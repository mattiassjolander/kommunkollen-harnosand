"""Att kassera en väntande uppgift (#202, #204–#208).

Ett utkast eller en granskad uppgift som inte ska publiceras, till exempel en dubblett eller fel fil, kasseras
av en utgivare med motivering. Uppgiften får status återkallad med motivering, vem och när, och finns kvar som
historik. Att den aldrig publicerades syns på att publicerad saknas. Att kassera är inget godkännande, så
utgivaren får kassera sin egen registrering (ADR-0002 hindrar det inte).

Varje uppgiftstyp har sina egna fel, så modulen tar emot dem: konflikt för fel status och ogiltig för en saknad
motivering.
"""

from __future__ import annotations

from datetime import datetime, timezone

import psycopg
from psycopg import sql

VANTANDE = ("utkast", "granskad")


def aterkallad(alias: str = "") -> str:
    """SQL-villkor för en återkallad uppgift som var publicerad, till skillnad från en kasserad. Läsarens notis om
    att en uppgift är tillbakadragen, och en ny version av den, gäller bara det som var publicerat (#206–#208)."""
    a = f"{alias}." if alias else ""
    return f"({a}status = 'aterkallad' AND {a}publicerad IS NOT NULL)"


def kasserad(rad: dict) -> bool:
    return rad["status"] == "aterkallad" and rad["publicerad"] is None


def kassera(conn: psycopg.Connection, tabell: str, rad: dict, data: dict, utgivare: str, *, vad: str,
            uppgiften: str, konflikt: type[Exception], ogiltig: type[Exception], nu: datetime | None = None,
            den_har: str = "den här") -> None:
    """Kasserar rad (hämtad med FOR UPDATE) i tabell. vad är "en granskad rättelse", uppgiften "rättelsen" och
    den_har "det här" för ett förslag."""
    if rad["status"] not in VANTANDE:
        raise konflikt(f"Bara ett utkast eller {vad} kan kasseras, {den_har} är {rad['status']}")
    motivering = (data.get("motivering") or "").strip()
    if not motivering:
        raise ogiltig(f"Ange varför {uppgiften} kasseras")
    conn.execute(
        sql.SQL("UPDATE {} SET status = 'aterkallad', aterkallad_av = %s, aterkallad = %s, aterkallelse = %s "
                "WHERE id = %s").format(sql.Identifier(tabell)),
        (utgivare, nu or datetime.now(timezone.utc), motivering, rad["id"]),
    )
