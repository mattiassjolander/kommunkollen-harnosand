"""Vakten (#240): larmar till Home Assistant när något går fel eller ser misstänkt ut.

Körs var 5:e minut av systemd-timern `kommunkollen-vakt.timer` på servern, i backend-containern:

    kommunkollen-vakt.sh  →  docker compose exec -T backend python -m app.vakt  <  uppgifter (JSON)

Skriptet på värden samlar det som bara värden ser (disken, SSH-loggen och säkerhetskopian) och skickar det
som JSON på stdin, tillsammans med inställningarna `LARM_*` ur `.env`. Vakten kontrollerar sedan fem fall:

- insamling: den senaste körningen av någon datakälla misslyckades eller fick delvis fel
- sakerhetskopia: den senaste säkerhetskopian misslyckades, eller den senaste dumpen är för gammal
- inloggningar: många nekade inloggningar den senaste timmen (inloggningsloggen, #227)
- ssh: många misslyckade SSH-inloggningar på servern under kort tid
- disk: disken är nästan full

Ett nytt problem ger ett larm. Samma larm skickas inte igen förrän problemet har varit löst, och när det
löses skickas ett meddelande om att det är åtgärdat. Tillståndet finns i tabellen `larm`. Ett fall som vakten
inte har uppgifter om (till exempel disken, när vakten körs utan skriptet) lämnas som det är.

Larmen skickas som JSON till Home Assistants webhook i `LARM_WEBHOOK`. Adressen är en hemlighet och loggas
aldrig. Utan `LARM_WEBHOOK` skickas inga larm, men varningarna loggas. Se docs/drift.md, avsnittet Övervakning.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import httpx
import psycopg

from . import db
from .insamling import UTAN_FEL
from .schema import SVERIGE

log = logging.getLogger("kommunkollen.vakt")

# Hur långt tillbaka insamlingens källor räknas. En källa som inte har körts på en vecka (till exempel en
# källa som har tagits bort) ger inget larm.
INSAMLING_DAGAR = 7
FELTEXT_MAX = 150


@dataclass(frozen=True)
class Installningar:
    """Tröskelvärdena och webhooken, ur `.env` (LARM_*)."""

    webhook: str | None = None
    nekade_per_timme: int = 10
    ssh_forsok: int = 20
    ssh_minuter: int = 10
    disk_procent: int = 85
    backup_timmar: int = 26

    @classmethod
    def fran(cls, miljo: Mapping[str, str]) -> Installningar:
        def tal(namn: str, standard: int) -> int:
            varde = (miljo.get(namn) or "").strip()
            return int(varde) if varde else standard

        return cls(
            webhook=(miljo.get("LARM_WEBHOOK") or "").strip() or None,
            nekade_per_timme=tal("LARM_NEKADE_PER_TIMME", cls.nekade_per_timme),
            ssh_forsok=tal("LARM_SSH_FORSOK", cls.ssh_forsok),
            ssh_minuter=tal("LARM_SSH_MINUTER", cls.ssh_minuter),
            disk_procent=tal("LARM_DISK_PROCENT", cls.disk_procent),
            backup_timmar=tal("LARM_BACKUP_TIMMAR", cls.backup_timmar),
        )

    def __repr__(self) -> str:  # webhookens adress får inte hamna i en logg
        return f"Installningar(webhook={'satt' if self.webhook else 'saknas'}, ...)"


@dataclass(frozen=True)
class Sakerhetskopia:
    misslyckad: bool
    senaste_dump: datetime | None  # None: ingen dump hittades


@dataclass(frozen=True)
class Vardens:
    """Uppgifterna som bara värden har. None betyder att uppgiften saknas, och fallet kontrolleras inte."""

    disk_procent: int | None = None
    ssh_misslyckade: int | None = None
    sakerhetskopia: Sakerhetskopia | None = None

    @classmethod
    def fran_json(cls, data: Mapping) -> Vardens:
        backup = data.get("sakerhetskopia")
        kopia = None
        if isinstance(backup, Mapping):
            senaste = backup.get("senaste_dump")
            kopia = Sakerhetskopia(
                misslyckad=bool(backup.get("misslyckad")),
                senaste_dump=datetime.fromtimestamp(float(senaste), timezone.utc) if senaste is not None else None,
            )
        disk, ssh = data.get("disk_procent"), data.get("ssh_misslyckade")
        return cls(
            disk_procent=int(disk) if disk is not None else None,
            ssh_misslyckade=int(ssh) if ssh is not None else None,
            sakerhetskopia=kopia,
        )


@dataclass(frozen=True)
class Problem:
    rubrik: str
    meddelande: str


# ---- Kontrollerna. Var och en ger ett Problem, None (inget problem) eller saknas (okänt). ----


def _insamling(conn: psycopg.Connection, nu: datetime) -> Problem | None:
    rader = conn.execute(
        """SELECT DISTINCT ON (k.datakalla_id) k.datakalla_id, d.titel, k.status, k.fel
           FROM kallkorning k JOIN datakalla d ON d.id = k.datakalla_id
           WHERE k.startad > %s
           ORDER BY k.datakalla_id, k.startad DESC, k.korning_id DESC""",
        (nu - timedelta(days=INSAMLING_DAGAR),),
    ).fetchall()
    felade = [r for r in rader if r["status"] not in UTAN_FEL]
    if not felade:
        return None

    def rad(r) -> str:
        utfall = "delvis fel" if r["status"] == "delvis_fel" else "misslyckades"
        fel = (r["fel"] or "").strip()
        if len(fel) > FELTEXT_MAX:
            fel = fel[: FELTEXT_MAX - 1] + "…"
        return f"{r['titel']} ({utfall})" + (f": {fel}" if fel else "")

    return Problem(
        "Insamlingen misslyckades",
        "Den senaste insamlingen felade för " + ("en källa" if len(felade) == 1 else f"{len(felade)} källor")
        + ":\n" + "\n".join(rad(r) for r in sorted(felade, key=lambda r: r["titel"])),
    )


def _inloggningar(conn: psycopg.Connection, inst: Installningar, nu: datetime) -> Problem | None:
    antal = conn.execute(
        "SELECT count(*) AS n FROM inloggningslogg WHERE utfall <> 'lyckad' AND tid > %s",
        (nu - timedelta(hours=1),),
    ).fetchone()["n"]
    if antal < inst.nekade_per_timme:
        return None
    return Problem(
        "Många nekade inloggningar",
        f"{antal} nekade inloggningar den senaste timmen (gränsen är {inst.nekade_per_timme}). "
        "Se inloggningsloggen under Redaktion.",
    )


def _sakerhetskopia(kopia: Sakerhetskopia, inst: Installningar, nu: datetime) -> Problem | None:
    skal = []
    if kopia.misslyckad:
        skal.append("Den senaste körningen misslyckades. Se journalctl -u kommunkollen-backup.")
    if kopia.senaste_dump is None:
        skal.append("Ingen dump finns i BACKUP_KATALOG.")
    else:
        alder = nu - kopia.senaste_dump
        if alder > timedelta(hours=inst.backup_timmar):
            skal.append(
                f"Den senaste dumpen är {int(alder.total_seconds() // 3600)} timmar gammal "
                f"(gränsen är {inst.backup_timmar})."
            )
    return Problem("Säkerhetskopian fungerar inte", " ".join(skal)) if skal else None


def kontrollera(conn: psycopg.Connection, inst: Installningar, vardens: Vardens, nu: datetime) -> dict:
    """Alla fall som går att kontrollera: nyckel → Problem eller None. Fall utan uppgifter saknas."""
    resultat: dict[str, Problem | None] = {
        "insamling": _insamling(conn, nu),
        "inloggningar": _inloggningar(conn, inst, nu),
    }
    if vardens.sakerhetskopia is not None:
        resultat["sakerhetskopia"] = _sakerhetskopia(vardens.sakerhetskopia, inst, nu)
    if vardens.ssh_misslyckade is not None:
        resultat["ssh"] = (
            Problem(
                "Många misslyckade SSH-inloggningar",
                f"{vardens.ssh_misslyckade} misslyckade SSH-inloggningar på servern de senaste "
                f"{inst.ssh_minuter} minuterna (gränsen är {inst.ssh_forsok}).",
            )
            if vardens.ssh_misslyckade >= inst.ssh_forsok
            else None
        )
    if vardens.disk_procent is not None:
        resultat["disk"] = (
            Problem(
                "Disken är nästan full",
                f"Disken på servern är {vardens.disk_procent} % full (gränsen är {inst.disk_procent} %).",
            )
            if vardens.disk_procent >= inst.disk_procent
            else None
        )
    return resultat


# ---- Larmen ----


def _meddela(klient: httpx.Client, inst: Installningar, lage: str, nyckel: str, rubrik: str, text: str) -> bool:
    """Loggar meddelandet och skickar det till webhooken. False om det inte gick att skicka."""
    log.warning("%s: %s", rubrik, text.replace("\n", " "))
    if not inst.webhook:
        log.info("LARM_WEBHOOK saknas, så inget larm skickas")
        return True
    try:
        svar = klient.post(inst.webhook, json={
            "lage": lage, "nyckel": nyckel, "rubrik": rubrik, "meddelande": text,
        })
    except httpx.HTTPError as e:
        # Bara typen: felmeddelandet kan innehålla webhookens adress.
        log.error("Kunde inte skicka larmet (%s). Försöker igen vid nästa kontroll.", type(e).__name__)
        return False
    if svar.status_code >= 400:
        log.error("Home Assistant svarade %s på larmet. Försöker igen vid nästa kontroll.", svar.status_code)
        return False
    return True


def kor(conn: psycopg.Connection, inst: Installningar, vardens: Vardens, nu: datetime | None = None,
        transport: httpx.BaseTransport | None = None) -> list[tuple[str, str]]:
    """En kontroll: larmar om nya problem och meddelar åtgärdade. Returnerar (läge, nyckel) för det som skickades."""
    nu = nu or datetime.now(timezone.utc)
    resultat = kontrollera(conn, inst, vardens, nu)
    aktiva = {r["nyckel"]: r for r in conn.execute("SELECT nyckel, rubrik, sedan FROM larm")}
    conn.commit()
    skickat: list[tuple[str, str]] = []
    with httpx.Client(timeout=10.0, transport=transport) as klient:
        for nyckel, problem in resultat.items():
            if problem is not None and nyckel not in aktiva:
                if _meddela(klient, inst, "larm", nyckel, problem.rubrik, problem.meddelande):
                    conn.execute(
                        "INSERT INTO larm (nyckel, rubrik, meddelande, sedan) VALUES (%s, %s, %s, %s)",
                        (nyckel, problem.rubrik, problem.meddelande, nu),
                    )
                    skickat.append(("larm", nyckel))
            elif problem is None and nyckel in aktiva:
                aktivt = aktiva[nyckel]
                sedan = aktivt["sedan"].astimezone(SVERIGE)
                if _meddela(klient, inst, "atgardat", nyckel, f"Åtgärdat: {aktivt['rubrik']}",
                            f"Problemet sedan {sedan:%Y-%m-%d %H:%M} är löst."):
                    conn.execute("DELETE FROM larm WHERE nyckel = %s", (nyckel,))
                    skickat.append(("atgardat", nyckel))
            conn.commit()
    return skickat


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    # httpx loggar varje anrops adress, och webhookens adress är en hemlighet.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    text = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
    data = json.loads(text) if text.strip() else {}
    inst = Installningar.fran({**os.environ, **(data.get("installningar") or {})})
    url = os.environ["DATABASE_URL"]
    db.migrate(url)
    with db.connect(url) as conn:
        kor(conn, inst, Vardens.fran_json(data))


if __name__ == "__main__":
    main()
