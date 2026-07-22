"""IMP-fájl formátum-író (NAV ÁNYK importálható).

Az ÁNYK a következő formátumot fogadja:

    [F]<vonalkód>
    [B]<lapnév>
    [M]<sorazonosító>=<érték>
    [M]<sorazonosító>=<érték>
    ...
    [B]<következő lapnév>
    [M]<sorazonosító>=<érték>
    ...
    [E]

Kódolás: **Windows-1250** (ISO-8859-2 alternatíva). UTF-8 nem fogadható.
A NAV szigorúan ellenőrzi a karakterkódolást.

Magyar speciális karakterek (á, é, í, ó, ö, ő, ú, ü, ű) helyesen átkonvertálhatók
Win-1250-be a Python `cp1250` codec-jével.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal


@dataclass
class ImpField:
    """Egy mező egy IMP-fájl adott lapján."""
    row_id: str
    value: str

    def serialize(self) -> str:
        return f"[M]{self.row_id}={self.value}\r\n"


@dataclass
class ImpSheet:
    """Egy lap (subform) egy IMP-fájlban — pl. '08A-01-01' vagy '08M-04'."""
    name: str
    fields: list[ImpField] = field(default_factory=list)

    def add(self, row_id: str, value: str | int | Decimal | date | None) -> "ImpSheet":
        if value is None or value == "":
            # Üres mezőt egyáltalán ne írjunk ki — a NAV is kihagyott mezőként
            # értelmezi és default-tal tölti
            return self
        self.fields.append(ImpField(row_id=row_id, value=_format_value(value)))
        return self

    def serialize(self) -> str:
        out = f"[B]{self.name}\r\n"
        for f in self.fields:
            out += f.serialize()
        return out


@dataclass
class ImpDocument:
    """Egy teljes IMP-dokumentum, egy nyomtatványra."""
    barcode: str  # 10 jegyű vonalkód, NAV által generált
    sheets: list[ImpSheet] = field(default_factory=list)

    def add_sheet(self, name: str) -> ImpSheet:
        sheet = ImpSheet(name=name)
        self.sheets.append(sheet)
        return sheet

    def serialize(self) -> str:
        out = f"[F]{self.barcode}\r\n"
        for s in self.sheets:
            out += s.serialize()
        out += "[E]\r\n"
        return out

    def to_bytes(self) -> bytes:
        """Win-1250 kódolt bytes-tömb. Ha a magyar ékezet nem alakítható, error."""
        text = self.serialize()
        try:
            return text.encode("cp1250")
        except UnicodeEncodeError as e:
            raise ValueError(
                f"Win-1250-be nem konvertálható karakter a NAV-bevallásban: {e}"
            ) from e


def _format_value(value: str | int | Decimal | date) -> str:
    """A különböző típusokat NAV-formátumra alakítja."""
    if isinstance(value, date):
        return value.strftime("%Y%m%d")
    if isinstance(value, Decimal):
        # NAV: Ft-ban, kerekítve, tizedes nélkül
        return str(int(value.quantize(Decimal("1"))))
    if isinstance(value, int):
        return str(value)
    return str(value).strip()


# ----------------------------------------------------------------------------
# Magas-szintű IMP-író helper
# ----------------------------------------------------------------------------

class ImpWriter:
    """Encapsulates IMP-document building with helper methods."""

    def __init__(self, barcode: str):
        self.doc = ImpDocument(barcode=barcode)
        self._sheet_index: dict[str, ImpSheet] = {}

    def sheet(self, name: str) -> ImpSheet:
        """Idempotent: visszaadja vagy létrehozza a lapot (egy-példányos lapokhoz)."""
        if name not in self._sheet_index:
            self._sheet_index[name] = self.doc.add_sheet(name)
        return self._sheet_index[name]

    def new_sheet(self, name: str) -> ImpSheet:
        """Mindig ÚJ lapot hoz létre az adott névvel — NEM von össze.

        A 2608M magánszemélyenkénti lapjai (`2608M`, `2608M-04`…) több
        dolgozónál ugyanazzal a `[B]` lapnévvel ismétlődnek; az ÁNYK ezeket
        sorrend szerinti lap-példányként olvassa. Ezért itt NEM idempotens —
        minden hívás külön `[B]<név>` blokkot ad a fájlhoz.
        """
        return self.doc.add_sheet(name)

    def to_bytes(self) -> bytes:
        return self.doc.to_bytes()

    def to_string(self) -> str:
        return self.doc.serialize()
