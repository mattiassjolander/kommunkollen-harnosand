"""Vilka behandlingar som kan vara svar på revisionens granskningar (#337). Regler utan databas, bara förslag:
en redaktör bekräftar eller avvisar varje koppling (ADR-0002).

**Ett svar till revisionen** är en behandling i ett annat organ än fullmäktige där beslutet nämner ett yttrande, svar
eller synpunkter och rubriken eller beslutet nämner revisionen eller en granskning. Ansvarsfrihet och
revisionsberättelsen räknas inte, och inte heller andra myndigheters granskningar (till exempel Skolinspektionens).

**Granskningen som svaret gäller** hittas på titeln. Protokollen förkortar den ofta ("Granskning - rekryteringsprocessen"),
så ordens början jämförs, och ord som står i de flesta titlar räknas inte (`_ALLMANNA`). Rubriken jämförs först och
beslutet sedan. Det räcker att minst halva titeln finns i texten, räknat i bokstäver, eller att alla rubrikens ord finns i
titeln. De tre typerna som kommer varje år har ingen egen titel och känns igen på typen:

- *grundläggande granskning*: svaret kommer från det granskade organet och rubriken nämner inget annat som granskats,
- *delårsrapport* och *bokslut och årsredovisning*: rubriken eller beslutet nämner dem.

Svaret ska ha beslutats efter rapportens datum och högst 18 månader senare (11 månader för de årliga). Passar flera granskningar, till exempel
samma titel från olika år, gäller den senaste före svaret.

**Svar utan rapport.** Ett svar på en granskning som inte passar någon rapport blir ett förslag till en granskning utan
rapport (beslut 3 i #337), när rubriken säger att det gäller en granskning eller en av de årliga rapporterna. Svar på
samma granskning samlas. Ett ärende som har ett diarienummer från före 2022 tas inte med, eftersom rapporter från före
2022 inte ingår.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import revisionstolkning
from .revisionstolkning import ORGANNAMN

FORSTA_AR = 2022
SVARSTID = timedelta(days=550)  # cirka 18 månader
SVARSTID_ARLIG = timedelta(days=330)  # nästa års rapport kommer efter ett år

_YTTRANDE = re.compile(r"\byttrande|\bsvar\b|\bsvaret|\bsvaren|revisionss?svar|besvara|synpunkter", re.IGNORECASE)
_REVISION = re.compile(r"\brevis(?:ion|or|on)", re.IGNORECASE)  # också "revisonen", som protokollen ofta skriver
_GRANSKNING = re.compile(r"granskning|revisionsrapport|förstudie", re.IGNORECASE)
_ANNAT = re.compile(r"ansvarsfrihet|revisionsberättelse|skolinspektion|arbetsmiljöverket|länsstyrelse|\bivo\b|"
                    r"inspektionen|lekmannarevisor|detaljplan|protokollsgranskning|för kännedom|delegationsbeslut",
                    re.IGNORECASE)
_PREFIX = re.compile(r"^(?:begäran om |kompletterande |kompletterat |yttranden? |svar |revisionssvar |revisionsrapport(?:en)? |"
                     r"(?:på|till|om|över|angående|avseende|från) |revision(?:en|ens)? |[-–—:,”\"“ ]+)+", re.IGNORECASE)
# Organet sist i rubriken ("…, kommunstyrelsen"). Fler organ kan ha svarat på samma granskning.
_ORGAN_SIST = re.compile(rf",\s*(?:{'|'.join(ORGANNAMN.values())})$", re.IGNORECASE)
_ORD = re.compile(r"[a-zåäöé0-9]+(?:[:-][a-zåäöé]+)*", re.IGNORECASE)
_AR = re.compile(r"\b(20\d{2})\b")

# Ord som står i många titlar och rubriker och inte säger vad som granskats.
_ALLMANNA = frozenset("""
    granskning granskningen granskningar uppföljning uppföljande uppföljd översiktlig grundläggande fördjupad tidigare
    förstudie revision revisionen revisionens revisionsrapport revisionsrapporten revisorernas revisorer bedömning rapport
    yttrande yttrandet svar svaret kompletterande begäran frågor fråga slutsatser synpunkter rekommendationer
    härnösand härnösands kommun kommunen kommunens kommunernas nämnden nämndens nämnderna
    av och för att i inom på till om mot per vid med från den det de en ett samt över avseende angående gällande
    arbete arbetet hantering hantera hanteringen rutiner rutin kring mellan åren år bli
