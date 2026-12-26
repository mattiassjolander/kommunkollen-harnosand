"""Sammanträdessidan före protokollet: kallelsens punkter med underlag och ärendekedja (#314).

Ett planerat sammanträde med en läst kallelse har en egen sida, märkt "Kommande sammanträde, enligt
kallelsen". När protokollet kommer är det samma sida (samma sammanträde), och den visar behandlingarna.

- **Dokumentet.** Sammanträdets kallelser är de med samma organ och datum (närmaste klockslag när organet
  har flera sammanträden samma dag), som i kalendern. Bara den gällande versionen används (`ersatt_av`,
  #303), och bara en vars föredragningslista har lästs (helt eller delvis). Handlingarna går före kallelsen
  och kungörelsen, och den senast publicerade före de äldre.
- **Ingen kopia.** Plattformen sparar och delar inte upp kommunens PDF. Varje punkt länkar till kommunens
  PDF på punktens sida (`#page=N`), med sidorna och filstorleken i texten.
- **Sidorna för en punkt** går från punktens sida till sidan före nästa punkt som har en sida. Den sista
  punkten går till dokumentets slut (kallelsens sidantal). En punkt utan sida har inget underlag. Är
  föredragningslistan bara delvis läst visas inga sidor, eftersom en felaktig sida ger fel underlag.
- **Kallelsen finns inte längre hos kommunen** när den inte syntes vid den senaste insamlingen av organets
  kallelser, alltså när dess `senast_sedd` är äldre än den senaste för organet. Då visas sidorna utan länkar.
- **Ärendekedjan.** En punkt med diarienummer kopplas till tidigare behandlingar med samma diarienummer i
  samma serie, med samma regel som kopplingarna (ADR-0003, `arenden`): inte samlingspunkter och inte
  stående diarienummer. Punkten visar de ärenden behandlingarna hör till, alltså bara automatiska och
  bekräftade kopplingar. Inga nya kopplingsregler tillkommer.
- **Förslaget till beslut** (#319) står under varje punkt när det kunde läsas ur paragrafsidan eller
  tjänsteskrivelsen (`foredragningslista`). Som sidorna visas det bara när föredragningslistan är helt läst,
  eftersom en delvis läst lista kan ha parat ihop sidan med fel punkt.
- **Märkningarna** (#162) står på varje tidigare behandling, med samma regler som på sammanträdets sida.
- **Efter protokollet** paras punkterna ihop med protokollets paragrafer som i #109 (`kallelsepunkter`), och
  varje behandling får länken "Underlag ur kallelsen" på punktens sida.
"""

from __future__ import annotations

from collections import Counter
from datetime import date

import psycopg

from . import behandlingar, markningar, radval
from .arenden import SAMLING, STAENDE_GRANS, serie, utfall
from .sources.harnosand import organ_ref

LASTA = ("last", "delvis_fel")
_TYPORDNING = {"handlingar": 0, "kallelse": 1, "kungorelse": 1}


def _kallelser_for(conn: psycopg.Connection, sammantrade: dict) -> list[dict]:
    """Sammanträdets gällande, lästa kallelser: handlingarna först, sedan den senast publicerade."""
    from .sammantradesplan import narmast

    dagens = conn.execute(
        "SELECT id, coalesce(starttid, plan_starttid) AS starttid FROM sammantrade WHERE organ = %s AND datum = %s",
        (sammantrade["organ"], sammantrade["datum"]),
    ).fetchall()
    ut = []
    for k in conn.execute(
        """
        SELECT k.*, k.senast_sedd < (SELECT max(x.senast_sedd) FROM kallelse x WHERE x.organ = k.organ) AS borta
        FROM kallelse k
        WHERE k.organ = %s AND k.datum = %s AND k.ersatt_av IS NULL AND k.punkter_status = ANY(%s)
        ORDER BY k.forst_sedd DESC, k.id DESC
        """,
        (sammantrade["organ"], sammantrade["datum"], list(LASTA)),
    ):
        # Som i kalendern (`kalender._koppla_kallelser`): utan klockslag gäller kallelsen alla dagens sammanträden.
        mal = [narmast(k["tid"], dagens)] if k["tid"] and len(dagens) > 1 else dagens
        if any(x is not None and x["id"] == sammantrade["id"] for x in mal):
            ut.append(k)
    ut.sort(key=lambda k: _TYPORDNING.get(k["typ"], 1))  # stabil: den senast publicerade först inom typen
    return ut


def kallelse_for(conn: psycopg.Connection, sammantrade_id: int) -> dict | None:
    """Kallelsen (eller handlingarna) som sammanträdets punkter och underlag kommer ur, eller None."""
    s = conn.execute("SELECT id, organ, datum FROM sammantrade WHERE id = %s", (sammantrade_id,)).fetchone()
    if s is None or s["datum"] is None:
        return None
    kallelser = _kallelser_for(conn, s)
    return kallelser[0] if kallelser else None


