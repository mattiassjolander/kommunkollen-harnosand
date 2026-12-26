"""Nytt sedan senast (#239): det som har hänt sedan kontots föregående inloggning, eller sedan "Rensa alla".

"Senast" är den senaste av två tider:

- den föregående lyckade inloggningen i inloggningsloggen (#227). Den senaste inloggningen är den pågående, så
  den föregående är den näst senaste. Kontot pekas ut med den pseudonyma koden, aldrig med e-postadressen.
- läsmarkeringen, som "Rensa alla" sätter till nu (tabellen lasmarkering).

Finns ingen av dem, till exempel vid kontots första inloggning eller när loggen och markeringen är äldre än
3 månader och har gallrats, finns inget "senast" och inget visas som nytt.

Tidsstämplarna tas ur datan, och inga kolumner har lagts till för rutan:

- protokoll: när plattformen först hämtade sammanträdets protokoll (dokument.hamtad för adressens första version).
  En ny version av samma protokoll är inte ett nytt sammanträde.
- beslut och voteringar: behandlingarna i ett dokument som hämtades första gången efter "senast".
- kallelser: när kallelsen först sågs på kommunens webbplats (kallelse.forst_sedd).
- nyheter från kommunen (#238): när nyheten först sågs i kommunens nyhetsflöde (nyhet.forst_sedd).
- redaktionens publicerade uppgifter: när uppgiften publicerades, och bara uppgifter som fortfarande är publicerade.
- förslag som väntar (bara redaktör och utgivare): när utkastet skapades, och bara utkast och granskade uppgifter.
- nya lagvarningar (#243, bara redaktör och utgivare): när kontrollen först hittade varningen, och bara varningar
  som fortfarande hittas och har status ny.
- bevakade ärenden (#307): nya behandlingar i ärenden som kontot bevakar, med eller utan beslut, och nya kallelser
  med en punkt som har ett bevakat diarienummer. Gruppen står först och visas oavsett vilka organ kontot följer.

Följer kontot några organ (#307), tas poster från andra organ bort. Poster utan organ, som nyheterna från kommunen,
står kvar.

Grupper som kontot har stängt av i notisinställningarna (#308, lasarval.NOTISVAL) står i "dolda" i stället för i
"grupper". De räknas inte i notisikonens antal och visas inte i panelen. Vyn /nytt visar dem under raden "Dolt enligt
dina inställningar", så att inget försvinner utan att det märks.
"""

from __future__ import annotations

from datetime import datetime

import psycopg

from .arenden import serie
from . import radval
from .gallande_uppgifter import satt_rubriker
from .rattelser import PARAGRAFEN_FINNS
from .schema import SVERIGE
from .sources.harnosand import organ_ref

# Ordningen grupperna visas i.
GRUPPER = (
    "bevakade", "protokoll", "kallelser", "beslut", "voteringar", "nyheter", "publicerat", "forslag", "lagvarningar",
)

REDAKTIONSROLLER = {"redaktor", "utgivare"}

# Första gången plattformen hämtade dokumentets adress. En ny version under samma adress är inte ny.
_FORST_HAMTAD = "(SELECT min(d2.hamtad) FROM dokument d2 WHERE d2.url = d.url)"


def sedan(conn: psycopg.Connection, kod: str) -> datetime | None:
    """Tiden som "nytt" räknas från: den senaste av föregående inloggning och läsmarkeringen."""
    inloggningar = conn.execute(
        "SELECT tid FROM inloggningslogg WHERE utfall = 'lyckad' AND kod = %s ORDER BY tid DESC, id DESC LIMIT 2",
        (kod,),
    ).fetchall()
    foregaende = inloggningar[1]["tid"] if len(inloggningar) > 1 else None
    markering = conn.execute("SELECT rensad FROM lasmarkering WHERE kod = %s", (kod,)).fetchone()
    tider = [t for t in (foregaende, markering and markering["rensad"]) if t]
    return max(tider) if tider else None


def rensa(conn: psycopg.Connection, kod: str) -> datetime:
    """Sätter kontots läsmarkering till nu. Därefter är bara det som kommer efter markeringen nytt."""
    rad = conn.execute(
        """INSERT INTO lasmarkering (kod) VALUES (%s)
           ON CONFLICT (kod) DO UPDATE SET rensad = now() RETURNING rensad""",
        (kod,),
    ).fetchone()
    return rad["rensad"]


