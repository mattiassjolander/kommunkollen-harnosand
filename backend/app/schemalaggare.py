"""Schemaläggaren: startar insamlingen automatiskt enligt schemat (kravspec 11.1).

Körs som en egen tjänst, oberoende av API:t och frontend:

    python -m app.schemalaggare

Varje minut kontrolleras om en planerad tidpunkt har passerat utan att en schemalagd körning
gjorts för den. Var tjänsten nere vid en tidpunkt körs insamlingen när den startar igen, en gång.
Samtidigt gallras inloggningsloggen (#227) på poster äldre än 3 månader, och läsarkonton (#306) som inte har
loggat in på 12 månader, med läsarens val (#307, #308). Gallringen görs också när schemat är avstängt.

Notiserna till enheten (#376) skickas i en egen tråd, så att en pågående insamling inte fördröjer dem.
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime

import httpx
import psycopg

from . import db, enhetsnotiser, inloggningslogg, konton, lasarval
from .insamling import InsamlingPagar, Korningsresultat, kor_insamling
from .main import standardkallor
from .schema import SVERIGE, Schema
from .sources.base import Datakalla

log = logging.getLogger("kommunkollen.schemalaggare")


def kor_om_dags(
    conn: psycopg.Connection, kallor: list[Datakalla], client: httpx.Client, schema: Schema, nu: datetime
) -> Korningsresultat | None:
    """Kör en insamling om den senast passerade planerade tidpunkten inte redan har körts."""
    planerad = schema.senaste(nu)
    redan = conn.execute(
        "SELECT 1 FROM insamlingskorning WHERE utlosare = 'schema' AND planerad_tid >= %s LIMIT 1", (planerad,)
    ).fetchone()
    conn.commit()
    if redan:
        return None
    try:
        return kor_insamling(conn, kallor, client, utlosare="schema", planerad_tid=planerad)
    except InsamlingPagar:
        log.info("En insamling pågår redan, försöker igen om en stund")
        return None


def gallra(conn: psycopg.Connection, hemlighet: str | None = None, testenv: bool = False) -> int:
    """Gallrar inloggningsloggen och läsarkontona. Returnerar antalet gallrade läsarkonton.

    Med `hemlighet` (SESSION_SECRET) raderas också läsarens val (#307) för gallrade konton, och val vars pseudonyma
    kod inte hör till något konto, till exempel efter en ändrad e-postadress. Med TESTENV finns testanvändarna inte
    i tabellen med konton, så deras val gallras inte på det sättet."""
    inloggningslogg.gallra(conn)
    enhetsnotiser.gallra(conn)
    antal = konton.gallra_lasarkonton(conn, hemlighet)
    if hemlighet and not testenv:
        lasarval.gallra(conn, konton.koder(conn, hemlighet))
    conn.commit()
    if antal:
        log.info("%s läsarkonton gallrades efter 12 månader utan inloggning", antal)
    return antal


def _gallringsmiljo() -> tuple[str | None, bool]:
    """SESSION_SECRET och TESTENV, samma som för API:t (docker-compose.yaml)."""
    return os.environ.get("SESSION_SECRET") or None, os.environ.get("TESTENV", "false").lower() == "true"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    url = os.environ["DATABASE_URL"]
    schema = Schema.fran_miljo()
    db.migrate(url)
    enhetsnotiser.starta(url)
    if schema is None:
        log.info("Schemat är avstängt (INSAMLING_DAGAR är tomt). Ingen automatisk insamling, bara gallring.")
        while True:
            try:
                with db.connect(url) as conn:
                    gallra(conn, *_gallringsmiljo())
            except Exception:
                log.exception("Gallringen misslyckades, försöker igen om en timme")
            time.sleep(3600)
    log.info("Schemalagd insamling dag %s kl %s. Nästa: %s", schema.dagar, schema.klockan,
             schema.nasta(datetime.now(SVERIGE)).isoformat())
    while True:
        try:
            with db.connect(url) as conn, httpx.Client(timeout=30.0, headers={"User-Agent": "kommunkollen/0.1"}) as client:
                gallra(conn, *_gallringsmiljo())
                res = kor_om_dags(conn, standardkallor(), client, schema, datetime.now(SVERIGE))
            if res:
                log.info("Körning %s: %s. Nästa: %s", res.korning_id, res.status,
                         schema.nasta(datetime.now(SVERIGE)).isoformat())
        except Exception:  # schemaläggaren ska överleva t.ex. en databas som startar om
            log.exception("Kontrollen misslyckades, försöker igen om en minut")
        time.sleep(60)


if __name__ == "__main__":
    main()
