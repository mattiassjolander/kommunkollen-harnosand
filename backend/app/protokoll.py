"""Protokoll: lagring av hämtade protokoll och läsning av det som tolkats ur dem.

Ett protokoll sparas som plattformens egen kopia med SHA-256. Nytt innehåll under samma
adress blir en ny version. Varje ny version tolkas (se `protokolltolkning`), och sammanträdets
automatiskt tolkade uppgifter ersätts med den nya tolkningen. Sammanträdet behåller sitt id,
så länkar till det fortsätter att fungera.

Hela protokollet är det primära. Ett paragrafprotokoll (omedelbart justerade paragrafer) visas
som sammanträdet tills hela protokollet finns, och protokollet blir då huvudkällan. Ett sammanträde
kan ha flera dokument (#229): paragrafprotokoll och delar av protokollet hänger kvar på sammanträdet,
och behandlingar som bara finns i ett paragrafprotokoll tolkas in med paragrafprotokollet som källa.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict
from datetime import date, datetime

import psycopg
from psycopg.types.json import Jsonb

from . import (arenden, artikellankar, avvikelser, gallande_uppgifter, ledamoter, markningar, protokollavvikelser,
               protokollgranskning, protokollsammanstallning, kalender, kallelseunderlag, sammanslagning, sammantradesplan,
               radval, utelamnanden)
from .gallande_uppgifter import rubrik_matchar, satt_rubriker
from .kallelsepunkter import Kallelsenummer, efter_rattelser
from .partitillhorighet import Gallande
from .rattelser import PARAGRAFEN_FINNS, Publicerade
from .protokolltolkning import Behandling, Narvaro, Tolkning, beslutande_i, beslutande_vid, beslutets_delar, tolka
from .sources.base import Dokument
from .sources.harnosand import ORGAN


def _datum_ur_filnamn(filnamn: str) -> date | None:
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", filnamn)
    try:
        return date(int(m[1]), int(m[2]), int(m[3])) if m else None
    except ValueError:
        return None


def lagra_dokument(
    conn: psycopg.Connection, datakalla_id: str, d: Dokument, korning_id: int, hamtad: datetime
) -> tuple[str, str | None]:
    """Sparar dokumentet och tolkar det. Returnerar ('ny' | 'andrad' | 'oforandrad', fel eller None)."""
    sha = hashlib.sha256(d.innehall).hexdigest()
    senaste = conn.execute(
        "SELECT sha256, version FROM dokument WHERE url = %s ORDER BY version DESC LIMIT 1", (d.url,)
    ).fetchone()
    if senaste is not None and senaste["sha256"] == sha:
        return "oforandrad", None
    if senaste is None and conn.execute("SELECT 1 FROM dokument WHERE sha256 = %s", (sha,)).fetchone():
        return "oforandrad", None  # samma innehåll har publicerats under en annan adress
    version = 1 if senaste is None else senaste["version"] + 1
    dokument_id = conn.execute(
        """
        INSERT INTO dokument (datakalla_id, url, version, filnamn, typ, organ, sha256, storlek, innehall, hamtad, korning_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
        """,
        (datakalla_id, d.url, version, d.filnamn, d.typ, d.organ, sha, len(d.innehall), d.innehall, hamtad, korning_id),
    ).fetchone()["id"]

    t = tolka(d.innehall, d.organ)
    _lagra_tolkning(conn, d, dokument_id, t, hamtad)
    sammanslagning.varna(conn, hamtad)
    fel = None
    if not t.tolkad:
        fel = f"{d.filnamn}: kunde inte tolkas automatiskt ({'; '.join(t.avvikelser)})"
    return ("ny" if version == 1 else "andrad"), fel


def _nyckel(d: Dokument, t: Tolkning) -> tuple[str, date | None]:
    if t.tolkad:
        return (f"{t.datum.isoformat()} {t.starttid}" if t.starttid else t.datum.isoformat()), t.datum
    # Utan tolkning identifieras sammanträdet av filen. Datumet tas ur filnamnet om det går.
    return f"fil:{d.filnamn}", t.datum or _datum_ur_filnamn(d.filnamn)


def tolka_om(conn: psycopg.Connection, tolkad: datetime) -> dict[str, int]:
    """Tolkar om de lagrade protokollen med den nuvarande tolkningen, t.ex. efter att den förbättrats.

    Sammanträdena behåller sina id, så att länkar till dem fortsätter att fungera. Protokollen tolkas först,
    sedan paragrafprotokoll och delar av protokoll, som hängs på protokollets sammanträde (#229). Ett
    sammanträde som då slås ihop med ett annat får en omdirigering dit, och redaktionens beslut följer med (#327).
    `sammanslagning.gjorda(conn, tolkad)` ger sammanslagningarna med sammanfattningar.

    Den senaste versionen av varje dokument tolkas, också paragrafprotokoll som inte hörde till något
    sammanträde före #229. Ett protokoll som inte är huvudkälla i något sammanträde har ersatts och tolkas inte.
    """
    rader = conn.execute(
        """
        SELECT DISTINCT ON (d.url) d.id AS dokument_id, d.url, d.filnamn, d.typ, d.organ, d.innehall,
               s.id, s.nyckel, s.tolkning
        FROM dokument d LEFT JOIN sammantrade s ON s.dokument_id = d.id
        WHERE d.typ IN ('protokoll', 'paragrafprotokoll')
        ORDER BY d.url, d.version DESC
        """
    ).fetchall()
    tolkade = []
    for r in rader:
        d = Dokument(url=r["url"], filnamn=r["filnamn"], typ=r["typ"], organ=r["organ"], innehall=bytes(r["innehall"]))
        t = tolka(d.innehall, d.organ)
        roll = _roll(d, t)
        if roll == "protokoll" and r["id"] is None and not _ar_bidokument(conn, r["dokument_id"]):
            continue  # ett protokoll som har ersatts
        tolkade.append((r, d, t, roll))
    # Protokollen först, i sammanträdenas ordning, så att de behåller sina id.
    tolkade.sort(key=lambda x: (x[3] != "protokoll", x[0]["id"] is None, x[0]["id"] or 0, x[0]["dokument_id"]))
    antal = {"sammantraden": sum(1 for x in tolkade if x[0]["id"] is not None), "nu_tolkade": 0, "nu_ej_tolkade": 0}
    for r, d, t, roll in tolkade:
        if roll == "protokoll" and r["id"] is not None:
            nyckel, _ = _nyckel(d, t)
            if nyckel != r["nyckel"]:
                annat = conn.execute(
                    "SELECT id FROM sammantrade WHERE organ = %s AND nyckel = %s", (d.organ, nyckel)
                ).fetchone()
                if annat is None:
                    conn.execute("UPDATE sammantrade SET nyckel = %s WHERE id = %s", (nyckel, r["id"]))
                elif annat["id"] != r["id"]:
                    # Sammanträdet finns redan, ur ett annat dokument. Vilket som gäller avgör _lagra_tolkning.
                    sammanslagning.sla_ihop(conn, r["id"], annat["id"], tolkad)
        _lagra_tolkning(conn, d, r["dokument_id"], t, tolkad)
        if r["id"] is None:
            continue
        if t.tolkad and r["tolkning"] == "ej_tolkad":
            antal["nu_tolkade"] += 1
        elif not t.tolkad and r["tolkning"] == "tolkad":
            antal["nu_ej_tolkade"] += 1
    sammanslagning.varna(conn, tolkad)
    antal["sammanslagna"] = len(sammanslagning.gjorda(conn, tolkad))
    return antal


# Ett sammanträde med flera dokument (#229)


def _roll(d: Dokument, t: Tolkning) -> str:
    """Dokumentets roll i sammanträdet: protokollet, ett paragrafprotokoll eller en del av protokollet."""
    if d.typ == "paragrafprotokoll":
        return "paragrafprotokoll"
    return "del" if t.delvis else "protokoll"


def _ar_bidokument(conn: psycopg.Connection, dokument_id: int) -> bool:
    return conn.execute("SELECT 1 FROM sammantradesdokument WHERE dokument_id = %s", (dokument_id,)).fetchone() is not None


def _egen(conn: psycopg.Connection, d: Dokument) -> dict | None:
    """Sammanträdet där dokumentet, eller en tidigare version av det (samma adress), är huvudkällan."""
    return conn.execute(
        "SELECT s.id, s.plan_nyckel FROM sammantrade s JOIN dokument x ON x.id = s.dokument_id WHERE x.url = %s",
        (d.url,),
    ).fetchone()


def _dagens(conn: psycopg.Connection, organ: str, datum: date, utom: int | None) -> list[dict]:
    """Organets sammanträden ett datum: med ett dokument, eller planerade. Ett inställt eller borttaget
    planerat sammanträde utan dokument räknas inte."""
    return conn.execute(
        """
        SELECT s.id, sd.roll FROM sammantrade s LEFT JOIN sammantradesdokument sd ON sd.dokument_id = s.dokument_id
        WHERE s.organ = %s AND coalesce(s.datum, s.plan_datum) = %s AND s.id IS DISTINCT FROM %s
          AND (s.dokument_id IS NOT NULL OR s.plan_status = 'planerat')
        ORDER BY s.id
        """,
        (organ, datum, utom),
    ).fetchall()


def _sammantrade_for_protokoll(conn: psycopg.Connection, organ: str, nyckel: str, datum: date | None,
                               starttid: str | None) -> int | None:
    """Det befintliga sammanträde ett protokoll hör till, när det inte har samma nyckel: det planerade
    sammanträdet, eller ett sammanträde där ett paragrafprotokoll eller en del av protokollet kom först och
    som är organets enda den dagen (#229)."""
    if conn.execute("SELECT 1 FROM sammantrade WHERE organ = %s AND nyckel = %s", (organ, nyckel)).fetchone():
        return None
    if (planerat := sammantradesplan.planerat_for_protokoll(conn, organ, datum, starttid)) is not None:
        return planerat
    if datum is None:
        return None
    dagens = _dagens(conn, organ, datum, None)
    if len(dagens) == 1 and dagens[0]["roll"] in ("paragrafprotokoll", "del"):
        return dagens[0]["id"]
    return None


def _sammantrade_for_bidokument(conn: psycopg.Connection, d: Dokument, t: Tolkning, nyckel: str,
                                datum: date | None, egen: dict | None) -> tuple[int | None, str | None]:
    """Sammanträdet som ett paragrafprotokoll eller en del av protokollet hängs på (#229), och en avvikelse
    när det inte går att avgöra.

    Regeln gissar inte. Dokumentet hör till sammanträdet med samma organ och nyckel (datum och starttid), annars
    till organets sammanträde samma datum om det finns exakt ett. Ett planerat sammanträde räknas. Finns flera
    samma dag förblir dokumentet ett eget sammanträde, med en avvikelse som redaktionen kan lösa."""
    # Dokumentets eget sammanträde räknas inte, om det inte också är ett planerat sammanträde.
    utom = egen["id"] if egen is not None and egen["plan_nyckel"] is None else None
    if t.tolkad and (r := conn.execute(
        "SELECT id FROM sammantrade WHERE organ = %s AND nyckel = %s AND id IS DISTINCT FROM %s",
        (d.organ, nyckel, utom),
    ).fetchone()):
        return r["id"], None
    if datum is None:
        return None, None
    dagens = _dagens(conn, d.organ, datum, utom)
    if len(dagens) == 1:
        return dagens[0]["id"], None
    if len(dagens) > 1:
        return None, (f"Organet har {len(dagens)} sammanträden {datum.isoformat()}, så dokumentet har inte "
                      "kopplats till något av dem")
    return None, None


def _koppla(conn: psycopg.Connection, sammantrade_id: int, d: Dokument, dokument_id: int, roll: str,
            t: Tolkning) -> None:
    """Dokumentet hör till sammanträdet, i stället för tidigare versioner av det (samma adress)."""
    conn.execute("DELETE FROM sammantradesdokument WHERE dokument_id IN "
                 "(SELECT id FROM dokument WHERE url = %s AND id <> %s)", (d.url, dokument_id))
    sidor, av_sidor = t.delvis if roll == "del" and t.delvis else (None, None)
    conn.execute(
        """
        INSERT INTO sammantradesdokument (dokument_id, sammantrade_id, roll, paragrafer, sidor, av_sidor)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (dokument_id) DO UPDATE SET sammantrade_id = EXCLUDED.sammantrade_id, roll = EXCLUDED.roll,
            paragrafer = EXCLUDED.paragrafer, sidor = EXCLUDED.sidor, av_sidor = EXCLUDED.av_sidor
        """,
        (dokument_id, sammantrade_id, roll,
         sorted({b.paragraf for b in t.behandlingar}) if roll == "paragrafprotokoll" else [], sidor, av_sidor),
    )


def _bidokument(conn: psycopg.Connection, sammantrade_id: int) -> None:
    """Behandlingarna som bara finns i sammanträdets paragrafprotokoll, med närvaron i paragrafprotokollet (#229).

    Huvudkällan gäller för en paragraf som finns i den, och paragrafprotokollet blir då bara en länk. Innehållet
    jämförs inte. Behandlingarna ordnas efter paragraf bland huvudkällans."""
    conn.execute("DELETE FROM behandling WHERE sammantrade_id = %s AND dokument_id IS NOT NULL", (sammantrade_id,))
    conn.execute("DELETE FROM dokumentnarvaro WHERE sammantrade_id = %s", (sammantrade_id,))
    rader = conn.execute(
        """
        SELECT d.id, d.innehall, d.organ FROM sammantradesdokument sd
        JOIN dokument d ON d.id = sd.dokument_id JOIN sammantrade s ON s.id = sd.sammantrade_id
        WHERE sd.sammantrade_id = %s AND sd.roll = 'paragrafprotokoll' AND sd.dokument_id <> s.dokument_id
        ORDER BY d.id
        """,
        (sammantrade_id,),
    ).fetchall()
    if not rader:
        return
    ordning: list[tuple[int, int | None, Behandling | None, int | None]] = [
        (r["paragraf"], r["id"], None, None) for r in conn.execute(
            "SELECT id, paragraf FROM behandling WHERE sammantrade_id = %s ORDER BY ordning", (sammantrade_id,))]
    har = {p for p, *_ in ordning}
    for r in rader:
        t = tolka(bytes(r["innehall"]), r["organ"])
        egna = [b for b in t.behandlingar if b.paragraf not in har]
        if not egna:
            continue
        har |= {b.paragraf for b in egna}
        for b in egna:
            # Efter huvudkällans sista behandling med ett lägre nummer.
            plats = max((i + 1 for i, x in enumerate(ordning) if x[0] < b.paragraf), default=0)
            ordning.insert(plats, (b.paragraf, None, b, r["id"]))
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO dokumentnarvaro (sammantrade_id, dokument_id, ordning, namn, parti, roll, kategori,
                                             tjanstgor_for, tjanstgor_for_parti, paragrafer, jav, tom_plats)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [(sammantrade_id, r["id"], i, n.namn, n.parti, n.roll, n.kategori, n.tjanstgor_for,
                  n.tjanstgor_for_parti, n.paragrafer, n.jav, n.tom_plats) for i, n in enumerate(t.narvaro)],
            )
        ledamoter.registrera(conn, (n.namn for n in t.narvaro if n.kategori != "ovrig"))
    for i, (_, behandling_id, b, dokument_id) in enumerate(ordning):
        if b is None:
            conn.execute("UPDATE behandling SET ordning = %s WHERE id = %s", (i, behandling_id))
        else:
            _lagra_behandling(conn, sammantrade_id, i, b, dokument_id)


def _lagra_tolkning(conn: psycopg.Connection, d: Dokument, dokument_id: int, t: Tolkning, tolkad: datetime) -> None:
    roll = _roll(d, t)
    nyckel, datum = _nyckel(d, t)
    egen = _egen(conn, d)
    avvikelser = list(t.avvikelser)
    if roll == "protokoll":
        # Ett protokoll för ett planerat sammanträde kopplas till det i stället för att skapa ett nytt.
        mal = _sammantrade_for_protokoll(conn, d.organ, nyckel, datum, t.starttid)
    else:
        mal, avvikelse = _sammantrade_for_bidokument(conn, d, t, nyckel, datum, egen)
        if avvikelse:
            avvikelser.append(avvikelse)
        huvud = conn.execute(
            "SELECT x.url FROM sammantrade s JOIN dokument x ON x.id = s.dokument_id WHERE s.id = %s", (mal,)
        ).fetchone() if mal is not None else None
        if huvud is not None and huvud["url"] != d.url:
            # Sammanträdet har redan en huvudkälla: dokumentet hängs på det.
            if egen is not None and egen["id"] != mal:
                sammanslagning.sla_ihop(conn, egen["id"], mal, tolkad)
            _koppla(conn, mal, d, dokument_id, roll, t)
            _bidokument(conn, mal)
            protokollgranskning.efter_tolkning(conn, mal, tolkad)
            return
        if mal is None and egen is not None:
            mal = egen["id"]  # dokumentet förblir ett eget sammanträde
    if mal is not None:
        if egen is not None and egen["id"] != mal:
            sammanslagning.sla_ihop(conn, egen["id"], mal, tolkad)
        if not conn.execute("SELECT 1 FROM sammantrade WHERE organ = %s AND nyckel = %s", (d.organ, nyckel)).fetchone():
            conn.execute("UPDATE sammantrade SET nyckel = %s WHERE id = %s", (nyckel, mal))
    fore = conn.execute(
        """
        SELECT s.dokument_id, x.url, sd.roll FROM sammantrade s
        LEFT JOIN dokument x ON x.id = s.dokument_id LEFT JOIN sammantradesdokument sd ON sd.dokument_id = s.dokument_id
        WHERE s.organ = %s AND s.nyckel = %s
        """,
        (d.organ, nyckel),
    ).fetchone()
    sammantrade_id = conn.execute(
        """
        INSERT INTO sammantrade (organ, nyckel, datum, starttid, sluttid, plats, dokument_id, tolkning, avvikelser, tolkad,
                                 ocr, ocr_paragrafer, olasta_paragrafer)
        VALUES (%(organ)s, %(nyckel)s, %(datum)s, %(starttid)s, %(sluttid)s, %(plats)s, %(dokument_id)s,
                %(tolkning)s, %(avvikelser)s, %(tolkad)s, %(ocr)s, %(ocr_paragrafer)s, %(olasta_paragrafer)s)
        ON CONFLICT (organ, nyckel) DO UPDATE SET
            datum = EXCLUDED.datum, starttid = EXCLUDED.starttid, sluttid = EXCLUDED.sluttid, plats = EXCLUDED.plats,
            dokument_id = EXCLUDED.dokument_id, tolkning = EXCLUDED.tolkning, avvikelser = EXCLUDED.avvikelser,
            tolkad = EXCLUDED.tolkad, ocr = EXCLUDED.ocr, ocr_paragrafer = EXCLUDED.ocr_paragrafer,
            olasta_paragrafer = EXCLUDED.olasta_paragrafer
        RETURNING id
        """,
        {"organ": d.organ, "nyckel": nyckel, "datum": datum, "starttid": t.starttid, "sluttid": t.sluttid,
         "plats": t.plats, "dokument_id": dokument_id, "tolkning": "tolkad" if t.tolkad else "ej_tolkad",
         "avvikelser": Jsonb(avvikelser), "tolkad": tolkad, "ocr": t.ocr,
         "ocr_paragrafer": t.ocr_paragrafer,
         # Ett paragrafprotokoll har bara en del av paragraferna, så där saknas inget (#358).
         "olasta_paragrafer": Jsonb([asdict(p) for p in t.olasta_paragrafer] if roll == "protokoll" else [])},
    ).fetchone()["id"]
    if fore is not None and fore["dokument_id"] is not None and fore["dokument_id"] != dokument_id:
        # Den tidigare huvudkällan: ett paragrafprotokoll eller en del av protokollet hänger kvar på sammanträdet.
        # Ett ersatt protokoll gör det inte.
        if fore["url"] == d.url or fore["roll"] in (None, "protokoll"):
            conn.execute("DELETE FROM sammantradesdokument WHERE dokument_id = %s", (fore["dokument_id"],))
    _koppla(conn, sammantrade_id, d, dokument_id, roll, t)
    # Planen kopplades kanske till dagens enda protokoll, och det här passar den bättre i tid (#107).
    sammantradesplan.koppla_om(conn, sammantrade_id)
    conn.execute("DELETE FROM narvaro WHERE sammantrade_id = %s", (sammantrade_id,))
    conn.execute("DELETE FROM behandling WHERE sammantrade_id = %s", (sammantrade_id,))
    conn.execute("DELETE FROM sittning WHERE sammantrade_id = %s", (sammantrade_id,))
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO sittning (sammantrade_id, ordning, plats, starttid, sluttid, paragrafer, delegation)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            [(sammantrade_id, i, x.plats, x.starttid, x.sluttid, x.paragrafer, x.delegation)
             for i, x in enumerate(t.sittningar)],
        )
        cur.executemany(
            """
            INSERT INTO narvaro (sammantrade_id, ordning, namn, parti, roll, kategori, tjanstgor_for,
                                 tjanstgor_for_parti, paragrafer, jav, tom_plats)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [(sammantrade_id, i, n.namn, n.parti, n.roll, n.kategori, n.tjanstgor_for, n.tjanstgor_for_parti,
              n.paragrafer, n.jav, n.tom_plats) for i, n in enumerate(t.narvaro)],
        )
    for i, b in enumerate(t.behandlingar):
        _lagra_behandling(conn, sammantrade_id, i, b)
    _bidokument(conn, sammantrade_id)
    ledamoter.registrera(conn, (n.namn for n in t.narvaro if n.kategori != "ovrig"))
    protokollavvikelser.lagra(conn, sammantrade_id, dokument_id, d.typ, t.kontroller, tolkad)
    # En granskning upphör om tolkningen ändrade någon uppgift (#176).
    protokollgranskning.efter_tolkning(conn, sammantrade_id, tolkad)


def _lagra_behandling(conn: psycopg.Connection, sammantrade_id: int, ordning: int, b: Behandling,
                      dokument_id: int | None = None) -> None:
    behandling_id = conn.execute(
        """
        INSERT INTO behandling (sammantrade_id, ordning, paragraf, rubrik, rubrik_ur_arendelistan, diarienummer, beslut,
                                paragraftext, propositionsordning, motionarer, dokument_id, olasta_tabeller, sekretess)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
        """,
        (sammantrade_id, ordning, b.paragraf, b.rubrik, b.rubrik_ur_arendelistan, b.diarienummer, b.beslut,
         b.paragraftext, b.propositionsordning, Jsonb([{"namn": n, "parti": p} for n, p in b.motionarer]),
         dokument_id, b.olasta_tabeller, b.sekretess),
    ).fetchone()["id"]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO yrkande (behandling_id, ordning, text, personer, inledning, att_satser)"
            " VALUES (%s, %s, %s, %s, %s, %s)",
            [(behandling_id, i, y.text, Jsonb([{"namn": n, "parti": p} for n, p in y.personer]), y.inledning,
              y.att_satser)
             for i, y in enumerate(b.yrkanden)],
        )
        cur.executemany(
            "INSERT INTO aterremisskal (behandling_id, ordning, text, personer) VALUES (%s, %s, %s, %s)",
            [(behandling_id, i, s.text, Jsonb([{"namn": n, "parti": p} for n, p in s.personer]))
             for i, s in enumerate(b.skal)],
        )
        cur.executemany(
            "INSERT INTO reservation (behandling_id, ordning, text, personer, partier) VALUES (%s, %s, %s, %s, %s)",
            [(behandling_id, i, r.text, Jsonb([{"namn": n, "parti": p} for n, p in r.personer]), r.partier)
             for i, r in enumerate(b.reservationer)],
        )
        cur.executemany(
            "INSERT INTO hanvisning (behandling_id, ordning, organ, datum, paragraf, text) VALUES (%s, %s, %s, %s, %s, %s)",
            [(behandling_id, i, h.organ, h.datum, h.paragraf, h.text) for i, h in enumerate(b.hanvisningar)],
        )
    for i, v in enumerate(b.voteringar):
        votering_id = conn.execute(
            """
            INSERT INTO votering (behandling_id, ordning, ja_forslag, nej_forslag, ja, nej, avstar, franvarande,
                                  resultat, vinnare)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
            """,
            (behandling_id, i, v.ja_forslag, v.nej_forslag, v.ja, v.nej, v.avstar, v.franvarande, v.resultat,
             v.vinnare),
        ).fetchone()["id"]
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO rost (votering_id, ordning, namn, parti, rost, ersatt, ersatt_parti)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                [(votering_id, k, r.namn, r.parti, r.rost, r.ersatt, r.ersatt_parti) for k, r in enumerate(v.roster)],
            )


# Läsning

_SAMMANTRADE = f"""
    SELECT s.id, s.organ, s.datum, s.starttid, s.sluttid, s.plats, s.tolkning, s.avvikelser, s.kallelse_avvikelser,
           s.tolkad, s.ocr, s.ocr_paragrafer, s.olasta_paragrafer, d.id AS dokument_id, d.url AS dokument_url, d.filnamn, d.typ AS dokument_typ,
           d.version AS dokument_version,
           d.sha256, d.storlek, d.hamtad, d.datakalla_id, k.titel AS datakalla_titel,
           (SELECT count(*) FROM behandling b WHERE b.sammantrade_id = s.id
               AND {radval.inte_skuggrad('b')}) AS antal_behandlingar,
           (SELECT min(paragraf) FROM behandling b WHERE b.sammantrade_id = s.id) AS forsta_paragraf,
           (SELECT max(paragraf) FROM behandling b WHERE b.sammantrade_id = s.id) AS sista_paragraf,
           (SELECT count(*) FROM rattelse r WHERE r.sammantrade_id = s.id AND r.status = 'publicerad'
              AND r.felet_i = 'protokollet' AND {PARAGRAFEN_FINNS}) AS felaktigheter,
           (SELECT g.granskad FROM protokollgranskning g
            WHERE g.sammantrade_id = s.id AND g.status = 'gallande') AS granskad
    FROM sammantrade s
    JOIN dokument d ON d.id = s.dokument_id
    JOIN datakalla k ON k.id = d.datakalla_id
"""


def _sammantrade(rad: dict) -> dict:
    organ = ORGAN.get(rad["organ"])
    return {
        "id": rad["id"],
        "organ": {"id": rad["organ"], "namn": organ.namn if organ else rad["organ"]},
        "datum": rad["datum"],
        "starttid": rad["starttid"],
        "sluttid": rad["sluttid"],
        "plats": rad["plats"],
        "tolkning": rad["tolkning"],
        # Protokollets avvikelser är strängar i databasen, kallelsens objekt med en länk (#121).
        "avvikelser": [avvikelser.objekt(a) for a in rad["avvikelser"] + rad["kallelse_avvikelser"]],
        "ocr": rad["ocr"],
        "antal_behandlingar": rad["antal_behandlingar"],
        "paragrafer": [rad["forsta_paragraf"], rad["sista_paragraf"]] if rad["forsta_paragraf"] is not None else None,
        # Publicerade rättelser av fel i själva protokollet (#74): protokollet "Innehåller felaktigheter".
        "felaktigheter": rad["felaktigheter"],
        # Datumet då redaktionen granskade protokollet (#176), eller None. Vem som granskade visas inte.
        "granskad": rad["granskad"].astimezone(kalender.TZ).date() if rad["granskad"] else None,
        "protokoll": {
            "dokument_id": rad["dokument_id"],
            "url": rad["dokument_url"],
            # None när kopian inte lämnas ut (`utelamnanden`). Källan är då kommunens protokoll.
            "kopia": _kopia(rad["dokument_id"], rad["organ"], rad["datum"], rad["filnamn"]),
            "filnamn": rad["filnamn"],
            "typ": rad["dokument_typ"],
            "version": rad["dokument_version"],
            "sha256": rad["sha256"],
            "storlek": rad["storlek"],
            "hamtad": rad["hamtad"],
            "tolkad": rad["tolkad"],
            "datakalla": {"id": rad["datakalla_id"], "titel": rad["datakalla_titel"]},
        },
    }


def lista_sammantraden(conn: psycopg.Connection, organ: str | None = None, ar: int | None = None) -> list[dict]:
    rader = conn.execute(
        f"{_SAMMANTRADE} WHERE (%(organ)s::text IS NULL OR s.organ = %(organ)s) "
        "AND (%(ar)s::int IS NULL OR extract(year FROM s.datum) = %(ar)s) "
        "ORDER BY s.datum DESC NULLS LAST, s.starttid DESC NULLS LAST, s.id DESC",
        {"organ": organ, "ar": ar},
    ).fetchall()
    # Den kompakta sammanställningen (#195), räknad för alla sammanträden på en gång.
    sammanstallningar = protokollsammanstallning.for_sammantraden(conn, rader, kompakta=True)
    # Publicerade tidningsartiklar (#273), en gång per adress. De är inte en märkning och står utanför sammanställningen.
    artiklar = artikellankar.antal_per_sammantrade(conn, [r["id"] for r in rader])
    return [_sammantrade(r) | {"sammanstallning": sammanstallningar[r["id"]], "tidningsartiklar": artiklar.get(r["id"], 0)}
            for r in rader]


SOKTRAFFAR = 200


def sok_behandlingar(
    conn: psycopg.Connection, q: str, organ: str | None = None, ar: int | None = None, datum: date | None = None
) -> dict:
    """Behandlingar vars rubrik (rättad eller tolkad) eller diarienummer innehåller söktexten, senaste först."""
    monster = "%" + q.strip().replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
    rader = conn.execute(
        f"""
        SELECT b.paragraf, b.rubrik, d.diarienummer, d.ur_kallelsen, s.id AS sammantrade_id, s.organ, s.datum,
               s.tolkning, count(*) OVER () AS antal
        FROM behandling b JOIN sammantrade s ON s.id = b.sammantrade_id
        LEFT JOIN kallelse_diarienummer kd ON kd.sammantrade_id = b.sammantrade_id AND kd.paragraf = b.paragraf
        -- Protokollets diarienummer, annars kallelsens (#109).
        CROSS JOIN LATERAL (SELECT CASE WHEN cardinality(b.diarienummer) = 0 AND kd.diarienummer IS NOT NULL
                                        THEN kd.diarienummer ELSE b.diarienummer END AS diarienummer,
                                   cardinality(b.diarienummer) = 0 AND kd.diarienummer IS NOT NULL AS ur_kallelsen) d
        WHERE ({rubrik_matchar("ILIKE", "m")} OR EXISTS (SELECT 1 FROM unnest(d.diarienummer) dnr WHERE dnr ILIKE %(m)s))
          AND (%(organ)s::text IS NULL OR s.organ = %(organ)s)
          AND (%(ar)s::int IS NULL OR extract(year FROM s.datum) = %(ar)s)
          AND (%(datum)s::date IS NULL OR s.datum = %(datum)s)
          AND {radval.inte_skuggrad('b')}
        ORDER BY s.datum DESC NULLS LAST, s.id DESC, b.ordning
        LIMIT %(grans)s
        """,
        {"m": monster, "organ": organ, "ar": ar, "datum": datum, "grans": SOKTRAFFAR},
    ).fetchall()
    return {
        "antal": rader[0]["antal"] if rader else 0,
        "traffar": [
            {
                "paragraf": r["paragraf"], "rubrik": r["rubrik"], "diarienummer": r["diarienummer"],
                "diarienummer_ur_kallelsen": r["ur_kallelsen"],
                "sammantrade": {
                    "id": r["sammantrade_id"], "datum": r["datum"], "tolkning": r["tolkning"],
                    "organ": {"id": r["organ"], "namn": ORGAN[r["organ"]].namn if r["organ"] in ORGAN else r["organ"]},
                },
            }
            for r in satt_rubriker(conn, rader)
        ],
    }


def _person(n: dict) -> dict:
    return {
        "ledamot_id": n["person"] if n["kategori"] != "ovrig" else None,
        "namn": n["namn"], "parti": n["parti"], "roll": n["roll"], "kategori": n["kategori"],
        "tjanstgor_for": n["tjanstgor_for"], "paragrafer": n["paragrafer"], "jav": n["jav"],
        **({"tom_plats": True} if n["tom_plats"] else {}),  # "Tom plats för Namn" (#165)
        # Varför partiet inte är det som närvarolistan anger (gallande_uppgifter.py).
        **{k: n[k] for k in ("rattelser", "partitillhorighet", "parti_harlett") if k in n},
    }


def _las_narvaro(conn: psycopg.Connection, sammantrade_id: int, dokument_id: int | None = None) -> list[dict]:
    """Sammanträdets närvaro, eller närvaron i ett paragrafprotokoll som behandlingar hämtats ur (#229)."""
    return gallande_uppgifter.narvaro(conn, sammantrade=sammantrade_id, dokument=dokument_id, ovriga=True, harled=True)


def _enligt(regel, narvaro: list[dict], paragrafer) -> list[dict]:
    """Personerna som tolkningens regel (beslutande_i eller beslutande_vid) väljer för paragraferna."""
    rader = [Narvaro(namn=n["namn"], parti=n["parti"], roll=n["roll"], kategori=n["kategori"],
                     paragrafer=n["paragrafer"], jav=n["jav"]) for n in narvaro]
    valda = {id(n) for n in regel(rader, paragrafer)}
    return [_person(n) for n, rad in zip(narvaro, rader) if id(rad) in valda]


def _paragraftext(paragrafer: list[int]) -> str:
    return f"§ {paragrafer[0]}" if len(paragrafer) == 1 else "§§ " + ", ".join(map(str, paragrafer))


def _lanktext(roll: str, paragrafer: list[int] | None = None, sidor: int | None = None,
              av_sidor: int | None = None) -> str:
    """Länktexten för ett av sammanträdets dokument (#229): "Protokoll", "Paragrafprotokoll § 155" eller
    "Protokoll, sida 1 av 58"."""
    if roll == "paragrafprotokoll":
        return f"Paragrafprotokoll {_paragraftext(paragrafer)}" if paragrafer else "Paragrafprotokoll"
    if roll == "del" and sidor and av_sidor:
        return f"Protokoll, sida {'1' if sidor == 1 else f'1–{sidor}'} av {av_sidor}"
    return "Protokoll"


_DOKUMENT = """
    SELECT sd.sammantrade_id, sd.roll, sd.paragrafer, sd.sidor, sd.av_sidor, d.id AS dokument_id, d.url, d.filnamn,
           d.typ, d.version, d.sha256, d.storlek, d.hamtad, d.datakalla_id, k.titel AS datakalla_titel,
           d.id = s.dokument_id AS huvudkalla, s.tolkad, s.organ, s.datum
    FROM sammantradesdokument sd
    JOIN dokument d ON d.id = sd.dokument_id
    JOIN sammantrade s ON s.id = sd.sammantrade_id
    JOIN datakalla k ON k.id = d.datakalla_id
"""


def _kopia(dokument_id: int, organ: str, datum: date | None, filnamn: str) -> str | None:
    return None if utelamnanden.utan_kopia(organ, datum, filnamn) else f"/api/dokument/{dokument_id}"


def _med_utelamnad(b: dict, sammantrade: dict) -> dict:
    """Paragrafen visas utan sin text, med en länk till kommunens protokoll (`utelamnanden`)."""
    if b["paragraf"] in utelamnanden.utelamnade(sammantrade["organ"], sammantrade["datum"]):
        b["text_utelamnad"] = True
    return b


def _dokument(r: dict) -> dict:
    return {
        "dokument_id": r["dokument_id"],
        "text": _lanktext(r["roll"], r["paragrafer"], r["sidor"], r["av_sidor"]),
        "roll": r["roll"],
        "huvudkalla": r["huvudkalla"],
        "url": r["url"],
        "kopia": _kopia(r["dokument_id"], r["organ"], r["datum"], r["filnamn"]),
        "filnamn": r["filnamn"],
        "typ": r["typ"],
        "version": r["version"],
        "sha256": r["sha256"],
        "storlek": r["storlek"],
        "hamtad": r["hamtad"],
        "tolkad": r["tolkad"],
        "datakalla": {"id": r["datakalla_id"], "titel": r["datakalla_titel"]},
    }


def dokument_for(conn: psycopg.Connection, sammantrade_id: int) -> list[dict]:
    """Sammanträdets dokument (#229): huvudkällan först, sedan paragrafprotokollen och delarna av protokollet."""
    return [_dokument(r) for r in conn.execute(
        f"{_DOKUMENT} WHERE sd.sammantrade_id = %s ORDER BY d.id = s.dokument_id DESC, sd.roll = 'del', d.id",
        (sammantrade_id,))]


def _behandling(r: dict) -> dict:
    ut = {"paragraf": r["paragraf"], "rubrik": r["rubrik"], "diarienummer": r["diarienummer"], "beslut": r["beslut"]}
    if r.get("dokument_id"):
        # Behandlingen finns bara i ett paragrafprotokoll (#229).
        ut["dokument"] = {"dokument_id": r["dokument_id"],
                          "text": _lanktext(r.get("dokument_roll") or "paragrafprotokoll", r.get("dokument_paragrafer"))}
    if r.get("rubrik_ur_arendelistan"):
        ut["rubrik_ur_arendelistan"] = True
    if r.get("paragraftext"):
        ut["paragraftext"] = r["paragraftext"]
    if r.get("sekretess"):
        ut["sekretess"] = True  # beslutet saknas i protokollet eftersom ärendet omfattas av sekretess (#355)
    for k in ("antal_voteringar", "antal_reservationer"):
        if k in r:
            ut[k] = r[k]
    return ut


def olasta_tabeller(b: dict, rattad: dict, url: str | None) -> list[dict]:
    """Tabellerna i beslutet som inte kunde läsas ut säkert (#321): sidan i PDF:en och länken till den. Inga när
    redaktionen har rättat beslutet, eftersom texten då är redaktionens."""
    if "beslut" in (rattad.get("rattelser") or {}):
        return []
    return [{"sida": s, "url": f"{url}#page={s}" if url else None} for s in b.get("olasta_tabeller") or []]


def olasta_paragrafer(sammantrade: dict, funna: set[int]) -> list[dict]:
    """Paragraferna i protokollets ärendelista som inte kunde läsas (#358), med en länk till sidan i kommunens PDF.
    En paragraf som finns i ett paragrafprotokoll räknas inte."""
    url = sammantrade["dokument_url"]
    return [p | {"url": f"{url}#page={p['sida']}" if p["sida"] else url}
            for p in sammantrade["olasta_paragrafer"] if p["paragraf"] not in funna]


def protokoll_for(conn: psycopg.Connection, sammantrade_ids: list[int]) -> dict[int, dict | None]:
    """Protokollet (originalet och plattformens kopia) per sammanträde, None för ett sammanträde utan protokoll."""
    return {r["id"]: _sammantrade(r)["protokoll"]
            for r in conn.execute(f"{_SAMMANTRADE} WHERE s.id = ANY(%s)", (list(sammantrade_ids),))}


def _las_sittningar(conn: psycopg.Connection, sammantrade_id: int) -> list[dict]:
    return conn.execute(
        "SELECT plats, starttid, sluttid, paragrafer, delegation FROM sittning WHERE sammantrade_id = %s ORDER BY ordning",
        (sammantrade_id,)).fetchall()


def las_sammantrade(conn: psycopg.Connection, sammantrade_id: int) -> dict | None:
    rad = conn.execute(f"{_SAMMANTRADE} WHERE s.id = %s", (sammantrade_id,)).fetchone()
    if rad is None:
        return None
    behandlingar = conn.execute(
        f"""
        SELECT b.*, (SELECT count(*) FROM votering v WHERE v.behandling_id = b.id) AS antal_voteringar,
               (SELECT count(*) FROM reservation r WHERE r.behandling_id = b.id) AS antal_reservationer,
               sd.roll AS dokument_roll, sd.paragrafer AS dokument_paragrafer
        FROM behandling b LEFT JOIN sammantradesdokument sd ON sd.dokument_id = b.dokument_id
        WHERE b.sammantrade_id = %s AND {radval.inte_skuggrad('b')} ORDER BY b.ordning
        """,
        (sammantrade_id,),
    ).fetchall()
    narvaro = _las_narvaro(conn, sammantrade_id)
    pub = Publicerade(conn, [sammantrade_id])
    kn = Kallelsenummer(conn, [sammantrade_id])
    rattade = [efter_rattelser(pub.behandling(sammantrade_id, kn.satt(sammantrade_id, _med_utelamnad(_behandling(b), rad))))
               for b in behandlingar]
    _med_markningar(conn, sammantrade_id, behandlingar, rattade)
    # Publicerade tidningsartiklar per paragraf och för hela sammanträdet (#273).
    artiklar = artikellankar.antal_per_behandling(conn, sammantrade_id)
    # Underlaget ur kallelsen på punktens sida (#314), för de paragrafer som paras ihop med en punkt.
    underlag = kallelseunderlag.underlag_per_paragraf(conn, sammantrade_id)
    for r in rattade:
        r["tidningsartiklar"] = artiklar.get(r["paragraf"], 0)
        r["underlag"] = underlag.get(r["paragraf"])
        if r["paragraf"] in rad["ocr_paragrafer"]:
            r["ocr"] = True  # paragrafen, eller en del av den, är läst ur en bild (#358)
        r |= beslutets_delar(r["beslut"])  # efter rättelserna (#296)
    dokumentens_url = {d["dokument_id"]: d["url"] for d in dokument_for(conn, sammantrade_id)}
    for b, r in zip(behandlingar, rattade):
        url = dokumentens_url.get(b["dokument_id"]) if b["dokument_id"] else rad["dokument_url"]
        r["olasta_tabeller"] = olasta_tabeller(b, r, url)
    return _sammantrade(rad) | {
        "tidningsartiklar": artikellankar.antal_per_sammantrade(conn, [sammantrade_id]).get(sammantrade_id, 0),
        "narvaro": [_person(n) for n in narvaro],
        # Bara när protokollet har flera sittningar (#85): var och en med sina beslutande.
        "sittningar": [
            {"nummer": i + 1} | x | {"beslutande": _enligt(beslutande_i, narvaro, x["paragrafer"])}
            for i, x in enumerate(_las_sittningar(conn, sammantrade_id))
        ],
        "behandlingar": rattade,
        "olasta_paragrafer": olasta_paragrafer(rad, {b["paragraf"] for b in behandlingar}),
        "sammanstallning": protokollsammanstallning.for_sammantraden(conn, [rad])[sammantrade_id],
        # Alla sammanträdets dokument (#229): protokollet, paragrafprotokoll och delar av protokollet.
        "dokument": dokument_for(conn, sammantrade_id),
    }


def _med_markningar(conn: psycopg.Connection, sammantrade_id: int, rader: list[dict], rattade: list[dict]) -> None:
    """Märkningarna (#162) på de rättade behandlingarna, räknade med de rättade besluten och typerna."""
    per = markningar.berakna(conn, [
        {"id": b["id"], "sammantrade_id": sammantrade_id, "paragraf": r["paragraf"], "beslut": r["beslut"],
         "typ": r.get("typ")} for b, r in zip(rader, rattade)])
    for b, r in zip(rader, rattade):
        r["markningar"] = per.get(b["id"], [])


def las_behandling(conn: psycopg.Connection, sammantrade_id: int, paragraf: int) -> dict | None:
    rad = conn.execute(f"{_SAMMANTRADE} WHERE s.id = %s", (sammantrade_id,)).fetchone()
    if rad is None:
        return None
    b = conn.execute(
        f"""
        SELECT b.*, sd.roll AS dokument_roll, sd.paragrafer AS dokument_paragrafer
        FROM behandling b LEFT JOIN sammantradesdokument sd ON sd.dokument_id = b.dokument_id
        WHERE b.sammantrade_id = %s AND b.paragraf = %s ORDER BY {radval.forst('b')} LIMIT 1
        """,
        (sammantrade_id, paragraf),
    ).fetchone()
    if b is None:
        return None
    grannar = conn.execute(
        """
        SELECT (SELECT max(paragraf) FROM behandling WHERE sammantrade_id = %(s)s AND paragraf < %(p)s) AS foregaende,
               (SELECT min(paragraf) FROM behandling WHERE sammantrade_id = %(s)s AND paragraf > %(p)s) AS nasta
        """,
        {"s": sammantrade_id, "p": paragraf},
    ).fetchone()
    # En behandling ur ett paragrafprotokoll har paragrafprotokollets närvaro och källa (#229).
    narvaro = _las_narvaro(conn, sammantrade_id, b["dokument_id"])
    kalla = (_dokument(conn.execute(f"{_DOKUMENT} WHERE sd.dokument_id = %s", (b["dokument_id"],)).fetchone())
             if b["dokument_id"] else None)
    behandling = efter_rattelser(Publicerade(conn, [sammantrade_id]).behandling(
        sammantrade_id, Kallelsenummer(conn, [sammantrade_id]).satt(sammantrade_id, _med_utelamnad(_behandling(b), rad))))
    _med_markningar(conn, sammantrade_id, [b], [behandling])
    behandling |= beslutets_delar(behandling["beslut"])  # efter rättelserna (#296)
    behandling["olasta_tabeller"] = olasta_tabeller(b, behandling, kalla["url"] if kalla else rad["dokument_url"])
    # Underlaget ur kallelsen på punktens sida (#314).
    behandling["underlag"] = kallelseunderlag.underlag_per_paragraf(conn, sammantrade_id).get(paragraf)
    return behandling | _yrkanden_och_voteringar(conn, b, rad["datum"]) | {
        "sammantrade": _sammantrade(rad),
        "ocr": rad["ocr"] or paragraf in rad["ocr_paragrafer"],
        # Dokumentet behandlingen kommer ifrån när det inte är sammanträdets protokoll (#229), annars None.
        "kalla": kalla,
        "beslutande": _enligt(beslutande_vid, narvaro, paragraf),
        "jav": [_person(n) for n in narvaro if paragraf in n["jav"]],
        # Ärendet med vägen som en kort tidslinje (#294).
        "arende": arenden.arendets_vag(conn, sammantrade_id, paragraf),
        # Sittningen paragrafen hör till, när protokollet har flera (#85).
        "sittning": next(({"nummer": i + 1} | x for i, x in enumerate(_las_sittningar(conn, sammantrade_id))
                          if paragraf in x["paragrafer"]), None),
        "foregaende": grannar["foregaende"],
        "nasta": grannar["nasta"],
    }


def _partiordning(parti: str | None) -> tuple:
    # Alfabetiskt efter förkortning (design.md), partilös och okänt parti sist.
    return (parti is None, parti == "-", parti or "")


def _yrkanden_och_voteringar(conn: psycopg.Connection, b: dict, datum=None) -> dict:
    yrkanden = conn.execute(
        "SELECT text, personer, inledning, att_satser FROM yrkande WHERE behandling_id = %s ORDER BY ordning",
        (b["id"],)).fetchall()
    reservationer = conn.execute(
        "SELECT text, personer, partier FROM reservation WHERE behandling_id = %s ORDER BY ordning", (b["id"],)
    ).fetchall()
    skal = conn.execute(
        "SELECT text, personer FROM aterremisskal WHERE behandling_id = %s ORDER BY ordning", (b["id"],)).fetchall()
    voteringar = conn.execute("SELECT * FROM votering WHERE behandling_id = %s ORDER BY ordning", (b["id"],)).fetchall()
    roster = gallande_uppgifter.roster(conn, behandlingar=[b["id"]])
    namn = [p["namn"] for y in [*yrkanden, *reservationer, *skal] for p in y["personer"]]
    gal = Gallande(conn, namn)
    namn += [n for r in roster for n in (r["namn"], r["ersatt"] and r["ersatt"]["namn"]) if n]
    personer = ledamoter.personer_for(conn, namn)

    def med_id(p: dict) -> dict:
        return gal.satt(dict(p), datum) | {"ledamot_id": personer.get(p["namn"])}

    ut_voteringar = []
    for v in voteringar:
        vr = [r for r in roster if r["votering_id"] == v["id"]]
        per_parti: dict[str | None, dict[str, int]] = {}
        for r in vr:
            per_parti.setdefault(r["parti"], {"ja": 0, "nej": 0, "avstar": 0, "franvarande": 0})[r["rost"]] += 1
        ut_voteringar.append({
            "nummer": v["ordning"] + 1,
            "ja_forslag": v["ja_forslag"], "nej_forslag": v["nej_forslag"],
            # Siffrorna som protokollets text anger, och siffrorna i voteringslistan.
            "angivet": {"ja": v["ja"], "nej": v["nej"], "avstar": v["avstar"], "franvarande": v["franvarande"]},
            "lista": {k: sum(1 for r in vr if r["rost"] == k) for k in ("ja", "nej", "avstar", "franvarande")},
            "resultat": v["resultat"],
            "vinnare": v["vinnare"],
            "roster": [
                {"namn": r["namn"], "parti": r["parti"], "rost": r["rost"], "rattelser": r.get("rattelser"),
                 "partitillhorighet": r.get("partitillhorighet"),
                 "ledamot_id": personer.get(r["namn"]) if r["namn"] else None,
                 "ersatt": r["ersatt"] | {"ledamot_id": personer.get(r["ersatt"]["namn"])} if r["ersatt"] else None}
                for r in vr
            ],
            "per_parti": [{"parti": p} | antal for p, antal in sorted(per_parti.items(), key=lambda x: _partiordning(x[0]))],
        })
    return {
        # Inledningen och att-satserna (#284). Ett yrkande som tolkades före #284 visas som hela texten.
        "yrkanden": [{"text": y["text"], "inledning": y["text"] if y["inledning"] is None else y["inledning"],
                      "att_satser": y["att_satser"], "personer": [med_id(p) for p in y["personer"]]}
                     for y in yrkanden],
        "propositionsordning": b["propositionsordning"],
        # Skälen för återremissen (#347), skilda från beslutstexten.
        "aterremisskal": [{"text": s["text"], "personer": [med_id(p) for p in s["personer"]]} for s in skal],
        "voteringar": ut_voteringar,
        "reservationer": [
            {"text": r["text"], "personer": [med_id(p) for p in r["personer"]], "partier": r["partier"]}
            for r in reservationer
        ],
    }


def las_dokument(conn: psycopg.Connection, dokument_id: int) -> dict | None:
    """Plattformens kopia av dokumentet. `lamnas_ut` är falskt när kopian inte visas (`utelamnanden`)."""
    d = conn.execute(
        """
        SELECT d.filnamn, d.innehall, d.sha256, d.url, d.organ,
               (SELECT array_agg(s.datum) FROM sammantrade s LEFT JOIN sammantradesdokument sd ON sd.sammantrade_id = s.id
                WHERE s.dokument_id = d.id OR sd.dokument_id = d.id) AS datum
        FROM dokument d WHERE d.id = %s
        """, (dokument_id,)).fetchone()
    if d is not None:
        d["lamnas_ut"] = not (any(utelamnanden.utelamnade(d["organ"], x) for x in d["datum"] or [])
                              or utelamnanden.utan_kopia(d["organ"], None, d["filnamn"], bytes(d["innehall"])))
    return d