""".split()) | {n.lower() for n in ORGANNAMN.values()} | {f"{n.lower()}s" for n in ORGANNAMN.values()}

_ARLIGA = {
    "grundlaggande": re.compile(r"grundläggande granskning", re.IGNORECASE),
    "delarsrapport": re.compile(r"delårs(?:rapport|bokslut)", re.IGNORECASE),
    "bokslut": re.compile(r"(?<!delårs)bokslut|årsredovisning", re.IGNORECASE),
}


@dataclass(frozen=True)
class Granskning:
    id: int
    titel: str
    typ: str | None
    organ: tuple[str, ...]
    fran: date  # det tidigaste datumet för ett svar


@dataclass
class UtanRapport:
    """En granskning som bara syns i protokollen: rubriken, året och behandlingarna som svarar på den."""

    titel: str
    typ: str | None
    ar: int
    organ: list[str]
    behandlingar: dict[tuple[int, int], tuple[str, str]] = field(default_factory=dict)


def ar_svar(b: dict) -> bool:
    """Behandlingen ser ut att vara ett organs svar till revisionen."""
    rubrik, beslut = b["rubrik"] or "", b["beslut"] or ""
    if b["organ"] == "KF" or _ANNAT.search(rubrik) or re.search(r"skolinspektion", beslut, re.IGNORECASE):
        return False
    if not _YTTRANDE.search(f"{rubrik} {beslut}"):
        return False
    return bool(_GRANSKNING.search(rubrik) or _REVISION.search(f"{rubrik} {beslut}"))


def karnord(text: str) -> list[str]:
    """Orden som säger vad som granskats, i textens ordning och utan dubbletter."""
    ord_ = [o.lower() for o in _ORD.findall(text)]
    return list(dict.fromkeys(o for o in ord_ if o not in _ALLMANNA and not o[0].isdigit() and len(o) > 2))


def _samma(a: str, b: str) -> bool:
    """Samma ord i olika böjning, till exempel delegationsordning och delegationsordningar."""
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return n >= 3 and n >= 0.7 * max(len(a), len(b))


def _traffar(ord_: Iterable[str], i: list[str]) -> list[str]:
    return [o for o in ord_ if any(_samma(o, x) for x in i)]


def _titelmatch(titel: str, rubrik: str, beslut: str) -> tuple[float, str, str] | None:
    """(andelen av titeln, grunden, det som förekommer), eller None."""
    karna = karnord(titel)
    if not karna:
        return None
    for grund, text in (("rubrik", rubrik), ("beslut", beslut)):
        ord_ = karnord(text)
        funna = _traffar(karna, ord_)
        andel = sum(map(len, funna)) / sum(map(len, karna))
        forkortad = grund == "rubrik" and funna and len(_traffar(ord_, karna)) == len(ord_) and max(map(len, funna)) >= 8
        if andel >= 0.5 or forkortad:
            return andel, grund, " ".join(o for o in _ORD.findall(text) if any(_samma(o.lower(), k) for k in funna))
    return None


def _arlig_match(typ: str, organ: tuple[str, ...], b: dict) -> tuple[float, str, str] | None:
    monster = _ARLIGA[typ]
    if typ == "grundlaggande" and (b["organ"] not in organ or karnord(_rensad(b["rubrik"]))):
        return None
    for grund, text in (("rubrik", b["rubrik"] or ""), ("beslut", b["beslut"] or "")):
        if m := monster.search(text):
            return 1.0, grund, m[0]
    return None


def _match(g: Granskning, b: dict) -> tuple[float, str, str] | None:
    if b["datum"] is None or not g.fran <= b["datum"] <= g.fran + (SVARSTID_ARLIG if g.typ in _ARLIGA else SVARSTID):
        return None
    if g.typ in _ARLIGA and not (g.typ == "grundlaggande" and not g.organ):
        return _arlig_match(g.typ, g.organ, b)
    return _titelmatch(g.titel, b["rubrik"] or "", b["beslut"] or "")


def basta(granskningar: Iterable[Granskning], b: dict) -> tuple[Granskning, str, str] | None:
    """Granskningen som behandlingen passar bäst, den senaste av dem som passar lika bra."""
    funna = [(g, m) for g in granskningar if (m := _match(g, b))]
    if not funna:
        return None
    # En träff i rubriken går före en i beslutet, sedan andelen av titeln.
    g, m = max(funna, key=lambda x: (x[1][1] == "rubrik", round(x[1][0], 1), x[0].fran, x[0].id))
    return g, m[1], m[2]


def _rensad(rubrik: str | None) -> str:
    r = _PREFIX.sub("", " ".join((rubrik or "").split())).strip(" -–—:,\"”“")
    r = _ORGAN_SIST.sub("", r)
    return r[:1].upper() + r[1:]


def _diariear(b: dict) -> int | None:
    ar = [int(m[1]) for d in b["diarienummer"] or [] if (m := _AR.search(d))]
    return min(ar, default=None)


def _utan_rapport(b: dict) -> tuple[str, str | None, list[str]] | None:
    """(titel, typ, organ) för granskningen som behandlingen svarar på, eller None om rubriken inte säger det."""
    rubrik = _rensad(b["rubrik"])
    typ, _ = revisionstolkning.typ(rubrik)
    if typ is None and _ARLIGA["delarsrapport"].search(rubrik):
        typ = "delarsrapport"
    if not (_GRANSKNING.search(b["rubrik"] or "") or typ == "delarsrapport"):
        return None
    if typ == "grundlaggande" and not karnord(rubrik):
        return f"Grundläggande granskning av {ORGANNAMN[b['organ']].lower()}", typ, [b["organ"]]
    if typ not in _ARLIGA and not karnord(rubrik):
        return None
    return rubrik, typ, []


def forslag(rapporter: list[Granskning], redan: list[Granskning], behandlingar: list[dict],
            ) -> tuple[dict[tuple[int, int, int], tuple[str, str]], list[UtanRapport]]:
    """Kopplingarna {(granskningens id, sammanträde, paragraf): (grund, underlag)} och granskningarna utan rapport.

    `redan` är granskningar utan rapport som en redaktör har beslutat om. De finns kvar och kan få fler svar."""
    ut: dict[tuple[int, int, int], tuple[str, str]] = {}
    nya: list[tuple[Granskning, UtanRapport]] = []
    for b in behandlingar:
        if b["datum"] is None or not ar_svar(b):
            continue
        nyckel = (b["sammantrade_id"], b["paragraf"])
        if traff := basta(rapporter, b) or basta(redan, b):
            ut[(traff[0].id, *nyckel)] = traff[1:]
            continue
        ny = _utan_rapport(b)
        ar = _diariear(b) or b["datum"].year
        if ny is None or ar < FORSTA_AR:
            continue
        if traff := basta([g for g, _ in nya], b):
            nya[traff[0].id][1].behandlingar[nyckel] = traff[1:]
            continue
        titel, typ, organ = ny
        u = UtanRapport(titel=titel, typ=typ, ar=ar, organ=organ)
        u.behandlingar[nyckel] = ("rubrik", " ".join((b["rubrik"] or "").split()))
        nya.append((Granskning(len(nya), titel, typ, tuple(organ), b["datum"]), u))
    return ut, [u for _, u in nya]
