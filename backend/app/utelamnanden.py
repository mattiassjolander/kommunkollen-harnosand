"""Uppgifter som plattformen utelämnar ur kommunens dokument (#355, #360, kravspecen avsnitt 18).

Reglerna läggs på dokumentets text direkt när den har lästs ur PDF:en, före tolkningen och sökindexet. Uppgifterna
finns därför inte i databasen, API:t, sökningen, avvikelserna eller flödena, och de utelämnas på samma sätt vid en
omtolkning och när kommunen publicerar en ny version.

**Personnummer** ersätts med "[nummer utelämnat]" i alla organs protokoll och kallelser och i övriga dokument som är
sökbara (`utan_personnummer`). En enskild firmas organisationsnummer är ägarens personnummer.

Övriga regler gäller de nämnder som `galler` känner igen:

- **Aktnummer** ersätts med "[aktnummer utelämnat]", i protokoll och kallelser.
- **Praktikanter, studerande och sommarjobbare** bland de närvarande: namnet utelämnas och rollen står kvar.
- **Paragrafer i `PARAGRAFER`** visas utan sin text, med en länk till kommunens protokoll. Plattformens kopia av det
  protokollet lämnas inte ut (`utan_kopia`), och dess adress leder till kommunens fil.

I övrigt är PDF-kopiorna oförändrade.
"""

from __future__ import annotations

import io
import re
from datetime import date

from pypdf import PdfReader

ORGAN = ("OFN", "VAL")

# (organ, sammanträdesdatum) -> paragraferna vars text utelämnas, med rubriken som står kvar.
PARAGRAFER: dict[tuple[str, date], dict[int, str]] = {
    ("OFN", date(2025, 10, 24)): {75: "Övriga frågor"},
}

AKTNUMMER = "[aktnummer utelämnat]"
NAMN = "[namn utelämnat]"
NUMMER = "[nummer utelämnat]"
# En rad i närvarolistan med en roll där namnet inte kunde skiljas ut. Hela raden utelämnas.
OSAKER_RAD = "[uppgift utelämnad]"


class KanInteUtelamnas(Exception):
    """Reglerna kan inte läggas säkert på protokollets text, så texten används inte."""


def _organ(forsta_sidan: str) -> str | None:
    topp = " ".join(" ".join(forsta_sidan.splitlines()[:15]).split())
    if re.search(r"Överförmyndarnämnden Härnösand", topp):
        return "OFN"
    return "VAL" if re.search(r"\bValnämnden\b", topp) else None


def galler(forsta_sidan: str) -> bool:
    """Om protokollet är en av nämndernas, enligt första sidan."""
    return _organ(forsta_sidan) is not None


# Personnummer

# Bindestrecket får ha mellanslag omkring sig, och raden får brytas där. Ett streck med mellanslag bara före är ett
# minustecken: "120101 -1234".
_S = r"[-\u2010-\u2015\u2212+]"
_STRECK = rf"(?:{_S}\s{{0,10}}|\s{{1,10}}{_S}\s{{1,10}}|\n[ ]{{0,10}}{_S})"
_SEKEL = r"(?:16|18|19|20)?"
_PERSONNUMMER = re.compile(
    r"(?:"
    # Momsregistreringsnumret är SE, numret och 01.
    r"\bSE[ ]?(?P<a>\d{6}-?\d{4})[ ]?01(?!\d)"
    # Med bindestreck: "850101-1234", "19850101-1234". Inte början av ett datumintervall, "20260101-2026-12-31".
    rf"|(?<!\d){_SEKEL}(?P<b>\d{{6}}{_STRECK}\d{{4}})(?!\d|-\d\d-\d\d)"
    r"|(?<!\d)(?:18|19|20)(?P<c>\d\d-\d\d-\d\d-\d{4})(?!\d|-\d\d-\d\d)"
    # Utan bindestreck. Inte en del av ett längre nummer, en adress eller en kontrollsumma.
    rf"|(?<![\da-fA-F])(?<!\d[.,/-]){_SEKEL}(?P<d>\d{{10}})(?![\da-fA-F]|[.,/-]\d)"
    # Med mellanslag. Inte i en rad med tal, och inte två diarienummer efter varandra ("2026-000101 2026-000102").
    rf"|(?<!\d)(?<!\d[\s.,/-]){_SEKEL}(?P<e>\d{{6}}[ \xa0]\d{{4}})(?!\d|[\s.,/-]\d)"
    r")(?P<efter>[ ]{2,})?")


