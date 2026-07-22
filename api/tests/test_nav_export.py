"""NAV-export validátorok és IMP-író tesztek."""
from datetime import date
from decimal import Decimal

import pytest

from payroll_api.services.nav_export import (
    NavValidationError,
    validate_tax_id,
    validate_taj,
    validate_employer_tax_number,
    ImpWriter,
)
from payroll_api.services.nav_export.forms import (
    generate_26t1041,
    T1041Employer,
    T1041Entry,
    T1041Person,
    generate_2608m,
    generate_2608a,
    Form2608Employer,
    Form2608Period,
    Form2608EmployeeLine,
)


# ============================================================================
# Validátor tesztek
# ============================================================================

class TestTaxId:
    def test_valid_tax_id(self):
        # 8372215336 — érvényes adóazonosító (példaszám)
        # Ellenőrző számítás: 8*1 + 3*2 + 7*3 + 2*4 + 2*5 + 1*6 + 5*7 + 3*8 + 3*9
        # = 8 + 6 + 21 + 8 + 10 + 6 + 35 + 24 + 27 = 145; 145 % 11 = 2 ≠ 6, hibás
        # Generáljunk valódit:
        # 1+2*2+3*3+4*4+5*5+6*6+7*7+8*8+9*9 = 1+4+9+16+25+36+49+64+81 = 285
        # 285 % 11 = 10 → érvénytelen kombináció (ezt a NAV nem osztja ki)
        # Próbáljuk: 8000000019 — első '8', utána 0-k, utolsó: 0*1+0*2+...+0*9 = 0; check = 0
        # de a leadership nem kérdez ide bele 8-tól, csak '8' bevezetéssel
        # Egyszerűbb: kreáljuk meg a check-et programatikusan
        digits = [8, 0, 7, 4, 6, 1, 5, 2, 3]
        weighted = sum(d * (i + 1) for i, d in enumerate(digits))
        check = weighted % 11
        if check != 10:
            tax_id = ''.join(str(d) for d in digits) + str(check)
            assert validate_tax_id(tax_id) == tax_id

    def test_invalid_length(self):
        with pytest.raises(NavValidationError, match="10 számjegy"):
            validate_tax_id("12345")

    def test_invalid_check_digit(self):
        with pytest.raises(NavValidationError, match="ellenőrző száma hibás"):
            validate_tax_id("8000000000")  # 0 ellenőrző helyett 0, de a számolás más

    def test_strips_dashes(self):
        # Generáljuk meg az érvényes számot, aztán szúrjunk be kötőjeleket
        digits = [8, 1, 2, 3, 4, 5, 6, 7, 8]
        weighted = sum(d * (i + 1) for i, d in enumerate(digits))
        check = weighted % 11
        if check != 10:
            tax_id = ''.join(str(d) for d in digits) + str(check)
            with_dashes = tax_id[:3] + "-" + tax_id[3:]
            assert validate_tax_id(with_dashes) == tax_id


class TestTaj:
    def test_valid_taj(self):
        # Generáljuk: 12345678X, ahol X = (1+3+5+7)*3 + (2+4+6+8)*7 mod 10
        # = 16*3 + 20*7 = 48 + 140 = 188; 188 % 10 = 8 → 123456788
        assert validate_taj("123456788") == "123456788"

    def test_taj_with_dashes(self):
        assert validate_taj("123-456-788") == "123456788"

    def test_invalid_check(self):
        with pytest.raises(NavValidationError):
            validate_taj("123456789")

    def test_invalid_length(self):
        with pytest.raises(NavValidationError, match="9 számjegy"):
            validate_taj("12345")


class TestEmployerTaxNumber:
    def test_valid(self):
        # 12345678 → check szám: súlyok [9,7,3,1,9,7,3]
        # 1*9 + 2*7 + 3*3 + 4*1 + 5*9 + 6*7 + 7*3 = 9+14+9+4+45+42+21 = 144
        # 10 - (144 % 10) = 10 - 4 = 6, mod 10 = 6
        # Tehát check = 6, és típuskód 0-5, terület 01-44
        # → 12345676-1-12 érvényes
        assert validate_employer_tax_number("12345676-1-12") == "12345676112"

    def test_invalid_check(self):
        with pytest.raises(NavValidationError, match="ellenőrző száma"):
            validate_employer_tax_number("12345678-1-12")

    def test_invalid_type_code(self):
        # 7-es típuskód érvénytelen
        with pytest.raises(NavValidationError, match="típus-kódja"):
            validate_employer_tax_number("12345676-7-12")


