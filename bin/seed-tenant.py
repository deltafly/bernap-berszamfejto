#!/usr/bin/env python3
"""Új tenant és cég létrehozása interaktívan.

Használat:
    python bin/seed-tenant.py

Ez a script egy könyvelő által futtatható, ami egy új ügyfelet indít.
Elkér minden szükséges adatot, és létrehozza:
  - tenant (az ügyfél, akinek az alkalmazás bérelve van)
  - company (a tenant által kezelt cég)
  - első admin app_user (be tud lépni)
"""
from __future__ import annotations
import asyncio
import os
import sys
from getpass import getpass
from pathlib import Path

# Argonid2 jelszó-hash
sys.path.insert(0, str(Path(__file__).parent.parent / "api" / "src"))

from argon2 import PasswordHasher
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine


async def main():
    print("═" * 64)
    print("  BÉRSZÁMFEJTŐ SaaS — Új ügyfél onboarding")
    print("═" * 64)
    print()

    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url:
        print("HIBA: DATABASE_URL env változó nincs beállítva.")
        sys.exit(1)

    # ─── Adatok bekérése ───────────────────────────────────────
    print("→ Tenant adatok (a könyvelő-iroda vagy maga az ügyfél)")
    tenant_name = input("  Tenant neve (pl. 'Kovács Bt.'): ").strip()
    if not tenant_name:
        print("HIBA: Tenant neve kötelező."); sys.exit(1)

    print()
    print("→ Cég adatok (amelyiknek bér-számfejtést végzünk)")
    company_name = input("  Cégnév: ").strip()
    tax_number = input("  Adószám (8-1-2 formátum, pl. 12345678-1-43): ").strip()
    company_reg_number = input("  Cégjegyzékszám (pl. 01-09-123456): ").strip()

    address_postal = input("  Cég-irányítószám: ").strip()
    address_city = input("  Cég-város: ").strip()
    address_street = input("  Cég-utca: ").strip()
    address_house = input("  Cég-házszám: ").strip()

    contact_email = input("  Cég-email: ").strip()
    contact_phone = input("  Cég-telefon: ").strip()

    representative_name = input("  Cég képviselője (név): ").strip()
    representative_title = input("  Pozíció (default: ügyvezető): ").strip() or "ügyvezető"

    bank_account = input("  Cég bankszámlaszáma (3×8 számjegy): ").strip()

    print()
    print("→ Első admin felhasználó (aki belép a webes admin-felületre)")
    admin_email = input("  Email: ").strip()
    admin_name = input("  Név: ").strip()
    admin_password = getpass("  Jelszó (minimum 12 karakter): ")
    if len(admin_password) < 12:
        print("HIBA: A jelszó legalább 12 karakter legyen.")
        sys.exit(1)

    # ─── Megerősítés ──────────────────────────────────────────
    print()
    print("─" * 64)
    print(f"  Tenant:       {tenant_name}")
    print(f"  Cég:          {company_name} ({tax_number})")
    print(f"  Cím:          {address_postal} {address_city}, {address_street} {address_house}")
    print(f"  Képviselő:    {representative_name} ({representative_title})")
    print(f"  Admin user:   {admin_email} ({admin_name})")
    print("─" * 64)
    confirm = input("  Létrehozzuk? [igen/nem]: ").strip().lower()
    if confirm not in ("igen", "i", "y", "yes"):
        print("Megszakítva.")
        sys.exit(0)

    # ─── Bevitelt végző session ───────────────────────────────
    engine = create_async_engine(db_url, echo=False)
    ph = PasswordHasher()
    pw_hash = ph.hash(admin_password)

    async with AsyncSession(engine) as s:
        # 1. Tenant
        tn = await s.execute(text("""
            INSERT INTO tenant (name, is_active)
            VALUES (:n, true)
            RETURNING id
        """), {"n": tenant_name})
        tenant_id = tn.scalar()

        # 2. Az új tenant RLS-kontextusa
        await s.execute(text(f"SET LOCAL app.tenant_id = '{tenant_id}'"))

        # 3. Bootstrap tax_constants és wage_codes katalógusát a __SYSTEM_TEMPLATE__-ből
        # (ezt az onboarding service teszi élesben — itt a séma-shared globalokat
        # használjuk, vagy másoljuk a template tenant-ből)
        # A mostani séma a tax_constants és wage_code katalógus-globalt vagy
        # tenant-szintűt egyaránt támogathat — ha kell, másoljuk.

        # 4. Company
        c = await s.execute(text("""
            INSERT INTO company (
              tenant_id, name, tax_number, company_registration_number,
              address_postal_code, address_city, address_street_name, address_house_number,
              contact_email, contact_phone, bank_account_number,
              representative_name, representative_title, is_active
            )
            VALUES (
              :tid, :n, :tn, :cgsz,
              :pc, :ci, :st, :hn,
              :em, :ph, :bk,
              :rn, :rt, true
            )
            RETURNING id
        """), {
            "tid": str(tenant_id), "n": company_name, "tn": tax_number,
            "cgsz": company_reg_number,
            "pc": address_postal, "ci": address_city,
            "st": address_street, "hn": address_house,
            "em": contact_email, "ph": contact_phone, "bk": bank_account,
            "rn": representative_name, "rt": representative_title,
        })
        company_id = c.scalar()

        # 5. Admin user
        await s.execute(text("""
            INSERT INTO app_user (
              tenant_id, email, password_hash, display_name, is_active
            )
            VALUES (:tid, :em, :pw, :nm, true)
        """), {
            "tid": str(tenant_id), "em": admin_email,
            "pw": pw_hash, "nm": admin_name,
        })

        await s.commit()

    print()
    print("═" * 64)
    print("  ✓ Onboarding sikeres!")
    print(f"  Tenant ID:  {tenant_id}")
    print(f"  Company ID: {company_id}")
    print()
    print("  Belépés a webes admin-felületre:")
    print(f"    Email:   {admin_email}")
    print(f"    Jelszó:  (a megadott)")
    print("═" * 64)


if __name__ == "__main__":
    asyncio.run(main())
