"""Detaljplaner och planprogram under framtagande (#237): sidan Detaljplaner under framtagande på harnosand.se.

Vänstermenyn under sidan har en sida per plan (`…/detaljplaner-under-framtagande/<namn>.html`). Menyn har också sidor
som inte är planer, till exempel formuläret för synpunkter, och de står i `INTE_PLANER`.

Varje plansida läses efter fasta regler, och inget gissas:

- **Skedet** är en rubrik (`h2`) som är exakt namnet på ett skede, till exempel "Granskning", och som har löptext under
  sig. En rubrik med bara dokumentlänkar under sig är en grupp av planhandlingar. Planens skede är det senaste skedet i
  planprocessen som sidan har en sådan rubrik för. En rubrik som nämner ett skede utan att vara exakt namnet, till
  exempel "Förnyad granskning", gör att skedet inte går att läsa säkert. Då, och när sidan inte har någon rubrik för
  ett skede, får planen en avvikelse och inget skede.
- **Datumet** för ett skede är det första fullständiga datumet i texten under rubriken: 2026-06-15, 2025- 12-12 eller
  15 juni 2026. Ett datum utan år får årtalet bara när det är början på ett intervall som slutar med ett fullständigt
  datum ("1 september till 22 september 2026").
- **Typen** är planprogram när namnet eller rubriken innehåller "planprogram", annars detaljplan när sidan nämner
  detaljplan. Annars får planen en avvikelse.
- **Diarienumret** läses bara när det står efter "Dnr" eller "Diarienummer".
- **Dokumenten** är länkarna till PDF:er på sidan, med rubriken de står under (till exempel "Samrådshandling").

Tolkningen lagras i `app.detaljplaner`. Bara dokument som inte redan är hämtade laddas ner (`kanda_plandokument`, som
insamlingen fyller i).
"""

from __future__ import annotations

import html
import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import unquote, urljoin

import httpx

from .base import Hamtning
from .harnosand import BAS

STIG = "/bygga-bo-trafik--miljo/samhallsplanering-och-kartor/detaljplanering/detaljplaner-under-framtagande"
SIDA = urljoin(BAS, f"{STIG}.html")

# Sidor i menyn som inte är planer.
INTE_PLANER = frozenset({"lamna-synpunkt-pa-detaljplaner", "prenumerera-pa-detaljplaner"})

# Skedena i planprocessens ordning: (id, namn, rubriker som betyder skedet).
SKEDEN = (
    ("samrad", "Samråd", ("samråd",)),
    ("granskning", "Granskning", ("granskning",)),
    ("antagande", "Antagande", ("antagande",)),
    ("overklagad", "Överklagad", ("överklagad", "överklagat", "överklagande")),
    ("laga_kraft", "Laga kraft", ("laga kraft",)),
)
SKEDESNAMN = {s: n for s, n, _ in SKEDEN}
ORDNING = {s: i for i, (s, _, _) in enumerate(SKEDEN)}
_RUBRIK_TILL_SKEDE = {r: s for s, _, rubriker in SKEDEN for r in rubriker}
# En rubrik som nämner ett skede. "Inför samråd" betyder att skedet inte har börjat och räknas inte.
_NAMNER_SKEDE = re.compile(r"samråd|gransk|antag|överklag|laga\s*kraft", re.IGNORECASE)
_INFOR = re.compile(r"^inför\s", re.IGNORECASE)

