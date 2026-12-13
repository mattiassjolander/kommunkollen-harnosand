"""Gällande uppgifter (#328): personers parti, röster och rubriker som de ska visas.

En gällande uppgift är den som visas när publicerade rättelser och fastställda partitillhörigheter är pålagda på
tolkningen. Den som vill ha ett parti, en röst eller en rubrik hämtar den färdig härifrån och behöver inte känna
till ordningen eller hur voteringar numreras:

- `narvaro`: personerna i närvarolistorna, med partiet som gäller och den som en ersättare tjänstgör för,
- `roster`: rösterna i voteringarna, med röst, parti och den som en ersättare röstade för,
- `parti_vid`: en persons parti vid ett sammanträde, också när personen inte står i närvarolistan,
- `satt_rubriker` och `rubrik_matchar`: den rättade rubriken i listor, och sökning på båda rubrikerna.

Ordningen för partiet är den i ADR-0006:

1. en publicerad rättelse av just den förekomsten,
2. en publicerad period (partitillhorighet.py),
3. protokollets uppgift,
4. ett härlett parti, bara i närvaron och bara när anroparen ber om det.

En rättelse gäller bara den förekomst den skrevs för. En partirättelse i närvaron ändrar alltså inte partiet i
voteringslistan, och den som en ersättare tjänstgör eller röstar för har ingen egen rättelse.

Ett härlett parti (ADR-0004) är för den som närvarolistan inte anger parti för:

- Samma protokoll: voteringslistan ("Namn (S)"), eller en tjänstgöring där personen är den som ersätts ("för Namn
  (S)"). Bara om protokollet ger ett enda parti.
- Annars närvarolistan i det protokoll som ligger närmast i tid där personen har ett parti.

Det bygger på det gällande partiet i källan, och visas med markering och källa.

Varje uppgift har med sig varför den skiljer sig från tolkningen: `rattelser` (per fält), `partitillhorighet`
(perioden, när den ändrade partiet) och `parti_harlett` (källan). Nycklarna finns bara när de behövs.

Moduler som i stället ska läsa tolkningen direkt står med skäl i tests/test_gallande_uppgifter.py.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import date

import psycopg

from .partitillhorighet import Gallande
from .rattelser import Publicerade
from .sources.harnosand import organ_ref

# Närvaron

_NARVARO = """
    SELECT n.sammantrade_id, s.organ, s.datum, s.starttid, s.tolkning, n.ordning,
           coalesce(l.huvud_id, l.id) AS person, n.namn, n.parti, n.roll, n.kategori,
           n.tjanstgor_for, n.tjanstgor_for_parti, n.paragrafer, n.jav, n.tom_plats
    FROM {tabell} n
    JOIN sammantrade s ON s.id = n.sammantrade_id
    LEFT JOIN ledamot l ON l.namn = n.namn
    WHERE {villkor}
    ORDER BY s.datum NULLS FIRST, s.starttid NULLS FIRST, s.id, n.ordning
