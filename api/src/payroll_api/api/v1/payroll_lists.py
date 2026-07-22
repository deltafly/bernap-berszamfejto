"""Bérlap és más bér-lista PDF endpointok.

A REST endpointok a DB-ből olvassák a `pay_run` snapshotokat — sosem generálnak
fake adatot. Ha a kért hónapra nincs számfejtés: 404.
"""
import io
import zipfile
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from payroll_api.api.deps import get_current_user, get_db_with_rls
from payroll_api.services.payslips import (
    generate_payslip_pdf, render_payslip_html,
    generate_payroll_register_pdf, render_payroll_register_html,
    assemble_payroll_register, PayrollRegisterNotFound,
)
from payroll_api.services.payslips.assembly import (
    assemble_payslip, PayslipNotFound,
)

router = APIRouter(prefix="/v1/payroll", tags=["payroll-lists"])


@router.get("/payslip/{employee_id}/{year}/{month}.pdf")
async def get_payslip_pdf(
    employee_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """A/4 bérlap PDF letöltése. 404 ha az adott hónapra nincs pay_run snapshot."""
    try:
        payslip = await assemble_payslip(session, employee_id, year, month)
    except PayslipNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    pdf = generate_payslip_pdf(payslip)
    filename = f"berlap_{payslip.employee.personnel_number}_{year}_{month:02d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/payslip/{employee_id}/{year}/{month}.html")
async def get_payslip_html(
    employee_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Bérlap HTML preview admin-felületre (iframe). 404 ha nincs adat."""
    try:
        payslip = await assemble_payslip(session, employee_id, year, month)
    except PayslipNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    html = render_payslip_html(payslip)
    return Response(content=html, media_type="text/html; charset=utf-8")


# ============================================================================
# Bérjegyzék — havi cég-szintű mátrix
# ============================================================================

@router.get("/register/{company_id}/{year}/{month}.pdf")
async def get_payroll_register_pdf(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Bérjegyzék PDF (A/4 fekvő mátrix dolgozók × jogcímek). 404 ha
    a kért hónapra egy cég sem dolgozóra sincs pay_run snapshot."""
    try:
        register = await assemble_payroll_register(session, company_id, year, month)
    except PayrollRegisterNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    pdf = generate_payroll_register_pdf(register)
    filename = f"berjegyzek_{year}_{month:02d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/register/{company_id}/{year}/{month}.html")
async def get_payroll_register_html(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Bérjegyzék HTML preview admin-felületre."""
    try:
        register = await assemble_payroll_register(session, company_id, year, month)
    except PayrollRegisterNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    html = render_payroll_register_html(register)
    return Response(content=html, media_type="text/html; charset=utf-8")


# ============================================================================
# Banki átutalási lista
# ============================================================================

@router.get("/bank-transfer/{company_id}/{year}/{month}.pdf")
async def get_bank_transfer_pdf(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Banki átutalási lista PDF (A/4). 404 ha nincs banki kifizetésre dolgozó."""
    from payroll_api.services.payslips import (
        assemble_bank_transfer_list, generate_bank_transfer_pdf, PayoutListNotFound,
    )
    try:
        transfer = await assemble_bank_transfer_list(session, company_id, year, month)
    except PayoutListNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    pdf = generate_bank_transfer_pdf(transfer)
    filename = f"banki_atutalas_{year}_{month:02d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/bank-transfer/{company_id}/{year}/{month}.csv")
