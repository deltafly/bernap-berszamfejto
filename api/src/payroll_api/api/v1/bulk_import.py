"""Tömeges import endpoint-ok (Excel/CSV → dolgozók).

A könyvelőiroda Excel-tábla feltöltésével egyszerre több dolgozót tud felvenni
egy céghez. A feltöltött fájlt validáljuk, hibás sorokat jelöljük, és
visszaadjuk a sikeres + sikertelen rekordok számát.

Excel-formátum (kötelező oszlopok az 1. sorban):
  personnel_number, last_name, first_name, mother_name, birth_place,
  birth_date, tax_id, social_security_id, postal_code, city, street, house_no,
  bank_account, monthly_wage, job_title, feor_code, start_date

Date-formátum: YYYY-MM-DD (vagy Excel-date)
"""
from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Optional
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_db_with_rls, require_role
from payroll_api.core.auth import TokenPayload

router = APIRouter(prefix="/v1/bulk-import", tags=["bulk-import"])


REQUIRED_COLUMNS = [
    "personnel_number",
    "last_name",
    "first_name",
    "tax_id",
    "social_security_id",
    "monthly_wage",
]

OPTIONAL_COLUMNS = [
    "mother_name", "birth_place", "birth_date",
    "postal_code", "city", "street", "house_no",
    "bank_account", "job_title", "feor_code", "start_date",
]


class BulkImportResult(BaseModel):
    total_rows: int
    successful: int
    failed: int
    errors: list[dict]  # [{row: 3, message: "..."}]
    created_employees: list[dict]  # [{personnel_number, name, id}]


class BulkImportPreview(BaseModel):
    total_rows: int
    valid_rows: int
    invalid_rows: int
    errors: list[dict]
    sample_rows: list[dict]  # első 5 sor


def _parse_date(value) -> Optional[date]:
    """Excel-cella date-objektummá."""
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        # YYYY-MM-DD
        try:
            return datetime.strptime(s, "%Y-%m-%d").date()
        except ValueError:
            pass
        # YYYY.MM.DD
        try:
            return datetime.strptime(s, "%Y.%m.%d").date()
        except ValueError:
            pass
        raise ValueError(f"Érvénytelen dátum: {s!r}")
    return None


def _parse_xlsx(content: bytes) -> tuple[list[str], list[dict]]:
    """Excel fájl → (header_list, list_of_row_dicts).

    Az 1. sor a header. Üres sorokat kihagyjuk.
    """
    from openpyxl import load_workbook
    wb = load_workbook(filename=io.BytesIO(content), data_only=True, read_only=True)
    ws = wb.active
    if ws is None:
        raise ValueError("Üres Excel-fájl")

    rows_iter = ws.iter_rows(values_only=True)
    try:
        header_row = next(rows_iter)
    except StopIteration:
        raise ValueError("Hiányzó header (üres fájl)")

    headers = [str(c).strip() if c else "" for c in header_row]

    rows = []
    for row in rows_iter:
        # Üres sor kihagyása
        if not any(c is not None and c != "" for c in row):
            continue
        rd = {}
        for i, h in enumerate(headers):
            if not h:
                continue
            rd[h] = row[i] if i < len(row) else None
        rows.append(rd)
    return headers, rows


def _parse_csv(content: bytes) -> tuple[list[str], list[dict]]:
    """CSV fájl → (header_list, list_of_row_dicts)."""
    import csv
    text_io = io.StringIO(content.decode("utf-8-sig"))
    reader = csv.DictReader(text_io)
    headers = list(reader.fieldnames or [])
    rows = [dict(r) for r in reader]
    return headers, rows


