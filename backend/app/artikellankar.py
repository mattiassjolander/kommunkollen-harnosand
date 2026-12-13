"""Länkar till tidningsartiklar (#238): en redaktör lägger till en länk på ett sammanträde eller en behandling.

Tidningarna samlas inte in automatiskt. Tidningen Ångermanlands robots.txt blockerar agenter och förbehåller sig text-
och datautvinning, och mycket ligger bakom betalvägg. Länken har titel, källa (tidningen) och datum och följer
granskningsflödet (ADR-0002): redaktören skriver den som utkast, och en utgivare som inte är samma person granskar och
publicerar den. Läsaren ser bara publicerade länkar. En utgivare kan kassera ett utkast eller en granskad länk, och
återkalla en publicerad. Redaktören kan ta bort sitt eget utkast.

En länk på en behandling anges med sammanträde och paragraf och visas på behandlingen och på ärendet som
behandlingen hör till. En länk utan paragraf gäller hela sammanträdet. Sammanträdet visar alla sina länkar, och
sammanträdeslistan och behandlingarna har antalet (#273), där en artikel räknas en gång per adress.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone

import psycopg

from . import kassering
from .gallande_uppgifter import satt_rubriker
from .sources.harnosand import organ_ref

_ADRESS = re.compile(r"^https?://[^\s/]+\.[^\s]+$", re.IGNORECASE)
MAX_TITEL = 300
MAX_KALLA = 100
MAX_ADRESS = 2000


class Ogiltig(ValueError):
    pass


class EjTillatet(Exception):
    pass


class Konflikt(Exception):
    pass


_SELECT = """
    SELECT a.*, s.datum AS sammantrade_datum, s.organ, b.rubrik
    FROM artikellank a
    JOIN sammantrade s ON s.id = a.sammantrade_id
    LEFT JOIN LATERAL (
        SELECT rubrik FROM behandling WHERE sammantrade_id = a.sammantrade_id AND paragraf = a.paragraf
        ORDER BY ordning LIMIT 1
    ) b ON true
