"""Statistik över protokollen (#44): behandlingar per organ, år och behandlingstyp.

Siffrorna räknas ur de tolkade protokollen, med publicerade rättelser pålagda. Underlaget redovisas
alltid bredvid: hur många sammanträden som räknats, vilka protokoll som inte gick att tolka (deras
behandlingar saknas i siffrorna) och vilka som bara finns som paragrafprotokoll (ofullständiga).

Överförmyndarnämnden är gemensam med Kramfors kommun och räknas inte in när alla organ räknas (#355). Svaret anger
det i `utanfor`. Nämnden går att välja för sig.
"""

from __future__ import annotations

import psycopg

from .behandlingstyper import TYPER
from .behandlingar import las as behandlingar_las
from .sources.harnosand import ORGAN, organ_ref, utanfor_summor

OKAND = "okand"


def _organordning(organ_id: str) -> int:
    return list(ORGAN).index(organ_id) if organ_id in ORGAN else len(ORGAN)


def tillgangliga_ar(conn: psycopg.Connection, organ: str | None = None) -> list[int]:
    """Åren med protokoll. Ett organ utanför summorna räknas bara när det är valt."""
    rad = conn.execute(
        "SELECT extract(year FROM min(datum))::int AS fran, extract(year FROM max(datum))::int AS till FROM sammantrade "
        "WHERE dokument_id IS NOT NULL AND organ <> ALL(%s)", (utanfor_summor(organ),)
    ).fetchone()
    return list(range(rad["fran"], rad["till"] + 1)) if rad and rad["fran"] else []


def behandlingar(conn: psycopg.Connection, fran: int, till: int, organ: str | None = None) -> dict:
    """Antal behandlingar per år, organ och typ för åren fran–till (båda inräknade)."""
    param = {"fran": fran, "till": till, "organ": organ, "utom": utanfor_summor(organ)}
    sammantraden = conn.execute(
        """
        SELECT s.id, s.organ, s.datum, s.tolkning, s.olasta_paragrafer, d.typ AS dokument_typ, extract(year FROM s.datum)::int AS ar
        FROM sammantrade s JOIN dokument d ON d.id = s.dokument_id
        WHERE s.datum >= make_date(%(fran)s, 1, 1) AND s.datum < make_date(%(till)s + 1, 1, 1)
          AND (%(organ)s::text IS NULL OR s.organ = %(organ)s) AND s.organ <> ALL(%(utom)s)
        ORDER BY s.datum, s.id
        """,
        param,
    ).fetchall()
    rader = behandlingar_las(conn, fran=fran, till=till, organ=organ, utom=param["utom"])

    sammantrade = {s["id"]: s for s in sammantraden}
    tomt = lambda: {t: 0 for t in [*TYPER, OKAND]}  # noqa: E731
    per: dict[tuple[int, str], dict] = {}
    for s in sammantraden:
        r = per.setdefault((s["ar"], s["organ"]), {"sammantraden": 0, "behandlingar": 0, "antal": tomt()})
        r["sammantraden"] += 1
    for s, _, typ in _med_typ(sammantrade, rader):
        r = per[(s["ar"], s["organ"])]
        r["behandlingar"] += 1
        r["antal"][typ or OKAND] += 1

    summa = {"sammantraden": 0, "behandlingar": 0, "antal": tomt()}
    for r in per.values():
        summa["sammantraden"] += r["sammantraden"]
        summa["behandlingar"] += r["behandlingar"]
        for t, n in r["antal"].items():
            summa["antal"][t] += n

    def kort(s: dict) -> dict:
        return {"id": s["id"], "datum": s["datum"], "organ": organ_ref(s["organ"])}

    utan_datum = conn.execute(
        "SELECT count(*) AS n FROM sammantrade WHERE datum IS NULL AND dokument_id IS NOT NULL "
        "AND (%(organ)s::text IS NULL OR organ = %(organ)s) AND organ <> ALL(%(utom)s)",
        param,
    ).fetchone()["n"]
    return {
        "fran": fran,
        "till": till,
        "organ": organ_ref(organ) if organ else None,
        "utanfor": [organ_ref(o) for o in param["utom"]],
        "typer": [{"id": t, "namn": n} for t, n in TYPER.items()] + [{"id": OKAND, "namn": "Kunde inte klassas"}],
        "rader": [
            {"ar": ar, "organ": organ_ref(o)} | r
            for (ar, o), r in sorted(per.items(), key=lambda x: (x[0][0], _organordning(x[0][1])))
        ],
        "summa": summa,
        "underlag": {
            # Protokoll som inte gick att tolka: deras behandlingar saknas i siffrorna.
            "ej_tolkade": [kort(s) for s in sammantraden if s["tolkning"] == "ej_tolkad"],
            # Sammanträden som bara finns som paragrafprotokoll: bara en del av behandlingarna.
            "paragrafprotokoll": [kort(s) for s in sammantraden if s["dokument_typ"] == "paragrafprotokoll"],
            # Paragrafer i protokollens ärendelistor som inte kunde läsas (#358): de räknas inte i siffrorna.
            "olasta_paragrafer": antal_olasta(sammantraden, rader),
            # Protokoll utan datum kan inte placeras på ett år och räknas inte.
            "utan_datum": utan_datum,
        },
        "tillgangliga_ar": tillgangliga_ar(conn, organ),
    }


def antal_olasta(sammantraden: list[dict], behandlingar: list[dict]) -> int:
    """Antalet paragrafer som inte kunde läsas (#358) och inte heller finns i ett paragrafprotokoll."""
    funna = {(b["sammantrade_id"], b["paragraf"]) for b in behandlingar}
    return sum((s["id"], p["paragraf"]) not in funna for s in sammantraden for p in s["olasta_paragrafer"])


def _med_typ(sammantrade: dict[int, dict], rader: list[dict]):
    """(sammanträde, behandling, typ) för varje behandling på de protokollförda sammanträdena."""
    for b in rader:
        if (s := sammantrade.get(b["sammantrade_id"])) is not None:
            yield s, b, b["typ"]


def behandlingar_av_typ(conn: psycopg.Connection, fran: int, till: int, organ: str | None, typ: str) -> list[dict]:
    """Behandlingarna bakom en siffra i statistiken: en typ (eller "okand") för åren fran–till."""
    param = {"fran": fran, "till": till, "organ": organ, "utom": utanfor_summor(organ)}
    sammantrade = {s["id"]: s for s in conn.execute(
        """
        SELECT s.id, s.organ, s.datum FROM sammantrade s
        WHERE s.dokument_id IS NOT NULL AND s.datum >= make_date(%(fran)s, 1, 1) AND s.datum < make_date(%(till)s + 1, 1, 1)
          AND (%(organ)s::text IS NULL OR s.organ = %(organ)s) AND s.organ <> ALL(%(utom)s)
        """, param).fetchall()}
    rader = behandlingar_las(conn, fran=fran, till=till, organ=organ, utom=param["utom"])
    ut = [{"sammantrade": {"id": s["id"], "datum": s["datum"], "organ": organ_ref(s["organ"])},
           "paragraf": b["paragraf"], "rubrik": b["rubrik"], "diarienummer": b["diarienummer"]}
          for s, b, t in _med_typ(sammantrade, rader) if (t or OKAND) == typ]
    ut.sort(key=lambda x: (x["sammantrade"]["datum"], _organordning(x["sammantrade"]["organ"]["id"]), x["paragraf"]),
            reverse=True)
    return ut