def las(conn: psycopg.Connection, kod: str, roller, poster_per_grupp: int | None = None,
        organ: list[str] | None = None, bevakade: dict[int, set[tuple[str, str]]] | None = None,
        dolda: set[str] | None = None) -> dict:
    """Det som är nytt för kontot, grupperat per typ. En grupp utan poster tas inte med.

    `poster_per_grupp` begränsar posterna i varje grupp (de senaste först), till exempel 3 i notispanelen (#258).
    Antalet räknar alltid alla. Utan gräns kommer alla poster, som vyn Nytt sedan senast behöver.

    `organ` är organen som kontot följer (#307), eller None för alla. `bevakade` är de bevakade ärendena med sina
    diarienummer (lasarval.bevakade_arenden). `dolda` är grupperna som kontot har stängt av (#308,
    lasarval.dolda_grupper): de kommer i "dolda" i stället för i "grupper"."""
    fran = sedan(conn, kod)
    if fran is None:
        return {"sedan": None, "grupper": [], "dolda": [], "organ": organ}
    poster = {
        "protokoll": _protokoll(conn, fran),
        "kallelser": _kallelser(conn, fran),
        "beslut": _behandlingar(conn, fran, "b.beslut IS NOT NULL AND btrim(b.beslut) <> ''"),
        "voteringar": _behandlingar(conn, fran, "EXISTS (SELECT 1 FROM votering v WHERE v.behandling_id = b.id)"),
        "nyheter": _nyheter(conn, fran),
        "publicerat": _uppgifter(conn, fran, "publicerad", ("publicerad",), redaktion=False),
    }
    if REDAKTIONSROLLER & set(roller):
        poster["forslag"] = _uppgifter(conn, fran, "skapad", ("utkast", "granskad"), redaktion=True)
        poster["lagvarningar"] = _lagvarningar(conn, fran)
    if organ is not None:
        poster = {typ: [p for p in lista if p["organ"] is None or p["organ"]["id"] in organ]
                  for typ, lista in poster.items()}
    if bevakade:
        poster["bevakade"] = _bevakade(conn, fran, bevakade)
    grupper = [
        {"typ": typ, "antal": len(poster[typ]), "poster": poster[typ][:poster_per_grupp]}
        for typ in GRUPPER
        if poster.get(typ)
    ]
    dolda = dolda or set()
    return {
        "sedan": fran,
        "grupper": [g for g in grupper if g["typ"] not in dolda],
        "dolda": [g for g in grupper if g["typ"] in dolda],
        "organ": organ,
    }


def _post(text: str, tid, organ: str | None = None, datum=None, till: str | None = None, url: str | None = None):
    return {
        "text": text,
        "tid": tid,
        "organ": organ_ref(organ) if organ else None,
        "datum": datum,
        "till": till,
        "url": url,
    }


def _protokoll(conn, fran) -> list[dict]:
    rader = conn.execute(
        f"""SELECT * FROM (
              SELECT s.id, s.organ, s.datum, {_FORST_HAMTAD} AS tid
              FROM sammantrade s JOIN dokument d ON d.id = s.dokument_id
            ) x WHERE tid > %s ORDER BY datum DESC NULLS LAST, id DESC""",
        (fran,),
    ).fetchall()
    return [_post("Protokoll", r["tid"], r["organ"], r["datum"], till=f"/politik/sammantraden/{r['id']}") for r in rader]


_KALLELSETYP = {"kungorelse": "Kungörelse", "kallelse": "Kallelse", "handlingar": "Handlingar"}


def _kallelser(conn, fran) -> list[dict]:
    rader = conn.execute(
        """SELECT organ, datum, typ, url, forst_sedd FROM kallelse
           WHERE forst_sedd > %s AND ersatt_av IS NULL ORDER BY datum DESC, id DESC""",
        (fran,),
    ).fetchall()
    # Kallelsen länkar till kommunens dokument, som i kalendern.
    return [_post(_KALLELSETYP[r["typ"]], r["forst_sedd"], r["organ"], r["datum"], url=r["url"]) for r in rader]


def _nyheter(conn, fran) -> list[dict]:
    rader = conn.execute(
        "SELECT titel, url, publicerad, forst_sedd FROM nyhet WHERE forst_sedd > %s ORDER BY publicerad DESC, id DESC",
        (fran,),
    ).fetchall()
    # Nyheten länkar till kommunens sida, som på sidan Nyheter från kommunen. Datumet är publiceringsdagen i svensk tid.
    return [_post(r["titel"], r["forst_sedd"], datum=r["publicerad"].astimezone(SVERIGE).date(), url=r["url"])
            for r in rader]