def _ar_personnummer(tio: str) -> bool:
    """Om de tio siffrorna är ett datum och har rätt kontrollsiffra. Dagen är 60 högre i ett samordningsnummer.

    Ett organisationsnummer för en juridisk person har minst 20 som månad och är därför aldrig ett personnummer."""
    ar, manad, dag = int(tio[:2]), int(tio[2:4]), int(tio[4:6])
    try:
        date(2000 + ar, manad, dag - 60 if dag > 60 else dag)  # skottåren är desamma på 1900-talet, utom 1900
    except ValueError:
        return False
    return sum(sum(divmod(int(c) * (2 - i % 2), 10)) for i, c in enumerate(tio)) % 10 == 0


def _utan_nummer(m: re.Match) -> str:
    if not _ar_personnummer(re.sub(r"\D", "", next(m[g] for g in "abcde" if m[g]))):
        return m[0]
    nummer = m[0].removesuffix(m["efter"] or "")
    # I en tabell med kolumner tas skillnaden i längd ur mellanrummet, så att kolumnerna efter står kvar.
    efter = " " * max(2, len(m[0]) - len(NUMMER)) if m["efter"] else ""
    return NUMMER + "\n" * nummer.count("\n") + efter


def utan_personnummer(text: str) -> str:
    return _PERSONNUMMER.sub(_utan_nummer, text)


def sidor_utan_personnummer(lop: list[str], layout: list[str]) -> tuple[list[str], list[str]]:
    """Dokumentets (löptext, layouttext) per sida utan personnummer.

    Textutvinningen kan dela ett nummer på ett ställe men inte på ett annat, så varje nummer som hittas söks också med
    mellanslag inuti, på alla sidor."""
    funna = {re.sub(r"\s", "", m[0]) for s in (*lop, *layout) for m in _PERSONNUMMER.finditer(s)
             if _utan_nummer(m) != m[0]}

    def utan(s: str) -> str:
        s = utan_personnummer(s)
        for n in funna:
            s = re.sub(rf"(?<!\d){_glest(n)}(?!\d)", lambda m: NUMMER + "\n" * m[0].count("\n"), s)
        return s

    return [utan(s) for s in lop], [utan(s) for s in layout]


# Aktnummer

# Numret på samma rad ("Akt 12", "akt.12", "Akt: 12-1", "aktnr 12 och 13") eller, när raden är bruten, på nästa.
_AKT = re.compile(
    r"\bakt(?:nummer|nr|er(?:na)?|en)?\b[ \t]*[.:]?[ \t]*(?:(?:nr|nummer)\b[ \t]*[.:]?)?[ \t]*[-–]?"
    r"(?:[ \t]*\d[\d/-]*(?:[ \t]*(?:,|och|samt)[ \t]*\d+(?![\d/-]))*|[ \t]*(?P<rad>\r?\n)[ \t]*\d{1,6}(?![\d/(-]))",
    re.IGNORECASE)


def utan_aktnummer(text: str) -> str:
    return _AKT.sub(lambda m: AKTNUMMER + (m["rad"] or ""), text)


def kallelsetext(text: str, organ: str) -> str:
    return utan_personnummer(utan_aktnummer(text) if organ in ORGAN else text)


def _glest(text: str) -> str:
    """Mönster för texten oavsett mellanslag: layouttexten kan dela ord."""
    return r"\s*".join(re.escape(c) for c in re.sub(r"\s", "", text))


# Namn i närvarolistan

_ROLLORD = (r"(?:praktikant|sommarjobb|sommarvikarie|feriearbet|feriejobb|prao|student|studerande|elev\b|yrkeshögskol|"
            r"högskol|universitet)")