def sidintervall(punkter: list[dict], sidor: int | None) -> list[tuple[int, int | None] | None]:
    """(från, till) per punkt: från punktens sida till sidan före nästa punkt som har en sida. Den sista
    punkten går till dokumentets slut (`sidor`, None när sidantalet inte är känt). None för en punkt utan sida."""
    ut: list[tuple[int, int | None] | None] = []
    for i, p in enumerate(punkter):
        if not p["sida"]:
            ut.append(None)
            continue
        nasta = next((q["sida"] for q in punkter[i + 1:] if q["sida"]), None)
        till = max(p["sida"], nasta - 1) if nasta is not None else (max(p["sida"], sidor) if sidor else None)
        ut.append((p["sida"], till))
    return ut


def dokumentet(k: dict) -> dict:
    """Kallelsen för sidan: titel, typ, storlek och sidantal, och länken när den finns hos kommunen."""
    return {
        "titel": k["titel"],
        "typ": k["typ"],
        "url": None if k["borta"] else f"{k['url']}#page=1",
        "storlek": k["storlek"],
        "sidor": k["sidor"],
        "status": k["punkter_status"],
        # Kallelsen syntes inte vid den senaste insamlingen (#314, beslut 8).
        "finns_inte_langre": bool(k["borta"]),
        "senast_sedd": k["senast_sedd"].date().isoformat(),
    }


def forslaget(k: dict, p: dict) -> dict | None:
    """Punktens förslag till beslut ur kallelsen, inget när föredragningslistan bara delvis är läst."""
    if p["forslag"] is None or k["punkter_status"] != "last":
        return None
    # En att-sats per rad som börjar med "att". Raderna efter den (en uppställning av ledamöter och ersättare) hör
    # till den, med radbrytningarna kvar. Rader före den första att-satsen fortsätter inledningen.
    fore: list[str] = []
    satser: list[str] = []
    for rad in p["forslag"].split("\n"):
        if rad.lower().startswith("att "):
            satser.append(rad)
        elif satser:
            satser[-1] = f"{satser[-1]}\n{rad}"
        else:
            fore.append(rad)
    # En tabellrad (#321) står på en egen rad, med sina tabbtecken.
    inledning = ""
    for t in (p["forslag_inledning"], *fore):
        if t:
            ny_rad = inledning and ("\t" in t or "\t" in inledning.rsplit("\n", 1)[-1])
            inledning = f"{inledning}\n{t}" if ny_rad else f"{inledning} {t}" if inledning else t
    inledning = inledning or None
    # Tabellerna som inte kunde läsas ut säkert (#321), med länken till sidan i kommunens PDF.
    olasta = [{"sida": s, "url": None if k["borta"] else f"{k['url']}#page={s}"}
              for s in p.get("forslag_olasta_tabeller") or []]
    return {"inledning": inledning, "att_satser": satser, "olasta_tabeller": olasta}


def underlag(k: dict, intervall: tuple[int, int | None] | None) -> dict | None:
    """En punkts underlag: sidorna, och länken till kommunens PDF på den första när kallelsen finns kvar.
    Inget underlag när föredragningslistan bara delvis är läst."""
    if intervall is None or k["punkter_status"] != "last":
        return None
    fran, till = intervall
    return {"fran": fran, "till": till, "storlek": k["storlek"],
            "url": None if k["borta"] else f"{k['url']}#page={fran}"}


def _punkter(conn: psycopg.Connection, kallelse_id: int) -> list[dict]:
    return conn.execute("SELECT * FROM kallelsepunkt WHERE kallelse_id = %s ORDER BY ordning", (kallelse_id,)).fetchall()