# ============================================================================
# IMP writer tesztek
# ============================================================================

class TestImpWriter:
    def test_basic_structure(self):
        w = ImpWriter(barcode="0123456789")
        sheet = w.sheet("2608A-01-01")
        sheet.add("D_NEV", "Pamut Labor Kft.")
        sheet.add("D_OSSZEG", Decimal("123456"))
        sheet.add("D_DATUM", date(2026, 5, 15))

        out = w.to_string()
        assert out.startswith("[F]0123456789\r\n")
        assert "[B]2608A-01-01\r\n" in out
        assert "[M]D_NEV=Pamut Labor Kft.\r\n" in out
        assert "[M]D_OSSZEG=123456\r\n" in out
        assert "[M]D_DATUM=20260515\r\n" in out
        assert out.endswith("[E]\r\n")

    def test_empty_values_skipped(self):
        w = ImpWriter(barcode="0000000001")
        sheet = w.sheet("2608A")
        sheet.add("D_VALAMI", "")
        sheet.add("D_MASIK", None)
        sheet.add("D_NEV", "Cég")

        out = w.to_string()
        assert "D_VALAMI" not in out
        assert "D_MASIK" not in out
        assert "D_NEV=Cég" in out

    def test_win_1250_encoding(self):
        w = ImpWriter(barcode="0000000001")
        sheet = w.sheet("2608A")
        sheet.add("D_NEV", "Árpád Kft. — Győrszentiván")  # tele ékezetekkel

        b = w.to_bytes()
        assert isinstance(b, bytes)
        # Visszaolvasva CP1250-ben minden karakter értelmes
        decoded = b.decode("cp1250")
        assert "Árpád" in decoded
        assert "Győrszentiván" in decoded

    def test_idempotent_sheet(self):
        w = ImpWriter(barcode="0000000001")
        s1 = w.sheet("2608M-001")
        s2 = w.sheet("2608M-001")
        assert s1 is s2  # ugyanaz a tárgy


# ============================================================================
# T1041 form tests
# ============================================================================

