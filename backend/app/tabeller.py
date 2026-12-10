"""Tabeller i beslut och förslag till beslut (#321).

Löptexten ur pypdf behåller en tabells rader men inte dess kolumner. Layouttexten
(`extract_text(extraction_mode="layout")`) behåller kolumnlägena, och tabellen läses därför ur den med en regel.
PDF:ens ritade linjer används inte.

- **En tabell** är rader i följd, utan tom rad emellan, där varje fält börjar i samma kolumnläge som ett fält i den
  första raden. Ett fält är ord åtskilda av ett mellanslag. Fälten skiljs åt av minst två mellanslag. Minst tre av
  raderna, den första inräknad, har minst tre fält.
- **En liten tabell**, med två kolumner eller färre än tre fulla rader, har minst fyra mellanslag mellan
  rubrikradens fält och minst två rader med minst två fält, alla i kolumnlägena (valen i kommunfullmäktige
  2026-12-14 § 212–215: "Ledamot (1 st)   Ersättare (1 st)"). Den slutar före en rad som börjar med liten bokstav,
  till exempel nästa att-sats. Raden före och efter är tom, har ett enda fält i den första kolumnen eller är löptext
  som börjar med liten bokstav där. Ett
  nummer eller datum som delas av mellanrum ("SAM 2022-   1251", "2024   -05-30"), eller ett fält som börjar med ett
  skiljetecken, gör att det inte är en tabell.
- **Löptext och listor är inga tabeller.** En rubrikrad vars första fält börjar med liten bokstav är löptext,
  till exempel att-satser utfyllda med två mellanslag där orden råkar stå i samma lägen (skolnämndens grundbelopp
  2025-11-06 § 105). En rubrikrad som inte börjar med en bokstav, en siffra eller en parentes är en punktlista
  (samhällsnämnden 2023-06-21 § 110 och 2022-10-13 § 173).
- **Rubrikraden**, den första raden, bestämmer kolumnerna. En kolumn som ingen rad under rubriken använder hör till
  rubrikcellen före ("Ledamöter       (11 st)" i kommunfullmäktige 2022-11-21 § 117). En rad där bara några celler
  är ifyllda får tomma celler (Sverigedemokraternas rad i kommunstyrelsens beslut 2026-12-01 § 186). En rubrikrad
  där varje cell är ett namn med parti ("Fred Nilsson (S)") är en rad med namn, och då är det ingen tabell.
- **Varje ord hamnar i den kolumn det står under.** Regeln gissar aldrig. Kan inte varje ord placeras säkert är
  tabellen osäker och får inga celler. Det gäller ett fält som inte börjar i ett kolumnläge, ett ord som går över
  till nästa kolumn (en sammanslagen cell), en rad direkt före eller efter tabellen som börjar till höger om den
  första kolumnen eller har flera fält, en rad utan något i den första kolumnen, en rad under rubriken som börjar
  med liten bokstav och en rad med bara den första cellen ifylld efter ett avstavat ord (en radbruten cell,
  stiftelsernas namn i kommunfullmäktige 2023-03-27 § 35). En rad mitt i tabellen med bara den första cellen
  ifylld godtas bara när varje cell i den första kolumnen är ett ord. Har den sista raden bara den första cellen
  ifylld, och står raden efter en tom rad under tabellen i samma kolumner med flera fält, kan tabellen fortsätta
  efter den tomma raden.

En säker tabell sparas i samma textfält som resten av texten: en textrad per tabellrad, med cellerna åtskilda av
tabbtecken. En osäker tabell sparas som i dag, och sidan sparas för reservrutan i webbplatsen.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from dataclasses import dataclass

# Ett fält: ord åtskilda av ett mellanslag. Två mellanslag skiljer fälten åt.
_FALT = re.compile(r"\S+(?: \S+)*")
_ORD = re.compile(r"\S+")
# Ett avstavat ord i slutet av en cell: "Sverige-". Ett ensamt streck är en cell som i dokumentet.
_AVSTAVAT = re.compile(r"\w-$")
# Hur långt ifrån kolumnläget ett fält får börja. Layouttexten placerar tecknen på hela teckenpositioner.
_TOLERANS = 1
MINSTA_RADER = 3
MINSTA_KOLUMNER = 3
# En liten tabell: minst två rader med minst två fält, och minst så många mellanslag mellan rubrikradens fält.
LITEN_MINSTA = 2
_LITEN_LUCKA = 4
# Ett ord som delas av mellanrum: "SAM 2022-   1251", "2024   -05-30".
_DELAT_SLUT = re.compile(r"\w-$")
_DELAT_BORJAN = re.compile(r"^(?:-\S|[,.;:)])")
# Ett namn med parti: "Fred Nilsson (S)". En rubrikrad med bara sådana celler är en rad med namn.
_NAMN_MED_PARTI = re.compile(r"\([A-ZÅÄÖ][A-Za-zÅÄÖåäö]{0,5}\)$")


@dataclass(frozen=True)
class Tabell:
    # Tabellens rader i layouttexten, utan mellanrum, för att hitta dem i löptexten.
    nycklar: tuple[str, ...]
    # Cellerna per rad, den första raden är rubrikraden. None när tabellen är osäker.
    celler: tuple[tuple[str, ...], ...] | None

    @property
    def saker(self) -> bool:
        return self.celler is not None

    def textrader(self) -> list[str]:
        """Tabellens rader som de sparas: cellerna åtskilda av tabbtecken."""
        assert self.celler is not None
        return ["\t".join(rad) for rad in self.celler]


def nyckel(rad: str) -> str:
    """En rad utan mellanrum, så att löptextens och layouttextens rader kan jämföras."""
    return "".join(unicodedata.normalize("NFC", rad).split())


def _falt(rad: str) -> list[tuple[int, int, str]]:
    return [(m.start(), m.end(), m.group()) for m in _FALT.finditer(rad)]


def _i_lage(start: int, kolumner: list[int]) -> bool:
    return any(abs(start - k) <= _TOLERANS for k in kolumner)


def _i_lagena(rad: str, kolumner: list[int]) -> bool:
    return all(_i_lage(s, kolumner) for s, _, _ in _falt(rad))


def _flera_falt_fran(rad: str, kolumn: int) -> bool:
    falt = _falt(rad)
    return len(falt) > 1 and abs(falt[0][0] - kolumn) <= _TOLERANS


def _forsta_start(rad: str) -> int | None:
    m = _ORD.search(rad)
    return m.start() if m else None


def _kan_vara_rubrikrad(falt: list[tuple[int, int, str]]) -> bool:
    """En rubrikrad har minst två fält och börjar inte som löptext eller en punktlista."""
    if len(falt) < LITEN_MINSTA:
        return False
    forsta = falt[0][2][:1]
    if all(_NAMN_MED_PARTI.search(f) for _, _, f in falt):
        return False  # en rad med namn, inte en rubrik
    return (forsta.isalnum() or forsta == "(") and not forsta.islower()


def _delat(falt: list[tuple[int, int, str]]) -> bool:
    """Ett ord som delas av mellanrum: ett fält som slutar med ett avstavat ord före nästa fält, eller ett fält efter
    det första som börjar med ett streck eller ett skiljetecken."""
    return (any(_DELAT_SLUT.search(f) for _, _, f in falt[:-1])
            or any(_DELAT_BORJAN.search(f) for _, _, f in falt[1:]))


def _fri_granne(rad: str, kolumn: int) -> bool:
    """En tom rad, en rad med ett fält som börjar i den första kolumnen eller till vänster om den, eller löptext som
    börjar med liten bokstav där (nästa att-sats, utfylld med två mellanslag)."""
    falt = _falt(rad)
    return (not falt or falt[0][0] <= kolumn + _TOLERANS and (len(falt) == 1 or falt[0][2][:1].islower()))


def _liten(rader: list[str], i: int, kolumner: list[int], rubrik: list[tuple[int, int, str]]) -> int | None:
    """Slutet på en liten tabell som börjar på rad i, eller None."""
    if any(b - a < _LITEN_LUCKA for (_, a, _), (b, _, _) in itertools.pairwise(rubrik)) or _delat(rubrik):
        return None
    j, minst_tva = i + 1, 1
    while (j < len(rader) and rader[j].strip() and _i_lagena(rader[j], kolumner)
           and not _falt(rader[j])[0][2][:1].islower()):
        falt = _falt(rader[j])
        if _delat(falt):
            return None
        minst_tva += len(falt) >= LITEN_MINSTA
        j += 1
    fore = rader[i - 1] if i > 0 else ""
    efter = rader[j] if j < len(rader) else ""
    if minst_tva < LITEN_MINSTA or not _fri_granne(fore, kolumner[0]) or not _fri_granne(efter, kolumner[0]):
        return None
    return j


def hitta(layoutsida: str) -> list[Tabell]:
    """Tabellerna på en sida i layouttext, säkra och osäkra, uppifrån och ned."""
    rader = unicodedata.normalize("NFC", layoutsida).splitlines()
    ut: list[Tabell] = []
    i = 0
    while i < len(rader):
        rubrik = _falt(rader[i])
        kolumner = [s for s, _, _ in rubrik]
        if not _kan_vara_rubrikrad(rubrik):
            i += 1
            continue
        # Raderna i kolumnlägena, och rader med flera fält från den första kolumnen som inte står i dem (de gör
        # tabellen osäker).
        j, fullare = i + 1, 1
        while j < len(rader) and rader[j].strip() and (_i_lagena(rader[j], kolumner) or _flera_falt_fran(
                rader[j], kolumner[0])):
            fullare += _i_lagena(rader[j], kolumner) and len(_falt(rader[j])) >= MINSTA_KOLUMNER
            j += 1
        fore = rader[i - 1] if i > 0 else ""
        efter = rader[j] if j < len(rader) else ""
        stor = len(rubrik) >= MINSTA_KOLUMNER and fullare >= MINSTA_RADER
        if not stor:
            j = _liten(rader, i, kolumner, rubrik)
            if j is None:
                i += 1
                continue
            fore = efter = ""  # grannraderna är redan prövade
        celler = _celler(rader[i:j], kolumner, fore, efter)
        # En tom rad mitt i tabellen: den sista raden har bara den första cellen ifylld, och raden efter den tomma
        # raden står i samma kolumner och har flera fält (stiftelsernas namn i KF 2023-03-27 § 35).
        k = j
        while k < len(rader) and not rader[k].strip():
            k += 1
        if (celler and k > j and k < len(rader) and not any(celler[-1][1:]) and len(_falt(rader[k])) > 1
                and _i_lagena(rader[k], kolumner)):
            celler = None
        ut.append(Tabell(tuple(nyckel(r) for r in rader[i:j]), celler))
        i = j
    return ut


def _celler(rader: list[str], kolumner: list[int], fore: str, efter: str) -> tuple[tuple[str, ...], ...] | None:
    """Cellerna, eller None när något ord inte kan placeras säkert."""
    # En rad direkt före eller efter tabellen som börjar till höger om den första kolumnen, eller har flera fält, kan
    # höra till tabellen: en rubrik på två rader, en cell på två rader eller en rad som inte står i kolumnlägena.
    for granne in (fore, efter):
        if (s := _forsta_start(granne)) is not None and (s > kolumner[0] + _TOLERANS or len(_falt(granne)) > 1):
            return None
    if not all(_i_lagena(rad, kolumner) for rad in rader):
        return None  # ett fält som inte står under någon kolumn
    # En rubrikcell med ett stort mellanrum inuti ("Ledamöter       (11 st)") ger en kolumn som ingen rad under
    # rubriken använder. Den hör till cellen före.
    kolumner = [kolumner[0]] + [k for k in kolumner[1:] if any(
        abs(s - k) <= _TOLERANS for rad in rader[1:] for s, _, _ in _falt(rad))]
    if len(kolumner) < LITEN_MINSTA:
        return None
    granser = [k - _TOLERANS for k in kolumner]
    ut: list[tuple[str, ...]] = []
    for n, rad in enumerate(rader):
        celler: list[list[str]] = [[] for _ in kolumner]
        for m in _ORD.finditer(rad):
            k = max((x for x, g in enumerate(granser) if g <= m.start()), default=None)
            if k is None or (k + 1 < len(granser) and m.end() > granser[k + 1]):
                return None  # ordet står inte under en kolumn, eller går över till nästa
            celler[k].append(m.group())
        rad_celler = tuple(" ".join(c) for c in celler)
        if n == 0 and not all(rad_celler):
            return None  # rubrikraden har en tom cell
        if not rad_celler[0] or (n > 0 and rad_celler[0][:1].islower()):
            return None  # inget i den första kolumnen, eller en rad som börjar med liten bokstav: en radbruten cell
        if n > 0 and not any(rad_celler[1:]) and any(_AVSTAVAT.search(c) for c in ut[-1]):
            return None  # en radbruten cell efter ett avstavat ord
        ut.append(rad_celler)
    # En rad med bara den första cellen ifylld, följd av en rad med fler celler, kan fortsätta cellen ovanför. Den
    # godtas bara när varje cell i den första kolumnen är ett ord (partierna i KS 2026-12-01 § 186).
    if not all(" " not in rad[0] for rad in ut):
        for n in range(1, len(ut) - 1):
            if not any(ut[n][1:]) and any(any(rad[1:]) for rad in ut[n + 1:]):
                return None
    return tuple(ut)


@dataclass(frozen=True)
class Utlast:
    rader: list[str]  # raderna med de säkra tabellerna som tabbseparerade rader, lika många som förut
    # De osäkra tabellerna: (sidan i PDF:en från 1, rubrikradens nyckel).
    osakra: list[tuple[int, str]]


def satt_in(rader: list[str], sidor: list[int], layout: dict[int, str]) -> Utlast:
    """Ersätter löptextens rader för varje säker tabell med tabellens rader. `sidor` är radens sida i PDF:en
    (från 1) och `layout` sidornas layouttext. Raderna hittas i löptexten på samma sida, i följd och med samma
    text. En tabell vars rader inte hittas lämnas orörd."""
    ut = list(rader)
    osakra: list[tuple[int, str]] = []
    nycklar = [nyckel(r) for r in rader]
    for sida in dict.fromkeys(sidor):
        if sida not in layout:
            continue
        for t in hitta(layout[sida]):
            n = len(t.nycklar)
            start = next((a for a in range(len(rader) - n + 1)
                          if all(sidor[a + x] == sida for x in range(n))
                          and tuple(nycklar[a:a + n]) == t.nycklar), None)
            if start is None:
                continue
            if t.saker:
                ut[start:start + n] = t.textrader()
            else:
                osakra.append((sida, t.nycklar[0]))
    return Utlast(ut, osakra)


def ar_tabellrad(rad: str) -> bool:
    return "\t" in rad


def olasta(text: str | None, osakra: list[tuple[int, str]]) -> list[int]:
    """Sidorna med de osäkra tabeller vars rubrikrad står i texten."""
    if not text:
        return []
    k = nyckel(text)
    return sorted({sida for sida, rubrik in osakra if rubrik in k})