_MENYLANK = re.compile(rf'<a\b[^>]*href="({re.escape(STIG)}/([^/"?#]+)\.html)"[^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)
_H1 = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.IGNORECASE | re.DOTALL)
_H2 = re.compile(r"<h2\b[^>]*>(.*?)</h2>", re.IGNORECASE | re.DOTALL)
_PDF = re.compile(r'<a\b[^>]*href="(/download/[^"]+?\.pdf)"[^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)
# Rubrik för en grupp av dokument: en rubrik, eller ett stycke med bara fetstil ("Samrådshandling").
_GRUPP = re.compile(r"<h[2-4]\b[^>]*>(.*?)</h[2-4]>|<p\b[^>]*>\s*<strong>(.*?)</strong>\s*</p>", re.IGNORECASE | re.DOTALL)
_DNR = re.compile(r"\b(?:dnr|diarienr|diarienummer)\b\.?\s*:?\s*([A-ZÅÄÖ]{2,5}\s?\d{4}\s?[/-]\s?\d{1,6})", re.IGNORECASE)
_UPPDATERAD = re.compile(r"Sidan uppdaterad\s+(\d{4}-\d{2}-\d{2})")

MANADER = {m: i for i, m in enumerate(
    ("januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober", "november",
     "december"), start=1)}
_MANAD = "|".join(MANADER)
_ISO = r"(?P<iso>(?:19|20)\d{2})-\s?(?P<im>\d{2})-\s?(?P<id>\d{2})"
_LANG = rf"(?P<d>\d{{1,2}})\s+(?P<m>{_MANAD})(?:\s+(?P<y>(?:19|20)\d{{2}}))?"
_DATUM = re.compile(rf"(?<!\d){_ISO}(?!\d)|(?<!\d){_LANG}\b", re.IGNORECASE)
_INTERVALL = re.compile(rf"^\s*(?:till och med|till|t\.o\.m\.|–|-)\s*(?:den\s+)?{_LANG}", re.IGNORECASE)


def text(s: str) -> str:
    """Synlig text ur HTML, med blanksteg ihopslagna."""
    s = re.sub(r"<(script|style)\b.*?</\1>", " ", s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r'<span class="env-(?:assistive-text|link-meta)"[^>]*>.*?</span>', " ", s, flags=re.DOTALL)
    s = re.sub(r"<br\s*/?>|</p>|</li>", " ", s, flags=re.IGNORECASE)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\xa0", " ").replace("​", "")
    return unicodedata.normalize("NFC", " ".join(s.split()))


def forsta_datum(s: str) -> date | None:
    """Det första fullständiga datumet i texten (se modulens beskrivning). None om det inte finns något."""
    for m in _DATUM.finditer(s):
        try:
            if m["iso"]:
                return date(int(m["iso"]), int(m["im"]), int(m["id"]))
            ar = m["y"]
            if ar is None:
                slut = _INTERVALL.match(s[m.end():])
                if not slut or not slut["y"]:
                    continue
                ar = slut["y"]
            return date(int(ar), MANADER[m["m"].lower()], int(m["d"]))
        except ValueError:
            continue
    return None


@dataclass(frozen=True)
class Planlank:
    sokvag: str  # sidans namn i adressen, t.ex. 'hamnparken'
    url: str
    namn: str  # länktexten i menyn


@dataclass(frozen=True)
class Plandokument:
    url: str
    titel: str
    grupp: str | None  # rubriken som länken står under


@dataclass(frozen=True)
class Skede:
    skede: str  # ett id ur SKEDEN
    rubrik: str  # rubriken som den står på sidan
    datum: date | None
    text: str  # texten under rubriken


@dataclass
class Plansida:
    rubrik: str | None
    typ: str | None  # 'detaljplan' | 'planprogram'
    skede: str | None
    skeden: list[Skede]  # skedena som sidan har rubriker för, i planprocessens ordning
    diarienummer: list[str]
    dokument: list[Plandokument]
    avvikelser: list[str]
    uppdaterad: date | None  # "Sidan uppdaterad" längst ner på kommunens sida


@dataclass
class Plan:
    lank: Planlank
    sida: Plansida | None  # None om sidan inte gick att hämta
    filer: dict[str, bytes] = field(default_factory=dict)  # dokumentens innehåll, de som hämtades nu


@dataclass
class Planlista:
    """Planerna i menyn, i menyns ordning, med det som lästes från varje plansida."""

    planer: list[Plan]


def planer_i_listan(sida: str) -> list[Planlank]:
    """Planerna i menyn (och i sidans text), i ordning och utan dubbletter."""
    planer: dict[str, Planlank] = {}
    for href, sokvag, etikett in _MENYLANK.findall(sida):
        sokvag = unquote(sokvag)
        if sokvag in INTE_PLANER or sokvag in planer:
            continue
        namn = text(etikett)
        if namn:
            planer[sokvag] = Planlank(sokvag=sokvag, url=urljoin(BAS, html.unescape(href)), namn=namn)
    return list(planer.values())


def _huvudinnehall(sida: str) -> str:
    """Sidans huvudinnehåll: från `<main>` till "Dela sidan" (eller `</main>`)."""
    i = sida.find("<main")
    if i < 0:
        i = 0
    slut = [j for j in (sida.find("Dela sidan", i), sida.find("</main>", i)) if j >= 0]
    return sida[i: min(slut) if slut else None]


def _dokument(innehall: str) -> list[Plandokument]:
    per_url: dict[str, dict] = {}
    handelser = sorted(
        [(m.start(), "grupp", text(m[1] or m[2] or "")) for m in _GRUPP.finditer(innehall)]
        + [(m.start(), "pdf", m) for m in _PDF.finditer(innehall)],
        key=lambda h: h[0],
    )
    grupp: str | None = None
    for _, slag, varde in handelser:
        if slag == "grupp":
            grupp = varde or grupp
            continue
        m = varde
        url = urljoin(BAS, html.unescape(m[1]))
        titel = text(m[2]) or unicodedata.normalize("NFC", unquote(m[1].rsplit("/", 1)[-1]))
        if url in per_url:
            # Samma fil i två länkar efter varandra, t.ex. "Samhällsnämndens protokoll," och "2026-06-17".
            if titel not in per_url[url]["titel"]:
                per_url[url]["titel"] = f"{per_url[url]['titel'].rstrip(',')} {titel}".strip()
            continue
        per_url[url] = {"url": url, "titel": titel, "grupp": grupp}
    return [Plandokument(**d) for d in per_url.values()]


def las_plansida(sida: str, namn: str) -> Plansida:
    """Tolkar en plansida enligt reglerna i modulens beskrivning."""
    innehall = _huvudinnehall(sida)
    h1 = _H1.search(innehall)
    rubrik = text(h1[1]) if h1 else None
    avvikelser: list[str] = []

    rubriker = list(_H2.finditer(innehall))
    funna: dict[str, Skede] = {}
    oklara: list[str] = []
    for i, m in enumerate(rubriker):
        kropp = innehall[m.end(): rubriker[i + 1].start() if i + 1 < len(rubriker) else len(innehall)]
        # Löptext: texten under rubriken utan länkar (dokumentlänkar och bilder).
        lop = text(re.sub(r"<a\b.*?</a>", " ", kropp, flags=re.IGNORECASE | re.DOTALL))
        if not lop:
            continue
        r = text(m[1]).strip(" :.")
        skede = _RUBRIK_TILL_SKEDE.get(r.casefold())
        if skede is not None:
            funna.setdefault(skede, Skede(skede=skede, rubrik=r, datum=forsta_datum(lop), text=lop[:1000]))
        elif _NAMNER_SKEDE.search(r) and not _INFOR.match(r):
            oklara.append(r)
    skeden = sorted(funna.values(), key=lambda s: ORDNING[s.skede])
    skede: str | None = skeden[-1].skede if skeden else None
    if oklara:
        skede = None
        avvikelser.append("Skedet kunde inte läsas säkert: rubriken " + ", ".join(f"”{r}”" for r in oklara)
                          + " nämner ett skede men är inte namnet på ett.")
    elif not skeden:
        avvikelser.append("Sidan har ingen rubrik för ett skede (samråd, granskning, antagande, överklagad eller "
                          "laga kraft), så skedet kunde inte läsas.")

    hela = text(innehall)
    if "planprogram" in f"{namn} {rubrik or ''}".casefold():
        typ: str | None = "planprogram"
    elif "detaljplan" in hela.casefold():
        typ = "detaljplan"
    else:
        typ = None
        avvikelser.append("Sidan säger inte om det är en detaljplan eller ett planprogram.")

    dnr = list(dict.fromkeys(" ".join(m.split()) for m in _DNR.findall(hela)))
    uppdaterad = _UPPDATERAD.search(text(sida))
    return Plansida(
        rubrik=rubrik, typ=typ, skede=skede, skeden=skeden, diarienummer=dnr, dokument=_dokument(innehall),
        avvikelser=avvikelser, uppdaterad=date.fromisoformat(uppdaterad[1]) if uppdaterad else None,
    )


class Detaljplaner:
    """Datakällan "Detaljplaner under framtagande"."""

    id = "harnosand-detaljplaner"
    titel = "Härnösands kommun – detaljplaner under framtagande"
    url = SIDA

    def __init__(self, hamta_dokument: bool = True, anrop_per_sekund: float | None = 1.0) -> None:
        self.hamta_dokument = hamta_dokument
        self.anrop_per_sekund = anrop_per_sekund
        # Dokumentens adresser som redan är hämtade. Fylls i av insamlingen.
        self.kanda_plandokument: set[str] = set()

    def hamta(self, client: httpx.Client, sedan: datetime | None) -> Hamtning:
        svar = client.get(self.url)
        svar.raise_for_status()
        lankar = planer_i_listan(svar.text)
        if not lankar:
            # En sida utan planer är troligen en ändrad sida. Ingen plan får märkas som avslutad.
            raise ValueError("Sidan innehåller inga länkar till planer")
        resultat = Hamtning()
        planer: list[Plan] = []
        for lank in lankar:
            try:
                s = client.get(lank.url)
                s.raise_for_status()
            except httpx.HTTPError as e:
                resultat.fel.append(f"{lank.namn}: {type(e).__name__}: {e}")
                planer.append(Plan(lank=lank, sida=None))
                continue
            plan = Plan(lank=lank, sida=las_plansida(s.text, lank.namn))
            planer.append(plan)
            if not self.hamta_dokument:
                continue
            for d in plan.sida.dokument:
                if d.url in self.kanda_plandokument:
                    continue
                try:
                    pdf = client.get(d.url)
                    pdf.raise_for_status()
                    plan.filer[d.url] = pdf.content
                except httpx.HTTPError as e:
                    resultat.fel.append(f"{lank.namn}, {d.titel}: {type(e).__name__}: {e}")
        if all(p.sida is None for p in planer):
            raise httpx.HTTPError(f"Ingen av {len(planer)} plansidor kunde hämtas")
        resultat.detaljplaner.append(Planlista(planer=planer))
        return resultat


def hamta_dokument_fran_miljo() -> bool:
    """DETALJPLAN_UTAN_DOKUMENT=1: planernas PDF:er hämtas inte (inspelningarna har dem inte)."""
    return os.environ.get("DETALJPLAN_UTAN_DOKUMENT", "").lower() not in ("1", "true", "ja")