class TestT1041:
    """08E (T1041) — VALÓDI ÁNYK fid-eket emit-el (NAV_T1041_5_0.tem.enyk).

    Főlap: `08E` (0A0001…), pótlap: `13.pótlap-NNNN` (0BXXXX…). Jelleg:
    U = belépés, V = jogviszony vége (kilépés). Lásd nav-anyk-field-codes.
    """

    def test_basic_entry_export(self):
        employer = T1041Employer(
            tax_number="12345676-1-12",
            name="Demo KKV Kft.",
            contact_email="hr@example.hu",
        )

        entry = T1041Entry(
            operation="entry",
            person=T1041Person(
                last_name="Kovács",
                first_name="József",
                tax_id=None,  # opcionális
                taj="123456788",
                birth_date=date(1985, 6, 9),
                mother_name="Szabó Erzsébet",
                nationality="HU",
            ),
            employment_kind_code="1101",  # munkaviszony
            feor08_code="3611",
            insurance_start_date=date(2026, 5, 1),
            weekly_hours=Decimal("40"),
            is_minimum_wage_paid=False,
        )

        result = generate_26t1041(employer, [entry], submission_date=date(2026, 5, 9))
        text = result.decode("cp1250")

        assert "[F]" in text
        assert "[B]08E" in text                       # főlap
        assert "0A0001E001A=12345676112" in text      # adózó adószáma
        assert "0A0001E008A=Demo KKV Kft." in text    # adózó neve
        assert "0A0001E011A=hr@example.hu" in text    # ügyintéző e-mail
        assert "0A0001E012A=1" in text                # 13. pótlapok darabszáma
        assert "[B]13.pótlap-0001" in text            # 13. pótlap, 1. példány
        assert "0B0001D004A=123456788" in text        # TAJ
        assert "0B0001D007A=Kovács" in text           # családi név
        assert "0B0001D008A=József" in text           # utónév
        assert "0B0001E001A=U" in text                # jelleg = új jogviszony
        assert "0B0001F0001CA=20260501" in text       # A3 jogviszony kezdete
        assert "0B0001F0003BA=1101" in text           # A5 jogviszonykód
        assert "0B0001F0004BA=3611" in text           # A6 FEOR-08
        assert "0B0001F0010CA=1" in text              # A11 jogviszony sorszáma (2026-os kezdet)
        assert "[E]" in text

    def test_invalid_tax_id_raises(self):
        employer = T1041Employer(tax_number="12345676-1-12", name="Cég Kft.")
        entry = T1041Entry(
            operation="entry",
            person=T1041Person(
                last_name="Kovács",
                first_name="József",
                tax_id="0000000001",  # checksum 0, de utolsó 1 → hibás
            ),
            employment_kind_code="1101",
        )
        with pytest.raises(NavValidationError):
            generate_26t1041(employer, [entry])

    def test_exit_jogviszony_vege(self):
        """Kilépés = V (változás) jelleg, a jogviszony vége a B4 oszlopba (F0002FA)."""
        employer = T1041Employer(tax_number="12345676-1-12", name="Cég Kft.")
        entry = T1041Entry(
            operation="exit",
            person=T1041Person(
                last_name="Tóth",
                first_name="Anna",
                taj="123456788",
            ),
            employment_kind_code="1101",
            insurance_start_date=date(2025, 3, 1),  # 2026 előtti kezdet → nincs sorszám
            insurance_end_date=date(2026, 4, 30),
        )
        result = generate_26t1041(employer, [entry])
        text = result.decode("cp1250")
        assert "0B0001E001A=V" in text                # jelleg = változás (jogviszony vége)
        assert "0B0001F0001CA=20250301" in text       # A3 kezdet (azonosítás)
        assert "0B0001F0003BA=1101" in text           # A5 jogviszonykód (azonosítás)
        assert "0B0001F0002FA=20260430" in text       # B4 jogviszony vége
        assert "0B0001F0010CA" not in text            # 2026 előtti kezdet → nincs sorszám

    def test_sorszam_only_for_2026_start(self):
        """A jogviszony sorszáma (A11) csak 2025.12.31 utáni kezdetnél kerül ki."""
        employer = T1041Employer(tax_number="12345676-1-12", name="Cég Kft.")
        old = T1041Entry(
            operation="entry",
            person=T1041Person(last_name="Kis", first_name="Pál", taj="123456788"),
            employment_kind_code="1101",
            insurance_start_date=date(2025, 6, 1),
        )
        text = generate_26t1041(employer, [old]).decode("cp1250")
        assert "0B0001F0010CA" not in text


# ============================================================================
# 2608M form tests
# ============================================================================

