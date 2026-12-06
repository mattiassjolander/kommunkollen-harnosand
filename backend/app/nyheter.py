"""Nyheter från kommunen (#238): lagring och läsning.

Hur flödet läses står i app.sources.nyheter. En nyhet känns igen på sin nyckel (`guid`). En ny nyckel blir en ny
nyhet. En känd nyckel med annan titel, annat datum, annan beskrivning eller annan länk uppdateras, eftersom kommunen
ibland ändrar en nyhet efter publiceringen. En nyhet som inte längre står i flödet finns kvar.
"""

from __future__ import annotations

from datetime import datetime

import psycopg

from .sources.nyheter import SIDA, Nyhetsflode

DATAKALLA = "harnosand-nyheter"


def lagra(conn: psycopg.Connection, flode: Nyhetsflode, korning_id: int, hamtad: datetime) -> dict:
    """Lagrar nyheterna i flödet. Ger antal nya, ändrade och oförändrade."""
    antal = {"nya": 0, "andrade": 0, "oforandrade": 0}
    for n in flode.nyheter:
        fore = conn.execute("SELECT titel, publicerad, beskrivning, url FROM nyhet WHERE guid = %s",
                            (n.guid,)).fetchone()
        varden = (n.titel, n.publicerad, n.beskrivning, n.url)
        if fore is None:
            conn.execute(
                "INSERT INTO nyhet (guid, titel, publicerad, beskrivning, url, forst_sedd, korning_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)", (n.guid, *varden, hamtad, korning_id))
            antal["nya"] += 1
        elif (fore["titel"], fore["publicerad"], fore["beskrivning"], fore["url"]) != varden:
            conn.execute(
                "UPDATE nyhet SET titel = %s, publicerad = %s, beskrivning = %s, url = %s, andrad = %s, "
                "korning_id = %s WHERE guid = %s", (*varden, hamtad, korning_id, n.guid))
            antal["andrade"] += 1
        else:
            antal["oforandrade"] += 1
    return antal


def _kalla(conn: psycopg.Connection) -> dict:
    rad = conn.execute(
        "SELECT max(avslutad) AS t FROM kallkorning WHERE datakalla_id = %s AND status <> 'misslyckad'",
        (DATAKALLA,)).fetchone()
    return {"titel": "Nyheter från Kommun & styrning", "url": SIDA,
            "kontrollerad": rad["t"].isoformat() if rad and rad["t"] else None}


def lista(conn: psycopg.Connection, antal: int | None = None) -> dict:
    """Nyheterna, nyast först. `antal` begränsar till de senaste. `andrad` är när kommunen senast ändrade nyheten
    efter publiceringen (#271), annars None."""
    rader = conn.execute(
        "SELECT id, titel, publicerad, andrad, beskrivning, url FROM nyhet ORDER BY publicerad DESC, id DESC LIMIT %s",
        (antal,)).fetchall()
    totalt = conn.execute("SELECT count(*) AS n FROM nyhet").fetchone()["n"]
    return {
        "nyheter": [{"id": r["id"], "titel": r["titel"], "publicerad": r["publicerad"].isoformat(),
                     "andrad": r["andrad"].isoformat() if r["andrad"] else None,
                     "beskrivning": r["beskrivning"], "url": r["url"]} for r in rader],
        "totalt": totalt,
        "kalla": _kalla(conn),
    }