def _arenden_per_punkt(conn: psycopg.Connection, organ: str, datum: date, punkter: list[dict]) -> list[list[dict]]:
    """Ärendena med tidigare behandlingar för varje punkt, genom diarienumret (samma regel som kopplingarna)."""
    sokta = {(serie(organ, d), d) for p in punkter if not SAMLING.search(p["rubrik"]) for d in p["diarienummer"]}
    if not sokta:
        return [[] for _ in punkter]
    per_dnr: dict[tuple[str, str], list[dict]] = {}
    for b in behandlingar.las(conn, till=datum.year):
        if SAMLING.search(b["rubrik"] or ""):
            continue
        for d in b["diarienummer"]:
            if (n := (serie(b["organ"], d), d)) in sokta:
                per_dnr.setdefault(n, []).append(b)
    arende_ids: dict[tuple[str, str], set[int]] = {}
    for n, rader in per_dnr.items():
        # Ett stående diarienummer kopplar ingenting.
        if max(Counter(b["organ"] for b in rader).values()) >= STAENDE_GRANS:
            continue
        arende_ids[n] = {b["arende_id"] for b in rader if b["arende_id"] is not None
                         and b["datum"] is not None and b["datum"] < datum}
    alla = sorted({a for ids in arende_ids.values() for a in ids})
    per_arende: dict[int, list[dict]] = {}
    if alla:
        for b in markningar.las(conn, arenden=alla):
            if b["datum"] is not None and b["datum"] < datum:
                per_arende.setdefault(b["arende_id"], []).append({
                    "sammantrade": {"id": b["sammantrade_id"], "datum": b["datum"], "organ": organ_ref(b["organ"])},
                    "paragraf": b["paragraf"], "rubrik": b["rubrik"], "beslut": b["beslut"],
                    "utfall": utfall(b["beslut"]), "markningar": b["markningar"],
                })
    ut = []
    for p in punkter:
        ids = sorted({a for d in p["diarienummer"] for a in arende_ids.get((serie(organ, d), d), set())}) \
            if not SAMLING.search(p["rubrik"]) else []
        ut.append([{"id": a, "behandlingar": per_arende[a]} for a in ids if a in per_arende])
    return ut


def kommande(conn: psycopg.Connection, sammantrade_id: int) -> dict | None:
    """Sammanträdet enligt kallelsen, när det inte har något protokoll men en läst kallelse. Annars None."""
    from . import kalender

    s = conn.execute("SELECT id, organ, datum, dokument_id FROM sammantrade WHERE id = %s",
                     (sammantrade_id,)).fetchone()
    if s is None or s["datum"] is None or s["dokument_id"] is not None:
        return None
    kallelser = _kallelser_for(conn, s)
    if not kallelser:
        return None
    k = kallelser[0]
    h = kalender.handelser(conn, sammantrade_id=sammantrade_id)[0]
    punkter = _punkter(conn, k["id"])
    intervall = sidintervall(punkter, k["sidor"])
    arenden = _arenden_per_punkt(conn, s["organ"], s["datum"], punkter)
    rader = []
    for p, iv, a in zip(punkter, intervall, arenden):
        rader.append({
            "ordning": p["ordning"],
            "paragraf": p["paragraf"],  # preliminär
            "rubrik": p["rubrik"] or p["tabellrubrik"],
            "diarienummer": list(p["diarienummer"]),
            "sida": p["sida"],
            "underlag": underlag(k, iv),
            "forslag": forslaget(k, p),
            "arenden": a,
        })
    avvikelser = []
    if k["punkter_status"] == "delvis_fel":
        # Som i #121, men utan sidlänkar eftersom sidorna kan vara fel.
        avvikelser.append({"text": f"{k['titel']}: kunde bara delvis läsas ({'; '.join(k['punkter_fel'])}). "
                                   "Sidorna anges därför inte.",
                           "lank": None if k["borta"] else {"titel": k["titel"], "url": k["url"], "sida": None}})
    return {
        "id": s["id"],
        "kommande": True,
        "organ": organ_ref(s["organ"]),
        "datum": s["datum"],
        "starttid": h["starttid"],
        "plats": h["plats"],
        "plats_kalla": h["plats_kalla"],
        "status": h["status"],
        "kallelse": dokumentet(k),
        "punkter": rader,
        "antal": {
            "punkter": len(rader),
            "med_underlag": sum(1 for r in rader if r["underlag"]),
            "arenden_med_tidigare_behandlingar": len({a["id"] for r in rader for a in r["arenden"]}),
        },
        "avvikelser": avvikelser,
    }


def underlag_per_paragraf(conn: psycopg.Connection, sammantrade_id: int) -> dict[int, dict]:
    """Underlaget ur kallelsen för protokollets paragrafer (#314, beslut 6): punkterna paras ihop med
    paragraferna som i #109, och varje ihopparad punkt med en sida ger sitt underlag."""
    from .kallelsepunkter import _para_ihop

    k = kallelse_for(conn, sammantrade_id)
    if k is None or k["punkter_status"] != "last":
        return {}
    punkter = _punkter(conn, k["id"])
    beh = conn.execute(
        f"""
        SELECT DISTINCT ON (paragraf) paragraf, rubrik, ordning FROM behandling
        WHERE sammantrade_id = %s ORDER BY paragraf, {radval.forst()}
        """,
        (sammantrade_id,),
    ).fetchall()
    beh.sort(key=lambda b: b["ordning"])
    intervall = sidintervall(punkter, k["sidor"])
    ut = {}
    for i, j in _para_ihop(punkter, beh).items():
        if (u := underlag(k, intervall[i])) is not None:
            ut[beh[j]["paragraf"]] = u | {"titel": k["titel"], "typ": k["typ"]}
    return ut
