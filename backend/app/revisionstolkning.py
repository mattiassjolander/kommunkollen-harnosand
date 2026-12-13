"""Uppgifterna ur revisionens rapporter (#337), lästa efter fasta regler. Inget gissas: det som inte framgår lämnas tomt.

**Typen** läses ur titeln. Passar titeln in på flera typer, eller på ingen, blir det en avvikelse och ingen typ.

**Följebrevet** är rapportens första sida när den är ställd "Till" ett eller flera organ. Ur det läses:

- *datumet*, som står på en egen rad,
- *de granskade organen*: de som revisionen önskar svar från ("Revisionen önskar att kommunstyrelsen och
  samhällsnämnden lämnar synpunkter …"). Nämns ett organ där som brevet inte är ställt till är brevet motsägelsefullt.
  Då gäller de organ som det är ställt till, och rapporten får en avvikelse,
- *sista svarsdag*: datumet efter "senast den".

Saknas följebrev läses datumet på omslaget, och organen är de som rapporten riktar sina rekommendationer till
("rekommenderar vi kommunstyrelsen att"). Sista svarsdag är då tom. **Revisionsbyrån** läses på de två första sidorna.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from .sources.detaljplaner import MANADER
from .sources.harnosand import ORGAN

TYPNAMN = {
    "fordjupad": "Fördjupad granskning",
    "uppfoljande": "Uppföljande granskning",
    "grundlaggande": "Grundläggande granskning",
    "delarsrapport": "Delårsrapport",
    "bokslut": "Bokslut och årsredovisning",
    "revisionsberattelse": "Revisionsberättelse",
    "forstudie": "Förstudie",
}

# Organ som revisionen granskar men vars protokoll plattformen inte läser (beslut 1 i #337).
ANDRA_ORGAN = {"OFN": "Överförmyndarnämnden", "ALN": "Arbetslivsnämnden"}
ORGANNAMN = {**{o.id: o.namn for o in ORGAN.values()}, **ANDRA_ORGAN}

_TYPER = (
    ("uppfoljande", re.compile(r"^(?:uppföljande granskning|uppföljning (?:av )?(?:tidigare )?granskning)", re.IGNORECASE)),
    ("grundlaggande", re.compile(r"^grundläggande granskning", re.IGNORECASE)),
    ("delarsrapport", re.compile(r"delårs(?:rapport|bokslut)", re.IGNORECASE)),
    ("bokslut", re.compile(r"årsredovisning|(?<!delårs)bokslut", re.IGNORECASE)),
    ("revisionsberattelse", re.compile(r"^revisionsberättelse", re.IGNORECASE)),
    ("forstudie", re.compile(r"^förstudie", re.IGNORECASE)),
)
_GRANSKNING = re.compile(r"^(?:fördjupad )?granskning\b", re.IGNORECASE)

_BYRAER = ((re.compile(r"\bazets\b", re.IGNORECASE), "Azets Revision & Rådgivning"),
           (re.compile(r"\bKPMG\b"), "KPMG"))

_ORGAN = re.compile("|".join(rf"(?P<{i}>{n[:-1]}n)" for i, n in ORGANNAMN.items()), re.IGNORECASE)
_BREV = re.compile(r"revisorer\s+till\b", re.IGNORECASE)
_ONSKAR = re.compile(r"önskar\s+att\s+(.{1,300}?)\s+lämnar\b", re.IGNORECASE | re.DOTALL)
_SENAST = re.compile(rf"\bsenast\s+(?:den\s+)?(\d{{1,2}})\s+({'|'.join(MANADER)})\s+(20\d{{2}})\b", re.IGNORECASE)
_REKOMMENDERAR = re.compile(r"\brekommenderar\s+vi\s+(.{1,200}?)\s+att\b", re.IGNORECASE | re.DOTALL)
_DATUMRAD = re.compile(r"^\s*(?:.*\bdatum\s+)?(20\d{2})-(\d{2})-(\d{2})\b", re.IGNORECASE | re.MULTILINE)


def typ(titel: str) -> tuple[str | None, str | None]:
    """(typen, avvikelsen) enligt titeln."""
    funna = [t for t, monster in _TYPER if monster.search(titel)]
    if not funna and _GRANSKNING.search(titel):
        funna = ["fordjupad"]
    if len(funna) == 1:
        return funna[0], None
    if funna:
        return None, "Titeln passar in på flera typer av rapport: " + ", ".join(TYPNAMN[t].lower() for t in funna) + "."
    return None, "Titeln visar inte vilken typ av rapport det är."


def organ_i(text: str) -> list[str]:
    """Organen som nämns i texten, i textens ordning. Ett organ i en annan kommun räknas inte."""
    text = " ".join(text.split())
    ut = [m.lastgroup for m in _ORGAN.finditer(text) if not re.match(r"s?\s+kramfors", text[m.end():], re.IGNORECASE)]
    return list(dict.fromkeys(o for o in ut if o))


def _datum(y: str, m: str, d: str) -> date | None:
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


@dataclass
class Rapportuppgifter:
    typ: str | None
    rapportdatum: date | None = None
    organ: list[str] = field(default_factory=list)
    sista_svarsdag: date | None = None
    utford_av: str | None = None
    har_foljebrev: bool = False
    avvikelser: list[str] = field(default_factory=list)


def tolka(titel: str, sidor: list[str]) -> Rapportuppgifter:
    """Uppgifterna ur rapportens titel och text, enligt reglerna i modulens beskrivning."""
    slag, avvikelse = typ(titel)
    u = Rapportuppgifter(typ=slag, avvikelser=[avvikelse] if avvikelse else [])
    if not any(s.strip() for s in sidor):
        u.avvikelser.append("Rapportens text kunde inte läsas.")
        return u
    forsta, omslag = sidor[0], "\n".join(sidor[:2])
    if slag != "revisionsberattelse":
        u.utford_av = next((namn for monster, namn in _BYRAER if monster.search(omslag)), None)
    brev = " ".join(forsta.split())
    u.har_foljebrev = bool(_BREV.search(brev[:300]))
    if d := _DATUMRAD.search(forsta if u.har_foljebrev else omslag):
        u.rapportdatum = _datum(*d.groups())

    if u.har_foljebrev:
        # Mottagarna står före datumet. "För kännedom" är en egen kolumn som bara kan ha KF och KS, och i texten går
        # kolumnerna ihop. Mottagarna används därför bara för att kontrollera de organ som ombeds svara.
        mottagare = organ_i(forsta[: d.start()] if d else "")
        onskar = _ONSKAR.search(brev)
        tillfragade = organ_i(onskar[1]) if onskar else []
        if fel := [o for o in tillfragade if o not in mottagare]:
            u.organ = [o for o in mottagare if o not in ("KF", "KS")]
            u.avvikelser.append(
                f"Följebrevet önskar svar från {_lista(fel)}, men är ställt till {_lista(u.organ) or 'andra'}.")
        else:
            u.organ = tillfragade
        if s := _SENAST.search(brev):
            u.sista_svarsdag = _datum(s[3], str(MANADER[s[2].lower()]), s[1])
    elif slag != "revisionsberattelse":
        u.organ = organ_i(" ".join(m[1] for m in _REKOMMENDERAR.finditer("\n".join(sidor))))
    return u


def _lista(organ: list[str]) -> str:
    namn = [ORGANNAMN[o].lower() for o in organ]
    return " och ".join([", ".join(namn[:-1]), namn[-1]] if len(namn) > 1 else namn)
