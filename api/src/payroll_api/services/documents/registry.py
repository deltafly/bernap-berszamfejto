"""Dokumentum-típusok regisztere.

Új dokumentum felvétele = egy sor itt + egy HTML fájl a templates/documents/-ben.
"""
from dataclasses import dataclass


class DocumentNotFound(Exception):
    pass


@dataclass(frozen=True)
class DocumentTypeInfo:
    """Egy dokumentum-típus metaadatai."""
    code: str                 # URL-szekvenciás slug, pl. 'munkaszerzodes'
    label_hu: str             # magyar megnevezés a UI-nak
    template_file: str        # a templates/documents/-ben
    requires_employment: bool # egy konkrét employment-hez tartozik?
    needs_pay_history: int    # hány hónap pay_run kell (0 = nincs)
    description: str          # röviden mi ez

    @property
    def filename_prefix(self) -> str:
        """A letöltött PDF fájlnév-prefixe."""
        return self.code.replace("-", "_")


# A regiszter — kibővíthető 1 sornyi munkával
DOCUMENT_REGISTRY: dict[str, DocumentTypeInfo] = {
    "munkaszerzodes": DocumentTypeInfo(
        code="munkaszerzodes",
        label_hu="Munkaszerződés",
        template_file="munkaszerzodes.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Új jogviszony alapja — Mt. 42-46. § szerinti szerződés-sablon",
    ),
    "munkaltatoi-igazolas": DocumentTypeInfo(
        code="munkaltatoi-igazolas",
        label_hu="Munkáltatói igazolás",
        template_file="munkaltatoi_igazolas.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Bank, hatóság, vízum-ügyintézés stb. felé szóló igazolás",
    ),
    "jovedelem-igazolas": DocumentTypeInfo(
        code="jovedelem-igazolas",
        label_hu="Jövedelemigazolás",
        template_file="jovedelem_igazolas.html",
        requires_employment=True,
        needs_pay_history=12,  # max 12 hónap pay_run-history
        description="Az utóbbi N hónap nettó jövedelmének összesítése — bankhitel-igénylés-hez",
    ),
    "kilepo-igazolas": DocumentTypeInfo(
        code="kilepo-igazolas",
        label_hu="Kilépő igazolás",
        template_file="kilepo_igazolas.html",
        requires_employment=True,
        needs_pay_history=12,  # YTD-jövedelem visszaadása
        description="Mt. 80. § szerinti igazolás a jogviszony megszűnéséről, "
                    "új munkáltató + NAV részére",
    ),
    "tb-jogviszony-igazolas": DocumentTypeInfo(
        code="tb-jogviszony-igazolas",
        label_hu="TB-jogviszony igazolás",
        template_file="tb_jogviszony_igazolas.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Társadalombiztosítási jogviszony tartamáról — "
                    "ellátás-igénylés (GYED, GYES, táppénz) céljára",
    ),
    "ny29-csaladi-kedvezmeny": DocumentTypeInfo(
        code="ny29-csaladi-kedvezmeny",
        label_hu="NY29 — Családi kedvezmény nyilatkozat",
        template_file="ny29_csaladi_kedvezmeny.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Adóelőleg-csökkentő kedvezmény-nyilatkozat (Szja tv. 29/A. §) — "
                    "új jogviszony / családi állapot változás",
    ),
    "felmondas-munkaltatoi": DocumentTypeInfo(
        code="felmondas-munkaltatoi",
        label_hu="Felmondási értesítő (munkáltatói)",
        template_file="felmondas_munkaltatoi.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Munkáltatói felmondás (Mt. 65–66., 69. §) — indokolással, "
                    "felmondási idő-számítással",
    ),
    "felmondas-munkavallaloi": DocumentTypeInfo(
        code="felmondas-munkavallaloi",
        label_hu="Felmondási értesítő (munkavállalói)",
        template_file="felmondas_munkavallaloi.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Munkavállalói felmondás (Mt. 67., 69. §) — a dolgozó által "
                    "a munkáltatónak átadandó nyilatkozat",
    ),
    "berelolg-igenyles": DocumentTypeInfo(
        code="berelolg-igenyles",
        label_hu="Bérelőleg-igénylés",
        template_file="berelolg_igenyles.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Munkavállalói bérelőleg-kérelem visszafizetési ütemtervvel — "
                    "Mt. 161. § szerinti levonás-keret figyelembevételével",
    ),
    "ny30-elso-hazasok": DocumentTypeInfo(
        code="ny30-elso-hazasok",
        label_hu="NY30 — Első házasok kedvezménye",
        template_file="ny30_elso_hazasok.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Első házasok adóelőleg-csökkentő nyilatkozata "
                    "(Szja tv. 29/C. §) — házasság-kötés első 24 hónapjában",
    ),
    "ny32-fiatalok-kedvezmenye": DocumentTypeInfo(
        code="ny32-fiatalok-kedvezmenye",
        label_hu="NY32 — 25 év alattiak kedvezménye",
        template_file="ny32_fiatalok_kedvezmenye.html",
        requires_employment=True,
        needs_pay_history=0,
        description="25 év alatti fiatalok adómentességi nyilatkozata "
                    "(Szja tv. 29/F. §) — havi minimálbér mértékéig",
    ),
    "munkavedelmi-oktatas": DocumentTypeInfo(
        code="munkavedelmi-oktatas",
        label_hu="Munkavédelmi oktatás aláírólap",
        template_file="munkavedelmi_oktatas.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Munkavédelmi oktatás megtartásáról szóló jelenléti és "
                    "értékelő ív (Mvt. 55. § kötelezően évente megismétlendő)",
    ),
    "gdpr-tajekoztato": DocumentTypeInfo(
        code="gdpr-tajekoztato",
        label_hu="GDPR adatkezelési tájékoztató",
        template_file="gdpr_tajekoztato.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Munkavállalói adatkezelési tájékoztató — GDPR 13. cikk + "
                    "Mt. 9-10. § szerint, új belépéskor kötelező",
    ),
    "m30-jovedelem-igazolas": DocumentTypeInfo(
        code="m30-jovedelem-igazolas",
        label_hu="M30 — Munkáltatói éves jövedelemigazolás",
        template_file="m30_jovedelem_igazolas.html",
        requires_employment=True,
        needs_pay_history=12,
        description="A teljes adóévre szóló M30-as munkáltatói jövedelemigazolás "
                    "(Szja tv. 49/B. §) — adóbevallás, banki, hatósági célokra",
    ),
    "kozos-megegyezes": DocumentTypeInfo(
        code="kozos-megegyezes",
        label_hu="Közös megegyezéses jogviszony-megszüntetés",
        template_file="kozos_megegyezes.html",
        requires_employment=True,
        needs_pay_history=0,
        description="A munkaviszony közös megegyezéses megszüntetése (Mt. 64. § (1) a) bek.) — "
                    "mindkét fél által aláírt megállapodás",
    ),
    "felmentes-munkavegzes-alol": DocumentTypeInfo(
        code="felmentes-munkavegzes-alol",
        label_hu="Felmentés a munkavégzés alól",
        template_file="felmentes_munkavegzes_alol.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Felmondási idő alatti felmentés (Mt. 70. § (3) bek.) — "
                    "munkavégzés alóli mentesítés távolléti díj fizetésével",
    ),
    "alkalmassagi-vizsgalat": DocumentTypeInfo(
        code="alkalmassagi-vizsgalat",
        label_hu="Alkalmassági orvosi vizsgálatra utalás",
        template_file="alkalmassagi_vizsgalat.html",
        requires_employment=True,
        needs_pay_history=0,
        description="33/1998. (VI. 24.) NM rendelet — előzetes / időszakos "
                    "munkaköri alkalmassági vizsgálat",
    ),
    "szabadsag-engedelyezo": DocumentTypeInfo(
        code="szabadsag-engedelyezo",
        label_hu="Szabadság-engedélyező lap",
        template_file="szabadsag_engedelyezo.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Munkavállalói szabadság-kérelem és munkáltatói engedélyezés "
                    "(Mt. 122–125. §)",
    ),
    "igazolatlan-figyelmeztetes": DocumentTypeInfo(
        code="igazolatlan-figyelmeztetes",
        label_hu="Igazolatlan távollét-figyelmeztetés",
        template_file="igazolatlan_figyelmeztetes.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Munkáltatói írásos figyelmeztetés igazolatlan távollét miatt "
                    "(Mt. 56. §, 78. §) — azonnali hatályú felmondás-megelőző lépés",
    ),
    "probaidos-ertekeles": DocumentTypeInfo(
        code="probaidos-ertekeles",
        label_hu="Próbaidős értékelés",
        template_file="probaidos_ertekeles.html",
        requires_employment=True,
        needs_pay_history=0,
        description="A próbaidő végén kiállított értékelő dokumentum "
                    "(Mt. 45. § (5) bek.) — döntés a végleges alkalmazásról",
    ),
    "tuzvedelmi-oktatas": DocumentTypeInfo(
        code="tuzvedelmi-oktatas",
        label_hu="Tűzvédelmi oktatás aláírólap",
        template_file="tuzvedelmi_oktatas.html",
        requires_employment=True,
        needs_pay_history=0,
        description="Tűzvédelmi oktatási jegyzőkönyv "
                    "(54/2014. (XII. 5.) BM rendelet 22. §) — kötelezően évente",
    ),
    "kollektiv-szerzodes-elfogadas": DocumentTypeInfo(
        code="kollektiv-szerzodes-elfogadas",
        label_hu="Kollektív szerződés-elfogadó nyilatkozat",
        template_file="kollektiv_szerzodes_elfogadas.html",
        requires_employment=True,
        needs_pay_history=0,
        description="A munkavállaló nyilatkozata a kollektív szerződés "
                    "ismeretéről és elfogadásáról (Mt. 277. §)",
    ),
    "vagyonnyilatkozat": DocumentTypeInfo(
        code="vagyonnyilatkozat",
        label_hu="Vagyonnyilatkozat (kötelezett)",
        template_file="vagyonnyilatkozat.html",
        requires_employment=True,
        needs_pay_history=0,
        description="2007. évi CLII. tv. szerinti vagyonnyilatkozati kötelezett "
                    "munkavállaló éves nyilatkozata (közbeszerzési, pénzügyi tisztségek)",
    ),
}


def lookup_document(code: str) -> DocumentTypeInfo:
    """Dokumentum-kód feloldása. KeyError → DocumentNotFound."""
    info = DOCUMENT_REGISTRY.get(code)
    if not info:
        raise DocumentNotFound(
            f"Ismeretlen dokumentum-típus: {code!r}. "
            f"Elérhetők: {', '.join(DOCUMENT_REGISTRY.keys())}"
        )
    return info