_ROLL = re.compile(_ROLLORD, re.IGNORECASE)
_ORD = r"[A-ZÅÄÖÉ][\wéüø]*(?:-[A-ZÅÄÖÉ]?[\wéüø]+)*"
_NAMN = rf"{_ORD}(?:\s+{_ORD}){{1,3}}"
# "Namn, praktikant" i löptext kan brytas mitt i namnet. I en lista med kolumner står namnet och rollen på samma rad.
_NAMN_FORE_ROLL = re.compile(rf"(?P<namn>{_NAMN})\s*[,(–]\s*(?=[^,()]{{0,60}}(?i:{_ROLLORD}))")
_NAMN_I_KOLUMN = re.compile(rf"(?P<namn>{_ORD}(?:[^\S\n]+{_ORD}){{1,3}})[^\S\n]+(?=(?i:{_ROLLORD}))")
_NAMN_EFTER_ROLL = re.compile(rf"(?i:praktikant|sommarjobbare|studerande|student)(?:(?:en|n)\s+|[^\S\n]+)(?P<namn>{_NAMN})")


# En rad om en förtroendevald, eller en etikett i listan.
_FORTROENDEVALD = re.compile(r"\(|\b(?:ledamot|ledamöter|ersättare|ordförande|justerare|beslutande)\b", re.IGNORECASE)


def _narvaron(sida: str) -> tuple[int, int] | None:
    """Var närvarolistan står på första sidan: från "Beslutande" till "Justerare"."""
    start = re.search(r"(?m)^\s*Beslutande\b", sida)
    if start is None:
        return None
    slut = re.compile(r"(?m)^\s*(?:Justerare|Justeringens|Underskrifter|Paragrafer)\b").search(sida, start.end())
    return start.start(), slut.start() if slut else len(sida)


def _utan_namn(lop: list[str], layout: list[str]) -> tuple[list[str], list[str]]:
    if not lop or (var := _narvaron(lop[0])) is None:
        return lop, layout
    lista = lop[0][var[0]:var[1]]
    if not _ROLL.search(lista):
        return lop, layout
    namn = {m["namn"] for monster in (_NAMN_FORE_ROLL, _NAMN_I_KOLUMN, _NAMN_EFTER_ROLL) for m in monster.finditer(lista)}
    for n in sorted(namn, key=len, reverse=True):
        # Namnet försvinner i hela protokollet: i listan står rollen ensam, i övrig text står att namnet utelämnats.
        i_listan = re.compile(rf"{_glest(n)}(?:\s*[,(–])?[ \t]*")
        annars = re.compile(rf"(?<!\w){_glest(n)}(?!\w)")
        lista = i_listan.sub("", lista)
        lop = [annars.sub(NAMN, s) for s in lop]
        layout = [annars.sub(NAMN, s) for s in layout]
    # En roll utan ett namn som har skilts ut: raden utelämnas hellre än att ett namn kan stå kvar. Namnet kan stå på
    # raden före eller efter, så de utelämnas också, om de inte gäller en förtroendevald.
    fore = lop[0].split("\n")
    if not namn or len(_ROLL.findall(lista)) > len(namn):
        rollrader = [i for i, r in enumerate(fore) if _ROLL.search(r) and NAMN not in r]
        osakra = {fore[i] for i in rollrader} | {
            fore[j] for i in rollrader for j in (i - 1, i + 1)
            if 0 <= j < len(fore) and fore[j].strip() and not _FORTROENDEVALD.search(fore[j])}
        lop = [_byt_rader(lop[0], osakra), *lop[1:]]
        layout = [_byt_rader(layout[0], osakra), *layout[1:]] if layout else layout
    # "[namn utelämnat], praktikant" blir "praktikant" i listan.
    return ([_bara_rollen(lop[0]), *lop[1:]], [_bara_rollen(layout[0]), *layout[1:]] if layout else layout)


def _bara_rollen(sida: str) -> str:
    # I en lista med namn och roll i var sin kolumn står markeringen kvar, så att raden behåller sina kolumner.
    return re.sub(rf"{re.escape(NAMN)}\s*[,(–]", lambda m: "\n" if "\n" in m[0] else "", sida)


def _byt_rader(sida: str, osakra: set[str]) -> str:
    tata = {re.sub(r"\s", "", r) for r in osakra}
    return "\n".join(OSAKER_RAD if re.sub(r"\s", "", r) in tata else r for r in sida.split("\n"))


# Paragrafer utan text

def utelamnade(organ: str | None, datum: date | None) -> dict[int, str]:
    return PARAGRAFER.get((organ, datum), {}) if organ and datum else {}


