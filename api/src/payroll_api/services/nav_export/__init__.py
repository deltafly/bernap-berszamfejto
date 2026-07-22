"""NAV ÁNYK export-szolgáltatások.

A magyar adóhatóság (NAV) felé történő adatszolgáltatás-generátorai:

  * **IMP-formátum** — az ÁNYK (Általános Nyomtatványkitöltő) desktop alkalmazásba
    importálható szöveges fájl, Win-1250 kódolással. A magyar piacon ez a
    leggyakoribb és könyvelőknek leginkább megszokott formátum.
  * **XML-formátum** (a jövőben) — közvetlen NAV-API beküldéshez.

Évenként új formátum (2608, 2708, 2808 stb.). A `nav_form_definition` táblából
olvassuk a mező-térképet (`field_definitions` JSONB), így új év = adatfeltöltés,
nem deploy. A generátor-osztályok formátum-független szerződést követnek,
csak a mező-szerkesztők változnak évről évre.
"""
from .imp_writer import ImpWriter
from .validators import (
    validate_tax_id,
    validate_taj,
    validate_employer_tax_number,
    NavValidationError,
)

__all__ = [
    "ImpWriter",
    "validate_tax_id",
    "validate_taj",
    "validate_employer_tax_number",
    "NavValidationError",
]
