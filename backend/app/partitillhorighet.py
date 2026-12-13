"""Fastställd partitillhörighet per period (#100, ADR-0006).

Enligt ADR-0004 tas en ledamots parti ur protokollet vid varje sammanträde. Protokollen saknar ofta parti
eller har lästs fel, och partibyten är sällsynta. Redaktionen kan därför fastställa en persons parti under en
period: parti (eller partilös, '-'), från och med ett datum och till och med ett datum eller tills vidare,
med motivering. Perioden går från utkast via granskad till publicerad, och en utgivare som inte skrev den
godkänner den (ADR-0002). Den ändras genom en ny version och kan återkallas, som en rättelse (#74). Ett utkast eller en granskad period
som inte ska publiceras, till exempel en dubblett, kasseras av en utgivare med motivering (#202).

En publicerad period gäller alla förekomster av personen, under alla ihopslagna namn, vid sammanträden inom
perioden: närvaro och "tjänstgör för", röster och ersatta i voteringslistan, yrkanden, reservationer och
motionärer. Den läggs på när uppgiften läses. Tolkningen ändras inte. Ordningen för vad som gäller:

1. en publicerad rättelse av en enskild förekomst,
2. en publicerad fastställd partitillhörighet,
3. det som protokollet anger,
4. ett härlett parti.

Ordningen läggs på i gallande_uppgifter.py, som ger partiet färdigt för närvaron och rösterna (#328).

En förekomst där perioden ändrade partiet (protokollet angav inget eller ett annat parti) får markeringen
"Parti fastställt av redaktionen" med vad protokollet sa. Ett sammanträde utan datum omfattas inte.
Perioder för samma person får inte överlappa, inte heller en ny period och ett väntande förslag (#202).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import date

import psycopg

from .publicering import EjTillatet, Flode, Konflikt, Ogiltig, Texter

_PARTI = re.compile(r"[A-ZÅÄÖ]{1,4}|-")
STATUSAR = ("utkast", "granskad", "publicerad", "ersatt", "aterkallad")

__all__ = ["EjTillatet", "Konflikt", "Ogiltig", "Gallande", "skapa", "andra", "ta_bort", "granska", "publicera",
           "ny_version", "aterkalla", "kassera", "las", "lista", "for_lasaren", "skapa_batch",
           "granska_batch", "publicera_batch"]


def _datum(v, namn: str, tomt: bool = False) -> date | None:
    if v in (None, "") and tomt:
        return None
    try:
        return v if isinstance(v, date) else date.fromisoformat(str(v))
    except ValueError as e:
        raise Ogiltig(f"Ange {namn} som ett datum, t.ex. 2026-01-01") from e


def _varden(data: dict, gammal: dict | None = None) -> dict:
    g = gammal or {}
    parti = data.get("parti", g.get("parti"))
    if not isinstance(parti, str) or not _PARTI.fullmatch(parti.strip()):
        raise Ogiltig("Partiet anges med förkortning, t.ex. S, eller - för partilös")
    fran = _datum(data.get("fran", g.get("fran")), "från och med")
    till = _datum(data.get("till", g.get("till")), "till och med", tomt=True)
    if till is not None and till < fran:
        raise Ogiltig("Perioden slutar före den börjar")
    motivering = (data.get("motivering") or "").strip()
    if not motivering:
        raise Ogiltig("Ange varför partitillhörigheten fastställs, till exempel vilka protokoll som visar den")
    return {"parti": parti.strip(), "fran": fran, "till": till, "motivering": motivering}


def _person(conn: psycopg.Connection, ledamot_id) -> int:
    if not isinstance(ledamot_id, int):
        raise Ogiltig("ledamot_id saknas")
    rad = conn.execute("SELECT coalesce(huvud_id, id) AS person FROM ledamot WHERE id = %s", (ledamot_id,)).fetchone()
    if rad is None:
        raise LookupError(f"Ledamoten {ledamot_id} finns inte")
    return rad["person"]


_VANTANDE = {"utkast": "ett utkast", "granskad": "ett granskat förslag"}


def _overlappar(conn: psycopg.Connection, person: int, fran: date, till: date | None,
                utom: Iterable[int] = (), vantande: bool = True) -> None:
    """Avvisar en period som överlappar en publicerad period för samma person, och med vantande också ett utkast
    eller en granskad period (#202), så att samma period inte registreras två gånger medan den första väntar.
    Perioderna i utom räknas inte: perioden själv och den period som en ny version ersätter."""
    rad = conn.execute(
        """
        SELECT t.parti, t.fran, t.till, t.status FROM partitillhorighet t JOIN ledamot l ON l.id = t.ledamot_id
        WHERE t.status = ANY(%(s)s) AND coalesce(l.huvud_id, l.id) = %(p)s AND NOT (t.id = ANY(%(utom)s))
          AND t.fran <= coalesce(%(till)s::date, 'infinity'::date) AND coalesce(t.till, 'infinity'::date) >= %(fran)s
        ORDER BY t.status = 'publicerad' DESC, t.status = 'granskad' DESC, t.id
        LIMIT 1
        """,
        {"p": person, "fran": fran, "till": till, "utom": [i for i in utom if i is not None],
         "s": ["publicerad", "granskad", "utkast"] if vantande else ["publicerad"]},
    ).fetchone()
    if rad:
        slut = rad["till"].isoformat() if rad["till"] else "tills vidare"
        beskrivning = f"{rad['parti']}, {rad['fran'].isoformat()}–{slut}"
        if rad["status"] == "publicerad":
            raise Konflikt(f"Perioden överlappar en publicerad period ({beskrivning})")
        raise Konflikt(f"Det finns redan {_VANTANDE[rad['status']]}: {beskrivning}")


def skapa(conn: psycopg.Connection, data: dict, redaktor: str) -> dict:
    person = _person(conn, data.get("ledamot_id"))
    v = _varden(data)
    _overlappar(conn, person, v["fran"], v["till"])
    pid = conn.execute(
        """
        INSERT INTO partitillhorighet (ledamot_id, parti, fran, till, motivering, status, redaktor)
        VALUES (%(l)s, %(parti)s, %(fran)s, %(till)s, %(motivering)s, 'utkast', %(red)s) RETURNING id
        """,
        v | {"l": person, "red": redaktor},
    ).fetchone()["id"]
    return las(conn, pid)


def _hamta(conn: psycopg.Connection, period_id: int) -> dict:
    rad = conn.execute(
        "SELECT t.*, coalesce(l.huvud_id, l.id) AS person FROM partitillhorighet t JOIN ledamot l ON l.id = t.ledamot_id "
        "WHERE t.id = %s FOR UPDATE OF t", (period_id,)).fetchone()
    if rad is None:
        raise LookupError(f"Partitillhörigheten {period_id} finns inte")
    return rad


def andra(conn: psycopg.Connection, period_id: int, data: dict, redaktor: str) -> dict:
    """Redaktören ändrar sitt utkast."""
    t = _hamta(conn, period_id)
    if t["redaktor"] != redaktor:
        raise EjTillatet("Bara redaktören som skrev perioden kan ändra den")
    if t["status"] != "utkast":
        raise Konflikt("Bara ett utkast kan ändras. Skapa en ny version i stället")
    v = _varden({"motivering": t["motivering"]} | data, t)
    _overlappar(conn, t["person"], v["fran"], v["till"], [period_id, t["ersatter_id"]])
    conn.execute("UPDATE partitillhorighet SET parti = %(parti)s, fran = %(fran)s, till = %(till)s, "
                 "motivering = %(motivering)s WHERE id = %(id)s", v | {"id": period_id})
    return las(conn, period_id)


def ta_bort(conn: psycopg.Connection, period_id: int, redaktor: str) -> None:
    t = _hamta(conn, period_id)
    if t["redaktor"] != redaktor:
        raise EjTillatet("Bara redaktören som skrev perioden kan ta bort den")
    if t["status"] != "utkast":
        raise Konflikt("Bara ett utkast kan tas bort")
    conn.execute("DELETE FROM partitillhorighet WHERE id = %s", (period_id,))


def ny_version(conn: psycopg.Connection, period_id: int, data: dict, redaktor: str) -> dict:
    """En ny version av en granskad eller publicerad period, som utkast. Den ersätter den gamla när den publiceras."""
    t = _hamta(conn, period_id)
    if t["status"] == "utkast":
        raise Konflikt("Ett utkast ändras direkt, utan ny version")
    if t["status"] not in ("granskad", "publicerad"):
        raise Konflikt(f"Perioden är {t['status']} och kan inte få en ny version")
    if conn.execute("SELECT 1 FROM partitillhorighet WHERE ersatter_id = %s AND status IN ('utkast', 'granskad')",
                    (period_id,)).fetchone():
        raise Konflikt("Det finns redan en ny version som väntar på granskning")
    v = _varden(data, t)
    _overlappar(conn, t["person"], v["fran"], v["till"], [period_id])
    pid = conn.execute(
        """
        INSERT INTO partitillhorighet (ledamot_id, parti, fran, till, motivering, status, redaktor, ersatter_id)
        VALUES (%(l)s, %(parti)s, %(fran)s, %(till)s, %(motivering)s, 'utkast', %(red)s, %(ersatter)s) RETURNING id
        """,
        v | {"l": t["person"], "red": redaktor, "ersatter": period_id},
    ).fetchone()["id"]
    return las(conn, pid)


def skapa_batch(conn: psycopg.Connection, data: dict, redaktor: str) -> list[dict]:
    """Förslag som redaktören bekräftar tillsammans (#100, del 2): {motivering, perioder: [{ledamot_id, parti, fran,
    till, motivering?}]}. Alla blir utkast i samma batch, med den gemensamma motiveringen om raden inte har en egen.
    Allt eller inget: en ogiltig rad, eller perioder som överlappar varandra eller en annan period, avvisar
    hela batchen och anger raden."""
    rader = data.get("perioder")
    if not isinstance(rader, list) or not rader:
        raise Ogiltig("Välj minst ett förslag")
    gemensam = (data.get("motivering") or "").strip()
    batch = conn.execute("SELECT nextval('partitillhorighet_batch_seq') AS b").fetchone()["b"]
    nya: list[tuple[int, dict]] = []
    for i, rad in enumerate(rader, 1):
        if not isinstance(rad, dict):
            raise Ogiltig(f"Rad {i}: ogiltig")
        try:
            person = _person(conn, rad.get("ledamot_id"))
            v = _varden(rad | {"motivering": (rad.get("motivering") or "").strip() or gemensam})
            _overlappar(conn, person, v["fran"], v["till"])
        except (Ogiltig, Konflikt, LookupError) as e:
            raise type(e)(f"Rad {i}: {e}") from e
        for annan, w in nya:
            if annan == person and v["fran"] <= (w["till"] or date.max) and w["fran"] <= (v["till"] or date.max):
                raise Konflikt(f"Rad {i}: perioden överlappar en annan rad för samma person")
        nya.append((person, v))
    ider = [conn.execute(
        """
        INSERT INTO partitillhorighet (ledamot_id, parti, fran, till, motivering, status, redaktor, batch)
        VALUES (%(l)s, %(parti)s, %(fran)s, %(till)s, %(motivering)s, 'utkast', %(red)s, %(batch)s) RETURNING id
        """,
        v | {"l": person, "red": redaktor, "batch": batch},
    ).fetchone()["id"] for person, v in nya]
    return [las(conn, i) for i in ider]


def _ledig(conn: psycopg.Connection, t: dict, till: str) -> None:
    """Andra perioder kan ha publicerats sedan utkastet skrevs. Väntande perioder hindrar inte publiceringen."""
    if till == "publicerad":
        _overlappar(conn, _person(conn, t["ledamot_id"]), t["fran"], t["till"], [t["id"], t["ersatter_id"]],
                    vantande=False)


# Granska, publicera, återkalla och kassera (#330). Personens alla perioder låses, under alla ihopslagna namn, så att
# två perioder som överlappar varandra inte kan publiceras samtidigt. Vid en återkallelse gäller protokollet och
# härledningen igen.
FLODE = Flode(
    "partitillhorighet", redaktor="redaktor",
    innehall=("ledamot_id", "parti", "fran", "till", "motivering", "ersatter_id"), ovrigt=("batch",),
    lasgrupp="(SELECT coalesce(huvud_id, id) FROM ledamot WHERE id = {t}.ledamot_id) = "
             "(SELECT coalesce(huvud_id, id) FROM ledamot WHERE id = {mal}.ledamot_id)",
    villkor=_ledig, las=lambda conn, i: las(conn, i),
    texter=Texter("perioden", "en publicerad period", "en granskad period", "Ingen godkänner sin egen registrering",
                  namn="Partitillhörigheten"),
)
granska, publicera, aterkalla, kassera = FLODE.granska, FLODE.publicera, FLODE.aterkalla, FLODE.kassera


def _batch(conn: psycopg.Connection, till: str, batch: int, data: dict, utgivare: str) -> list[dict]:
    def namn(t: dict) -> str:
        return las(conn, t["id"])["ledamot"]["namn"]

    return FLODE.grupp(conn, till, "batch", batch, data, utgivare, gruppen="Batchen", uppgifterna="perioder", namn=namn)


def granska_batch(conn: psycopg.Connection, batch: int, data: dict, utgivare: str) -> list[dict]:
    """Granskar batchens alla utkast: {versioner: {period: versionsmarkor}}. Perioder som redan granskats eller
    publicerats rad för rad lämnas. Har någon ändrats sedan utgivaren öppnade batchen granskas ingen."""
    return _batch(conn, "granskad", batch, data, utgivare)


def publicera_batch(conn: psycopg.Connection, batch: int, data: dict, utgivare: str) -> list[dict]:
    """Publicerar batchens alla granskade perioder. Allt eller inget: överlappar en period en publicerad period, eller
    har någon ändrats sedan utgivaren öppnade batchen, publiceras ingen."""
    return _batch(conn, "publicerad", batch, data, utgivare)


_LISTA = f"""
    SELECT t.*, {FLODE.markor("t")} AS versionsmarkor, p.id AS person, p.namn AS person_namn
    FROM partitillhorighet t JOIN ledamot l ON l.id = t.ledamot_id
    JOIN ledamot p ON p.id = coalesce(l.huvud_id, l.id)
