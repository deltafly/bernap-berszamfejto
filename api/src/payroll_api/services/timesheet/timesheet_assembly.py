"""Havi jelenléti ív összeállítás (Mt. 134. §).

A `time_entry` (clock-in/out) és `time_off_request` (jóváhagyott szabadság)
táblákból havi bontásban összeállítja egy munkavállaló jelenléti adatait.

Output:
  - napi bontás: clock_in/out időpontok, ledolgozott óra, kategória
    (D=dolgozott, SZ=szabadság, T=táppénz, IT=igazolatlan, PI=pihenőnap)
  - havi totálok: ledolgozott napok, szabadság-napok, táppénz-napok, túlóra
  - éves YTD-túlóra (a 250/300/400-as keret-figyelmeztetésekhez)

Mt. 134. § kötelező: a munkáltató köteles munkaidő-nyilvántartást vezetni,
3 évig megőrizni.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class TimesheetNotFound(Exception):
    pass


class DayCategory(str, Enum):
    """A nap besorolása."""
    WORKED = "D"           # Dolgozott (volt clock-in és clock-out)
    VACATION = "SZ"        # Szabadság (engedélyezett)
    SICK_LEAVE = "BSZ"     # Betegszabadság
    SICK_BENEFIT = "T"     # Táppénz
    UNAUTHORIZED = "IT"    # Igazolatlan távollét
    REST_DAY = "PI"        # Pihenőnap (hétvége / ünnepnap)
    INCOMPLETE = "?"       # Csak részleges clock (pl. csak in nincs out)


@dataclass
class TimesheetDay:
    day_date: date
    day_of_week: str           # "H" / "K" / "Sze" / "Cs" / "P" / "Szo" / "V"
    category: DayCategory
    clock_in: Optional[datetime] = None
    clock_out: Optional[datetime] = None
    worked_hours: Decimal = Decimal("0")
    overtime_hours: Decimal = Decimal("0")  # > 8h ledolgozott
    note: str = ""                          # szabadság-típus, megjegyzés


@dataclass
class TimesheetEmployee:
    """Egy dolgozó havi jelenléti adatai."""
    employee_id: UUID
    full_name: str
    personnel_number: Optional[str]
    job_title: Optional[str]
    weekly_hours: Decimal
    daily_hours: Decimal       # weekly_hours / 5

    days: list[TimesheetDay] = field(default_factory=list)

    # Havi aggregátum
    days_worked: int = 0
    days_vacation: int = 0
    days_sick: int = 0
    days_unauthorized: int = 0
    days_rest: int = 0
    total_worked_hours: Decimal = Decimal("0")
    total_overtime_hours: Decimal = Decimal("0")

    # Éves YTD-túlóra (a 250/300/400-as keret-figyelmeztetésekhez)
    ytd_overtime_hours: Decimal = Decimal("0")


@dataclass
class TimesheetReport:
    company_name: str
    company_tax_number: str
    company_address: Optional[str]
    company_representative: Optional[str]
    period_year: int
    period_month: int
    generated_at: date
    employees: list[TimesheetEmployee] = field(default_factory=list)

    @property
    def label_hu(self) -> str:
        months = ["január", "február", "március", "április", "május", "június",
                  "július", "augusztus", "szeptember", "október", "november", "december"]
        return f"{self.period_year}. {months[self.period_month - 1]}"


_DOW_HU = ["H", "K", "Sze", "Cs", "P", "Szo", "V"]


# absence_kind / time_off_type.code → jelenléti kategória
def _absence_category(kind: str) -> DayCategory:
    if kind == "sick_leave_paid":
        return DayCategory.SICK_LEAVE
    if kind in ("sick_pay", "accident_sick_pay"):
        return DayCategory.SICK_BENEFIT
    return DayCategory.VACATION  # vacation / extra_vacation + egyéb távollét


def _code_category(code: str) -> DayCategory:
    if code == "BETEGSZ":
        return DayCategory.SICK_LEAVE
    if code == "TAPPENZ":
        return DayCategory.SICK_BENEFIT
    return DayCategory.VACATION


# ============================================================================
# Fő összeállító
# ============================================================================

async def assemble_timesheet(
    session: AsyncSession,
    employee_id: UUID,
    year: int,
    month: int,
) -> TimesheetEmployee:
    """Egy dolgozó havi jelenléti adatait gyűjti össze."""

    erow = await session.execute(text("""
        SELECT
          e.id, e.last_name, e.first_name, e.personnel_number,
          em.weekly_hours,
          (em.job_title) AS job_title
          FROM employee e
          LEFT JOIN employment em ON em.employee_id = e.id
            AND (em.end_date IS NULL OR em.end_date >= :p_start)
            AND em.start_date <= :p_end
         WHERE e.id = :eid
         ORDER BY (em.end_date IS NULL) DESC, em.start_date DESC
         LIMIT 1
    """), {"eid": str(employee_id),
           "p_start": date(year, month, 1),
           "p_end": date(year, month, calendar.monthrange(year, month)[1])})
    e = erow.mappings().first()
    if not e:
        raise TimesheetNotFound(f"Dolgozó nem található: {employee_id}")

    full_name = f"{e['last_name']} {e['first_name']}"
    weekly = Decimal(str(e["weekly_hours"] or 40))
    daily = (weekly / 5).quantize(Decimal("0.01"))

    # Clock-in/out adatok a hónapra
    p_start = date(year, month, 1)
    p_end = date(year, month, calendar.monthrange(year, month)[1])
    p_end_excl = p_end + timedelta(days=1)

    clocks = await session.execute(text("""
        SELECT direction, recorded_at
          FROM time_entry
         WHERE employee_id = :eid
           AND recorded_at >= :p_start
           AND recorded_at < :p_end_excl
         ORDER BY recorded_at
    """), {"eid": str(employee_id), "p_start": p_start, "p_end_excl": p_end_excl})

    clocks_by_day: dict[date, dict[str, datetime]] = {}
    for c in clocks.mappings():
        dt = c["recorded_at"]
        d = dt.date() if hasattr(dt, "date") else dt
        if d not in clocks_by_day:
            clocks_by_day[d] = {}
        # Ha több clock_in/out is van, az utolsót vesszük (vagy első in / utolsó out)
        if c["direction"] == "clock_in":
            if "in" not in clocks_by_day[d]:
                clocks_by_day[d]["in"] = dt
        else:
            clocks_by_day[d]["out"] = dt

    # Engedélyezett távollétek — ELSŐDLEGESEN a canonical `absence` táblából (ez a
    # számfejtést is tápláló forrás), kiegészítve a time_off_request-tel azokra a
    # (historikus) napokra, amikre még nincs absence-rekord. Hétvége nem számít
    # távollét-napnak (a szabadság munkanapokra jár, Mt. 115. §).
    leave_by_day: dict[date, tuple[DayCategory, str]] = {}

    abs_rows = await session.execute(text("""
        SELECT a.date, a.kind, tt.name AS off_name
          FROM absence a
          LEFT JOIN time_off_request tor ON tor.id = a.request_id
          LEFT JOIN time_off_type tt ON tt.id = tor.time_off_type_id
         WHERE a.employee_id = :eid
           AND a.deleted_at IS NULL
           AND a.date BETWEEN :p_start AND :p_end
    """), {"eid": str(employee_id), "p_start": p_start, "p_end": p_end})
    for r in abs_rows.mappings():
        d = r["date"]
        if d.weekday() < 5:
            leave_by_day[d] = (_absence_category(r["kind"]), r["off_name"] or r["kind"])

    tor_rows = await session.execute(text("""
        SELECT tor.start_date, tor.end_date, tt.code AS off_code, tt.name AS off_name
          FROM time_off_request tor
          JOIN time_off_type tt ON tt.id = tor.time_off_type_id
         WHERE tor.employee_id = :eid
           AND tor.state = 'approved'
           AND tor.start_date <= :p_end
           AND tor.end_date >= :p_start
    """), {"eid": str(employee_id), "p_start": p_start, "p_end": p_end})
    for leave in tor_rows.mappings():
        s = max(leave["start_date"], p_start)
        ee = min(leave["end_date"], p_end)
        d = s
        while d <= ee:
            if d.weekday() < 5 and d not in leave_by_day:
                leave_by_day[d] = (_code_category(leave["off_code"]), leave["off_name"])
            d += timedelta(days=1)

    days: list[TimesheetDay] = []
    days_worked = 0
    days_vacation = 0
    days_sick = 0
    days_unauthorized = 0
    days_rest = 0
    total_worked = Decimal("0")
    total_overtime = Decimal("0")

    d = p_start
    while d <= p_end:
        dow = d.weekday()  # 0=H..6=V
        dow_hu = _DOW_HU[dow]
        is_weekend = dow >= 5

        clock_in = clocks_by_day.get(d, {}).get("in")
        clock_out = clocks_by_day.get(d, {}).get("out")
        leave = leave_by_day.get(d)

        category: DayCategory
        worked = Decimal("0")
        overtime = Decimal("0")
        note = ""

        if leave:
            category, name = leave
            if category in (DayCategory.SICK_LEAVE, DayCategory.SICK_BENEFIT):
                days_sick += 1
            else:
                days_vacation += 1
            note = name
        elif clock_in and clock_out:
            # Ledolgozott
            delta = (clock_out - clock_in).total_seconds() / 3600
            worked = Decimal(str(round(delta, 2)))
            # 30 perc ebéd-szünet levonása ha 6 óránál többet dolgozott
            if worked > 6:
                worked -= Decimal("0.5")
            if worked > daily:
                overtime = (worked - daily).quantize(Decimal("0.01"))
            category = DayCategory.WORKED
            days_worked += 1
            total_worked += worked
            total_overtime += overtime
        elif is_weekend:
            category = DayCategory.REST_DAY
            days_rest += 1
        elif clock_in or clock_out:
            # Részleges
            category = DayCategory.INCOMPLETE
            note = "hiányzó clock"
        else:
            category = DayCategory.UNAUTHORIZED
            days_unauthorized += 1

        days.append(TimesheetDay(
            day_date=d,
            day_of_week=dow_hu,
            category=category,
            clock_in=clock_in,
            clock_out=clock_out,
            worked_hours=worked,
            overtime_hours=overtime,
            note=note,
        ))
        d += timedelta(days=1)

    # Éves YTD-túlóra (jan 1. − tárgyhó vége)
    ytd = await session.execute(text("""
        SELECT COALESCE(SUM(GREATEST(0,
          EXTRACT(epoch FROM (out_t.recorded_at - in_t.recorded_at)) / 3600 - :daily_hrs - 0.5
        )), 0) AS ytd_overtime
          FROM time_entry in_t
          JOIN time_entry out_t ON out_t.employee_id = in_t.employee_id
                               AND DATE(out_t.recorded_at) = DATE(in_t.recorded_at)
                               AND out_t.direction = 'clock_out'
         WHERE in_t.employee_id = :eid
           AND in_t.direction = 'clock_in'
           AND in_t.recorded_at >= :y_start
           AND in_t.recorded_at <= :p_end_dt
    """), {"eid": str(employee_id),
           "y_start": date(year, 1, 1),
           "p_end_dt": datetime.combine(p_end, time(23, 59, 59)),
           "daily_hrs": float(daily)})
    ytd_row = ytd.scalar()
    ytd_overtime = Decimal(str(ytd_row or 0)).quantize(Decimal("0.01"))

    return TimesheetEmployee(
        employee_id=employee_id,
        full_name=full_name,
        personnel_number=e["personnel_number"],
        job_title=e["job_title"],
        weekly_hours=weekly,
        daily_hours=daily,
        days=days,
        days_worked=days_worked,
        days_vacation=days_vacation,
        days_sick=days_sick,
        days_unauthorized=days_unauthorized,
        days_rest=days_rest,
        total_worked_hours=total_worked.quantize(Decimal("0.01")),
        total_overtime_hours=total_overtime.quantize(Decimal("0.01")),
        ytd_overtime_hours=ytd_overtime,
    )


async def assemble_timesheet_report(
    session: AsyncSession,
    employee_id: UUID,
    year: int,
    month: int,
) -> TimesheetReport:
    """Egy konkrét dolgozó havi jelenléti íve, cégadatokkal."""
    crow = await session.execute(text("""
        SELECT
          c.name, c.tax_number,
          c.address_postal_code, c.address_city,
          c.address_street_name, c.address_house_number,
          c.representative_name, c.representative_title
          FROM employee e
          JOIN company c ON c.id = e.company_id
         WHERE e.id = :eid
    """), {"eid": str(employee_id)})
    c = crow.mappings().first()
    if not c:
        raise TimesheetNotFound(f"Cég-adatok nem találhatók: {employee_id}")

    addr_parts = [p for p in [c["address_postal_code"], c["address_city"]] if p]
    if c["address_street_name"]:
        s = c["address_street_name"]
        if c["address_house_number"]:
            s += f" {c['address_house_number']}."
        addr_parts.append(s)
    addr = " ".join(addr_parts) if addr_parts else None

    rep = c["representative_name"]
    if rep and c["representative_title"]:
        rep = f"{rep} ({c['representative_title']})"

    employee = await assemble_timesheet(session, employee_id, year, month)

    return TimesheetReport(
        company_name=c["name"],
        company_tax_number=c["tax_number"] or "",
        company_address=addr,
        company_representative=rep,
        period_year=year,
        period_month=month,
        generated_at=date.today(),
        employees=[employee],
    )
