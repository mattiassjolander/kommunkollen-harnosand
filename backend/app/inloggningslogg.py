"""Inloggningsloggen (#227): vem som har loggat in och när, utan e-postadresser.

- Lyckad inloggning: tid, namnet från Google-kontot, en pseudonym kod, rollerna och metoden (google eller test).
- Nekat försök: bara tid och skäl (ej-behorig eller misslyckad).
- Sparas aldrig: e-postadress, IP-adress och webbläsare. Utloggningar loggas inte.
- Poster äldre än 3 månader gallras, vid varje inloggning, när loggen läses och i schemaläggaren.
- Kontona visas med Senast aktiv (#270), som konton.py sparar med samma pseudonyma kod.

Den pseudonyma koden är en kort HMAC av e-postadressen med serverns hemlighet (SESSION_SECRET). Den visar att
två poster gäller samma konto, även om namnet ändras eller två personer heter likadant, men går inte att
räkna tillbaka till adressen utan hemligheten.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from collections import defaultdict
from dataclasses import dataclass

import psycopg

from . import db
from .schema import SVERIGE

log = logging.getLogger("kommunkollen.inloggningslogg")

SPARAS = "3 months"
NEKADE_SKAL = ("ej-behorig", "misslyckad")
METODER = ("google", "test")


def kod(hemlighet: str, epost: str) -> str:
    """Den pseudonyma koden för ett konto: 12 hexadecimala tecken av HMAC-SHA256 över e-postadressen."""
    return hmac.new(hemlighet.encode(), epost.strip().lower().encode(), hashlib.sha256).hexdigest()[:12]


def gallra(conn: psycopg.Connection) -> int:
    """Tar bort poster äldre än 3 månader, och läsmarkeringar för Nytt sedan senast (#239) och Senast aktiv (#270)
    som är lika gamla. Returnerar antalet borttagna poster i loggen."""
    conn.execute(f"DELETE FROM lasmarkering WHERE rensad < now() - interval '{SPARAS}'")
    conn.execute(f"DELETE FROM senast_aktiv WHERE tid < now() - interval '{SPARAS}'")
    return conn.execute(f"DELETE FROM inloggningslogg WHERE tid < now() - interval '{SPARAS}'").rowcount


def logga_lyckad(conn: psycopg.Connection, hemlighet: str, epost: str, namn: str, roller, metod: str) -> None:
    if metod not in METODER:
        raise ValueError(f"Okänd metod: {metod}")
    conn.execute(
        "INSERT INTO inloggningslogg (utfall, kod, namn, roller, metod) VALUES ('lyckad', %s, %s, %s, %s)",
        (kod(hemlighet, epost), namn, sorted(roller), metod),
    )
    gallra(conn)


def logga_nekad(conn: psycopg.Connection, skal: str) -> None:
    if skal not in NEKADE_SKAL:
        raise ValueError(f"Okänt skäl: {skal}")
    conn.execute("INSERT INTO inloggningslogg (utfall) VALUES (%s)", (skal,))
    gallra(conn)


def las(conn: psycopg.Connection) -> dict:
    """Loggen för utgivaren: en rad per konto, alla inloggningar och nekade försök per dag."""
    gallra(conn)
    inloggningar = conn.execute(
        """SELECT tid, kod, namn, roller, metod FROM inloggningslogg
           WHERE utfall = 'lyckad' ORDER BY tid DESC, id DESC"""
    ).fetchall()
    konton = conn.execute(
        """SELECT DISTINCT ON (l.kod) l.kod, l.namn, l.roller, l.metod, l.tid AS senaste,
                  count(*) OVER (PARTITION BY l.kod) AS antal, a.tid AS senast_aktiv
           FROM inloggningslogg l LEFT JOIN senast_aktiv a ON a.kod = l.kod WHERE l.utfall = 'lyckad'
           ORDER BY l.kod, l.tid DESC, l.id DESC"""
    ).fetchall()
    konton.sort(key=lambda k: k["senaste"], reverse=True)
    # Per dag i svensk tid. Räknas här och inte i SQL, eftersom alla databaser inte har tidszonerna.
    per_dag: dict = defaultdict(lambda: {"ej_behorig": 0, "misslyckad": 0})
    for rad in conn.execute("SELECT tid, utfall FROM inloggningslogg WHERE utfall <> 'lyckad'"):
        per_dag[rad["tid"].astimezone(SVERIGE).date()][rad["utfall"].replace("-", "_")] += 1
    nekade = [{"dag": dag, **antal} for dag, antal in sorted(per_dag.items(), reverse=True)]
    conn.commit()
    return {"sparas_manader": 3, "konton": konton, "inloggningar": inloggningar, "nekade": nekade}


@dataclass(frozen=True)
class Inloggningslogg:
    """Skriver i loggen åt inloggningen. Ett fel i loggen stoppar inte inloggningen."""

    database_url: str
    hemlighet: str

    def lyckad(self, epost: str, namn: str, roller, metod: str) -> None:
        self._skriv(logga_lyckad, self.hemlighet, epost, namn, roller, metod)

    def nekad(self, skal: str) -> None:
        self._skriv(logga_nekad, skal)

    def _skriv(self, steg, *args) -> None:
        try:
            with db.connect(self.database_url) as conn:
                steg(conn, *args)
                conn.commit()
        except psycopg.Error:
            log.exception("Kunde inte skriva i inloggningsloggen")