def _behandlingar(conn, fran, villkor: str) -> list[dict]:
    rader = conn.execute(
        f"""SELECT * FROM (
              SELECT s.id AS sammantrade_id, s.organ, s.datum, b.paragraf, b.rubrik, b.ordning, {_FORST_HAMTAD} AS tid
              FROM behandling b
              JOIN sammantrade s ON s.id = b.sammantrade_id
              JOIN dokument d ON d.id = coalesce(b.dokument_id, s.dokument_id)
              WHERE {villkor} AND {radval.inte_skuggrad('b')}
            ) x WHERE tid > %s ORDER BY datum DESC NULLS LAST, sammantrade_id DESC, ordning""",
        (fran,),
    ).fetchall()
    return [
        _post(f"§ {r['paragraf']} {r['rubrik']}", r["tid"], r["organ"], r["datum"],
              till=f"/politik/sammantraden/{r['sammantrade_id']}/paragraf/{r['paragraf']}")
        for r in satt_rubriker(conn, rader)
    ]


def _bevakade(conn, fran, bevakade: dict[int, set[tuple[str, str]]]) -> list[dict]:
    """Nya behandlingar i de bevakade ärendena och nya kallelser med en punkt som har ett bevakat diarienummer."""
    rader = conn.execute(
        f"""SELECT * FROM (
              SELECT s.id AS sammantrade_id, s.organ, s.datum, b.paragraf, b.rubrik, b.ordning, {_FORST_HAMTAD} AS tid
              FROM behandling b
              JOIN sammantrade s ON s.id = b.sammantrade_id
              JOIN arende_behandling a ON a.sammantrade_id = b.sammantrade_id AND a.paragraf = b.paragraf
              JOIN dokument d ON d.id = coalesce(b.dokument_id, s.dokument_id)
              WHERE a.arende_id = ANY(%s) AND {radval.inte_skuggrad('b')}
            ) x WHERE tid > %s ORDER BY datum DESC NULLS LAST, sammantrade_id DESC, ordning""",
        (list(bevakade), fran),
    ).fetchall()
    ut = [_post(f"§ {r['paragraf']} {r['rubrik']}", r["tid"], r["organ"], r["datum"],
                till=f"/politik/sammantraden/{r['sammantrade_id']}/paragraf/{r['paragraf']}") for r in satt_rubriker(conn, rader)]
    nycklar = set().union(*bevakade.values())
    punkter = conn.execute(
        """SELECT k.organ, k.datum, k.typ, k.url, k.forst_sedd, p.rubrik, p.sida, p.diarienummer
           FROM kallelse k JOIN kallelsepunkt p ON p.kallelse_id = k.id
           WHERE k.forst_sedd > %s AND k.ersatt_av IS NULL AND p.diarienummer && %s
           ORDER BY k.datum DESC, k.id DESC, p.ordning""",
        (fran, sorted({d for _, d in nycklar})),
    ).fetchall()
    for r in punkter:
        if any((serie(r["organ"], d), d) in nycklar for d in r["diarienummer"]):
            # Kallelsen länkar till punktens sida i kommunens dokument, som avvikelserna (kallelsepunkter.py).
            url = f"{r['url']}#page={r['sida']}" if r["sida"] else r["url"]
            ut.append(_post(f"{_KALLELSETYP[r['typ']]}: {r['rubrik']}", r["forst_sedd"], r["organ"], r["datum"],
                            url=url))
    # Senaste sammanträdet först. Kallelsen till ett kommande sammanträde hamnar därför överst.
    ut.sort(key=lambda p: (p["datum"] is not None, p["datum"] or p["tid"].date()), reverse=True)
    return ut


