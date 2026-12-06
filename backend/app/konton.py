"""Konton och redaktionen (#270): vilka som får logga in, med vilka roller, och jävsdeklarationen för Om-sidan.

- Kontona står i tabellen `konto`. AUTH_ANVANDARE läses in en gång, när tabellen är tom, och finns sedan kvar som
  reserv. Rollerna läses från tabellen vid varje anrop, så en ändring gäller direkt.
- Utgivaren lägger till, ändrar och tar bort konton på sidan Redaktionen. Ändringarna gäller direkt, utan
  granskning: ADR-0002 gäller registreringar av uppgifter, inte behörigheter.
- Skydd mot utelåsning: ingen ändrar sina egna roller eller tar bort sig själv, och den sista utgivaren finns kvar.
- Varje ändring sparas i historiken med vem, när och vad, med namn och aldrig med e-postadress.
- Jävsdeklarationen för Om-sidan: redaktörer och utgivare, utan e-postadress. Ett fält som inte är ifyllt är None,
  och Om-sidan visar då en platshållare.
- Senast aktiv: när ett inloggat konto senast anropade API:t, högst en gång per 5 minuter, per pseudonym kod.

E-postadresser skrivs aldrig i loggar, i historiken eller i felmeddelanden.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field

import psycopg

from . import db, inloggningslogg

log = logging.getLogger("kommunkollen.konton")

ROLLER = ("lasare", "redaktor", "utgivare")
REDAKTION = {"redaktor", "utgivare"}
# Partierna i Härnösands kommunfullmäktige, alfabetiskt efter förkortning (C, KD, L, M, MP, NP, S, SD, V).
PARTIER = (
    "Centerpartiet",
    "Kristdemokraterna",
    "Liberalerna",
    "Moderaterna",
    "Miljöpartiet de gröna",
    "Norrlandspartiet",
    "Socialdemokraterna",
    "Sverigedemokraterna",
    "Vänsterpartiet",
)
INGET_PARTI = "Inget parti"
JAVSFALT = ("partimedlemskap", "politiska_uppdrag", "anstallning_i_kommunen")
FALTNAMN = {
    "namn": "Namn",
    "roller": "Roller",
    "partimedlemskap": "Partimedlemskap",
    "politiska_uppdrag": "Politiska uppdrag",
    "anstallning_i_kommunen": "Anställning i kommunen",
    "ansvarig_utgivare": "Ansvarig utgivare",
}
ROLLNAMN = {"lasare": "läsare", "redaktor": "redaktör", "utgivare": "utgivare"}
AKTIV_INTERVALL = 5 * 60  # sekunder
INLASNINGEN = "Inläsningen från AUTH_ANVANDARE"


class Ogiltigt(ValueError):
    """Uppgifterna går inte att spara (422)."""


class Nekad(PermissionError):
    """Ändringen skulle låsa ute någon (409)."""


class Saknas(LookupError):
    """Kontot finns inte (404)."""


def _rolltext(roller) -> str:
    return ", ".join(ROLLNAMN[r] for r in ROLLER if r in roller) or "inga"


def _ja_nej(varde: bool) -> str:
    return "ja" if varde else "nej"


# Inläsning och roller


def las_in(conn: psycopg.Connection, anvandare: dict[str, frozenset[str]]) -> int:
    """Läser in AUTH_ANVANDARE om tabellen är tom. Returnerar antalet inlästa konton."""
    conn.execute("LOCK TABLE konto IN EXCLUSIVE MODE")
    if conn.execute("SELECT 1 FROM konto LIMIT 1").fetchone():
        return 0
    for epost, roller in sorted(anvandare.items()):
        conn.execute(
            "INSERT INTO konto (epost, roller) VALUES (%s, %s)",
            (epost.strip().lower(), [r for r in ROLLER if r in roller | {"lasare"}]),
        )
        conn.execute(
            "INSERT INTO kontohistorik (handelse, namn, utford_av, andringar) VALUES ('tillagd', NULL, %s, %s)",
            (INLASNINGEN, [f"Roller: {_rolltext(roller | {'lasare'})}"]),
        )
    return len(anvandare)


def roller(conn: psycopg.Connection, epost: str) -> frozenset[str] | None:
    rad = conn.execute("SELECT roller FROM konto WHERE epost = %s", (epost.strip().lower(),)).fetchone()
    return frozenset(rad["roller"]) if rad else None


# Utgivarens sida


def lista(conn: psycopg.Connection, hemlighet: str) -> dict:
    """Allt för sidan Redaktionen: kontona med e-postadress, senaste inloggning och senast aktiv, och historiken."""
    inloggningslogg.gallra(conn)
    konton = conn.execute("SELECT * FROM konto ORDER BY namn NULLS FIRST, id").fetchall()
    koder = {k["id"]: inloggningslogg.kod(hemlighet, k["epost"]) for k in konton}
    inloggning = {
        r["kod"]: r["senaste"]
        for r in conn.execute(
            "SELECT kod, max(tid) AS senaste FROM inloggningslogg WHERE kod = ANY(%s) GROUP BY kod",
            (list(koder.values()),),
        )
    }
    aktiv = {
        r["kod"]: r["tid"]
        for r in conn.execute("SELECT kod, tid FROM senast_aktiv WHERE kod = ANY(%s)", (list(koder.values()),))
    }
    for k in konton:
        kod = koder[k["id"]]
        k.update(kod=kod, senaste_inloggning=inloggning.get(kod), senast_aktiv=aktiv.get(kod))
    historik = conn.execute(
        "SELECT tid, handelse, namn, utford_av, andringar FROM kontohistorik ORDER BY tid DESC, id DESC"
    ).fetchall()
    conn.commit()
    return {"konton": konton, "historik": historik, "partier": [*PARTIER, INGET_PARTI]}


def _text(data: dict, falt: str) -> str | None:
    varde = data.get(falt)
    if varde is None:
        return None
    if not isinstance(varde, str):
        raise Ogiltigt(f"{FALTNAMN.get(falt, falt)} ska vara text")
    return " ".join(varde.split()) or None


def _uppgifter(data: dict) -> dict:
    """Kontrollerar uppgifterna. Namn och roller krävs alltid. Redaktörer och utgivare står på Om-sidan, så för dem
    krävs också jävsuppgifterna, där "Inga" är ett giltigt svar. För en ren läsare sparas inga jävsuppgifter."""
    epost = _text(data, "epost")
    if not epost or " " in epost or epost.count("@") != 1 or not all(epost.split("@")):
        raise Ogiltigt("Ange en giltig e-postadress")
    namn = _text(data, "namn")
    if not namn:
        raise Ogiltigt("Ange namnet")
    valda = data.get("roller")
    if not isinstance(valda, list) or not valda or not set(valda) <= set(ROLLER):
        raise Ogiltigt("Välj minst en roll")
    rollmangd = set(valda) | {"lasare"}
    ut = {
        "epost": epost.lower(),
        "namn": namn,
        "roller": [r for r in ROLLER if r in rollmangd],
        "ansvarig_utgivare": bool(data.get("ansvarig_utgivare")),
    }
    if rollmangd & REDAKTION:
        for falt in JAVSFALT:
            ut[falt] = _text(data, falt)
            if not ut[falt]:
                raise Ogiltigt(f"Fyll i {FALTNAMN[falt].lower()}. Skriv Inga om svaret är inga")
        if ut["partimedlemskap"] not in (*PARTIER, INGET_PARTI):
            raise Ogiltigt("Välj partimedlemskap ur listan")
    else:
        if ut["ansvarig_utgivare"]:
            raise Ogiltigt("Ansvarig utgivare måste vara redaktör eller utgivare")
        ut.update(dict.fromkeys(JAVSFALT))
    return ut


def _utforare(conn: psycopg.Connection, epost: str, namn: str) -> str:
    """Namnet på den som gör ändringen: namnet i tabellen, annars namnet från inloggningen."""
    rad = conn.execute("SELECT namn FROM konto WHERE epost = %s", (epost,)).fetchone()
    return (rad and rad["namn"]) or namn


def _historik(conn, handelse: str, namn: str | None, utford_av: str, andringar: list[str]) -> None:
    conn.execute(
        "INSERT INTO kontohistorik (handelse, namn, utford_av, andringar) VALUES (%s, %s, %s, %s)",
        (handelse, namn, utford_av, andringar),
    )


def _flytta_ansvarig(conn, utom: int, utford_av: str) -> None:
    """Markeringen Ansvarig utgivare kan bara sitta på en person. Den som hade den förlorar den, med historik."""
    for rad in conn.execute(
        "UPDATE konto SET ansvarig_utgivare = false WHERE ansvarig_utgivare AND id <> %s RETURNING namn", (utom,)
    ).fetchall():
        _historik(conn, "andrad", rad["namn"], utford_av, ["Ansvarig utgivare: ja → nej"])


def _utgivare_kvar(conn, utom: int) -> int:
    return conn.execute(
        "SELECT count(*) AS n FROM konto WHERE 'utgivare' = ANY(roller) AND id <> %s", (utom,)
    ).fetchone()["n"]


FINNS_REDAN = "Det finns redan ett konto med den e-postadressen"


def _finns_redan(conn, epost: str, utom: int | None = None) -> None:
    """Kontrolleras före INSERT och UPDATE, så att databasen inte skriver adressen i sin logg vid en dubblett."""
    if conn.execute("SELECT 1 FROM konto WHERE epost = %s AND id IS DISTINCT FROM %s", (epost, utom)).fetchone():
        raise Ogiltigt(FINNS_REDAN)


def lagg_till(conn: psycopg.Connection, data: dict, epost: str, namn: str) -> dict:
    """Lägger till ett konto. `epost` och `namn` är den inloggade utgivarens."""
    ny = _uppgifter(data)
    _finns_redan(conn, ny["epost"])
    utford_av = _utforare(conn, epost, namn)
    try:
        rad = conn.execute(
            """INSERT INTO konto (epost, namn, roller, partimedlemskap, politiska_uppdrag, anstallning_i_kommunen,
                                  ansvarig_utgivare)
               VALUES (%(epost)s, %(namn)s, %(roller)s, %(partimedlemskap)s, %(politiska_uppdrag)s,
                       %(anstallning_i_kommunen)s, false) RETURNING *""",
            ny,
        ).fetchone()
    except psycopg.errors.UniqueViolation:
        conn.rollback()
        raise Ogiltigt(FINNS_REDAN) from None
    andringar = [f"Roller: {_rolltext(ny['roller'])}"]
    andringar += [f"{FALTNAMN[f]}: {ny[f]}" for f in JAVSFALT if ny[f]]
    _historik(conn, "tillagd", ny["namn"], utford_av, andringar)
    if ny["ansvarig_utgivare"]:
        _flytta_ansvarig(conn, rad["id"], utford_av)
        rad = conn.execute("UPDATE konto SET ansvarig_utgivare = true WHERE id = %s RETURNING *", (rad["id"],)).fetchone()
        _historik(conn, "andrad", ny["namn"], utford_av, ["Ansvarig utgivare: nej → ja"])
    conn.commit()
    return rad


def andra(conn: psycopg.Connection, id: int, data: dict, epost: str, namn: str) -> dict:
    gammal = conn.execute("SELECT * FROM konto WHERE id = %s FOR UPDATE", (id,)).fetchone()
    if gammal is None:
        raise Saknas("Kontot finns inte")
    ny = _uppgifter(data)
    sig_sjalv = gammal["epost"] == epost
    if sig_sjalv and (ny["roller"] != gammal["roller"] or ny["epost"] != gammal["epost"]):
        raise Nekad("Du kan inte ändra dina egna roller eller din egen e-postadress")
    if "utgivare" in gammal["roller"] and "utgivare" not in ny["roller"] and not _utgivare_kvar(conn, id):
        raise Nekad("Det måste finnas minst en utgivare")
    utford_av = _utforare(conn, epost, namn)
    andringar = []
    if ny["epost"] != gammal["epost"]:
        andringar.append("E-postadressen ändrad")
    for falt in ("namn", *JAVSFALT):
        if ny[falt] != gammal[falt]:
            andringar.append(f"{FALTNAMN[falt]}: {gammal[falt] or 'inte ifyllt'} → {ny[falt] or 'inte ifyllt'}")
    if ny["roller"] != gammal["roller"]:
        andringar.insert(0, f"Roller: {_rolltext(gammal['roller'])} → {_rolltext(ny['roller'])}")
    if ny["ansvarig_utgivare"] != gammal["ansvarig_utgivare"]:
        andringar.append(
            f"Ansvarig utgivare: {_ja_nej(gammal['ansvarig_utgivare'])} → {_ja_nej(ny['ansvarig_utgivare'])}"
        )
    if not andringar:
        conn.rollback()
        return gammal
    _finns_redan(conn, ny["epost"], id)
    if ny["ansvarig_utgivare"]:
        _flytta_ansvarig(conn, id, utford_av)
    try:
        rad = conn.execute(
            """UPDATE konto SET epost = %(epost)s, namn = %(namn)s, roller = %(roller)s,
                      partimedlemskap = %(partimedlemskap)s, politiska_uppdrag = %(politiska_uppdrag)s,
                      anstallning_i_kommunen = %(anstallning_i_kommunen)s, ansvarig_utgivare = %(ansvarig_utgivare)s
               WHERE id = %(id)s RETURNING *""",
            {**ny, "id": id},
        ).fetchone()
    except psycopg.errors.UniqueViolation:
        conn.rollback()
        raise Ogiltigt(FINNS_REDAN) from None
    _historik(conn, "andrad", ny["namn"], utford_av, andringar)
    conn.commit()
    return rad


def ta_bort(conn: psycopg.Connection, id: int, epost: str, namn: str, hemlighet: str) -> None:
    gammal = conn.execute("SELECT * FROM konto WHERE id = %s FOR UPDATE", (id,)).fetchone()
    if gammal is None:
        raise Saknas("Kontot finns inte")
    if gammal["epost"] == epost:
        raise Nekad("Du kan inte ta bort dig själv")
    if "utgivare" in gammal["roller"] and not _utgivare_kvar(conn, id):
        raise Nekad("Den sista utgivaren kan inte tas bort")
    utford_av = _utforare(conn, epost, namn)
    conn.execute("DELETE FROM konto WHERE id = %s", (id,))
    # Senast aktiv behövs inte längre när kontot är borttaget.
    conn.execute("DELETE FROM senast_aktiv WHERE kod = %s", (inloggningslogg.kod(hemlighet, gammal["epost"]),))
    _historik(conn, "borttagen", gammal["namn"], utford_av, [f"Roller: {_rolltext(gammal['roller'])}"])
    conn.commit()


# Om-sidan


def javsdeklaration(conn: psycopg.Connection) -> list[dict]:
    """Redaktörer och utgivare med jävsuppgifterna, utan e-postadress. Ansvarig utgivare står först."""
    return conn.execute(
        """SELECT namn, roller, ansvarig_utgivare, partimedlemskap, politiska_uppdrag, anstallning_i_kommunen
           FROM konto WHERE roller && ARRAY['redaktor', 'utgivare']
           ORDER BY ansvarig_utgivare DESC, 'utgivare' = ANY(roller) DESC, namn NULLS LAST, id"""
    ).fetchall()


# Senast aktiv


def markera_aktiv(conn: psycopg.Connection, kod: str) -> bool:
    """Sparar att kontot är aktivt nu, om det inte redan har markerats de senaste 5 minuterna."""
    return bool(
        conn.execute(
            f"""INSERT INTO senast_aktiv (kod) VALUES (%s)
                ON CONFLICT (kod) DO UPDATE SET tid = now()
                WHERE senast_aktiv.tid < now() - interval '{AKTIV_INTERVALL} seconds'""",
            (kod,),
        ).rowcount
    )


@dataclass
class Konton:
    """Kontona åt inloggningen. Läser roller ur tabellen och markerar senast aktiv."""

    database_url: str
    hemlighet: str
    klocka: object = time.monotonic
    _markerad: dict[str, float] = field(default_factory=dict)
    _las: threading.Lock = field(default_factory=threading.Lock)

    def roller(self, epost: str) -> frozenset[str] | None:
        with db.connect(self.database_url) as conn:
            return roller(conn, epost)

    def aktiv(self, epost: str) -> None:
        """Markerar senast aktiv. Inom 5 minuter från förra markeringen i processen görs inget anrop till databasen,
        och databasen skriver inte heller om värdet förrän 5 minuter har gått."""
        kod = inloggningslogg.kod(self.hemlighet, epost)
        nu = self.klocka()
        with self._las:
            if nu - self._markerad.get(kod, float("-inf")) < AKTIV_INTERVALL:
                return
            self._markerad[kod] = nu
        try:
            with db.connect(self.database_url) as conn:
                markera_aktiv(conn, kod)
                conn.commit()
        except psycopg.Error:
            log.exception("Kunde inte spara senast aktiv")