class TestForm2608M:
    """2608M — VALÓDI ÁNYK fid-eket emit-el (NAV_2608_5_0.tem.enyk-ből visszafejtve).

    Lapok: 2608M (főlap), 2608M-04 (jövedelem), 2608M-05 (kedvezmények+adóelőleg),
    2608M-09-02 (TB-járulék). A cég-szintű összesítő a KÜLÖN generate_2608a (2608A).
    """

    def test_empty_period_generates(self):
        """Üres lista is érvényes (minden dolgozó kilépett) — minimális IMP."""
        employer = Form2608Employer(tax_number="12345676-1-12", name="Cég Kft.")
        period = Form2608Period(year=2026, month=5)
        result = generate_2608m(employer, period, [])
        text = result.decode("cp1250")
        # Nincs magánszemély-lap, de érvényes keret ([F]…[E])
        assert text.startswith("[F]")
        assert text.rstrip().endswith("[E]")
        assert "[B]2608M" not in text

    def test_main_sheet_real_fids(self):
        """A 2608M főlap valódi azonosító-fid-eket emit-el (0A0001…)."""
        employer = Form2608Employer(tax_number="12345676-1-12", name="Cég Kft.")
        period = Form2608Period(year=2026, month=5)
        emp = Form2608EmployeeLine(
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
            taj="123456788",
            last_name="Kovács", first_name="József",
            birth_date=date(1990, 5, 1),
            consolidated_income=Decimal("450000"),
            regular_income=Decimal("450000"),
        )
        text = generate_2608m(employer, period, [emp]).decode("cp1250")
        assert "[B]2608M" in text
        assert "0A0001C001A=12345676112" in text         # cég adószáma (kötőjel nélkül)
        assert f"0A0001C007A={emp.tax_id}" in text       # munkavállaló adóazonosító
        assert "0A0001C017A=Kovács" in text              # vezetéknév
        assert "0A0001C018A=József" in text              # keresztnév
        assert "0A0001D001A=123456788" in text           # TAJ
        assert "0A0001C027A=19900501" in text            # születési idő
        assert "0A0001E001A=20260501" in text            # időszak kezdete
        assert "0A0001E002A=20260531" in text            # időszak vége (május = 31)
        # Jövedelem a 2608M-04 lapon
        assert "[B]2608M-04" in text
        assert "0B0001D0270DA=450000" in text            # 270. sor bérjövedelem
        assert "0B0001D0288DA=450000" in text            # 288. sor összevont jövedelem

    def test_2608a_aggregates_totals(self):
        """A cég-szintű 2608A összesíti a levont SZJA-t (adónem 103/290)."""
        employer = Form2608Employer(tax_number="12345676-1-12", name="Cég Kft.")
        period = Form2608Period(year=2026, month=5)
        emp1 = Form2608EmployeeLine(
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3), taj="123456788",
            last_name="Kovács", first_name="József",
            withheld_tax_advance=Decimal("67500"),
        )
        emp2 = Form2608EmployeeLine(
            tax_id=_make_valid_tax_id(8, 1, 2, 3, 4, 5, 6, 7, 8), taj="123456788",
            last_name="Tóth", first_name="Anna",
            withheld_tax_advance=Decimal("52500"),
        )
        text = generate_2608a(employer, period, [emp1, emp2]).decode("cp1250")
        assert "[B]2608A" in text
        assert "0A0001C002A=12345676112" in text          # cég adószáma
        assert "0A0001C032A=2" in text                   # magánszemélyek száma
        # SZJA összesen: 67500 + 52500 = 120000 (1. és 8. sor)
        assert "0B0001C0001CA=120000" in text
        assert "0B0001C0008CA=120000" in text

    def test_2608m_credits_real_fids_unblocked(self):
        """A korábban BLOCKED kedvezmény-mezők most VALÓDI fid-del emit-elődnek
        a 2608M-05 lapon (template-ből verifikálva, lásd nav-anyk-field-codes)."""
        employer = Form2608Employer(tax_number="12345676-1-12", name="Cég Kft.")
        period = Form2608Period(year=2026, month=5)
        emp = Form2608EmployeeLine(
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3), taj="123456788",
            last_name="Nagy", first_name="Erzsébet",
            young_mother_under_30_credit=Decimal("50000"),   # 311. sor
            mother_of_two_credit=Decimal("100000"),          # 312. sor
            mother_of_four_credit=Decimal("75000"),          # 314. sor
            young_under_25_credit=Decimal("30000"),          # 319. sor
            newlywed_credit=Decimal("33335"),               # 321. sor
            family_allowance_used=Decimal("266660"),         # 322. sor
            withheld_tax_advance=Decimal("12345"),           # 331. sor
        )
        text = generate_2608m(employer, period, [emp]).decode("cp1250")
        assert "[B]2608M-05" in text
        assert "0C0001C0311BA=50000" in text     # 30 év alatti anya
        assert "0C0001C0312BA=100000" in text    # két gyermekes anya
        assert "0C0001C0314BA=75000" in text     # négy+ gyermekes anya
        assert "0C0001C0319BA=30000" in text     # 25 év alatti fiatal
        assert "0C0001C0321BA=33335" in text     # első házasok
        assert "0C0001C0322BA=266660" in text    # családi kedvezmény
        assert "0C0001D0331BA=12345" in text     # levont adóelőleg

    def test_2608m_tb_jarulek_unified_18_5(self):
        """A 2608M-09-02 a 629. soron az egységes 18,5% TB-járulékot adja a
        járulékalapból számolva (nincs 2020-előtti rész-kulcs-bontás)."""
        employer = Form2608Employer(tax_number="12345676-1-12", name="Cég Kft.")
        period = Form2608Period(year=2026, month=5)
        emp = Form2608EmployeeLine(
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3), taj="123456788",
            last_name="Kis", first_name="Anna",
            consolidated_income=Decimal("450000"),
        )
        text = generate_2608m(employer, period, [emp]).decode("cp1250")
        assert "[B]2608M-09-02" in text
        assert "0I0001D0626CA=450000" in text             # járulékalap
        assert "0I0001D0629CA=83250" in text              # 18,5% × 450 000
        # Nincs családi járulékkedvezmény → 633 = 629, és a 620/630 sorok kimaradnak
        assert "0I0001D0633CA=83250" in text
        assert "0I0001D0620CA" not in text
        assert "0I0001D0630CA" not in text

    def test_2608m_family_contribution_credit_lines(self):
        """Családi járulékkedvezmény esetén a 2608M-09-02 a kitöltési útmutató
        szerint tölti a 620/621/623/630/633 sorokat: 620 = kedvezmény alapja,
        621 = 620 × 15%, 630 = érvényesített összeg, 633 = 629 − 630."""
        employer = Form2608Employer(tax_number="12345676-1-12", name="Cég Kft.")
        period = Form2608Period(year=2026, month=5)
        emp = Form2608EmployeeLine(
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3), taj="123456788",
            last_name="Nagy", first_name="Anna",
            consolidated_income=Decimal("450000"),
            family_contribution_credit_used=Decimal("200000"),  # 620. sor (alap)
        )
        text = generate_2608m(employer, period, [emp]).decode("cp1250")
        assert "0I0001C007A=I" in text                    # igénybevétel jelölő
        assert "0I0001D0629CA=83250" in text              # 18,5% × 450 000
        assert "0I0001D0620CA=200000" in text             # kedvezmény alapja
        assert "0I0001D0621CA=30000" in text              # 200 000 × 15%
        assert "0I0001D0623CA=30000" in text              # érvényesíthető
        assert "0I0001D0630CA=30000" in text              # érvényesített
        assert "0I0001D0633CA=53250" in text              # 83 250 − 30 000

    def test_multiple_employees_repeat_real_pagenames(self):
        """Több dolgozó → a valódi 2608M lapnév ismétlődik (NEM -NNN suffix)."""
        employer = Form2608Employer(tax_number="12345676-1-12", name="Cég Kft.")
        period = Form2608Period(year=2026, month=5)
        emp1 = Form2608EmployeeLine(
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3), taj="123456788",
            last_name="Kovács", first_name="József",
        )
        emp2 = Form2608EmployeeLine(
            tax_id=_make_valid_tax_id(8, 1, 2, 3, 4, 5, 6, 7, 8), taj="123456788",
            last_name="Tóth", first_name="Anna",
        )
        text = generate_2608m(employer, period, [emp1, emp2]).decode("cp1250")
        assert text.count("[B]2608M\r\n") == 2      # két magánszemély főlapja
        assert "0A0001C017A=Kovács" in text
        assert "0A0001C017A=Tóth" in text


