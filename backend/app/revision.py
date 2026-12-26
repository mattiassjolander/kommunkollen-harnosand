"""Revision (#337): revisionens granskningar, rapporterna, nämndernas svar och kopplingsförslagen.

Begreppen finns i GLOSSARY.md, avsnitt Revision. Hur kommunens sida läses står i `app.sources.revision`, hur uppgifterna
läses ur en rapport i `app.revisionstolkning` och reglerna för förslagen i `app.revisionsforslag`.

**Lagringen.** En fil känns igen på Sitevisions id. Får den ett nytt id med samma filnamn, år och slag som en fil som
försvann i samma kontroll är det samma fil. Ändrat innehåll ger en ny version, och de tidigare finns kvar. En fil som
har försvunnit från sidan märks borttagen med datum och sparas. Uppgifterna räknas om ur den sparade texten vid varje
insamling, så att ändrade regler slår igenom utan ny hämtning.

**De publicerade svaren** på sidan hör till rapporten som titeln anger ("Kommunstyrelsens svar på granskning av
investeringsprocessen"), när den stämmer ord för ord med en rapport under samma årsrubrik. Annars visas svaret inte, och
insamlingen ger ett fel som syns på sidan Datakällor.

**Svaren i protokollen** är kopplingar mellan en granskning och behandlingar. Plattformen föreslår dem, och en redaktör
bekräftar eller avvisar dem i Redaktion › Kopplingar (ADR-0002). Läsaren ser bara bekräftade kopplingar. En granskning
utan rapport visas först när den har en bekräftad koppling. Hittas rapporten senare föreslås kopplingen också för den,
och när den bekräftas avvisas den gamla, så att svaret bara står på ett ställe.

**Analysen** (bedömningen, rekommendationerna och uppföljningen) ligger i `app.revisionsanalys`. Får en rapport eller
ett svar en ny version märks analyserna som citerar det.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import psycopg

from . import (behandlingar as behandlingar_, protokolltolkning, radval, revisionsanalys, revisionsforslag,
               revisionstolkning, utelamnanden)
from .gallande_uppgifter import satt_rubriker
from .revisionsforslag import Granskning
from .revisionsanalys import organet
from .revisionstolkning import TYPNAMN
from .sources.revision import SIDA, Revisionslank, Revisionslista

DATAKALLA = "harnosand-revision"


# Lagring

def kanda_filer(conn: psycopg.Connection) -> set[str]:
    """Adresserna till de filer som redan är hämtade."""
    return {r["url"] for r in conn.execute("SELECT url FROM revisionsdokument WHERE borttagen IS NULL")}


def _las_text(pdf: bytes) -> tuple[list[str], bool, str | None]:
    try:
        sidor, _, ocr = protokolltolkning.las_sidtexter(pdf, layout=False)
    except protokolltolkning.EjLasbar as e:
        return [], False, str(e)
    return [s.replace("\x00", "") for s in utelamnanden.sidor_utan_personnummer(sidor, [])[0]], ocr, None


def _ny_version(conn: psycopg.Connection, dokument_id: int, lank: Revisionslank, innehall: bytes, korning_id: int,
                hamtad: datetime) -> bool:
    """Sparar filen som en ny version om den skiljer sig från den senaste. True om en version sparades."""
    sha = hashlib.sha256(innehall).hexdigest()
    senaste = conn.execute("SELECT id, version, sha256 FROM revisionsdokument_version WHERE dokument_id = %s "
                           "ORDER BY version DESC LIMIT 1", (dokument_id,)).fetchone()
    if senaste is not None and senaste["sha256"] == sha:
        return False
    if senaste is not None:
        conn.execute("UPDATE revisionsdokument_version SET ersatt = %s WHERE id = %s", (hamtad, senaste["id"]))
    sidor, ocr, textfel = _las_text(innehall)
    conn.execute(
        """
        INSERT INTO revisionsdokument_version (dokument_id, version, url, publicerad, sha256, storlek, innehall, hamtad,
                                               korning_id, sidor, ocr, textfel)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (dokument_id, 1 if senaste is None else senaste["version"] + 1, lank.url, lank.publicerad, sha, len(innehall),
         innehall, hamtad, korning_id, sidor, ocr, textfel))
    if senaste is not None:
        revisionsanalys.markera_andrat(conn, dokument_id, hamtad.date())
    return True