"""


def _ut(t: dict) -> dict:
    return {
        "id": t["id"], "ledamot": {"id": t["person"], "namn": t["person_namn"]},
        "parti": t["parti"], "fran": t["fran"], "till": t["till"], "motivering": t["motivering"],
        "status": t["status"], "ersatter_id": t["ersatter_id"], "batch": t["batch"],
        "redaktor": t["redaktor"], "skapad": t["skapad"], "granskad_av": t["granskad_av"], "granskad": t["granskad"],
        "publicerad_av": t["publicerad_av"], "publicerad": t["publicerad"],
        "aterkallad_av": t["aterkallad_av"], "aterkallad": t["aterkallad"], "aterkallelse": t["aterkallelse"],
        "versionsmarkor": t["versionsmarkor"],
    }


def las(conn: psycopg.Connection, period_id: int) -> dict:
    rad = conn.execute(f"{_LISTA} WHERE t.id = %s", (period_id,)).fetchone()
    if rad is None:
        raise LookupError(f"Partitillhörigheten {period_id} finns inte")
    return _ut(rad)


def lista(conn: psycopg.Connection, status: str | None = None, ledamot_id: int | None = None) -> list[dict]:
    """Perioderna för redaktionen, med vem som skrev, granskade och publicerade dem."""
    person = _person(conn, ledamot_id) if ledamot_id is not None else None
    rader = conn.execute(
        f"""{_LISTA}
        WHERE (%(s)s::text IS NULL OR t.status = %(s)s) AND (%(p)s::bigint IS NULL OR p.id = %(p)s)
        ORDER BY p.namn, t.fran, t.id
        """,
        {"s": status, "p": person},
    ).fetchall()
    return [_ut(r) for r in rader]


def for_lasaren(conn: psycopg.Connection, ledamot_id: int) -> list[dict]:
    """Personens publicerade perioder som läsaren ser dem. Vem i redaktionen som skrev, granskade och publicerade
    dem sparas med e-postadress och lämnas bara till redaktionen (`lista`)."""
    return [{k: t[k] for k in ("id", "parti", "fran", "till", "motivering", "publicerad")}
            for t in lista(conn, "publicerad", ledamot_id)]


# Pålägg vid läsning

class Gallande:
    """De publicerade perioderna för personerna bakom en uppsättning namn i protokollen."""

    def __init__(self, conn: psycopg.Connection, namn: Iterable[str]) -> None:
        namn = sorted({n for n in namn if n})
        self._person: dict[str, int] = {}
        self._perioder: dict[int, list[dict]] = defaultdict(list)
        if not namn:
            return
        for r in conn.execute(
            "SELECT namn, coalesce(huvud_id, id) AS person FROM ledamot WHERE namn = ANY(%s)", (namn,)
        ):
            self._person[r["namn"]] = r["person"]
        if not self._person:
            return
        for t in conn.execute(
            f"{_LISTA} WHERE t.status = 'publicerad' AND p.id = ANY(%s) ORDER BY t.fran",
            (sorted(set(self._person.values())),),
        ):
            self._perioder[t["person"]].append(t)

    def period(self, namn: str | None, datum: date | None) -> dict | None:
        if not namn or datum is None or (person := self._person.get(namn)) is None:
            return None
        return next((t for t in self._perioder.get(person, [])
                     if t["fran"] <= datum and (t["till"] is None or datum <= t["till"])), None)

    def satt(self, mal: dict | None, datum: date | None, namn: str = "namn", parti: str = "parti") -> dict | None:
        """Lägger perioden på en förekomst (dict med namn och parti), om ingen rättelse av partiet finns.
        Ändrar perioden partiet får förekomsten "partitillhorighet" med vad protokollet sa."""
        if mal is None or "parti" in (mal.get("rattelser") or {}):
            return mal
        t = self.period(mal.get(namn), datum)
        if t is not None and mal.get(parti) != t["parti"]:
            mal["partitillhorighet"] = {
                "id": t["id"], "protokollet": mal.get(parti), "fran": t["fran"], "till": t["till"],
                "motivering": t["motivering"], "publicerad": t["publicerad"],
            }
            mal[parti] = t["parti"]
            mal.pop("parti_harlett", None)
        return mal