# Redaktionens uppgifter som går genom utkast → granskad → publicerad (ADR-0002). Varje fråga ger tid, text,
# organ, datum och länken för läsaren. `redaktion` är verktyget där ett väntande förslag tas om hand.
_UPPGIFTER = (
    (
        """SELECT r.{tid} AS tid, s.organ, s.datum,
                  CASE WHEN r.paragraf IS NULL THEN 'Rättelse' ELSE 'Rättelse i § ' || r.paragraf END AS text,
                  CASE WHEN r.objekt = 'narvaro' OR r.paragraf IS NULL THEN '/politik/sammantraden/' || s.id
                       ELSE '/politik/sammantraden/' || s.id || '/paragraf/' || r.paragraf END AS till
           FROM rattelse r JOIN sammantrade s ON s.id = r.sammantrade_id
           WHERE r.status = ANY(%(status)s) AND r.{tid} > %(fran)s
             AND (r.status <> 'publicerad' OR """ + PARAGRAFEN_FINNS + ")",
        "/redaktion/rattelser",
    ),
    (
        """SELECT a.{tid} AS tid, s.organ, s.datum, 'Tidningsartikel: ' || a.titel AS text,
                  CASE WHEN a.paragraf IS NULL THEN '/politik/sammantraden/' || s.id
                       ELSE '/politik/sammantraden/' || s.id || '/paragraf/' || a.paragraf END AS till
           FROM artikellank a JOIN sammantrade s ON s.id = a.sammantrade_id
           WHERE a.status = ANY(%(status)s) AND a.{tid} > %(fran)s
             AND (a.status <> 'publicerad' OR a.paragraf IS NULL OR EXISTS (
                  SELECT 1 FROM behandling b WHERE b.sammantrade_id = a.sammantrade_id AND b.paragraf = a.paragraf))""",
        "/redaktion/tidningsartiklar",
    ),
    (
        """SELECT {tid} AS tid, NULL AS organ, NULL::date AS datum,
                  'Budgetförslag ' || budgetar || ': ' || titel AS text,
                  '/politik/budget/' || budgetar || '/' || nyckel AS till
           FROM budgetforslag WHERE status = ANY(%(status)s) AND {tid} > %(fran)s""",
        "/redaktion/budgetutkast",
    ),
    (
        """SELECT {tid} AS tid, NULL AS organ, NULL::date AS datum,
                  'Planförutsättningar ' || budgetar AS text, '/politik/budget' AS till
           FROM planforutsattningar WHERE status = ANY(%(status)s) AND {tid} > %(fran)s""",
        "/redaktion/budgetutkast",
    ),
    (
        """SELECT {tid} AS tid, NULL AS organ, NULL::date AS datum,
                  'Budget och utfall ' || budgetar AS text, '/ekonomi/budget-och-utfall' AS till
           FROM uppfoljning WHERE status = ANY(%(status)s) AND {tid} > %(fran)s""",
        "/redaktion/budgetutkast",
    ),
    (
        """SELECT p.{tid} AS tid, NULL AS organ, NULL::date AS datum,
                  'Partitillhörighet: ' || l.namn AS text, '/politik/ledamoter/' || l.id AS till
           FROM partitillhorighet p JOIN ledamot l ON l.id = p.ledamot_id
           WHERE p.status = ANY(%(status)s) AND p.{tid} > %(fran)s""",
        "/redaktion/partitillhorighet",
    ),
    (
        """SELECT p.{tid} AS tid, NULL AS organ, NULL::date AS datum,
                  'Kön och födelseår: ' || l.namn AS text, '/politik/ledamoter/' || l.id AS till
           FROM personuppgift p JOIN ledamot l ON l.id = p.ledamot_id
           WHERE p.status = ANY(%(status)s) AND p.{tid} > %(fran)s""",
        "/politik/sammansattning",
    ),
    (
        """SELECT {tid} AS tid, NULL AS organ, NULL::date AS datum,
                  'Motstridighet i de styrande dokumenten' AS text,
                  '/politik/styrande-dokument/motstridigheter' AS till
           FROM motstridighet WHERE status = ANY(%(status)s) AND {tid} > %(fran)s""",
        "/redaktion/motstridigheter",
    ),
    (
        """SELECT {tid} AS tid, NULL AS organ, NULL::date AS datum,
                  'Process: ' || namn AS text, '/politik/styrande-dokument/processer/' || id AS till
           FROM process WHERE status = ANY(%(status)s) AND {tid} > %(fran)s""",
        "/redaktion/processer",
    ),
    (
        """SELECT a.{tid} AS tid, NULL AS organ, NULL::date AS datum,
                  'Revisionens bedömning och rekommendationer: ' || g.titel AS text, '/politik/revision/' || g.id AS till
           FROM revisionsanalys a JOIN revisionsgranskning g ON g.id = a.granskning_id
           WHERE a.status = ANY(%(status)s) AND a.{tid} > %(fran)s""",
        "/redaktion/revision",
    ),
)


def _uppgifter(conn, fran, tid: str, status: tuple[str, ...], redaktion: bool) -> list[dict]:
    """Redaktionens uppgifter med `status` vars tidsstämpel `tid` (publicerad eller skapad) är efter `fran`."""
    ut = []
    for sql, verktyg in _UPPGIFTER:
        for r in conn.execute(sql.format(tid=tid), {"status": list(status), "fran": fran}):
            ut.append(_post(r["text"], r["tid"], r["organ"], r["datum"], till=verktyg if redaktion else r["till"]))
    ut.sort(key=lambda p: p["tid"], reverse=True)
    return ut


def _lagvarningar(conn, fran) -> list[dict]:
    """Nya lagvarningar (#243). De länkar till redaktionens sida, filtrerad på organet och statusen ny."""
    from .lagvarningar import KONTROLLER, LAGRUM

    rader = conn.execute(
        """SELECT kontroll, lagrum, organ, datum, hittad FROM lagvarning
           WHERE hittad > %s AND hittas AND status = 'ny' ORDER BY datum DESC NULLS LAST, id DESC""",
        (fran,),
    ).fetchall()
    return [_post(f"{KONTROLLER[r['kontroll']]} (KL {LAGRUM[r['lagrum']]})", r["hittad"], r["organ"], r["datum"],
                  till=f"/redaktion/lagvarningar?organ={r['organ']}&status=ny") for r in rader]