def _validate_row(row: dict, row_index: int) -> list[str]:
    """Egy soron a validációs hibákat visszaadja (üres lista = OK)."""
    errors = []

    for col in REQUIRED_COLUMNS:
        value = row.get(col)
        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"Hiányzó kötelező mező: {col}")

    # Adóazonosító 10 számjegy
    tax_id = row.get("tax_id")
    if tax_id is not None:
        s = str(tax_id).strip()
        if s and (not s.isdigit() or len(s) != 10):
            errors.append(f"Adóazonosító 10 számjegyű kell legyen: {s!r}")

    # TAJ 9 számjegy (kötőjellel megengedett)
    taj = row.get("social_security_id")
    if taj is not None:
        s = str(taj).strip().replace("-", "")
        if s and (not s.isdigit() or len(s) != 9):
            errors.append(f"TAJ-szám 9 számjegyű kell legyen: {taj!r}")

    # Havi bér > 0
    wage = row.get("monthly_wage")
    if wage is not None and wage != "":
        try:
            w = Decimal(str(wage))
            if w <= 0:
                errors.append("Havi bér pozitív kell legyen")
        except Exception:
            errors.append(f"Érvénytelen havi bér: {wage!r}")

    # Dátumok
    try:
        _parse_date(row.get("birth_date"))
    except ValueError as e:
        errors.append(f"Születési dátum: {e}")
    try:
        _parse_date(row.get("start_date"))
    except ValueError as e:
        errors.append(f"Kezdés dátuma: {e}")

    return errors


@router.post("/employees/preview", response_model=BulkImportPreview)
async def preview_employees_import(
    file: UploadFile = File(...),
    _user: TokenPayload = Depends(require_role("tenant_admin", "hr_manager")),
):
    """Excel/CSV feltöltés előzetes validációja — semmit nem ment, csak elemzi."""
    content = await file.read()
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Üres fájl")

    filename = file.filename or ""
    try:
        if filename.endswith(".xlsx"):
            headers, rows = _parse_xlsx(content)
        elif filename.endswith(".csv"):
            headers, rows = _parse_csv(content)
        else:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Csak .xlsx és .csv fájlokat fogadunk el",
            )
    except Exception as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Fájl-elemzés sikertelen: {e}")

    # Header-ellenőrzés
    missing = [c for c in REQUIRED_COLUMNS if c not in headers]
    if missing:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Hiányzó oszlopok: {', '.join(missing)}",
        )

    errors = []
    valid_count = 0
    for i, row in enumerate(rows, start=2):  # 2-től, mert az 1. sor a header
        row_errors = _validate_row(row, i)
        if row_errors:
            errors.append({"row": i, "messages": row_errors})
        else:
            valid_count += 1

    return BulkImportPreview(
        total_rows=len(rows),
        valid_rows=valid_count,
        invalid_rows=len(rows) - valid_count,
        errors=errors[:50],  # max 50 hiba megjelenítve
        sample_rows=[{k: str(v) if v is not None else "" for k, v in r.items()} for r in rows[:5]],
    )