class TestT1042E:
    """T1042E (EFO bejelentés) — hivatalos NAV ÁNYK-fid-eket használ.

    A `fid`-eket a `NAV_T1042E_1_0.tem.enyk` JAR-template-ből bontottuk ki:
    főlap: `0A0001*`, pótlap-23: `0BXXXX...` (XXXX = pótlap-sorszám 0001..0999).
    """

    def test_main_sheet_with_employer(self):
        """Főlap-szintű mezők — adószám, adóazonosító, ügyintéző neve/tel."""
        from payroll_api.services.nav_export.forms import (
            T1042EEmployer, T1042EWorker, generate_t1042e,
        )

        employer = T1042EEmployer(
            tax_number="12345676-1-12",
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
            contact_name="Kovács Anna",
            contact_phone="+36 30 1234567",
        )
        # Mock egyetlen munkavállalóval, hogy a főlap teljes legyen
        worker = T1042EWorker(
            full_name="Nagy János",
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
            taj="123456788",
        )
        result = generate_t1042e(employer, [worker])
        text = result.decode("cp1250")

        # Főlap NAV-azonosítói
        assert "0A0001C001A=123456761" in text   # 1.a) adószám (kötőjel nélkül)
        assert "0A0001C005A=" in text             # 2) adóazonosító
        assert "0A0001D001A=1" in text            # 3) pótlapok darab = 1
        assert "0A0001E001A=Kovács Anna" in text  # 4) ügyintéző név

    def test_potlap_23_mapping_alkalmi(self):
        """Pótlap-23: alkalmi munka (jelleg `06`), Win-1250 helyes magyar nevekkel."""
        from datetime import date as date_
        from payroll_api.services.nav_export.forms import (
            T1042EEmployer, T1042EWorker, T1042EKind, generate_t1042e,
        )

        employer = T1042EEmployer(
            tax_number="12345676-1-12",
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
        )
        worker = T1042EWorker(
            full_name="Kovács Péter",
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
            taj="123456788",
            efo_kind=T1042EKind.ALKALMI_MUNKA,
            work_start_date=date_(2026, 6, 15),
            days_worked=5,
        )
        result = generate_t1042e(employer, [worker])
        text = result.decode("cp1250")

        # Pótlap (XXXX = 0001) NAV-azonosítói
        assert "0B0001C0001AA=Kovács Péter" in text
        assert "0B0001C0003BA=123456788" in text  # TAJ
        assert "0B0001D0005AA=U" in text           # bejelentés jelleg (új)
        assert "0B0001D0008AA=06" in text          # alkalmi munka kód
        assert "0B0001D0009AA=20260615" in text    # foglalkoztatás kezdete
        assert "0B0001D0010AA=5" in text           # napok száma

    def test_potlap_23_mapping_mezogazd_maps_to_03(self):
        """A két mezőgazdasági alfaj (1-120 és 121-210 nap) is `03` jelleg-kódot kap az ÁNYK-ban."""
        from payroll_api.services.nav_export.forms import (
            T1042EEmployer, T1042EWorker, T1042EKind, generate_t1042e,
        )

        employer = T1042EEmployer(tax_number="12345676-1-12")
        w1 = T1042EWorker(
            full_name="Munkás A",
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
            taj="123456788",
            efo_kind=T1042EKind.MEZOGAZD_IDENYMUNKA_1_120,
        )
        w2 = T1042EWorker(
            full_name="Munkás B",
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
            taj="123456788",
            efo_kind=T1042EKind.MEZOGAZD_IDENYMUNKA_121_210,
        )
        result = generate_t1042e(employer, [w1, w2])
        text = result.decode("cp1250")

        assert "0B0001D0008AA=03" in text  # mindkét alfaj 03-as
        assert "0B0002D0008AA=03" in text

    def test_multiple_workers_get_sequential_potlap_numbers(self):
        """Több munkavállaló esetén a pótlap-sorszám 0001, 0002, ... 0003."""
        from payroll_api.services.nav_export.forms import (
            T1042EEmployer, T1042EWorker, generate_t1042e,
        )

        employer = T1042EEmployer(tax_number="12345676-1-12")
        workers = [
            T1042EWorker(
                full_name=f"Munkás {i}",
                tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
                taj="123456788",
            )
            for i in range(1, 4)
        ]
        result = generate_t1042e(employer, workers)
        text = result.decode("cp1250")

        assert "0B0001C0001AA=Munkás 1" in text
        assert "0B0002C0001AA=Munkás 2" in text
        assert "0B0003C0001AA=Munkás 3" in text
        # Pótlapok darabszáma = 3
        assert "0A0001D001A=3" in text

    def test_pre_company_without_tax_number(self):
        """Előtárs. nem-adószám esetén az X-kódkocka (1.b) ki van pipálva, és az
        adószám-mező üres."""
        from payroll_api.services.nav_export.forms import (
            T1042EEmployer, T1042EWorker, generate_t1042e,
        )

        employer = T1042EEmployer(
            tax_number="",
            is_pre_company_without_tax_number=True,
        )
        worker = T1042EWorker(
            full_name="Munkás A",
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
            taj="123456788",
        )
        result = generate_t1042e(employer, [worker])
        text = result.decode("cp1250")

        assert "0A0001C002A=X" in text   # 1.b X-elve
        # 1.a adószám-mező nem küldés (üres)
        assert "0A0001C001A=" not in text

    def test_max_999_potlapok_enforced(self):
        """999-nél több pótlapnál ValueError-rel száll el."""
        from payroll_api.services.nav_export.forms import (
            T1042EEmployer, T1042EWorker, generate_t1042e,
        )

        employer = T1042EEmployer(tax_number="12345676-1-12")
        too_many = [
            T1042EWorker(
                full_name="W",
                tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
                taj="123456788",
            )
            for _ in range(1000)
        ]
        with pytest.raises(ValueError, match="max 999"):
            generate_t1042e(employer, too_many)


