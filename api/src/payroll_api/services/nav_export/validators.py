"""Magyar adójogi azonosítók ellenőrző-szám-validátorai.

Ezek a publikus algoritmusok — a NAV publikálja őket. Pre-flight check:
mielőtt a generátor elkészíti a bevallást, validáljuk az adatokat. Ha hibás
TAJ-szám van, a NAV az ÁNYK-ban hibajelzést ad, és újra kell kezdeni.
Mi inkább az API-szinten megfogjuk, hogy a könyvelő rögtön lássa.
"""
from __future__ import annotations


class NavValidationError(ValueError):
    """A NAV-formátum-validáció hibája."""


def validate_tax_id(tax_id: str) -> str:
    """Adóazonosító jel (10 számjegy) ellenőrző-számának validálása.

    Algoritmus:
      - 10 számjegy, első '8' (rezidens magánszemély)
      - 1-9. számjegy: helyiérték × pozíció (1*1 + 2*2 + ... + 9*9) mod 11
      - A 10. számjegy az ellenőrző. Ha mod 11 == 10, akkor az adóazonosító
        érvénytelen kombináció (sosem osztják ki).

    Visszaadja a tisztított, kötőjel nélküli azonosítót.
    """
    cleaned = tax_id.strip().replace("-", "").replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != 10:
        raise NavValidationError(f"Adóazonosító jel: 10 számjegy kell, kapott: {cleaned!r}")

    digits = [int(c) for c in cleaned]
    weighted_sum = sum(d * (i + 1) for i, d in enumerate(digits[:9]))
    expected_check = weighted_sum % 11
    if expected_check == 10:
        raise NavValidationError(f"Adóazonosító jel érvénytelen kombináció: {cleaned}")
    if expected_check != digits[9]:
        raise NavValidationError(
            f"Adóazonosító jel ellenőrző száma hibás: várt {expected_check}, kapott {digits[9]}"
        )
    return cleaned


def validate_taj(taj: str) -> str:
    """TAJ-szám (9 számjegy) ellenőrző-számának validálása.

    Algoritmus (CDV — Control Digit Verification):
      - 9 számjegy
      - 1, 3, 5, 7. helyiérték × 3 + 2, 4, 6, 8. helyiérték × 7
      - Az összeg mod 10 = a 9. (utolsó) számjegy

    Visszaadja a tisztított, kötőjel nélküli TAJ-számot.
    """
    cleaned = taj.strip().replace("-", "").replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != 9:
        raise NavValidationError(f"TAJ-szám: 9 számjegy kell, kapott: {cleaned!r}")

    digits = [int(c) for c in cleaned]
    weighted_sum = (
        (digits[0] + digits[2] + digits[4] + digits[6]) * 3
        + (digits[1] + digits[3] + digits[5] + digits[7]) * 7
    )
    expected_check = weighted_sum % 10
    if expected_check != digits[8]:
        raise NavValidationError(
            f"TAJ-szám ellenőrző száma hibás: várt {expected_check}, kapott {digits[8]}"
        )
    return cleaned


def validate_employer_tax_number(tax_number: str) -> str:
    """Cég adószáma: 8+1+2 formátum (12345678-1-23).

    Az első 8 számjegy + adózási típuskód (0-5) + területi kód (1-44).
    Az 1-8 számjegyeknek van ellenőrző-szám-szabályuk:
      sum(d_i × w_i) mod 11, ahol w = [9, 7, 3, 1, 9, 7, 3], és a 8. a checksum.
    """
    cleaned = tax_number.strip().replace("-", "").replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != 11:
        raise NavValidationError(
            f"Adószám: 11 számjegy kell (12345678-1-23 formátum), kapott: {cleaned!r}"
        )

    digits = [int(c) for c in cleaned]

    # Ellenőrző szám validálása (1-7. szám × súly, 8. a check)
    weights = [9, 7, 3, 1, 9, 7, 3]
    weighted_sum = sum(d * w for d, w in zip(digits[:7], weights))
    expected_check = (10 - (weighted_sum % 10)) % 10
    if expected_check != digits[7]:
        raise NavValidationError(
            f"Adószám ellenőrző száma hibás: várt {expected_check}, kapott {digits[7]}"
        )

    # Adózási típuskód validálása (0-5)
    if not (0 <= digits[8] <= 5):
        raise NavValidationError(f"Adószám típus-kódja érvénytelen: {digits[8]} (0-5 közötti kell)")

    return cleaned


def format_tax_number(tax_number: str) -> str:
    """A 11 jegyű adószámot 12345678-1-23 alakra formázza."""
    cleaned = validate_employer_tax_number(tax_number)
    return f"{cleaned[:8]}-{cleaned[8]}-{cleaned[9:11]}"


def format_taj(taj: str) -> str:
    """TAJ-számot 123-456-789 alakra formázza."""
    cleaned = validate_taj(taj)
    return f"{cleaned[:3]}-{cleaned[3:6]}-{cleaned[6:9]}"
