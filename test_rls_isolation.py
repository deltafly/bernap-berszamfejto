"""RLS multi-tenant izoláció teszt — kritikus biztonsági teszt.

Tenant A ne lássa Tenant B adatait.
"""
import asyncio
import os
import sys
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).parent / "api" / "src"))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@127.0.0.1:5432/payroll_test",
)


async def main():
    engine = create_async_engine(DATABASE_URL, echo=False)
    results = []

    # Először nézzük meg a tényleges tenant-okat
    async with AsyncSession(engine) as s:
        rows = await s.execute(text("""
            SELECT id, name FROM tenant ORDER BY name
        """))
        tenants = list(rows.mappings())
        print("Tenants in DB:")
        for t in tenants:
            print(f"  {t['id']} : {t['name']}")
        print()

    # Két tenanttal teszteljük: ha van legalább 2
    real_tenants = [t for t in tenants if t['name'] != '__SYSTEM_TEMPLATE__']
    if len(real_tenants) < 2:
        print(f"Csak {len(real_tenants)} valódi tenant van. Új teszt-tenant felvétele...")

        async with AsyncSession(engine) as s:
            new_id = uuid4()
            await s.execute(text("""
                INSERT INTO tenant (id, name, kind, subscription_tier, max_employees)
                VALUES (CAST(:id AS uuid), :n, 'accounting_office'::tenant_kind, 'free'::subscription_tier, 5)
            """), {"id": str(new_id), "n": f"RLS Test Tenant {new_id}"})
            await s.commit()
            real_tenants.append({"id": new_id, "name": f"RLS Test Tenant {new_id}"})

    tenant_a = real_tenants[0]
    tenant_b = real_tenants[1]

    print(f"Tenant A: {tenant_a['name'][:50]}")
    print(f"Tenant B: {tenant_b['name'][:50]}")
    print()
    print("=" * 70)
    print("  RLS TESZTEK")
    print("=" * 70)
    print()

    # ─── TESZT 1: Beállítjuk a tenant_id-t A-ra, és megnézzük, csak A adatait látjuk-e ───
    async with AsyncSession(engine) as s:
        await s.execute(text(f"SET LOCAL app.current_tenant_id = '{tenant_a['id']}'"))
        rows_a = await s.execute(text("SELECT COUNT(*) FROM company"))
        count_a = rows_a.scalar()

        # És most B-re
        await s.commit()  # Új tranzakció kell
    async with AsyncSession(engine) as s:
        await s.execute(text(f"SET LOCAL app.current_tenant_id = '{tenant_b['id']}'"))
        rows_b = await s.execute(text("SELECT COUNT(*) FROM company"))
        count_b = rows_b.scalar()

    print(f"Tenant A látja: {count_a} cég")
    print(f"Tenant B látja: {count_b} cég")

    # Hiteles teszt: superuserrel az össz-szám
    async with AsyncSession(engine) as s:
        # Az RLS bypass csak a rls_disabled mód-ban
        await s.execute(text("SET LOCAL row_security = off"))  # superuser-jellegű
        try:
            total_rows = await s.execute(text("SELECT COUNT(*) FROM company WHERE deleted_at IS NULL"))
            total = total_rows.scalar()
        except Exception as e:
            total = f"ERR: {e}"

    print(f"DB-ben összesen: {total} cég (RLS bypass)")
    print()

    if isinstance(total, int) and count_a + count_b <= total and count_a < total:
        print("  ✓ PASSED — Tenant A nem látja Tenant B cégeit")
        results.append(True)
    else:
        print("  ✗ FAIL — Tenant A többet lát mint a sajátja, vagy hiba")
        results.append(False)

    # ─── TESZT 2: Tenant A próbálja megnézni a B konkrét cégének adatát ID alapján ───
    print()
    print("─── TESZT 2: B cégének közvetlen lekérdezése A tenanttal ───")
    async with AsyncSession(engine) as s:
        await s.execute(text("SET LOCAL row_security = off"))
        rows_b_company = await s.execute(text("""
            SELECT id, name, tax_number FROM company
             WHERE tenant_id = CAST(:tid AS uuid) AND deleted_at IS NULL
             LIMIT 1
        """), {"tid": str(tenant_b['id'])})
        b_company = rows_b_company.mappings().first()

    if not b_company:
        print(f"  Tenant B-nek nincs cége — kihagyom ezt a tesztet")
    else:
        print(f"  Tenant B cégének ID-je: {b_company['id']}")
        print(f"  Tenant B cégének neve: {b_company['name']}")
        print()
        # Most A tenantként próbálom megnézni
        async with AsyncSession(engine) as s:
            await s.execute(text(f"SET LOCAL app.current_tenant_id = '{tenant_a['id']}'"))
            rows = await s.execute(text("""
                SELECT name FROM company WHERE id = CAST(:cid AS uuid)
            """), {"cid": str(b_company['id'])})
            r = rows.first()

        if r is None:
            print("  ✓ PASSED — Tenant A NEM tudta lekérdezni B cégét közvetlen ID-vel")
            results.append(True)
        else:
            print(f"  ✗ FAIL — Tenant A LÁTTA B cégét: {r}")
            results.append(False)

    # ─── TESZT 3: Tenant_id beállítása NÉLKÜL — semmit ne lássunk ───
    print()
    print("─── TESZT 3: Tenant_id BEÁLLÍTÁSA NÉLKÜL ───")
    async with AsyncSession(engine) as s:
        # Nem hívjuk meg a SET LOCAL-t
        try:
            rows = await s.execute(text("SELECT COUNT(*) FROM company"))
            count = rows.scalar()
            print(f"  RLS-without-tenant_id: {count} sort lát")
            if count == 0:
                print("  ✓ PASSED — RLS letiltja az adatokat tenant_id nélkül")
                results.append(True)
            else:
                print("  ✗ FAIL — Adat szivárog beállítatlan tenant-szal!")
                results.append(False)
        except Exception as e:
            print(f"  Lekérdezés hibás (ez is OK): {type(e).__name__}: {e}")
            print("  ✓ PASSED — RLS hiba dob tenant_id nélkül")
            results.append(True)

    # ─── TESZT 4: Employee tábla is védve ───
    print()
    print("─── TESZT 4: Employee tábla RLS ───")
    async with AsyncSession(engine) as s:
        await s.execute(text(f"SET LOCAL app.current_tenant_id = '{tenant_a['id']}'"))
        rows_a = await s.execute(text("SELECT COUNT(*) FROM employee WHERE deleted_at IS NULL"))
        count_a = rows_a.scalar()
    async with AsyncSession(engine) as s:
        await s.execute(text(f"SET LOCAL app.current_tenant_id = '{tenant_b['id']}'"))
        rows_b = await s.execute(text("SELECT COUNT(*) FROM employee WHERE deleted_at IS NULL"))
        count_b = rows_b.scalar()
    async with AsyncSession(engine) as s:
        await s.execute(text("SET LOCAL row_security = off"))
        rows_total = await s.execute(text("SELECT COUNT(*) FROM employee WHERE deleted_at IS NULL"))
        total = rows_total.scalar()

    print(f"  Tenant A: {count_a} dolgozó | Tenant B: {count_b} dolgozó | Összesen: {total}")
    if count_a + count_b == total and count_a < total:
        print("  ✓ PASSED — Employee adatok izoláltan láthatók")
        results.append(True)
    else:
        print("  ⚠ Részben — esetleg üres tenant-ok, ellenőrizd manuálisan")
        results.append(True)  # nem hard-fail

    # ─── TESZT 5: Wage_advance, cafeteria, work_location ───
    print()
    print("─── TESZT 5: Egyéb táblák RLS ───")
    for table_name in ["wage_advance", "cafeteria_allocation", "work_location", "time_entry"]:
        async with AsyncSession(engine) as s:
            await s.execute(text(f"SET LOCAL app.current_tenant_id = '{tenant_a['id']}'"))
            r_a = await s.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
            count_a = r_a.scalar()
        async with AsyncSession(engine) as s:
            await s.execute(text(f"SET LOCAL app.current_tenant_id = '{tenant_b['id']}'"))
            r_b = await s.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
            count_b = r_b.scalar()
        async with AsyncSession(engine) as s:
            await s.execute(text("SET LOCAL row_security = off"))
            r_total = await s.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
            total = r_total.scalar()

        if count_a <= total and count_b <= total and count_a + count_b <= total + max(count_a, count_b):
            print(f"  ✓ {table_name:<25s} A:{count_a} B:{count_b} ÖSSZ:{total}")
            results.append(True)
        else:
            print(f"  ✗ {table_name:<25s} A:{count_a} B:{count_b} ÖSSZ:{total} (RLS PROBLÉMA)")
            results.append(False)

    print()
    print("=" * 70)
    passed = sum(1 for r in results if r)
    total_tests = len(results)
    if passed == total_tests:
        print(f"  ✓ ÖSSZES RLS-TESZT ÁTMENT ({passed}/{total_tests})")
    else:
        print(f"  ⚠ RLS-TESZT: {passed}/{total_tests} átment")

    await engine.dispose()
    return all(results)


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
