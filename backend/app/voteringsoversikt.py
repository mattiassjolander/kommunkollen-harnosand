"""Voteringar: hur partierna röstade, sida vid sida (#295).

Sidan har två delar och ett underlag:

- **Hur partierna röstade:** en rad per votering och en kolumn per parti. Partiets röst räknas på partiets
  närvarande ledamöter: röstade alla likadant är rösten "Ja", "Nej" eller "Avstår", annars "Delat" med fördelningen
  ja–nej–avstår ("Delat 3–1–0"). Frånvarande räknas inte. Är ingen av partiets ledamöter närvarande är rösten "–".
- **Röstade lika:** för varje par av partier andelen voteringar där båda hade en entydig röst och den var
  densamma. Avstår är en egen röst. Voteringar där något av partierna röstade delat eller inte var närvarande
  räknas inte för paret.
- **Underlag:** antalet voteringar i urvalet, voteringar utan röstlista (som inte räknas), röster utan parti och
  partier som röstade delat.

Rösterna läses ur voteringslistorna med redaktionens publicerade rättelser. Partiet är det som gäller vid
sammanträdet, med samma regel som Topplistor: protokollet, eller fastställd partitillhörighet (`Gallande`). En röst
från en partilös ledamot eller utan parti räknas inte för något parti och redovisas i underlaget.

Urvalet är ett kalenderår eller en mandatperiod, som Topplistor, och ett organ eller alla organ. Standard är
kommunfullmäktige och den pågående mandatperioden. Partierna står i bokstavsordning efter förkortning, och kolumnerna är de partier som
har röstat i urvalet.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from itertools import combinations

import psycopg

from . import behandlingar, topplistor
from .arenden import NIVA
from .partitillhorighet import Gallande
from .rattelser import Publicerade
from .sammansattning import PERIODER, periodnamn
from .sources.harnosand import ORGAN, organ_ref
from .statistik import tillgangliga_ar

STANDARDORGAN = "KF"
ALLA = "alla"
ALLA_ORGAN = {"id": ALLA, "namn": "Alla organ"}
NARVARANDE = ("ja", "nej", "avstar")
TEXT = {"ja": "Ja", "nej": "Nej", "avstar": "Avstår"}
PARTILOS = "-"

Ogiltigt = topplistor.Ogiltigt


def urval(conn: psycopg.Connection, ar: str | None, period: int | None, organ: str | None,
          idag: date | None = None) -> dict:
    """Urvalet: ett år eller en mandatperiod (standard den pågående), och ett organ eller "alla" (standard KF)."""
    organ = organ or STANDARDORGAN
    if organ != ALLA and organ not in ORGAN:
        raise Ogiltigt(f"Organet {organ} finns inte")
    if ar in (None, "") and period is None:
        idag = idag or date.today()
        ar = topplistor.MANDATPERIOD
        period = next((p for p, (fran, till) in PERIODER.items() if fran <= idag <= till), None)
    return topplistor.urval(conn, ar, period) | {"organ": organ}


def organ_namn(organ: str) -> dict:
    return dict(ALLA_ORGAN) if organ == ALLA else organ_ref(organ)


def partiets_rost(roster: list[str]) -> dict:
    """Partiets röst ur ledamöternas röster ("ja", "nej", "avstar" eller "franvarande").

    Ger {"rost": "ja" | "nej" | "avstar" | "delat" | None, "ja", "nej", "avstar", "text"}. rost är None när ingen
    av partiets ledamöter var närvarande.
    """
    n = Counter(r for r in roster if r in NARVARANDE)
    antal = {k: n[k] for k in NARVARANDE}
    if not n:
        return {"rost": None, **antal, "text": "–"}
    if len(n) == 1:
        [rost] = n
        return {"rost": rost, **antal, "text": TEXT[rost]}
    return {"rost": "delat", **antal, "text": f"Delat {antal['ja']}–{antal['nej']}–{antal['avstar']}"}


def roster_lika(voteringar: list[dict], partier: list[str]) -> list[dict]:
    """Röstade lika: för varje par av partier antalet jämförbara voteringar och hur många med samma röst.

    En votering är jämförbar för paret när båda partierna hade en entydig röst (ja, nej eller avstår).
    """
    par: dict[tuple[str, str], dict] = {}
    for a, b in combinations(partier, 2):
        jamforbara = lika = 0
        for v in voteringar:
            ra, rb = v["partier"][a]["rost"], v["partier"][b]["rost"]
            if ra in NARVARANDE and rb in NARVARANDE:
                jamforbara += 1
                lika += ra == rb
        par[(a, b)] = par[(b, a)] = {
            "lika": lika, "jamforbara": jamforbara,
            "andel": round(100 * lika / jamforbara) if jamforbara else None,
        }
    return [{"parti": a, "mot": [{"parti": b} | par[(a, b)] if a != b else {"parti": b, "lika": None,
                                                                         "jamforbara": None, "andel": None}
                                 for b in partier]}
            for a in partier]


def berakna(conn: psycopg.Connection, valt: dict) -> dict:
    fran, till = valt["fran"], valt["till"]
    rader = [b for b in behandlingar.las(conn, fran=fran.year, till=till.year,
                                             organ=None if valt["organ"] == ALLA else valt["organ"])
             if b["datum"] is not None and fran <= b["datum"] <= till]
    ids = {b["id"]: b for b in rader}
    voteringar = conn.execute(
        "SELECT id, behandling_id, ordning, ja_forslag, nej_forslag, vinnare FROM votering "
        "WHERE behandling_id = ANY(%s) ORDER BY behandling_id, ordning", (list(ids),)).fetchall()
    per_votering: dict[int, list[dict]] = defaultdict(list)
    for r in conn.execute(
            "SELECT votering_id, namn, parti, rost FROM rost WHERE votering_id = ANY(%s) ORDER BY votering_id, ordning",
            ([v["id"] for v in voteringar],)):
        per_votering[r["votering_id"]].append(dict(r))
    pub = Publicerade(conn, sorted({b["sammantrade_id"] for b in rader}))
    gal = Gallande(conn, [r["namn"] for rs in per_votering.values() for r in rs])

    med_lista, utan_lista = [], []
    utan_parti = partilosa = 0
    for v in voteringar:
        b = ids[v["behandling_id"]]
        nummer = v["ordning"] + 1
        rad = {
            "sammantrade": {"id": b["sammantrade_id"], "datum": b["datum"], "organ": organ_ref(b["organ"])},
            "paragraf": b["paragraf"], "rubrik": b["rubrik"], "votering": nummer,
            "ja_forslag": v["ja_forslag"], "nej_forslag": v["nej_forslag"], "vinnare": v["vinnare"],
        }
        if not per_votering.get(v["id"]):
            utan_lista.append(rad)
            continue
        per_parti: dict[str, list[str]] = defaultdict(list)
        for r in per_votering[v["id"]]:
            r = gal.satt(pub.rost(b["sammantrade_id"], b["paragraf"], nummer, r), b["datum"])
            if not r.get("parti"):
                utan_parti += 1
            elif r["parti"] == PARTILOS:
                partilosa += 1
            else:
                per_parti[r["parti"]].append(r["rost"])
        rad["per_parti"] = per_parti
        med_lista.append(rad)

    # Kolumnerna är partierna som har röstat i urvalet: minst en närvarande ledamot i någon votering.
    partier = sorted({p for rad in med_lista for p, rs in rad["per_parti"].items() if any(r in NARVARANDE for r in rs)})
    for rad in med_lista:
        per_parti = rad.pop("per_parti")
        rad["partier"] = {p: partiets_rost(per_parti.get(p, [])) for p in partier}

    nyast_forst = lambda r: (r["sammantrade"]["datum"], NIVA.get(r["sammantrade"]["organ"]["id"], 0),  # noqa: E731
                             r["paragraf"], r["votering"])
    med_lista.sort(key=nyast_forst, reverse=True)
    utan_lista.sort(key=nyast_forst, reverse=True)
    delat = Counter(p for rad in med_lista for p, x in rad["partier"].items() if x["rost"] == "delat")

    return {
        "urval": {k: valt[k] for k in ("ar", "period", "namn", "fran", "till")} | {"organ": organ_namn(valt["organ"])},
        "val": {"ar": tillgangliga_ar(conn),
                "perioder": [{"valar": p, "namn": periodnamn(p)} for p in sorted(PERIODER, reverse=True)],
                "organ": [ALLA_ORGAN, *(organ_ref(o) for o in ORGAN)]},
        "partier": partier,
        "voteringar": med_lista,
        "roster_lika": roster_lika(med_lista, partier),
        "underlag": {
            "voteringar": len(med_lista) + len(utan_lista),
            "med_roster": len(med_lista),
            "utan_roster": utan_lista,
            "roster_utan_parti": utan_parti,
            "roster_partilosa": partilosa,
            "delat": [{"parti": p, "voteringar": delat[p]} for p in partier if delat[p]],
        },
    }