"""


def _iso(v) -> str | None:
    return v.isoformat() if v is not None else None


def _ut(r: dict, redaktion: bool = True) -> dict:
    ut = {
        "id": r["id"], "url": r["url"], "titel": r["titel"], "kalla": r["kalla"], "datum": r["datum"].isoformat(),
        "sammantrade": {"id": r["sammantrade_id"], "datum": _iso(r["sammantrade_datum"]), "organ": organ_ref(r["organ"])},
        "paragraf": r["paragraf"], "rubrik": r["rubrik"],
    }
    if redaktion:
        ut |= {k: _iso(r[k]) if isinstance(r[k], datetime) else r[k] for k in (
            "status", "redaktor", "skapad", "granskad_av", "granskad", "publicerad_av", "publicerad",
            "aterkallad_av", "aterkallad", "aterkallelse")}
    return ut


def _hamta(conn: psycopg.Connection, lank_id: int) -> dict:
    r = conn.execute(f"{_SELECT} WHERE a.id = %s", (lank_id,)).fetchone()
    if r is None:
        raise LookupError(f"Länken {lank_id} finns inte")
    return satt_rubriker(conn, [r])[0]


def las(conn: psycopg.Connection, lank_id: int) -> dict:
    return _ut(_hamta(conn, lank_id))


def lista(conn: psycopg.Connection, status: str | None = None) -> list[dict]:
    """Alla länkar för redaktionen, senast skapade först."""
    rader = conn.execute(
        f"{_SELECT} WHERE %(s)s::text IS NULL OR a.status = %(s)s ORDER BY a.skapad DESC, a.id DESC",
        {"s": status}).fetchall()
    return [_ut(r) for r in satt_rubriker(conn, rader)]


def _text(data: dict, falt: str, namn: str, maxlangd: int) -> str:
    v = data.get(falt)
    v = " ".join(v.split()) if isinstance(v, str) else ""
    if not v:
        raise Ogiltig(f"Ange {namn}")
    if len(v) > maxlangd:
        raise Ogiltig(f"{namn[0].upper()}{namn[1:]} får vara högst {maxlangd} tecken")
    return v


def skapa(conn: psycopg.Connection, data: dict, redaktor: str, idag: date,
          nu: datetime | None = None) -> dict:
    """En länk som utkast: {sammantrade_id, paragraf (eller null för hela sammanträdet), url, titel, kalla, datum}."""
    sid, paragraf = data.get("sammantrade_id"), data.get("paragraf")
    if not isinstance(sid, int) or isinstance(sid, bool):
        raise Ogiltig("Ange sammanträdet")
    if paragraf is not None and (not isinstance(paragraf, int) or isinstance(paragraf, bool)):
        raise Ogiltig("Paragrafen ska vara ett heltal")
    if not conn.execute("SELECT 1 FROM sammantrade WHERE id = %s", (sid,)).fetchone():
        raise LookupError(f"Sammanträdet {sid} finns inte")
    if paragraf is not None and not conn.execute(
            "SELECT 1 FROM behandling WHERE sammantrade_id = %s AND paragraf = %s", (sid, paragraf)).fetchone():
        raise LookupError(f"§ {paragraf} finns inte i sammanträdet {sid}")
    url = (data.get("url") or "").strip() if isinstance(data.get("url"), str) else ""
    if not _ADRESS.match(url) or len(url) > MAX_ADRESS:
        raise Ogiltig("Ange artikelns adress, som börjar med https://")
    titel = _text(data, "titel", "artikelns titel", MAX_TITEL)
    kalla = _text(data, "kalla", "källan, till exempel tidningens namn", MAX_KALLA)
    try:
        datum = date.fromisoformat(str(data.get("datum") or ""))
    except ValueError:
        raise Ogiltig("Ange artikelns datum som ÅÅÅÅ-MM-DD") from None
    if datum > idag:
        raise Ogiltig("Artikelns datum kan inte vara efter i dag")
    if conn.execute(
            "SELECT 1 FROM artikellank WHERE sammantrade_id = %s AND paragraf IS NOT DISTINCT FROM %s AND url = %s "
            "AND status <> 'aterkallad'", (sid, paragraf, url)).fetchone():
        raise Konflikt("Artikeln är redan länkad här")
    lank_id = conn.execute(
        "INSERT INTO artikellank (sammantrade_id, paragraf, url, titel, kalla, datum, redaktor, skapad) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (sid, paragraf, url, titel, kalla, datum, redaktor, nu or datetime.now(timezone.utc))).fetchone()["id"]
    conn.commit()
    return las(conn, lank_id)


def ta_bort(conn: psycopg.Connection, lank_id: int, anvandare: str) -> None:
    """Redaktören tar bort sitt eget utkast."""
    r = _hamta(conn, lank_id)
    if r["redaktor"] != anvandare:
        raise EjTillatet("Bara den som skrev utkastet kan ta bort det")
    if r["status"] != "utkast":
        raise Konflikt(f"Bara ett utkast kan tas bort, länken är {r['status']}")
    conn.execute("DELETE FROM artikellank WHERE id = %s", (lank_id,))
    conn.commit()


def _godkann(conn: psycopg.Connection, lank_id: int, utgivare: str, fran: str) -> dict:
    r = _hamta(conn, lank_id)
    if r["redaktor"] == utgivare:
        raise EjTillatet("Ingen godkänner sin egen länk")
    if r["status"] != fran:
        raise Konflikt(f"Länken är {r['status']}, inte {fran}")
    return r


def granska(conn: psycopg.Connection, lank_id: int, utgivare: str, nu: datetime | None = None) -> dict:
    _godkann(conn, lank_id, utgivare, "utkast")
    conn.execute("UPDATE artikellank SET status = 'granskad', granskad_av = %s, granskad = %s WHERE id = %s",
                 (utgivare, nu or datetime.now(timezone.utc), lank_id))
    conn.commit()
    return las(conn, lank_id)


def publicera(conn: psycopg.Connection, lank_id: int, utgivare: str, nu: datetime | None = None) -> dict:
    _godkann(conn, lank_id, utgivare, "granskad")
    conn.execute("UPDATE artikellank SET status = 'publicerad', publicerad_av = %s, publicerad = %s WHERE id = %s",
                 (utgivare, nu or datetime.now(timezone.utc), lank_id))
    conn.commit()
    return las(conn, lank_id)


def aterkalla(conn: psycopg.Connection, lank_id: int, data: dict, utgivare: str,
              nu: datetime | None = None) -> dict:
    """En utgivare återkallar en publicerad länk direkt, med motivering."""
    r = _hamta(conn, lank_id)
    if r["status"] != "publicerad":
        raise Konflikt(f"Bara en publicerad länk kan återkallas, den här är {r['status']}")
    motivering = (data.get("motivering") or "").strip()
    if not motivering:
        raise Ogiltig("Ange varför länken återkallas")
    conn.execute(
        "UPDATE artikellank SET status = 'aterkallad', aterkallad_av = %s, aterkallad = %s, aterkallelse = %s "
        "WHERE id = %s", (utgivare, nu or datetime.now(timezone.utc), motivering, lank_id))
    conn.commit()
    return las(conn, lank_id)


def kassera(conn: psycopg.Connection, lank_id: int, data: dict, utgivare: str) -> dict:
    """En utgivare kasserar ett utkast eller en granskad länk som inte ska publiceras."""
    kassering.kassera(conn, "artikellank", _hamta(conn, lank_id), data, utgivare, vad="en granskad länk",
                      uppgiften="länken", konflikt=Konflikt, ogiltig=Ogiltig)
    conn.commit()
    return las(conn, lank_id)


# Läsaren: bara publicerade länkar, nyast artikel först. En länk till en paragraf som inte finns i sammanträdet
# visas inte (#327).

def _publicerade(conn: psycopg.Connection, villkor: str, params: tuple) -> list[dict]:
    rader = conn.execute(
        f"{_SELECT} WHERE a.status = 'publicerad' AND (a.paragraf IS NULL OR b.rubrik IS NOT NULL) "
        f"AND {villkor} ORDER BY a.datum DESC, a.id DESC", params).fetchall()
    return [_ut(r, redaktion=False) for r in satt_rubriker(conn, rader)]


def for_sammantrade(conn: psycopg.Connection, sammantrade_id: int) -> list[dict]:
    """Sammanträdets alla länkar (#273), både de som gäller hela sammanträdet och de som gäller en paragraf.

    En artikel står en gång per adress, även om den är länkad på flera ställen, så att listan stämmer med antalet
    (`antal_per_sammantrade`). `behandlingar` är paragraferna den gäller, i paragrafordning, och tom när den bara
    gäller hela sammanträdet.
    """
    ut: dict[str, dict] = {}
    for lank in _publicerade(conn, "a.sammantrade_id = %s", (sammantrade_id,)):
        forsta = ut.setdefault(lank["url"], lank | {"behandlingar": []})
        if lank["paragraf"] is not None and lank["paragraf"] not in {b["paragraf"] for b in forsta["behandlingar"]}:
            forsta["behandlingar"].append({"paragraf": lank["paragraf"], "rubrik": lank["rubrik"]})
    for lank in ut.values():
        lank["behandlingar"].sort(key=lambda b: b["paragraf"])
    return list(ut.values())


def antal_per_sammantrade(conn: psycopg.Connection, sammantrade_ids: list[int]) -> dict[int, int]:
    """Antalet publicerade artiklar per sammanträde (#273), hela sammanträdet och paragraferna. En artikel räknas en
    gång per adress. Sammanträden utan artiklar saknas i svaret."""
    return {r["sammantrade_id"]: r["n"] for r in conn.execute(
        "SELECT sammantrade_id, count(DISTINCT url) AS n FROM artikellank a "
        "WHERE status = 'publicerad' AND sammantrade_id = ANY(%s) AND (paragraf IS NULL OR EXISTS "
        "(SELECT 1 FROM behandling b WHERE b.sammantrade_id = a.sammantrade_id AND b.paragraf = a.paragraf)) "
        "GROUP BY sammantrade_id", (list(sammantrade_ids),))}


def antal_per_behandling(conn: psycopg.Connection, sammantrade_id: int) -> dict[int, int]:
    """Antalet publicerade artiklar per paragraf i sammanträdet (#273), en gång per adress."""
    return {r["paragraf"]: r["n"] for r in conn.execute(
        "SELECT paragraf, count(DISTINCT url) AS n FROM artikellank "
        "WHERE status = 'publicerad' AND sammantrade_id = %s AND paragraf IS NOT NULL GROUP BY paragraf",
        (sammantrade_id,))}


def for_behandling(conn: psycopg.Connection, sammantrade_id: int, paragraf: int) -> list[dict]:
    return _publicerade(conn, "a.sammantrade_id = %s AND a.paragraf = %s", (sammantrade_id, paragraf))


def for_arende(conn: psycopg.Connection, arende_id: int) -> list[dict]:
    """Länkarna på ärendets behandlingar."""
    return _publicerade(
        conn, "EXISTS (SELECT 1 FROM arende_behandling ab WHERE ab.arende_id = %s "
              "AND ab.sammantrade_id = a.sammantrade_id AND ab.paragraf = a.paragraf)", (arende_id,))