def _protokollets(organ: str, forsta_sidan: str) -> dict[int, str]:
    """Paragraferna som utelämnas i protokollet, efter sammanträdesdatumet på första sidan."""
    angivet = re.search(r"Sammanträdesdatum\s*(\d{4}-\d{2}-\d{2})", forsta_sidan)
    ut: dict[int, str] = {}
    for (o, datum), paragrafer in PARAGRAFER.items():
        if o == organ and (angivet[1] == datum.isoformat() if angivet else datum.isoformat() in forsta_sidan):
            ut |= paragrafer
    return ut


_PARAGRAFRAD = re.compile(r"^\s*§\s*(\d+)\b")


def _utan_paragraf(sidor: list[str], nr: int, rubrik: str) -> list[str]:
    """Sidorna utan paragrafens text. Raden med paragrafnumret och rubriken står kvar."""
    ut, i_paragrafen, hittad, namns = [], False, False, False
    vantar = ""  # det som återstår av rubriken
    for sida in sidor:
        # I ärendelistan har raderna punktlinjer fram till sidnumret.
        lista = len(re.findall(r"\.{5,}", sida)) >= 2
        rader = []
        for rad in sida.split("\n"):
            m = _PARAGRAFRAD.match(rad)
            namns = namns or bool(m and int(m[1]) == nr)
            if lista:
                rader.append(rad)
                continue
            if m:
                i_paragrafen = int(m[1]) == nr
                if i_paragrafen:
                    hittad, vantar = True, re.sub(r"\s", "", rubrik)
                    rader.append(m[0] + (f" {d[0]}" if (d := re.search(r"Dnr\s+[\d./ -]+", rad)) else ""))
                    continue
            if not i_paragrafen:
                rader.append(rad)
            elif vantar and (tat := re.sub(r"\s", "", rad)):
                if vantar == tat:
                    rader.append(rad)
                vantar = ""
        ut.append("\n".join(rader))
    if namns and not hittad:
        raise KanInteUtelamnas(f"§ {nr} hittades inte i protokollets text")
    return ut


# Protokollets text

def protokolltext(lop: list[str], layout: list[str], organ: str | None = None) -> tuple[list[str], list[str]]:
    """Protokollets (löptext, layouttext) per sida utan uppgifterna som utelämnas.

    `organ` är dokumentets organ. Är det en av nämnderna men första sidan inte går att känna igen som nämndens, till
    exempel efter ett nytt format eller ett läsfel i OCR, är det osäkert om reglerna fungerar, och texten används inte."""
    last = _organ(lop[0]) if lop else None
    if organ in ORGAN and last != organ:
        raise KanInteUtelamnas("Protokollets första sida känns inte igen som nämndens, så texten används inte")
    organ = last
    if organ is None:
        return sidor_utan_personnummer(lop, layout)
    for nr, rubrik in _protokollets(organ, lop[0]).items():
        lop, layout = _utan_paragraf(lop, nr, rubrik), _utan_paragraf(layout, nr, rubrik)
    lop, layout = _utan_namn(lop, layout)
    for akt in sorted({m[0] for s in lop for m in _AKT.finditer(s)}, key=len, reverse=True):
        # Layouttexten kan dela numret, så den söks också efter det som löptexten har.
        layout = [re.sub(rf"(?<!\w){_glest(akt)}(?!\d)", lambda m: AKTNUMMER + "\n" * m[0].count("\n"), s)
                  for s in layout]
    return sidor_utan_personnummer([utan_aktnummer(s) for s in lop], [utan_aktnummer(s) for s in layout])


# Plattformens kopia

def _filens_datum(filnamn: str) -> date | None:
    m = re.search(r"(\d{4})[-_ ](\d{2})[-_ ](\d{2})", filnamn)
    try:
        return date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:
        return None


def utan_kopia(organ: str | None, datum: date | None, filnamn: str = "", pdf: bytes | None = None) -> bool:
    """Om plattformens kopia av dokumentet inte ska lämnas ut. Med `pdf` avgör också dokumentets första sida."""
    if not any(o == organ for o, _ in PARAGRAFER):
        return False
    if utelamnade(organ, datum) or utelamnade(organ, _filens_datum(filnamn)):
        return True
    if pdf is None:
        return False
    try:
        return bool(_protokollets(organ, PdfReader(io.BytesIO(pdf)).pages[0].extract_text() or ""))
    except Exception:  # en fil som inte går att läsa kan inte kontrolleras
        return True