"""


def narvaro(
    conn: psycopg.Connection,
    *,
    sammantrade: int | None = None,
    dokument: int | None = None,
    person: int | None = None,
    organ: str | None = None,
    fran: date | None = None,
    till: date | None = None,
    ovriga: bool = False,
    harled: bool = False,
) -> list[dict]:
    """Förekomsterna i närvarolistorna med partiet som gäller, äldsta sammanträdet först och i listans ordning.

    dokument ger närvaron i ett av sammanträdets paragrafprotokoll (#229) i stället för sammanträdets egen. person är
    personens id (huvudnamnets). ovriga tar med övriga närvarande, som inte finns i registret. Med harled får den
    som saknar parti ett härlett.

    Varje rad har `sammantrade_id`, `organ`, `datum`, `starttid`, `tolkning`, `person`, `namn`, `parti`, `roll`,
    `kategori`, `paragrafer`, `jav`, `tom_plats` och `tjanstgor_for` ({namn, parti} eller None).
    """
    villkor = []
    if sammantrade is not None:
        villkor.append("n.sammantrade_id = %(sammantrade)s")
    if dokument is not None:
        villkor.append("n.dokument_id = %(dokument)s")
    if person is not None:
        villkor.append("coalesce(l.huvud_id, l.id) = %(person)s")
    if organ is not None:
        villkor.append("s.organ = %(organ)s")
    if fran is not None:
        villkor.append("s.datum >= %(fran)s")
    if till is not None:
        villkor.append("s.datum <= %(till)s")
    if not ovriga:
        villkor.append("n.kategori <> 'ovrig' AND l.id IS NOT NULL")
    rader = _las_narvaro(
        conn, " AND ".join(villkor) or "true",
        {"sammantrade": sammantrade, "dokument": dokument, "person": person, "organ": organ, "fran": fran,
         "till": till},
        tabell="narvaro" if dokument is None else "dokumentnarvaro")
    if harled:
        _satt_harlett(conn, rader)
    return rader


def _las_narvaro(conn: psycopg.Connection, villkor: str, parametrar: dict, tabell: str = "narvaro") -> list[dict]:
    rader = conn.execute(_NARVARO.format(tabell=tabell, villkor=villkor), parametrar).fetchall()
    pub = Publicerade(conn, list({r["sammantrade_id"] for r in rader}))
    perioder = Gallande(conn, {n for r in rader for n in (r["namn"], r["tjanstgor_for"])})
    for r in rader:
        pub.person(r["sammantrade_id"], r)
        if r["kategori"] != "ovrig":
            perioder.satt(r, r["datum"])
        for_parti = r.pop("tjanstgor_for_parti")
        r["tjanstgor_for"] = perioder.satt({"namn": r["tjanstgor_for"], "parti": for_parti},
                                           r["datum"]) if r["tjanstgor_for"] else None
    return rader


# Rösterna

_ROSTER = """
    SELECT b.sammantrade_id, s.organ, s.datum, v.behandling_id, b.paragraf, r.votering_id, v.ordning + 1 AS votering,
           r.namn, r.parti, r.rost, r.ersatt, r.ersatt_parti
    FROM rost r
    JOIN votering v ON v.id = r.votering_id
    JOIN behandling b ON b.id = v.behandling_id
    JOIN sammantrade s ON s.id = b.sammantrade_id
    WHERE {villkor}
    ORDER BY s.datum DESC, s.id DESC, b.ordning, v.ordning, r.ordning
"""


def roster(conn: psycopg.Connection, *, behandlingar: Iterable[int] | None = None,
           namn: Iterable[str] | None = None) -> list[dict]:
    """Rösterna i behandlingarna (id), eller för ett eller flera namn, med rösten och partiet som gäller. Senaste
    sammanträdet först, annars i protokollets ordning.

    Varje rad har `sammantrade_id`, `organ`, `datum`, `behandling_id`, `paragraf`, `votering_id`, `votering`
    (voteringens nummer i behandlingen, från 1), `namn` (None för en tom stol), `parti`, `rost` och `ersatt`
    ({namn, parti} eller None). Ett parti som saknas härleds inte.
    """
    villkor = []
    if behandlingar is not None:
        villkor.append("v.behandling_id = ANY(%(behandlingar)s)")
        behandlingar = list(behandlingar)
    if namn is not None:
        villkor.append("r.namn = ANY(%(namn)s)")
        namn = list(namn)
    return _las_roster(conn, " AND ".join(villkor) or "true", {"behandlingar": behandlingar, "namn": namn})


def _las_roster(conn: psycopg.Connection, villkor: str, parametrar: dict) -> list[dict]:
    rader = conn.execute(_ROSTER.format(villkor=villkor), parametrar).fetchall()
    pub = Publicerade(conn, list({r["sammantrade_id"] for r in rader}))
    perioder = Gallande(conn, {n for r in rader for n in (r["namn"], r["ersatt"])})
    for r in rader:
        perioder.satt(pub.rost(r["sammantrade_id"], r["paragraf"], r["votering"], r), r["datum"])
        for_parti = r.pop("ersatt_parti")
        r["ersatt"] = perioder.satt({"namn": r["ersatt"], "parti": for_parti}, r["datum"]) if r["ersatt"] else None
    return rader


# Härlett parti

def _satt_harlett(conn: psycopg.Connection, rader: list[dict]) -> None:
    """Härlett parti på personerna som saknar ett, med källan i `parti_harlett`. En rättelse som säger att
    protokollet inte anger något parti står kvar."""
    saknar = [r for r in rader if r["parti"] is None and r["kategori"] != "ovrig"
              and "parti" not in (r.get("rattelser") or {})]
    harlett = _harled(conn, {(r["sammantrade_id"], r["namn"]): r["datum"] for r in saknar})
    for r in saknar:
        if h := harlett.get((r["sammantrade_id"], r["namn"])):
            r["parti"], r["parti_harlett"] = h["parti"], h["kalla"]


def _harled(conn: psycopg.Connection, saknar: dict[tuple[int, str], date | None]) -> dict[tuple[int, str], dict]:
    """(sammanträde, namn) → {"parti", "kalla": {"grund": "samma_protokoll" | "annat_protokoll", "sammantrade"}}.
    saknar ger sammanträdets datum för dem som ska härledas."""
    if not saknar:
        return {}
    param = {"s": list({s for s, _ in saknar}), "n": list({n for _, n in saknar})}
    partier: dict[tuple[int, str], set[str]] = defaultdict(set)
    for r in _las_roster(conn, "b.sammantrade_id = ANY(%(s)s) AND (r.namn = ANY(%(n)s) OR r.ersatt = ANY(%(n)s))",
                         param):
        for p in (r, r["ersatt"]):
            if p and p["parti"]:
                partier[r["sammantrade_id"], p["namn"]].add(p["parti"])
    for r in _las_narvaro(conn, "n.sammantrade_id = ANY(%(s)s) AND n.tjanstgor_for = ANY(%(n)s)", param):
        if (p := r["tjanstgor_for"])["parti"]:
            partier[r["sammantrade_id"], p["namn"]].add(p["parti"])
    ut = {k: {"parti": next(iter(partier[k])), "kalla": {"grund": "samma_protokoll", "sammantrade": None}}
          for k in saknar if len(partier.get(k, ())) == 1}

    if rest := [k for k in saknar if k not in ut]:
        kallor: dict[str, list[dict]] = defaultdict(list)
        for r in _las_narvaro(conn, "n.namn = ANY(%(n)s)", {"n": list({n for _, n in rest})}):
            if r["parti"]:
                kallor[r["namn"]].append(r)
        for sammantrade, namn in rest:
            andra = [r for r in kallor[namn] if r["sammantrade_id"] != sammantrade]
            if andra:
                r = min(andra, key=lambda r: _avstand(r, saknar[sammantrade, namn]))
                ut[sammantrade, namn] = {"parti": r["parti"], "kalla": {"grund": "annat_protokoll", "sammantrade": {
                    "id": r["sammantrade_id"], "datum": r["datum"], "organ": organ_ref(r["organ"])}}}
    return ut


def _avstand(r: dict, datum: date | None) -> tuple:
    """Närmast i tid först, sedan det senare av två lika nära. Ett sammanträde utan datum kommer sist."""
    if r["datum"] is None:
        return (1, 0, 0, -r["sammantrade_id"])
    dagar = abs((r["datum"] - datum).days) if datum else 0
    return (0, dagar, -r["datum"].toordinal(), -r["sammantrade_id"])


def parti_vid(conn: psycopg.Connection, sammantrade_id: int, person: int) -> dict:
    """Personens parti vid sammanträdet, under något av sina namn och också när personen inte står i närvarolistan:
    {"parti", "kalla": {"grund": "narvaro" | "partitillhorighet" | "samma_protokoll" | "annat_protokoll",
    "sammantrade"}}. Båda är None om inget hittas."""
    namn = [r["namn"] for r in conn.execute(
        "SELECT namn FROM ledamot WHERE coalesce(huvud_id, id) = %s ORDER BY id", (person,))]
    s = conn.execute("SELECT datum FROM sammantrade WHERE id = %s", (sammantrade_id,)).fetchone()
    datum = s["datum"] if s else None
    rader = _las_narvaro(conn, "n.sammantrade_id = %(s)s AND n.namn = ANY(%(n)s)", {"s": sammantrade_id, "n": namn})
    if rattad := next((r for r in rader if "parti" in (r.get("rattelser") or {})), None):
        return {"parti": rattad["parti"], "kalla": {"grund": "narvaro", "sammantrade": None}}
    if namn and (period := Gallande(conn, namn).period(namn[0], datum)):
        return {"parti": period["parti"], "kalla": {"grund": "partitillhorighet", "sammantrade": None}}
    if angiven := next((r for r in rader if r["parti"]), None):
        return {"parti": angiven["parti"], "kalla": {"grund": "narvaro", "sammantrade": None}}
    harlett = _harled(conn, {(sammantrade_id, n): datum for n in namn})
    # Samma protokoll går före ett annat protokoll.
    for grund in ("samma_protokoll", "annat_protokoll"):
        for n in namn:
            if (h := harlett.get((sammantrade_id, n))) and h["kalla"]["grund"] == grund:
                return h
    return {"parti": None, "kalla": None}


# Rubrikerna

def satt_rubriker(conn: psycopg.Connection, rader: list[dict], prefix: str = "") -> list[dict]:
    """Lägger den rättade rubriken på rader med `sammantrade_id`, `paragraf` och `rubrik`, med `prefix` före namnen.
    En rad utan rubrik (paragrafen saknas eller finns inte) lämnas. Ger tillbaka raderna."""
    s, p, rubrik = (f"{prefix}{k}" for k in ("sammantrade_id", "paragraf", "rubrik"))
    pub = Publicerade(conn, list({r[s] for r in rader if r[rubrik] is not None}))
    for r in rader:
        if r[rubrik] is not None and (rattad := pub.rubrik(r[s], r[p])) is not None:
            r[rubrik] = rattad
    return rader


def rubrik_matchar(operator: str, parameter: str) -> str:
    """SQL-villkor: behandlingen `b` har en rubrik, rättad eller tolkad, som matchar parametern, till exempel
    `rubrik_matchar("ILIKE", "monster")`."""
    return (f"(b.rubrik {operator} %({parameter})s OR EXISTS (SELECT 1 FROM rattelse rr "
            "WHERE rr.sammantrade_id = b.sammantrade_id AND rr.objekt = 'behandling' AND rr.paragraf = b.paragraf "
            f"AND rr.falt = 'rubrik' AND rr.status = 'publicerad' AND rr.nytt #>> '{{}}' {operator} %({parameter})s))")