async def get_bank_transfer_csv(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Magyar bank-importálható CSV (Sorszám;Számlaszám;Név;Összeg;Közlemény)."""
    from payroll_api.services.payslips import (
        assemble_bank_transfer_list, export_bank_transfer_csv, PayoutListNotFound,
    )
    try:
        transfer = await assemble_bank_transfer_list(session, company_id, year, month)
    except PayoutListNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    csv_data = export_bank_transfer_csv(transfer)
    filename = f"banki_atutalas_{year}_{month:02d}.csv"
    return Response(
        content=csv_data.encode("utf-8-sig"),  # BOM-mal a magyar Excel kompatibilitás
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ============================================================================
# Készpénzes kifizetési jegyzék
# ============================================================================

@router.get("/cash-payout/{company_id}/{year}/{month}.pdf")
async def get_cash_payout_pdf(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Készpénzes kifizetési jegyzék PDF (A/4 + aláírás-oszlopok).
    404 ha nincs készpénzes dolgozó."""
    from payroll_api.services.payslips import (
        assemble_cash_payout_list, generate_cash_payout_pdf, PayoutListNotFound,
    )
    try:
        payout = await assemble_cash_payout_list(session, company_id, year, month)
    except PayoutListNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    pdf = generate_cash_payout_pdf(payout)
    filename = f"keszpenz_kifizetes_{year}_{month:02d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ============================================================================
# NAV adó-átutalási bizonylat
# ============================================================================

@router.get("/nav-payment/{company_id}/{year}/{month}.pdf")
async def get_nav_payment_pdf(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """NAV adó-átutalási bizonylat PDF (A/4). 404 ha nincs számfejtés a hónapra.

    A bizonylat tartalmazza a SZJA-előleget, TBJ-t, SZHO-t adónem-kódonként
    és NAV-számlaszámonként, illetve a 2608M bevallási határidőt.
    """
    from payroll_api.services.payslips import (
        assemble_nav_payment_summary, generate_nav_payment_pdf, NavPaymentNotFound,
    )
    try:
        summary = await assemble_nav_payment_summary(session, company_id, year, month)
    except NavPaymentNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    pdf = generate_nav_payment_pdf(summary)
    filename = f"nav_atutalas_{year}_{month:02d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ============================================================================
# Levonási jegyzék (letiltások, gyermektartás, bérelőleg-visszafizetés, ...)
# ============================================================================

@router.get("/deductions/{company_id}/{year}/{month}.pdf")
async def get_deduction_register_pdf(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Levonási jegyzék PDF (A/4). Részletes lista + típus szerinti
    átutalási összesítő. 404 ha nincs levonás a hónapra."""
    from payroll_api.services.payslips import (
        assemble_deduction_register, generate_deduction_register_pdf,
        DeductionRegisterNotFound,
    )
    try:
        register = await assemble_deduction_register(session, company_id, year, month)
    except DeductionRegisterNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    pdf = generate_deduction_register_pdf(register)
    filename = f"levonasi_jegyzek_{year}_{month:02d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ============================================================================
# Számfejtett dolgozók listája (havi audit + 2608M melléklet)
# ============================================================================

@router.get("/settled-employees/{company_id}/{year}/{month}.pdf")
async def get_settled_employees_pdf(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Számfejtett dolgozók listája PDF (A/4). Cég-szintű audit-lista
    a NAV-2608M-bevallás mellékleteként és a havi belső kontrollra.
    404 ha nincs számfejtés."""
    from payroll_api.services.payslips import (
        assemble_settled_employees, generate_settled_employees_pdf,
        SettledEmployeesNotFound,
    )
    try:
        emp_list = await assemble_settled_employees(session, company_id, year, month)
    except SettledEmployeesNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    pdf = generate_settled_employees_pdf(emp_list)
    filename = f"szamfejtett_dolgozok_{year}_{month:02d}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ============================================================================
# Főkönyvi feladás (CSV/XLSX a könyvelőszoftverbe importáláshoz)
# ============================================================================

@router.get("/ledger-feed/{company_id}/{year}/{month}.csv")
async def get_ledger_feed_csv(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Főkönyvi feladás RLB-Win kompatibilis CSV-formátumban.

    Pontosvesszős, UTF-8 BOM-mal — a magyar piacvezető könyvelőszoftverek
    natív importja:
       Sorszám;Dátum;T-számla;K-számla;Összeg;Megnevezés;Bizonylat-szám
    """
    from payroll_api.services.payslips import (
        assemble_ledger_feed, export_ledger_csv_rlb, LedgerFeedNotFound,
    )
    try:
        feed = await assemble_ledger_feed(session, company_id, year, month)
    except LedgerFeedNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    csv_data = export_ledger_csv_rlb(feed)
    filename = f"fokonyvi_feladas_{year}_{month:02d}.csv"
    return Response(
        content=csv_data.encode("utf-8-sig"),  # BOM a magyar Excel-kompatibilitásra
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Entry-Count": str(len(feed.entries)),
            "X-Total-Amount": f"{feed.total_debit:.0f}",
            "X-Balanced": "true" if feed.is_balanced else "false",
        },
    )


@router.get("/ledger-feed/{company_id}/{year}/{month}.xlsx")
async def get_ledger_feed_xlsx(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """Főkönyvi feladás XLSX-formátumban — formázott táblázat
    importálható minden hazai könyvelőszoftverbe."""
    from payroll_api.services.payslips import (
        assemble_ledger_feed, export_ledger_xlsx, LedgerFeedNotFound,
    )
    try:
        feed = await assemble_ledger_feed(session, company_id, year, month)
    except LedgerFeedNotFound as e:
        raise HTTPException(status_code=404, detail=str(e))

    xlsx_bytes = export_ledger_xlsx(feed)
    filename = f"fokonyvi_feladas_{year}_{month:02d}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ============================================================================
# Teljes havi dokumentum-csomag (ZIP) — minden kimenet egyben
# ============================================================================

@router.get("/bundle/{company_id}/{year}/{month}.zip")
async def get_payroll_bundle_zip(
    company_id: UUID = Path(...),
    year: int = Path(..., ge=2020, le=2099),
    month: int = Path(..., ge=1, le=12),
    user = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_with_rls),
) -> Response:
    """A havi számfejtés MINDEN dokumentumát egy ZIP-be csomagolja:
    dolgozónkénti bérlapok + cég-szintű listák (bérjegyzék, banki átutalás,
    készpénzes jegyzék, NAV-bizonylat, levonási jegyzék, számfejtett dolgozók,
    főkönyvi feladás).

    Defenzív: amelyik dokumentumhoz nincs adat (pl. nincs készpénzes dolgozó),
    azt csendben kihagyja. 404 csak akkor, ha a hónapra egyáltalán nincs
    számfejtés (a ZIP üres lenne).
    """
    from payroll_api.services.payslips import (
        generate_payroll_register_pdf,
        assemble_bank_transfer_list, generate_bank_transfer_pdf, export_bank_transfer_csv,
        assemble_cash_payout_list, generate_cash_payout_pdf,
        assemble_nav_payment_summary, generate_nav_payment_pdf,
        assemble_deduction_register, generate_deduction_register_pdf,
        assemble_settled_employees, generate_settled_employees_pdf,
        assemble_ledger_feed, export_ledger_csv_rlb,
        PayoutListNotFound, NavPaymentNotFound, DeductionRegisterNotFound,
        SettledEmployeesNotFound, LedgerFeedNotFound,
    )

    buf = io.BytesIO()
    added = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # --- Dolgozónkénti bérlapok ---
        rows = await session.execute(text("""
            SELECT DISTINCT e.id AS employee_id, e.personnel_number,
                   e.last_name, e.first_name
              FROM pay_run pr
              JOIN employment em ON em.id = pr.employment_id
              JOIN employee e ON e.id = em.employee_id
             WHERE pr.company_id = :cid
               AND pr.period_year = :year
               AND pr.period_month = :month
             ORDER BY e.last_name, e.first_name
        """), {"cid": str(company_id), "year": year, "month": month})
        for r in rows.mappings():
            try:
                payslip = await assemble_payslip(session, r["employee_id"], year, month)
            except PayslipNotFound:
                continue
            pdf = generate_payslip_pdf(payslip)
            pn = r["personnel_number"] or str(r["employee_id"])[:8]
            zf.writestr(f"berlapok/berlap_{pn}_{year}_{month:02d}.pdf", pdf)
            added += 1

        # --- Cég-szintű listák (mind defenzív) ---
        try:
            reg = await assemble_payroll_register(session, company_id, year, month)
            zf.writestr(f"berjegyzek_{year}_{month:02d}.pdf",
                        generate_payroll_register_pdf(reg))
            added += 1
        except PayrollRegisterNotFound:
            pass

        try:
            transfer = await assemble_bank_transfer_list(session, company_id, year, month)
            zf.writestr(f"banki_atutalas_{year}_{month:02d}.pdf",
                        generate_bank_transfer_pdf(transfer))
            zf.writestr(f"banki_atutalas_{year}_{month:02d}.csv",
                        export_bank_transfer_csv(transfer).encode("utf-8-sig"))
            added += 1
        except PayoutListNotFound:
            pass

        try:
            payout = await assemble_cash_payout_list(session, company_id, year, month)
            zf.writestr(f"keszpenz_kifizetes_{year}_{month:02d}.pdf",
                        generate_cash_payout_pdf(payout))
            added += 1
        except PayoutListNotFound:
            pass

        try:
            summary = await assemble_nav_payment_summary(session, company_id, year, month)
            zf.writestr(f"nav_atutalas_{year}_{month:02d}.pdf",
                        generate_nav_payment_pdf(summary))
            added += 1
        except NavPaymentNotFound:
            pass

        try:
            dreg = await assemble_deduction_register(session, company_id, year, month)
            zf.writestr(f"levonasi_jegyzek_{year}_{month:02d}.pdf",
                        generate_deduction_register_pdf(dreg))
            added += 1
        except DeductionRegisterNotFound:
            pass

        try:
            emp_list = await assemble_settled_employees(session, company_id, year, month)
            zf.writestr(f"szamfejtett_dolgozok_{year}_{month:02d}.pdf",
                        generate_settled_employees_pdf(emp_list))
            added += 1
        except SettledEmployeesNotFound:
            pass

        try:
            feed = await assemble_ledger_feed(session, company_id, year, month)
            zf.writestr(f"fokonyvi_feladas_{year}_{month:02d}.csv",
                        export_ledger_csv_rlb(feed).encode("utf-8-sig"))
            added += 1
        except LedgerFeedNotFound:
            pass

    if added == 0:
        raise HTTPException(
            status_code=404,
            detail="Nincs számfejtés a kért hónapra — a csomag üres lenne.",
        )

    filename = f"berszamfejtes_csomag_{year}_{month:02d}.zip"
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
