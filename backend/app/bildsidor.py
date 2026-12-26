"""Bildsidor i ett protokoll som i övrigt har text (#358).

Kommunen publicerar ibland enstaka sidor som bilder, oftast för att uppgifter om enskilda har maskerats. Sidorna läses
med OCR, var för sig, och resten av protokollet läses som vanligt. Bara det som syns på sidan läses: kommunens svarta
rutor blir "[maskat]". Det som inte kan läsas anges, så att paragraferna på sidan kan visas som oläsbara.
"""

from __future__ import annotations

import hashlib
import re
import subprocess

from . import ocr

# Sidor som redan har lästs, så att tolkningen och sökindexet inte läser samma sida var för sig.
_lasta: dict[tuple[str, int], tuple[str, str]] = {}
_MAX_LASTA = 500

_SIDNUMMER = re.compile(r"\b(\d+)\((\d+)\)")


def tomma(lop: list[str]) -> list[int]:
    """Sidorna utan text, som index. Första sidan räknas inte: utan text där är hela protokollet bilder (#52)."""
    return [i for i, s in enumerate(lop) if i and not s.strip()]


def las(pdf: bytes, sidor: list[int], lop: list[str], layout: list[str], organrad: str | None,
        far_lasas: bool = True) -> tuple[list[str], list[str], set[int], set[int]]:
    """(löptext, layouttext, lästa med OCR, olästa) när `sidor`, de tomma sidorna, har lästs. Sidorna är index.

    Med `far_lasas` falskt, eller utan OCR, blir bildsidorna olästa. En sida som är helt tom hör inte till någon av
    mängderna."""
    lop, layout = list(lop), list(layout)
    sha = hashlib.sha256(pdf).hexdigest()
    intervall = ocr.paragrafintervall(lop[0])
    lasta: set[int] = set()
    olasta: set[int] = set()
    las_nu = far_lasas and ocr.tillganglig()
    for i in sidor:
        text = _lasta.get((sha, i))
        if text is None:
            bild = ocr.sidbild(pdf, i, ocr.DPI if las_nu else 50)
            if ocr.tom_bild(bild):
                continue
            if not las_nu:
                olasta.add(i)
                continue
            try:
                text = ocr.bildtext(bild)
            except (ocr.OcrSaknas, OSError, subprocess.SubprocessError):
                olasta.add(i)
                continue
            if len(_lasta) >= _MAX_LASTA:
                _lasta.clear()
            _lasta[sha, i] = text
        elif not las_nu:
            olasta.add(i)
            continue
        egen_lop, egen_layout = _utan_sidhuvud(*text, organrad)
        if not re.search(r"\w{3}", egen_lop):
            olasta.add(i)
            continue
        huvud = "\n".join(x for x in (organrad, "SAMMANTRÄDESPROTOKOLL", _sidnummer(lop, i)) if x)
        lop[i] = f"{huvud}\n{_rattad(egen_lop, intervall)}"
        if layout:
            layout[i] = f"{huvud}\n{_rattad(egen_layout, intervall)}"
        lasta.add(i)
    return lop, layout, lasta, olasta


def _rattad(text: str, intervall: tuple[int, int] | None) -> str:
    return "\n".join(ocr.ratta(r, intervall) for r in text.splitlines())


def _utan_sidhuvud(lop: str, layout: str, organrad: str | None) -> tuple[str, str]:
    """Texten mellan sidhuvudet och sidfoten. Kommunvapnet och underskrifterna i kanterna läses annars som skräp.

    De två texterna har samma rader, så samma rader tas bort ur båda."""
    a, b = lop.splitlines(), layout.splitlines()
    borjar = next((i + 1 for i, r in enumerate(a[:15]) if organrad and " ".join(r.split()) == organrad), None)
    if borjar is None:
        borjar = next((i + 1 for i, r in enumerate(a[:15]) if "SAMMANTRÄDESPROTOKOLL" in r), 0)
    slut = next((i for i, r in enumerate(a) if i >= borjar and re.match(r"Justerandes sign|Utdragsbestyrkande", r)),
                len(a))
    kvar = [i for i in range(borjar, slut) if re.search(r"\w", a[i]) or re.fullmatch(r"\s*_+\s*", a[i])]
    return "\n".join(a[i] for i in kvar), "\n".join(b[i] for i in kvar)


def _sidnummer(lop: list[str], index: int) -> str | None:
    """Sidans nummer, "6(36)", ur närmaste sidor med text. Bara när sidorna före och efter är överens."""
    def ur(ordning) -> tuple[int, int] | None:
        for j in ordning:
            if m := _SIDNUMMER.search(lop[j]):
                return int(m[1]) + index - j, int(m[2])
        return None

    fore, efter = ur(range(index - 1, -1, -1)), ur(range(index + 1, len(lop)))
    if fore and efter and fore != efter:
        return None
    nummer = fore or efter
    return f"{nummer[0]}({nummer[1]})" if nummer else None