@router.post("/employees/{company_id}", response_model=BulkImportResult)
async def execute_employees_import(
    company_id: UUID,
    file: UploadFile = File(...),
    db: Annotated[AsyncSession, Depends(get_db_with_rls)] = None,
    user: Annotated[TokenPayload, Depends(require_role("tenant_admin", "hr_manager"))] = None,
):
    """Excel/CSV feltöltés és ténylegesen mentés.

    Csak a hiba nélküli sorokat menti, hibásokat kihagyja és listázza.
    """
    content = await file.read()
    if not content:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Üres fájl")

    # Cég ellenőrzés
    cr = await db.execute(
        text("SELECT id FROM company WHERE id = CAST(:cid AS uuid) AND deleted_at IS NULL"),
        {"cid": str(company_id)},
    )
    if not cr.scalar():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cég nem található")

    filename = file.filename or ""
    if filename.endswith(".xlsx"):
        headers, rows = _parse_xlsx(content)
    elif filename.endswith(".csv"):
        headers, rows = _parse_csv(content)
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Csak .xlsx és .csv")

    missing = [c for c in REQUIRED_COLUMNS if c not in headers]
    if missing:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Hiányzó oszlopok: {', '.join(missing)}",
        )

    errors = []
    created = []

    for i, row in enumerate(rows, start=2):
        row_errors = _validate_row(row, i)
        if row_errors:
            errors.append({"row": i, "messages": row_errors})
            continue

        try:
            emp_id = uuid4()
            await db.execute(text("""
                INSERT INTO employee (
                  id, tenant_id, company_id, personnel_number,
                  last_name, first_name, mother_name, birth_place, birth_date,
                  tax_id, social_security_id,
                  permanent_postal_code, permanent_city, permanent_street_name, permanent_house_number,
                  bank_account, is_active
                ) VALUES (
                  CAST(:id AS uuid), CAST(:tid AS uuid), CAST(:cid AS uuid), :pn,
                  :ln, :fn, :mn, :bp, :bd,
                  :tax, :ssi,
                  :pc, :ci, :st, :hn,
                  :bank, true
                )
            """), {
                "id": str(emp_id), "tid": str(user.tid), "cid": str(company_id),
                "pn": str(row.get("personnel_number") or "").strip(),
                "ln": str(row.get("last_name") or "").strip(),
                "fn": str(row.get("first_name") or "").strip(),
                "mn": str(row.get("mother_name") or "").strip() or None,
                "bp": str(row.get("birth_place") or "").strip() or None,
                "bd": _parse_date(row.get("birth_date")),
                "tax": str(row.get("tax_id") or "").strip(),
                "ssi": str(row.get("social_security_id") or "").strip().replace("-", ""),
                "pc": str(row.get("postal_code") or "").strip() or None,
                "ci": str(row.get("city") or "").strip() or None,
                "st": str(row.get("street") or "").strip() or None,
                "hn": str(row.get("house_no") or "").strip() or None,
                "bank": str(row.get("bank_account") or "").strip() or None,
            })

            # Munkaviszony alap
            wage = Decimal(str(row.get("monthly_wage")))
            start = _parse_date(row.get("start_date")) or date.today()
            await db.execute(text("""
                INSERT INTO employment (
                  tenant_id, employee_id, kind, start_date, income_type,
                  contract_type, feor_code, agreed_wage, weekly_hours,
                  payment_method, bank_account_number, job_title,
                  apply_minimum_wage, pay_via_transfer
                ) VALUES (
                  CAST(:tid AS uuid), CAST(:eid AS uuid),
                  'foglalkozas_fo'::employment_kind, :sd,
                  'monthly_salary'::income_type, 'indefinite'::contract_type,
                  :feor, :wage, 40,
                  'bank_transfer'::payment_method,
                  :bank, :title, true, true
                )
            """), {
                "tid": str(user.tid), "eid": str(emp_id), "sd": start,
                "feor": str(row.get("feor_code") or "").strip() or None,
                "wage": wage,
                "bank": str(row.get("bank_account") or "").strip() or None,
                "title": str(row.get("job_title") or "").strip() or None,
            })

            created.append({
                "id": str(emp_id),
                "personnel_number": str(row.get("personnel_number")),
                "name": f"{row.get('last_name')} {row.get('first_name')}",
            })
        except Exception as e:
            errors.append({"row": i, "messages": [f"Adatbázis-hiba: {str(e)[:100]}"]})

    await db.commit()

    return BulkImportResult(
        total_rows=len(rows),
        successful=len(created),
        failed=len(errors),
        errors=errors[:50],
        created_employees=created,
    )


@router.get("/employees/template.csv")
async def download_csv_template(
    _user: TokenPayload = Depends(require_role("tenant_admin", "hr_manager")),
):
    """CSV-sablon letöltés a tömeges importhoz."""
    from fastapi.responses import Response
    header = ",".join(REQUIRED_COLUMNS + OPTIONAL_COLUMNS)
    sample = ",".join([
        "EMP-001",  # personnel_number
        "Kovács",   # last_name
        "János",    # first_name
        "8123456787",  # tax_id
        "123-456-788",  # social_security_id
        "450000",   # monthly_wage
        # Optional
        "Nagy Mária",  # mother_name
        "Budapest",     # birth_place
        "1985-06-15",   # birth_date
        "1234", "Budapest", "Fő utca", "10",  # cím
        "11600006-12345678-12345678",  # bank
        "kőműves",  # job_title
        "7112",     # feor_code
        "2026-01-01",  # start_date
    ])
    content = f"{header}\n{sample}\n"
    return Response(
        content="\ufeff" + content,  # UTF-8 BOM Excel-kompatibilitáshoz
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="employee_import_template.csv"'},
    )
