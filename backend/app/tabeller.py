"""Tabeller i beslut och förslag till beslut (#321).

Löptexten ur pypdf behåller en tabells rader men inte dess kolumner. Layouttexten
(`extract_text(extraction_mode="layout")`) behåller kolumnlägena, och tabellen läses därför ur den med en regel.
PDF:ens ritade linjer används inte.

- **En tabell** är rader i följd, utan tom rad emellan, där varje fält börjar i samma kolumnläge som ett fält i den
  första raden. Ett fält är ord åtskilda av ett mellanslag. Fälten skiljs åt av minst två mellanslag. Minst tre av
  raderna, den första inräknad, har minst tre fält.
- **Löptext och listor är inga tabeller.** En rubrikrad vars första fält börjar med liten bokstav är löptext,
  till exempel att-satser utfyllda med två mellanslag där orden råkar stå i samma lägen (skolnämndens grundbelopp
  2025-11-06 § 105). En rubrikrad som börjar med en listpunkt är en punktlista (samhällsnämnden 2023-06-21 § 110).
- **Rubrikraden**, den första raden, bestämmer kolumnerna. En rad där bara några celler är ifyllda får tomma celler
  (Sverigedemokraternas rad i kommunstyrelsens beslut 2026-12-01 § 186).
- **Varje ord hamnar i den kolumn det står under.** Regeln gissar aldrig. Kan inte varje ord placeras säkert är
  tabellen osäker och får inga celler. Det gäller ett fält som inte börjar i ett kolumnläge, ett ord som går över
  till nästa kolumn (en sammanslagen cell), en rad direkt före eller efter tabellen som börjar till höger om den
  första kolumnen eller har flera fält, en rad utan något i den första kolumnen, och en rad med bara den första
  cellen ifylld efter ett avstavat ord eller som börjar med liten bokstav (en radbruten cell).

En säker tabell sparas i samma textfält som resten av texten: en textrad per tabellrad, med cellerna åtskilda av
tabbtecken. En osäker tabell sparas som i dag, och sidan sparas för reservrutan i webbplatsen.
"""

from __future__ import annotations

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
# Listpunkter. En rad som börjar med en av dem inleder en punktlista, inte en tabell.
_LISTPUNKTER = frozenset("•◦▪▫‣∙·●○■□–—-*")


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
    """En rubrikrad har minst tre fält och börjar inte som löptext eller en punktlista."""
    if len(falt) < MINSTA_KOLUMNER:
        return False
    forsta = falt[0][2]
    return not (forsta[:1].islower() or forsta[:1] in _LISTPUNKTER)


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
        if fullare < MINSTA_RADER:
            i += 1
            continue
        fore = rader[i - 1] if i > 0 else ""
        efter = rader[j] if j < len(rader) else ""
        ut.append(Tabell(tuple(nyckel(r) for r in rader[i:j]), _celler(rader[i:j], kolumner, fore, efter)))
        i = j
    return ut


def _celler(rader: list[str], kolumner: list[int], fore: str, efter: str) -> tuple[tuple[str, ...], ...] | None:
    """Cellerna, eller None när något ord inte kan placeras säkert."""
    # En rad direkt före eller efter tabellen som börjar till höger om den första kolumnen, eller har flera fält, kan
    # höra till tabellen: en rubrik på två rader, en cell på två rader eller en rad som inte står i kolumnlägena.
    for granne in (fore, efter):
        if (s := _forsta_start(granne)) is not None and (s > kolumner[0] + _TOLERANS or len(_falt(granne)) > 1):
            return None
    granser = [k - _TOLERANS for k in kolumner]
    ut: list[tuple[str, ...]] = []
    for n, rad in enumerate(rader):
        if not _i_lagena(rad, kolumner):
            return None  # ett fält som inte står under någon kolumn
        celler: list[list[str]] = [[] for _ in kolumner]
        for m in _ORD.finditer(rad):
            k = max((x for x, g in enumerate(granser) if g <= m.start()), default=None)
            if k is None or (k + 1 < len(granser) and m.end() > granser[k + 1]):
                return None  # ordet står inte under en kolumn, eller går över till nästa
            celler[k].append(m.group())
        rad_celler = tuple(" ".join(c) for c in celler)
        if n == 0 and not all(rad_celler):
            return None  # rubrikraden har en tom cell
        if not rad_celler[0]:
            return None  # inget i den första kolumnen: en radbruten cell
        if n > 0 and not any(rad_celler[1:]) and (
                rad_celler[0][:1].islower() or any(_AVSTAVAT.search(c) for c in ut[-1])):
            return None  # en radbruten cell
        ut.append(rad_celler)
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
