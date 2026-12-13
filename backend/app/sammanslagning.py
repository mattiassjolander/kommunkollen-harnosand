"""Sammanslagning av sammanträden (#327): två poster som visar sig vara samma sammanträde blir ett.

`sla_ihop(conn, fran, till, tid)` är enda vägen att slå ihop två sammanträden. Vilka som är samma avgör anroparna
(`protokoll` och `sammantradesplan`). Modulen äger vad som flyttas, i vilken ordning och vad som gäller vid krockar:

- **Allt som en redaktör eller utgivare har beslutat följer med, med historik.** Bara det som räknas fram ur
  protokollet raderas, eftersom det räknas om.
- **Två publicerade rättelser av samma uppgift:** den senast publicerade gäller, den andra får statusen `ersatt`.
  Väntande rättelser behålls alla.
- **Protokollgranskning:** en gällande granskning av sammanträdet som försvinner flyttas till historiken (`andrad`).
- **Samma koppling eller plankoppling på båda:** en redaktörs beslut går före en automatisk koppling eller ett förslag,
  och det senaste beslutet gäller. Historiken från båda finns kvar. En koppling från en paragraf till sig själv tas bort.
- **Lagvarningar och protokollavvikelser:** den status som en person satte senast gäller, före `ny`.
- **Ett beslut vars paragraf saknas** i det sammanslagna sammanträdet flyttas oförändrat och ger en varning. Det
  flyttas aldrig till en annan paragraf.
- **Har båda en plan** blir `fran` kvar som planerat, utan protokoll och utan omdirigering. Annars tas `fran` bort, och
  den gamla adressen leder till `till` (`omdirigering`).

Varje främmande nyckel till `sammantrade` har en regel i `REGLER`. Ett test faller om någon saknas, och databasen
vägrar radera ett sammanträde som har beslut kvar (migrering 0071).

Varje sammanslagning sparas i `sammanslagning` med tid och en sammanfattning, som `python -m app.tolka_om` skriver ut.
Sammanslagningen görs före den nya tolkningen, så varningarna räknas om efter den (`varna`).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

import psycopg
from psycopg.types.json import Jsonb

from . import arenden, sammantradesplan
from .sources.harnosand import ORGAN

FLYTTAS, RAKNAS_OM, SARSKILT = "flyttas", "räknas om", "hanteras särskilt"

# Regeln för varje främmande nyckel till sammantrade: (tabell, kolumn).
REGLER: dict[tuple[str, str], str] = {
    ("sammantradesdokument", "sammantrade_id"): FLYTTAS,
    ("artikellank", "sammantrade_id"): FLYTTAS,
    ("revisionsuppgift", "sammantrade_id"): FLYTTAS,
    ("sammantrade", "plan_beslut_sammantrade_id"): FLYTTAS,
    ("planversion", "beslut_sammantrade_id"): FLYTTAS,
    ("sammantradesomdirigering", "till_id"): FLYTTAS,
    ("behandling", "sammantrade_id"): RAKNAS_OM,
    ("narvaro", "sammantrade_id"): RAKNAS_OM,
    ("sittning", "sammantrade_id"): RAKNAS_OM,
    ("dokumentnarvaro", "sammantrade_id"): RAKNAS_OM,
    ("kallelse_diarienummer", "sammantrade_id"): RAKNAS_OM,
    ("sokenhet", "sammantrade_id"): RAKNAS_OM,
    ("rattelse", "sammantrade_id"): SARSKILT,
    ("koppling", "fran_sammantrade_id"): SARSKILT,
    ("koppling", "till_sammantrade_id"): SARSKILT,
    ("detaljplan_koppling", "sammantrade_id"): SARSKILT,
    ("revision_koppling", "sammantrade_id"): SARSKILT,
    ("protokollgranskning", "sammantrade_id"): SARSKILT,
    ("protokollavvikelse", "sammantrade_id"): SARSKILT,
    ("lagvarning", "sammantrade_id"): SARSKILT,
    ("arende_behandling", "sammantrade_id"): SARSKILT,
    ("planversion", "sammantrade_id"): SARSKILT,
}

# Sorterna av beslut i sammanfattningen: (ett, flera).
SORTER = {
    "rattelser": ("rättelse", "rättelser"),
    "kopplingar": ("koppling", "kopplingar"),
    "plankopplingar": ("plankoppling", "plankopplingar"),
    "revisionskopplingar": ("revisionskoppling", "revisionskopplingar"),
    "granskningar": ("protokollgranskning", "protokollgranskningar"),
    "protokollavvikelser": ("protokollavvikelse", "protokollavvikelser"),
    "lagvarningar": ("lagvarning", "lagvarningar"),
    "artikellankar": ("tidningsartikel", "tidningsartiklar"),
}

_ALDRIG = datetime.min.replace(tzinfo=timezone.utc)


def sla_ihop(conn: psycopg.Connection, fran: int, till: int, tid: datetime) -> dict:
    """Slår ihop sammanträdet `fran` med `till`. Returnerar sammanslagningen, som `gjorda`."""
    # Raderna låses, så att ett beslut som sparas samtidigt inte hamnar på ett sammanträde som försvinner.
    rader = {r["id"]: r for r in conn.execute(
        "SELECT id, plan_nyckel FROM sammantrade WHERE id = ANY(%s) ORDER BY id FOR UPDATE", ([fran, till],))}
    if fran == till or len(rader) != 2:
        raise ValueError(f"sammanträde {fran} kan inte slås ihop med {till}")
    s = {"flyttade": {sort: [] for sort in SORTER}, "ersatta": [], "borttagna": [], "plan": None, "varningar": []}

    _rattelser(conn, fran, till, s)
    _kopplingar(conn, fran, till, s)
    _objektkopplingar(conn, fran, till, s, "detaljplan", "plan_id", "plankopplingar")
    _objektkopplingar(conn, fran, till, s, "revision", "granskning_id", "revisionskopplingar")
    _granskningar(conn, fran, till, tid, s)
    _med_status(conn, fran, till, s, "protokollavvikelse", "protokollavvikelser", ("nyckel",))
    _med_status(conn, fran, till, s, "lagvarning", "lagvarningar", ("kontroll", "nyckel"))
    _arenden(conn, fran, till)
    s["flyttade"]["artikellankar"] = [r["id"] for r in conn.execute(
        "SELECT id FROM artikellank WHERE sammantrade_id = %s ORDER BY id", (fran,))]
    for (tabell, kolumn), regel in REGLER.items():
        if regel == FLYTTAS:
            conn.execute(f"UPDATE {tabell} SET {kolumn} = %s WHERE {kolumn} = %s", (till, fran))
        elif regel == RAKNAS_OM:
            conn.execute(f"DELETE FROM {tabell} WHERE {kolumn} = %s", (fran,))

    if rader[fran]["plan_nyckel"] is not None and rader[till]["plan_nyckel"] is not None:
        s["plan"] = "kvar"
        _bara_planerat(conn, fran)
    else:
        if rader[fran]["plan_nyckel"] is not None:
            s["plan"] = "flyttad"
            sammantradesplan.flytta_plan(conn, fran, till)
        conn.execute("INSERT INTO sammantradesomdirigering (fran_id, till_id) VALUES (%s, %s)", (fran, till))
        conn.execute("DELETE FROM sammantrade WHERE id = %s", (fran,))

    sid = conn.execute("INSERT INTO sammanslagning (tid, fran_id, till_id, sammanfattning) VALUES (%s, %s, %s, %s) "
                       "RETURNING id", (tid, fran, till, Jsonb(s))).fetchone()["id"]
    varna(conn, tid)
    return _las(conn, "x.id = %s", sid)[0]


def omdirigering(conn: psycopg.Connection, sammantrade_id: int) -> int | None:
    """Sammanträdet som ett sammanslaget sammanträde har slagits ihop med (#229), eller None."""
    r = conn.execute("SELECT till_id FROM sammantradesomdirigering WHERE fran_id = %s", (sammantrade_id,)).fetchone()
    return r["till_id"] if r else None


# Det som flyttas

def _rattelser(conn: psycopg.Connection, fran: int, till: int, s: dict) -> None:
    for par in conn.execute(
        """
        SELECT f.id AS fran_id, t.id AS till_id, f.publicerad > t.publicerad AS fran_galler
        FROM rattelse f JOIN rattelse t ON t.objekt = f.objekt AND t.paragraf IS NOT DISTINCT FROM f.paragraf
          AND t.votering IS NOT DISTINCT FROM f.votering AND t.namn = f.namn AND t.falt = f.falt
        WHERE f.sammantrade_id = %s AND t.sammantrade_id = %s AND f.status = 'publicerad' AND t.status = 'publicerad'
        ORDER BY f.id
        """,
        (fran, till),
    ).fetchall():
        ersatt, av = (par["till_id"], par["fran_id"]) if par["fran_galler"] else (par["fran_id"], par["till_id"])
        conn.execute("UPDATE rattelse SET status = 'ersatt' WHERE id = %s", (ersatt,))
        s["ersatta"].append({"sort": "rattelser", "id": ersatt, "av": av})
    s["flyttade"]["rattelser"] = sorted(r["id"] for r in conn.execute(
        "UPDATE rattelse SET sammantrade_id = %s WHERE sammantrade_id = %s RETURNING id", (till, fran)))


def _behall_en(conn: psycopg.Connection, tabell: str, historik: str, sort: str, rader: list[dict], s: dict) -> dict:
    """Av flera rader för samma koppling blir en kvar: den med det senaste beslutet, annars en automatisk. Kopplingens
    status är alltid det senaste beslutet, också när det var att lägga tillbaka den som förslag (#77). Historiken
    från de andra flyttas till den."""
    kvar = max(rader, key=lambda r: (r["beslut"] or _ALDRIG, r["status"] == "automatisk", not r["flyttas"]))
    for r in rader:
        if r["id"] == kvar["id"]:
            continue
        conn.execute(f"UPDATE {historik} SET koppling_id = %s WHERE koppling_id = %s", (kvar["id"], r["id"]))
        conn.execute(f"DELETE FROM {tabell} WHERE id = %s", (r["id"],))
        if r["beslut"]:
            s["ersatta"].append({"sort": sort, "id": r["id"], "av": kvar["id"]})
    s["flyttade"][sort] += [kvar["id"] for r in rader if r["flyttas"] and r["beslut"]]
    return kvar


def _kopplingar(conn: psycopg.Connection, fran: int, till: int, s: dict) -> None:
    rader = conn.execute(
        """
        SELECT k.*, coalesce((SELECT max(tid) FROM kopplingsbeslut b WHERE b.koppling_id = k.id), k.beslutad) AS beslut,
               %(fran)s IN (k.fran_sammantrade_id, k.till_sammantrade_id) AS flyttas
        FROM koppling k WHERE k.fran_sammantrade_id IN (%(fran)s, %(till)s) OR k.till_sammantrade_id IN (%(fran)s, %(till)s)
        ORDER BY k.id
        """,
        {"fran": fran, "till": till},
    ).fetchall()

    def ande(r: dict, sida: str) -> tuple[int, int]:
        sid = r[f"{sida}_sammantrade_id"]
        return (till if sid == fran else sid), r[f"{sida}_paragraf"]

    # Riktningen följer sammanträdenas ordning, och kan ändras av sammanslagningen. Samma par är samma koppling.
    par: dict[frozenset, list[dict]] = defaultdict(list)
    for r in rader:
        par[frozenset((ande(r, "fran"), ande(r, "till")))].append(r)
    tider = {r["id"]: r for r in conn.execute(
        "SELECT id, organ, coalesce(datum, plan_datum) AS datum FROM sammantrade WHERE id = ANY(%s)",
        ([n[0] for p in par for n in p],))}
    for andar, rr in par.items():
        if not any(r["flyttas"] for r in rr):
            continue
        if len(andar) == 1:
            # Från en paragraf till samma paragraf i samma sammanträde.
            conn.execute("DELETE FROM koppling WHERE id = ANY(%s)", ([r["id"] for r in rr],))
            s["borttagna"] += [{"sort": "kopplingar", "id": r["id"]} for r in rr if r["beslut"]]
            continue
        kvar = _behall_en(conn, "koppling", "kopplingsbeslut", "kopplingar", rr, s)
        a, b = sorted(andar, key=lambda n: arenden.ordning(tider[n[0]]["organ"], tider[n[0]]["datum"], n))
        conn.execute("UPDATE koppling SET fran_sammantrade_id = %s, fran_paragraf = %s, till_sammantrade_id = %s, "
                     "till_paragraf = %s WHERE id = %s", (*a, *b, kvar["id"]))


def _objektkopplingar(conn: psycopg.Connection, fran: int, till: int, s: dict, namn: str, objekt: str, sort: str) -> None:
    """Kopplingarna mellan behandlingar och något annat: en detaljplan eller en av revisionens granskningar."""
    par: dict[tuple, list[dict]] = defaultdict(list)
    for r in conn.execute(
        f"""
        SELECT k.*, coalesce((SELECT max(tid) FROM {namn}_kopplingsbeslut b WHERE b.koppling_id = k.id), k.beslutad)
                 AS beslut, k.sammantrade_id = %(fran)s AS flyttas
        FROM {namn}_koppling k WHERE k.sammantrade_id IN (%(fran)s, %(till)s) ORDER BY k.id
        """,
        {"fran": fran, "till": till},
    ).fetchall():
        par[(r[objekt], r["paragraf"])].append(r)
    for rr in par.values():
        if any(r["flyttas"] for r in rr):
            kvar = _behall_en(conn, f"{namn}_koppling", f"{namn}_kopplingsbeslut", sort, rr, s)
            conn.execute(f"UPDATE {namn}_koppling SET sammantrade_id = %s WHERE id = %s", (till, kvar["id"]))


def _granskningar(conn: psycopg.Connection, fran: int, till: int, tid: datetime, s: dict) -> None:
    conn.execute("UPDATE protokollgranskning SET status = 'andrad', andrad = %s "
                 "WHERE sammantrade_id = %s AND status = 'gallande'", (tid, fran))
    s["flyttade"]["granskningar"] = sorted(r["id"] for r in conn.execute(
        "UPDATE protokollgranskning SET sammantrade_id = %s WHERE sammantrade_id = %s RETURNING id", (till, fran)))


_STATUSFALT = ("status", "statusdatum", "anteckning", "status_satt_av", "status_satt")


def _med_status(conn: psycopg.Connection, fran: int, till: int, s: dict, tabell: str, sort: str,
                nyckel: tuple[str, ...]) -> None:
    """Protokollavvikelser och lagvarningar, med `<tabell>_status` som historik."""
    rader: dict[int, dict[tuple, dict]] = {fran: {}, till: {}}
    for r in conn.execute(
        f"""
        SELECT x.*, x.status <> 'ny' OR x.status_satt IS NOT NULL
                 OR EXISTS (SELECT 1 FROM {tabell}_status h WHERE h.{tabell}_id = x.id) AS satt
        FROM {tabell} x WHERE x.sammantrade_id = ANY(%s) ORDER BY x.id
        """,
        ([fran, till],),
    ).fetchall():
        rader[r["sammantrade_id"]][tuple(r[k] for k in nyckel)] = r
    for k, r in rader[fran].items():
        annan = rader[till].get(k)
        if annan is not None:
            # Samma varning på båda: uppgifterna är det kvarvarande sammanträdets, statusen den senast satta.
            if (r["satt"], r["status_satt"] or _ALDRIG) > (annan["satt"], annan["status_satt"] or _ALDRIG):
                conn.execute(f"UPDATE {tabell} SET {', '.join(f'{f} = %s' for f in _STATUSFALT)} WHERE id = %s",
                             (*(r[f] for f in _STATUSFALT), annan["id"]))
            conn.execute(f"UPDATE {tabell}_status SET {tabell}_id = %s WHERE {tabell}_id = %s", (annan["id"], r["id"]))
            conn.execute(f"DELETE FROM {tabell} WHERE id = %s", (r["id"],))
            if r["satt"] and annan["satt"]:
                s["ersatta"].append({"sort": sort, "id": r["id"], "av": annan["id"]})
        elif tabell == "protokollavvikelse" and not r["satt"] and r["atgardad_dokument_id"] is None:
            # Räknas om ur protokollet. Att kommunen har rättat en avvikelse (Reviderad av källan) gör det inte.
            conn.execute("DELETE FROM protokollavvikelse WHERE id = %s", (r["id"],))
        else:
            conn.execute(f"UPDATE {tabell} SET sammantrade_id = %s WHERE id = %s", (till, r["id"]))
            if tabell == "protokollavvikelse":
                # Kontrollerna körs på huvudkällan. Hittas avvikelsen där sätts den tillbaka när protokollet tolkas.
                conn.execute("UPDATE protokollavvikelse SET hittas = false WHERE id = %s", (r["id"],))
        if r["satt"]:
            s["flyttade"][sort].append(annan["id"] if annan else r["id"])


def _arenden(conn: psycopg.Connection, fran: int, till: int) -> None:
    """Ärendena räknas om, men flyttas så att de behåller sina id och adresser."""
    conn.execute(
        "DELETE FROM arende_behandling a WHERE a.sammantrade_id = %s AND EXISTS "
        "(SELECT 1 FROM arende_behandling b WHERE b.sammantrade_id = %s AND b.paragraf = a.paragraf)", (fran, till))
    conn.execute("UPDATE arende_behandling SET sammantrade_id = %s WHERE sammantrade_id = %s", (till, fran))


def _bara_planerat(conn: psycopg.Connection, sammantrade_id: int) -> None:
    """Sammanträdet blir ett planerat sammanträde utan protokoll, som när planen lästes in."""
    conn.execute(
        """
        UPDATE sammantrade s SET datum = plan_datum, starttid = NULL, sluttid = NULL, plats = NULL, dokument_id = NULL,
               tolkning = NULL, tolkad = NULL, avvikelser = '[]', kallelse_avvikelser = '[]', ocr = false,
               nyckel = 'plan:' || plan_nyckel || CASE WHEN EXISTS (
                   SELECT 1 FROM sammantrade x WHERE x.organ = s.organ AND x.nyckel = 'plan:' || s.plan_nyckel
                   AND x.id <> s.id) THEN ':' || s.id ELSE '' END
        WHERE id = %s
        """,
        (sammantrade_id,),
    )


# Sammanfattningen

_SAKNAS = "NOT EXISTS (SELECT 1 FROM behandling b WHERE b.sammantrade_id = %(till)s AND b.paragraf = x.paragraf)"
# Var besluten finns, för varningen om paragrafer som saknas. Det som inte längre gäller ger ingen varning.
_PLATSER = {
    "rattelser": "SELECT id, sammantrade_id, paragraf FROM rattelse WHERE status NOT IN ('ersatt', 'aterkallad')",
    "kopplingar": "SELECT id, fran_sammantrade_id AS sammantrade_id, fran_paragraf AS paragraf FROM koppling "
                  "UNION ALL SELECT id, till_sammantrade_id, till_paragraf FROM koppling",
    "plankopplingar": "SELECT id, sammantrade_id, paragraf FROM detaljplan_koppling",
    "revisionskopplingar": "SELECT id, sammantrade_id, paragraf FROM revision_koppling",
    "protokollavvikelser": "SELECT id, sammantrade_id, paragraf FROM protokollavvikelse",
    "lagvarningar": "SELECT id, sammantrade_id, paragraf FROM lagvarning",
    "artikellankar": "SELECT id, sammantrade_id, paragraf FROM artikellank WHERE status <> 'aterkallad'",
}


def varna(conn: psycopg.Connection, tid: datetime) -> None:
    """Räknar om varningarna för sammanslagningarna som gjordes `tid`: flyttade beslut vars paragraf saknas. Körs när
    protokollen har tolkats, eftersom paragraferna är kända först då."""
    for x in conn.execute("SELECT id, till_id, sammanfattning FROM sammanslagning WHERE tid = %s", (tid,)).fetchall():
        s = x["sammanfattning"]
        varningar = [
            f"{SORTER[sort][0].capitalize()} {r['id']} gäller § {r['paragraf']}, som inte finns i det sammanslagna "
            "sammanträdet"
            for sort, platser in _PLATSER.items() if s["flyttade"][sort]
            for r in conn.execute(
                f"SELECT DISTINCT x.id, x.paragraf FROM ({platser}) x WHERE x.id = ANY(%(ids)s) "
                f"AND x.sammantrade_id = %(till)s AND x.paragraf IS NOT NULL AND {_SAKNAS} ORDER BY x.id, x.paragraf",
                {"ids": s["flyttade"][sort], "till": x["till_id"]})
        ]
        if varningar != s["varningar"]:
            conn.execute("UPDATE sammanslagning SET sammanfattning = %s WHERE id = %s",
                         (Jsonb(s | {"varningar": varningar}), x["id"]))


def _las(conn: psycopg.Connection, villkor: str, varde) -> list[dict]:
    return conn.execute(
        f"""
        SELECT x.id, x.tid, x.fran_id, x.till_id, x.sammanfattning, s.organ, coalesce(s.datum, s.plan_datum) AS datum
        FROM sammanslagning x LEFT JOIN sammantrade s ON s.id = x.till_id WHERE {villkor} ORDER BY x.id
        """,
        (varde,),
    ).fetchall()


def gjorda(conn: psycopg.Connection, tid: datetime) -> list[dict]:
    """Sammanslagningarna som gjordes `tid` (omtolkningens eller insamlingens tidpunkt)."""
    return _las(conn, "x.tid = %s", tid)


def skriv(sammanslagningar: list[dict]) -> list[str]:
    """Sammanfattningarna som text, för kommandona."""
    ut = []
    for x in sammanslagningar:
        s = x["sammanfattning"]
        namn = ORGAN[x["organ"]].namn if x["organ"] in ORGAN else x["organ"]
        antal = [f"{len(ids)} {SORTER[sort][len(ids) != 1]}" for sort, ids in s["flyttade"].items() if ids]
        ut.append(f"  {namn or 'Sammanträde'} {x['datum'] or 'utan datum'}: {x['fran_id']} → {x['till_id']}. "
                  f"Flyttade beslut: {', '.join(antal) or 'inga'}.")
        if s["plan"] == "kvar":
            ut.append(f"    Båda har en plan: {x['fran_id']} är kvar som planerat sammanträde utan protokoll.")
        ut += [f"    Ersatt: {SORTER[e['sort']][0]} {e['id']} av {e['av']}." for e in s["ersatta"]]
        ut += [f"    Borttagen: {SORTER[b['sort']][0]} {b['id']}, från en paragraf till samma paragraf."
               for b in s["borttagna"]]
        ut += [f"    Varning: {v}." for v in s["varningar"]]
    return ut