def _para_ihop(alla: list[dict], lankar: list[Revisionslank]) -> dict[str, dict]:
    """{länkens adress: dokumentet} enligt modulens beskrivning."""
    per_id: dict[str, dict] = {}
    for d in sorted(alla, key=lambda d: (d["borttagen"] is not None, d["id"])):
        per_id.setdefault(d["sitevision_id"], d)
    ut = {k.url: per_id[k.sitevision_id] for k in lankar if k.sitevision_id in per_id}
    tagna = {d["id"] for d in ut.values()}
    for k in lankar:
        if k.url in ut:
            continue
        d = next((d for d in alla if d["id"] not in tagna
                  and (d["filnamn"], d["ar"], d["slag"]) == (k.filnamn, k.ar, k.slag)), None)
        if d is not None:
            ut[k.url] = d
            tagna.add(d["id"])
    return ut


def lagra(conn: psycopg.Connection, lista: Revisionslista, korning_id: int, hamtad: datetime, idag: date,
          fel: list[str]) -> dict:
    """Lagrar sidan från en kontroll. Ger antal nya, ändrade och oförändrade filer. Det som inte gick att tolka läggs
    till i `fel`."""
    antal = {"nya": 0, "andrade": 0, "oforandrade": 0}
    alla = conn.execute("SELECT * FROM revisionsdokument").fetchall()
    matchade = _para_ihop(alla, lista.lankar)
    sedda = {d["id"] for d in matchade.values()}
    borta = [d for d in alla if d["id"] not in sedda and d["borttagen"] is None]
    aktiva = sum(1 for d in alla if d["borttagen"] is None)
    if len(borta) > max(5, aktiva // 2):
        # Så många borttagna på en gång tyder på en ändrad sida. Kontrollen misslyckas och inget lagras.
        raise ValueError(f"{len(borta)} av {aktiva} filer saknas på revisionens sida, sidan kan ha ändrats")

    for lank in lista.lankar:
        d, innehall = matchade.get(lank.url), lista.filer.get(lank.url)
        if d is None:
            if innehall is None:
                continue  # en ny fil som inte gick att hämta försöks igen vid nästa kontroll
            dokument_id = conn.execute(
                """
                INSERT INTO revisionsdokument (slag, sitevision_id, url, filnamn, titel, ar, publicerad, forst_sedd,
                                               senast_sedd)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
                """,
                (lank.slag, lank.sitevision_id, lank.url, lank.filnamn, lank.titel, lank.ar, lank.publicerad, hamtad,
                 hamtad)).fetchone()["id"]
            _ny_version(conn, dokument_id, lank, innehall, korning_id, hamtad)
            antal["nya"] += 1
            continue
        if innehall is None and lank.url != d["url"]:
            # Den utbytta filen gick inte att hämta. Adressen ändras inte, så att hämtningen görs om.
            conn.execute("UPDATE revisionsdokument SET senast_sedd = %s, borttagen = NULL WHERE id = %s", (hamtad, d["id"]))
            antal["oforandrade"] += 1
            continue
        nytt = (lank.filnamn, lank.titel, lank.ar, lank.publicerad, None)
        andrad = nytt != (d["filnamn"], d["titel"], d["ar"], d["publicerad"], d["borttagen"])
        if innehall is not None:
            andrad |= _ny_version(conn, d["id"], lank, innehall, korning_id, hamtad)
        conn.execute(
            "UPDATE revisionsdokument SET sitevision_id = %s, url = %s, filnamn = %s, titel = %s, ar = %s, publicerad = %s, "
            "borttagen = %s, senast_sedd = %s WHERE id = %s", (lank.sitevision_id, lank.url, *nytt, hamtad, d["id"]))
        antal["andrade" if andrad else "oforandrade"] += 1
    for d in borta:
        conn.execute("UPDATE revisionsdokument SET borttagen = %s WHERE id = %s", (idag, d["id"]))
        antal["andrade"] += 1

    _tolka_rapporter(conn, hamtad)
    fel += _koppla_publicerade_svar(conn)
    foresla_kopplingar(conn)
    return antal


_SENASTE = "SELECT DISTINCT ON (dokument_id) * FROM revisionsdokument_version ORDER BY dokument_id, version DESC"


def _tolka_rapporter(conn: psycopg.Connection, tid: datetime) -> None:
    """Varje rapport har en granskning med uppgifterna ur den senaste versionen."""
    for d in conn.execute(
        f"SELECT d.id, d.granskning_id, d.titel, d.ar, v.sidor FROM revisionsdokument d JOIN ({_SENASTE}) v "
        "ON v.dokument_id = d.id WHERE d.slag = 'rapport' ORDER BY d.id").fetchall():
        u = revisionstolkning.tolka(d["titel"], d["sidor"])
        varden = (d["titel"], d["ar"], u.typ, u.rapportdatum, u.organ, u.sista_svarsdag, u.utford_av, u.har_foljebrev,
                  u.avvikelser)
        if d["granskning_id"] is None:
            gid = conn.execute(
                """
                INSERT INTO revisionsgranskning (kalla, titel, ar, typ, rapportdatum, organ, sista_svarsdag, utford_av,
                                                 har_foljebrev, avvikelser, skapad)
                VALUES ('rapport', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
                """, (*varden, tid)).fetchone()["id"]
            conn.execute("UPDATE revisionsdokument SET granskning_id = %s WHERE id = %s", (gid, d["id"]))
        else:
            conn.execute(
                "UPDATE revisionsgranskning SET titel = %s, ar = %s, typ = %s, rapportdatum = %s, organ = %s, "
                "sista_svarsdag = %s, utford_av = %s, har_foljebrev = %s, avvikelser = %s WHERE id = %s",
                (*varden, d["granskning_id"]))


_SVARSTITEL = re.compile(r"^(?P<organ>\S+?)s svar på (?P<titel>.+)$", re.IGNORECASE)


def _koppla_publicerade_svar(conn: psycopg.Connection) -> list[str]:
    """Svaren på sidan till sina rapporter. Ger en text för varje svar vars rapport inte går att avgöra."""
    rapporter = defaultdict(list)
    for r in conn.execute("SELECT granskning_id, titel, ar FROM revisionsdokument WHERE slag = 'rapport'"):
        rapporter[(r["titel"].casefold(), r["ar"])].append(r["granskning_id"])
    fel = []
    for d in conn.execute("SELECT id, titel, ar, borttagen FROM revisionsdokument WHERE slag = 'svar'").fetchall():
        m = _SVARSTITEL.match(d["titel"])
        organ = revisionstolkning.organ_i(m["organ"]) if m else []
        ids = rapporter[(m["titel"].casefold(), d["ar"])] if m else []
        entydig = len(organ) == 1 and len(ids) == 1
        conn.execute("UPDATE revisionsdokument SET organ = %s, granskning_id = %s WHERE id = %s",
                     (organ[0] if entydig else None, ids[0] if entydig else None, d["id"]))
        if not entydig and d["borttagen"] is None:
            fel.append(f"Svaret ”{d['titel']}” ({d['ar']}) kunde inte kopplas till någon rapport")
    return fel


# Kopplingsförslag

def foresla_kopplingar(conn: psycopg.Connection) -> dict[str, int]:
    """Räknar om förslagen. Redaktörens beslut står kvar."""
    antal = {"nya": 0, "borttagna": 0}
    rapporter = [Granskning(r["id"], r["titel"], r["typ"], tuple(r["organ"]), r["fran"]) for r in conn.execute(
        """
        SELECT g.id, g.titel, g.typ, g.organ, coalesce(g.rapportdatum, d.publicerad, make_date(g.ar, 1, 1)) AS fran
        FROM revisionsgranskning g JOIN revisionsdokument d ON d.granskning_id = g.id AND d.slag = 'rapport'
        WHERE g.typ IS DISTINCT FROM 'revisionsberattelse'
        """)]
    if not rapporter:
        return antal
    # Granskningar utan rapport som en redaktör har beslutat om. Ett annat organ kan ha svarat före det första svaret.
    redan = [Granskning(r["id"], r["titel"], r["typ"], tuple(r["organ"]), r["forsta"] - timedelta(days=120))
             for r in conn.execute(
        """
        SELECT g.id, g.titel, g.typ, g.organ, min(s.datum) AS forsta
        FROM revisionsgranskning g JOIN revision_koppling k ON k.granskning_id = g.id AND k.status <> 'forslag'
        JOIN sammantrade s ON s.id = k.sammantrade_id AND s.datum IS NOT NULL
        WHERE g.kalla = 'protokoll' GROUP BY g.id
        """)]
    kopplingar, utan_rapport = revisionsforslag.forslag(rapporter, redan, behandlingar_.las(conn))

    # En granskning utan rapport känns igen på sina behandlingar.
    befintliga = {(r["sammantrade_id"], r["paragraf"]): r["granskning_id"] for r in conn.execute(
        "SELECT k.* FROM revision_koppling k JOIN revisionsgranskning g ON g.id = k.granskning_id "
        "WHERE g.kalla = 'protokoll' ORDER BY k.id DESC")}
    anvanda: set[int] = set()
    for u in utan_rapport:
        gid = next((befintliga[b] for b in u.behandlingar if befintliga.get(b, 0) and befintliga[b] not in anvanda), None)
        if gid is None:
            gid = conn.execute(
                "INSERT INTO revisionsgranskning (kalla, titel, ar, typ, organ, skapad) "
                "VALUES ('protokoll', %s, %s, %s, %s, now()) RETURNING id", (u.titel, u.ar, u.typ, u.organ)).fetchone()["id"]
        else:
            conn.execute("UPDATE revisionsgranskning SET titel = %s, ar = %s, typ = %s, organ = %s WHERE id = %s",
                         (u.titel, u.ar, u.typ, u.organ, gid))
        anvanda.add(gid)
        kopplingar |= {(gid, *b): grund for b, grund in u.behandlingar.items()}

    for r in conn.execute("SELECT * FROM revision_koppling").fetchall():
        grund = kopplingar.pop((r["granskning_id"], r["sammantrade_id"], r["paragraf"]), None)
        if r["status"] != "forslag":
            continue
        if grund is None:
            conn.execute("DELETE FROM revision_koppling WHERE id = %s", (r["id"],))
            antal["borttagna"] += 1
        elif grund != (r["grund"], r["underlag"]):
            conn.execute("UPDATE revision_koppling SET grund = %s, underlag = %s WHERE id = %s", (*grund, r["id"]))
    for (gid, sammantrade_id, paragraf), (grund, underlag) in kopplingar.items():
        conn.execute("INSERT INTO revision_koppling (granskning_id, sammantrade_id, paragraf, grund, underlag, status) "
                     "VALUES (%s, %s, %s, %s, %s, 'forslag')", (gid, sammantrade_id, paragraf, grund, underlag))
        antal["nya"] += 1
    conn.execute("DELETE FROM revisionsgranskning g WHERE g.kalla = 'protokoll' "
                 "AND NOT EXISTS (SELECT 1 FROM revision_koppling k WHERE k.granskning_id = g.id)")
    return antal


def _kopplingar(conn: psycopg.Connection, villkor: str, parametrar: dict) -> list[dict]:
    rader = conn.execute(
        f"""
        SELECT k.*, g.titel, g.typ, g.ar, g.kalla, s.organ, s.datum, b.rubrik
        FROM revision_koppling k
        JOIN revisionsgranskning g ON g.id = k.granskning_id
        JOIN sammantrade s ON s.id = k.sammantrade_id
        LEFT JOIN LATERAL (SELECT rubrik FROM behandling WHERE sammantrade_id = k.sammantrade_id
                           AND paragraf = k.paragraf ORDER BY {radval.forst()} LIMIT 1) b ON true
        {villkor}
        ORDER BY s.datum DESC NULLS LAST, k.paragraf, k.id
        """, parametrar).fetchall()
    satt_rubriker(conn, rader)
    rader = [r for r in rader if r["rubrik"] is not None]
    historik: dict[int, list[dict]] = defaultdict(list)
    for h in conn.execute("SELECT koppling_id, status, redaktor, tid, motivering FROM revision_kopplingsbeslut "
                          "WHERE koppling_id = ANY(%s) ORDER BY tid, id", ([r["id"] for r in rader],)):
        historik[h.pop("koppling_id")].append(h)
    return [{
        "id": r["id"], "status": r["status"], "grund": r["grund"], "underlag": r["underlag"],
        "redaktor": r["redaktor"], "beslutad": r["beslutad"],
        "granskning": {"id": r["granskning_id"], "titel": r["titel"], "typ": r["typ"], "typnamn": TYPNAMN.get(r["typ"]),
                       "ar": r["ar"], "har_rapport": r["kalla"] == "rapport"},
        "behandling": {"sammantrade": {"id": r["sammantrade_id"], "datum": r["datum"], "organ": organet(r["organ"])},
                       "paragraf": r["paragraf"], "rubrik": r["rubrik"]},
        "historik": historik[r["id"]],
    } for r in rader]


def lista_kopplingar(conn: psycopg.Connection, status: str, redaktor: str | None = None) -> list[dict]:
    return _kopplingar(conn, "WHERE k.status = %(s)s AND (%(r)s::text IS NULL OR k.redaktor = %(r)s)",
                       {"s": status, "r": redaktor})


class OgiltigtBeslut(ValueError):
    """Beslutet går inte att fatta, t.ex. att ändra ett beslut utan motivering."""


def _satt_beslut(conn: psycopg.Connection, koppling_id: int, status: str, redaktor: str, motivering: str | None) -> None:
    nu = datetime.now(timezone.utc)
    vem = (None, None) if status == "forslag" else (redaktor, nu)
    conn.execute("UPDATE revision_koppling SET status = %s, redaktor = %s, beslutad = %s WHERE id = %s",
                 (status, *vem, koppling_id))
    conn.execute("INSERT INTO revision_kopplingsbeslut (koppling_id, status, redaktor, tid, motivering) "
                 "VALUES (%s, %s, %s, %s, %s)", (koppling_id, status, redaktor, nu, motivering))


def besluta(conn: psycopg.Connection, koppling_id: int, status: str, redaktor: str,
            motivering: str | None = None) -> dict:
    """En redaktör bekräftar eller avvisar ett förslag, eller ändrar ett tidigare beslut med motivering."""
    rad = conn.execute("SELECT k.*, g.kalla FROM revision_koppling k JOIN revisionsgranskning g ON g.id = k.granskning_id "
                       "WHERE k.id = %s FOR UPDATE OF k", (koppling_id,)).fetchone()
    if rad is None:
        raise LookupError(f"Kopplingen {koppling_id} finns inte")
    motivering = (motivering or "").strip() or None
    if status not in ("forslag", "bekraftad", "avvisad"):
        raise OgiltigtBeslut(f"Okänt beslut: {status}")
    if status == rad["status"]:
        raise OgiltigtBeslut("Kopplingen har redan det beslutet")
    if rad["status"] != "forslag" and motivering is None:
        raise OgiltigtBeslut("Att ändra ett beslut kräver en motivering")
    _satt_beslut(conn, koppling_id, status, redaktor, motivering)
    if status == "bekraftad" and rad["kalla"] == "rapport":
        for k in conn.execute(
            "SELECT k.id FROM revision_koppling k JOIN revisionsgranskning g ON g.id = k.granskning_id "
            "WHERE g.kalla = 'protokoll' AND k.status = 'bekraftad' AND k.sammantrade_id = %s AND k.paragraf = %s",
            (rad["sammantrade_id"], rad["paragraf"])).fetchall():
            _satt_beslut(conn, k["id"], "avvisad", redaktor, "Rapporten har hittats. Svaret är kopplat till den i stället.")
    # Ett förslag som lagts tillbaka och inte längre stämmer tas bort.
    foresla_kopplingar(conn)
    rader = _kopplingar(conn, "WHERE k.id = %(id)s", {"id": koppling_id})
    return rader[0] if rader else {"id": koppling_id, "status": "borttagen"}


# Läsning

def _kalla(conn: psycopg.Connection) -> dict:
    """Källan, och när den senast kontrollerades utan att kontrollen misslyckades."""
    t = conn.execute("SELECT max(avslutad) AS t FROM kallkorning WHERE datakalla_id = %s AND status <> 'misslyckad'",
                     (DATAKALLA,)).fetchone()["t"]
    return {"titel": "Revisionen", "url": SIDA, "kontrollerad": t}


# En granskning utan rapport syns först när en redaktör har bekräftat ett svar.
_SYNLIG = ("(g.kalla = 'rapport' OR EXISTS (SELECT 1 FROM revision_koppling k WHERE k.granskning_id = g.id "
           "AND k.status = 'bekraftad'))")


def _las(conn: psycopg.Connection, granskning_id: int | None = None) -> list[dict]:
    rader = conn.execute(
        f"SELECT g.*, d.publicerad FROM revisionsgranskning g LEFT JOIN revisionsdokument d ON d.granskning_id = g.id "
        f"AND d.slag = 'rapport' WHERE {_SYNLIG} AND (%(id)s::bigint IS NULL OR g.id = %(id)s)",
        {"id": granskning_id}).fetchall()
    svar = defaultdict(list)
    for k in _kopplingar(conn, "WHERE k.status = 'bekraftad' AND (%(id)s::bigint IS NULL OR k.granskning_id = %(id)s)",
                         {"id": granskning_id}):
        svar[k["granskning"]["id"]].append(k["behandling"])
    # Organ med ett förslag som ingen har beslutat om än. Läsaren får veta att ett möjligt svar granskas, men inte vilket,
    # så att sidan inte säger att inget svar har hittats.
    granskas = {(r["granskning_id"], r["organ"]) for r in conn.execute(
        "SELECT DISTINCT k.granskning_id, s.organ FROM revision_koppling k JOIN sammantrade s ON s.id = k.sammantrade_id "
        "WHERE k.status = 'forslag'")}
    uppfoljning = revisionsanalys.uppfoljning(conn)
    ut = []
    for r in rader:
        # Organen som granskats, och de som har svarat utan att rapporten nämner dem.
        organ = list(dict.fromkeys([*r["organ"], *sorted(b["sammantrade"]["organ"]["id"] for b in svar[r["id"]])]))
        ut.append({
            "id": r["id"], "titel": r["titel"], "ar": r["ar"], "typ": r["typ"], "typnamn": TYPNAMN.get(r["typ"]),
            "publicerad": r["publicerad"], "har_rapport": r["kalla"] == "rapport",
            "organ": [{**organet(o), "granskas": (r["id"], o) in granskas} for o in organ],
            # Svaren i tidsordning. Ett organ kan ha svarat flera gånger.
            "svar": sorted(svar[r["id"]], key=lambda b: (str(b["sammantrade"]["datum"]), b["paragraf"])),
            "rapportdatum": r["rapportdatum"], "sista_svarsdag": r["sista_svarsdag"], "utford_av": r["utford_av"],
            "har_foljebrev": r["har_foljebrev"], "avvikelser": list(r["avvikelser"]),
            # Ur den publicerade analysen. Utan analys är antalet okänt, inte noll.
            "uppfoljning": uppfoljning.get(r["id"]),
        })
    # Den senast publicerade först. En granskning utan rapport står vid sitt första svar.
    ut.sort(key=lambda g: (g["ar"], str(g["publicerad"] or (g["svar"][0]["sammantrade"]["datum"] if g["svar"] else "")),
                           g["id"]), reverse=True)
    return ut


def lista(conn: psycopg.Connection) -> dict:
    return {"granskningar": _las(conn), "kalla": _kalla(conn)}


def las(conn: psycopg.Connection, granskning_id: int) -> dict | None:
    rader = _las(conn, granskning_id)
    if not rader:
        return None
    dokument: dict[int, dict] = {}
    for r in conn.execute(
        """
        SELECT d.id, d.slag, d.titel, d.url, d.organ, d.publicerad, d.borttagen, v.version, v.storlek, v.hamtad, v.ersatt,
               v.publicerad AS version_publicerad, cardinality(v.sidor) AS sidor
        FROM revisionsdokument d JOIN revisionsdokument_version v ON v.dokument_id = d.id
        WHERE d.granskning_id = %s ORDER BY d.slag, d.publicerad, d.id, v.version DESC
        """, (granskning_id,)):
        d = dokument.setdefault(r["id"], {
            "id": r["id"], "slag": r["slag"], "titel": r["titel"], "kommunens_url": r["url"],
            "organ": organet(r["organ"]) if r["organ"] else None, "publicerad": r["publicerad"],
            "borttagen": r["borttagen"], "versioner": []})
        d["versioner"].append({
            "version": r["version"], "kopia": f"/api/revision/dokument/{r['id']}/versioner/{r['version']}",
            "storlek": r["storlek"], "sidor": r["sidor"], "publicerad": r["version_publicerad"], "hamtad": r["hamtad"],
            "ersatt": r["ersatt"]})
    alla = list(dokument.values())
    # Besluten som de står i protokollen, med publicerade rättelser.
    beslut = {(b["sammantrade_id"], b["paragraf"]): b["beslut"] for b in behandlingar_.las(
        conn, sammantraden=[s["sammantrade"]["id"] for s in rader[0]["svar"]])}
    for s in rader[0]["svar"]:
        s |= protokolltolkning.beslutets_delar(beslut.get((s["sammantrade"]["id"], s["paragraf"])))
    return {**rader[0], "rapport": next((d for d in alla if d["slag"] == "rapport"), None),
            "publicerade_svar": [d for d in alla if d["slag"] == "svar"], "kalla": _kalla(conn),
            "analys": revisionsanalys.publicerad(conn, granskning_id),
            "foljs_upp_av": revisionsanalys.foljs_upp_av(conn, granskning_id)}


def fil(conn: psycopg.Connection, dokument_id: int, version: int) -> dict | None:
    return conn.execute("SELECT v.innehall, v.sha256, d.filnamn FROM revisionsdokument_version v JOIN revisionsdokument d "
                        "ON d.id = v.dokument_id WHERE d.id = %s AND v.version = %s AND d.granskning_id IS NOT NULL",
                        (dokument_id, version)).fetchone()


def for_behandling(conn: psycopg.Connection, sammantrade_id: int, paragraf: int) -> list[dict]:
    """Granskningarna som en redaktör har bekräftat att behandlingen svarar på."""
    return [{**r, "typnamn": TYPNAMN.get(r["typ"])} for r in conn.execute(
        "SELECT g.id, g.titel, g.typ, g.ar FROM revision_koppling k JOIN revisionsgranskning g ON g.id = k.granskning_id "
        "WHERE k.sammantrade_id = %s AND k.paragraf = %s AND k.status = 'bekraftad' ORDER BY g.ar DESC, g.titel",
        (sammantrade_id, paragraf))]


def sokdokument(conn: psycopg.Connection) -> list[dict]:
    """Den senaste versionen av varje rapport och publicerat svar, för sökindexet."""
    return conn.execute(
        f"SELECT d.id, d.granskning_id, d.slag, d.titel, d.ar, d.publicerad, coalesce(d.organ, CASE WHEN "
        f"cardinality(g.organ) = 1 THEN g.organ[1] END) AS organ, g.rapportdatum, v.version, v.sidor, v.ocr "
        f"FROM revisionsdokument d JOIN revisionsgranskning g ON g.id = d.granskning_id "
        f"JOIN ({_SENASTE}) v ON v.dokument_id = d.id ORDER BY d.id").fetchall()
