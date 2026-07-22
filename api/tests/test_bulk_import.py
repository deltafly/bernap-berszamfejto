"""Tömeges Excel/CSV import tesztek."""
import io
import pytest
from datetime import date
from decimal import Decimal

import openpyxl
from openpyxl import Workbook

from payroll_api.api.v1.bulk_import import (
    _parse_csv,
    _parse_xlsx,
    _parse_date,
    _validate_row,
    REQUIRED_COLUMNS,
    OPTIONAL_COLUMNS,
)


# ─── _parse_date helper ───────────────────────────────────

class TestParseDate:
    def test_iso_format(self):
        assert _parse_date("2026-04-15") == date(2026, 4, 15)

    def test_hungarian_dot_format(self):
        assert _parse_date("2026.04.15") == date(2026, 4, 15)

    def test_empty_string(self):
        assert _parse_date("") is None

    def test_none(self):
        assert _parse_date(None) is None

    def test_date_object(self):
        d = date(2026, 1, 1)
        assert _parse_date(d) == d

    def test_invalid_string(self):
        with pytest.raises(ValueError):
            _parse_date("nem-datum")


# ─── _validate_row ────────────────────────────────────────

class TestValidateRow:
    def test_valid_row(self):
        row = {
            "personnel_number": "EMP-001",
            "last_name": "Kovács",
            "first_name": "János",
            "tax_id": "8123456787",
            "social_security_id": "123456788",
            "monthly_wage": "450000",
        }
        errors = _validate_row(row, 2)
        assert errors == []

    def test_missing_required(self):
        row = {"personnel_number": "EMP-001"}
        errors = _validate_row(row, 2)
        assert len(errors) >= 5  # 5 további kötelező mező

    def test_invalid_tax_id_length(self):
        row = {
            "personnel_number": "EMP-001",
            "last_name": "Kovács",
            "first_name": "János",
            "tax_id": "12345",  # 5 számjegy, nem 10
            "social_security_id": "123456788",
            "monthly_wage": "450000",
        }
        errors = _validate_row(row, 2)
        assert any("Adóazonosító" in e for e in errors)

    def test_invalid_taj_length(self):
        row = {
            "personnel_number": "EMP-001",
            "last_name": "Kovács",
            "first_name": "János",
            "tax_id": "8123456787",
            "social_security_id": "12345",  # 5 számjegy
            "monthly_wage": "450000",
        }
        errors = _validate_row(row, 2)
        assert any("TAJ" in e for e in errors)

    def test_taj_with_dashes_accepted(self):
        """TAJ-ban a kötőjelek megengedettek (123-456-788)"""
        row = {
            "personnel_number": "EMP-001",
            "last_name": "Kovács",
            "first_name": "János",
            "tax_id": "8123456787",
            "social_security_id": "123-456-788",
            "monthly_wage": "450000",
        }
        errors = _validate_row(row, 2)
        assert not any("TAJ" in e for e in errors)

    def test_negative_wage_rejected(self):
        row = {
            "personnel_number": "EMP-001",
            "last_name": "Kovács",
            "first_name": "János",
            "tax_id": "8123456787",
            "social_security_id": "123456788",
            "monthly_wage": "-100",
        }
        errors = _validate_row(row, 2)
        assert any("pozitív" in e for e in errors)

    def test_invalid_date_format(self):
        row = {
            "personnel_number": "EMP-001",
            "last_name": "Kovács",
            "first_name": "János",
            "tax_id": "8123456787",
            "social_security_id": "123456788",
            "monthly_wage": "450000",
            "birth_date": "valami-rossz",
        }
        errors = _validate_row(row, 2)
        assert any("Születési dátum" in e for e in errors)


# ─── _parse_xlsx / _parse_csv ────────────────────────────

class TestParseXlsx:
    def test_parse_simple_xlsx(self):
        """1 header + 2 sor"""
        wb = Workbook()
        ws = wb.active
        ws.append(["personnel_number", "last_name", "first_name"])
        ws.append(["EMP-001", "Kovács", "János"])
        ws.append(["EMP-002", "Nagy", "Éva"])

        buf = io.BytesIO()
        wb.save(buf)
        content = buf.getvalue()

        headers, rows = _parse_xlsx(content)
        assert headers == ["personnel_number", "last_name", "first_name"]
        assert len(rows) == 2
        assert rows[0]["last_name"] == "Kovács"
        assert rows[1]["first_name"] == "Éva"

    def test_skip_empty_rows(self):
        wb = Workbook()
        ws = wb.active
        ws.append(["personnel_number", "last_name"])
        ws.append(["EMP-001", "Kovács"])
        ws.append([None, None])  # üres
        ws.append(["EMP-002", "Nagy"])

        buf = io.BytesIO()
        wb.save(buf)
        content = buf.getvalue()

        headers, rows = _parse_xlsx(content)
        assert len(rows) == 2  # üres sor kihagyva


class TestParseCsv:
    def test_basic_csv(self):
        csv_content = b"personnel_number,last_name,first_name\nEMP-001,Kovacs,Janos\nEMP-002,Nagy,Eva\n"
        headers, rows = _parse_csv(csv_content)
        assert "personnel_number" in headers
        assert len(rows) == 2

    def test_utf8_bom_csv(self):
        """Excel által UTF-8 BOM-os CSV"""
        csv_content = "\ufeffpersonnel_number,last_name\nEMP-001,Kovács\n".encode("utf-8")
        headers, rows = _parse_csv(csv_content)
        # A BOM-ot is le kell venni
        assert "personnel_number" in headers
        assert rows[0]["last_name"] == "Kovács"