class TestM30:
    """25M30 munkáltatói összesített igazolás — VALÓDI ÁNYK fid-eket emit-el
    (NAV_25M30_1_0.tem.enyk + kitöltési útmutató alapján visszafejtve).

    Lapok: 25M30 (főlap, azonosítás + jövedelmek), 01 (kedvezmények).
    """

    def _submission(self, **emp_kw):
        from payroll_api.services.nav_export.assembly_m30 import (
            M30Submission, M30EmployeeData,
        )
        from datetime import date as date_
        defaults = dict(
            tax_id=_make_valid_tax_id(8, 0, 7, 4, 6, 1, 5, 2, 3),
            full_name="Kovács József",
            address="1011 Budapest",
            last_name="Kovács", first_name="József",
            postal_code="1011", city="Budapest",
            period_from=date_(2025, 1, 1), period_to=date_(2025, 12, 31),
            gross_total=Decimal("3600000"),
            nontaxable_benefits=Decimal("0"),
            taxable_total=Decimal("3600000"),
            szja_advance=Decimal("200000"),
            tbj=Decimal("666000"),
        )
        defaults.update(emp_kw)
        return M30Submission(
            company_tax_number="12345676-1-12",
            company_name="Demo Kft.",
            company_postal_code="1051", company_city="Budapest",
            company_address="1051 Budapest",
            tax_year=2025,
            employees=[M30EmployeeData(**defaults)],
        )

    def test_main_sheet_real_fids(self):
        from payroll_api.services.nav_export.assembly_m30 import submission_to_imp
        text = submission_to_imp(self._submission()).decode("cp1250")
        assert "[B]25M30" in text
        assert "0A0001C001A=Demo Kft." in text           # munkáltató neve
        assert "0A0001C002A=12345676112" in text          # munkáltató adószáma
        assert "0A0001C005A=" in text                     # dolgozó adóazonosító
        assert "0A0001C007A=Kovács" in text               # vezetéknév
        assert "0A0001C008A=József" in text               # utónév
        assert "0A0001D0001DA=3600000" in text            # 1. sor bérjövedelem
        assert "0A0001D0022DA=3600000" in text            # 22. sor összevont össz
        assert "0A0001E0065BA=200000" in text             # 65. sor levont adóelőleg
        # A régi fake kódok NEM szerepelnek
        assert "M30_FOOLDAL" not in text
        assert "BRUTTO_OSSZESEN" not in text
        # M30-on nincs levont TBJ sor → a tbj nem kerül a fájlba
        assert "666000" not in text

    def test_credits_sheet_real_fids(self):
        from payroll_api.services.nav_export.assembly_m30 import submission_to_imp
        sub = self._submission(
            family_credit_used=Decimal("400000"),
            young_mother_credit=Decimal("100000"),
            mother_of_four_credit=Decimal("75000"),
        )
        text = submission_to_imp(sub).decode("cp1250")
        assert "[B]01" in text
        assert "0B0001C0612BA=400000" in text             # 612: családi kedvezmény
        assert "0B0001C0609BA=100000" in text             # 609: 30 év alatti anya
        assert "0B0001C0606BA=75000" in text              # 606: négy+ gyermekes anya

    def test_no_credits_no_01_sheet(self):
        from payroll_api.services.nav_export.assembly_m30 import submission_to_imp
        text = submission_to_imp(self._submission()).decode("cp1250")
        assert "[B]01" not in text                         # nincs kedvezmény → nincs 01 lap


def _make_valid_tax_id(*first_nine: int) -> str:
    """Helper: 9 számjegyből generál érvényes 10 jegyű adóazonosítót."""
    weighted = sum(d * (i + 1) for i, d in enumerate(first_nine))
    check = weighted % 11
    if check == 10:
        # Próbáljunk másik kombinációt
        first_nine = list(first_nine)
        first_nine[-1] = (first_nine[-1] + 1) % 10
        return _make_valid_tax_id(*first_nine)
    return ''.join(str(d) for d in first_nine) + str(check)
