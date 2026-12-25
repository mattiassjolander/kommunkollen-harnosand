"""Analysen av revisionens granskningar (#337, steg 2): bedömningen, rekommendationerna och vad som har hänt sedan.

Skillen `harnosandskollen-revision` läser rapporterna och organens yttranden, och en redaktör läser in resultatet som
utkast (`las_in`, formatet i docs/revision.md). Backend anropar ingen AI (ADR-0009). Analysen går som en helhet från
utkast via granskad till publicerad (ADR-0002, `app.publicering`).

**Citaten.** Syftet, bedömningen, rekommendationerna, svaren och åtgärderna är ordagranna. Inläsningen avvisar ett citat
som inte står på den angivna sidan. Ett citat får fortsätta på nästa sida. Sammanfattningen är plattformens egna ord,
högst två meningar utan värderande ord, och visas märkt Analys.

**Organen.** Varje rekommendation är riktad till ett eller flera organ och följs upp per organ. `riktad_till` är rapportens
egna ord. Organen som nämns där ska finnas bland rekommendationens organ, och inga andra om orden inte också omfattar
"nämnderna".

**Källorna** till svar och åtgärder är en rapport, ett publicerat svar, ett protokoll eller handlingarna till ett
sammanträde. Yttrandena finns oftast bara i handlingarna, som bilagor. Plattformen sparar ingen kopia av dem (#314), så
de hämtas från kommunen när citatet kontrolleras. Ett yttrande i handlingarna är ett förslag tills organet har antagit
det. Därför krävs att en redaktör har bekräftat organets behandling vid det sammanträdet som svar på granskningen.
Datumet är alltid källans och anges inte i filen.

**Uppföljningsstatusen** räknas ut per rekommendation och organ (`uppfoljningsstatus`) och lagras inte.

`python -m app.revisionsanalys FIL --redaktor EPOST` läser in skillens fil, med `-` från stdin. Med `--prova` kontrolleras
filen utan att något sparas. `--underlag` skriver det som skillen behöver: granskningarna, texterna och var svaren finns.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import defaultdict
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import psycopg
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from . import db, protokolltolkning, utelamnanden
from .motstridigheter import jamforbar
from .publicering import Flode, Konflikt, Ogiltig, Texter
from .revisionstolkning import ORGANNAMN, TYPNAMN, organ_i
from .sources.harnosand import ORGAN

GRANSKNING = ("utkast", "granskad", "publicerad", "avvisad", "aterkallad", "ersatt")
# Rapporterna som analyseras i den första versionen (beslut 2 i #337).
ANALYSERAS = ("fordjupad", "uppfoljande")

STATUSNAMN = {
    "beslutad": "Beslutad",
    "paborjad": "Påbörjad",
    "genomford": "Genomförd",
    "ej_genomford": "Ej genomförd",
    "ingen_uppgift": "Ingen uppgift",
}
ATGARDSSTATUS = tuple(s for s in STATUSNAMN if s != "ingen_uppgift")

_VARDERANDE = re.compile(
    r"\b(?:fel(?:et|en|aktig\w*)?|brist\w*|slarv\w*|dålig\w*|undermålig\w*|allvarlig\w*|otillräcklig\w*|misslyck\w*|"
    r"försumm?\w*|anmärkningsvär\w*|skandal\w*|oacceptab\w*|tyvärr|bra|utmärkt\w*|föredömlig\w*|lyckligtvis)\b",
    re.IGNORECASE)
_MENING = re.compile(r"[.!?](?=\s+[A-ZÅÄÖ\"”]|\s*$)")


# Uppföljningsstatusen

def uppfoljningsstatus(atgarder: list[str]) -> str:
    """Rekommendationens status för ett organ, ur åtgärdernas senaste statusar.

    Utan åtgärder finns ingen uppgift. Har alla samma status gäller den. Annars är rekommendationen påbörjad om någon
    åtgärd är påbörjad eller genomförd, och annars beslutad."""
    olika = set(atgarder)
    if not olika:
        return "ingen_uppgift"
    if len(olika) == 1:
        return olika.pop()
    return "paborjad" if olika & {"paborjad", "genomford"} else "beslutad"


# Handlingarna hos kommunen

class Handlingar:
    """Sidornas text i kommunens handlingar. En fil hämtas en gång, till en tillfällig fil: den kan vara flera hundra MB."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport
        self._katalog = tempfile.TemporaryDirectory(prefix="handlingar-")
        self._filer: dict[str, Path] = {}

    def __enter__(self) -> Handlingar:
        return self

    def __exit__(self, *_: object) -> None:
        self._katalog.cleanup()

    def sidor(self, url: str, sida: int) -> list[str]:
        """Texten på sidan och nästa. Tom lista om sidan inte finns."""
        if url not in self._filer:
            fil = Path(self._katalog.name) / f"{len(self._filer)}.pdf"
            try:
                with httpx.Client(transport=self._transport, timeout=60, follow_redirects=True) as klient:
                    with klient.stream("GET", url) as svar:
                        svar.raise_for_status()
                        with fil.open("wb") as f:
                            for bit in svar.iter_bytes():
                                f.write(bit)
            except httpx.HTTPError as e:
                raise Ogiltig(f"handlingarna gick inte att hämta från kommunen ({type(e).__name__}): {url}") from None
            self._filer[url] = fil
        try:
            with self._filer[url].open("rb") as f:
                alla = PdfReader(f).pages
                return [alla[i].extract_text() or "" for i in range(sida - 1, min(sida + 1, len(alla)))]
        except PyPdfError as e:
            raise Ogiltig(f"handlingarna gick inte att läsa: {e}") from None


Sidlasare = Callable[[str, int], list[str]]


# Inläsning från skillen

def _objekt(v: Any, var: str, falt: set[str], formen: str) -> dict:
    if not isinstance(v, dict):
        raise Ogiltig(f"{var}: ska vara {formen}")
    if okanda := set(v) - falt:
        raise Ogiltig(f"{var}: okända fält {', '.join(sorted(okanda))}")
    return v


def _lista(v: Any, var: str, namn: str) -> list:
    if v is None:
        return []
    if not isinstance(v, list):
        raise Ogiltig(f"{var}: {namn} ska vara en lista")
    return v


def _text(v: Any, var: str, namn: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise Ogiltig(f"{var}: {namn} saknas")
    return " ".join(v.split())


def _sidan(v: Any, var: str) -> int:
    if not isinstance(v, int) or isinstance(v, bool) or v < 1:
        raise Ogiltig(f"{var}: sidan saknas. Ange sidan i PDF:en räknat från 1")
    return v


def star_pa_sidan(text: str, sidor: list[str]) -> bool:
    """Om citatet står på den första av sidorna, eller börjar sist på den och fortsätter på nästa."""
    if jamforbar(text) in jamforbar(sidor[0]):
        return True
    if len(sidor) < 2:
        return False
    forsta, andra, ord_ = jamforbar(sidor[0]), jamforbar(sidor[1]), text.split()
    # Minst tre ord på varje sida, så att delningen inte blir en tillfällighet.
    return any(jamforbar(" ".join(ord_[:i])) in forsta and jamforbar(" ".join(ord_[i:])) in andra
               for i in range(3, len(ord_) - 2))


def _citat(text: Any, sida: Any, var: str, sidor: list[str], titel: str) -> tuple[str, int]:
    """Citatet och sidan, kontrollerade mot dokumentets alla sidor."""
    sida = _sidan(sida, var)
    if sida > len(sidor):
        raise Ogiltig(f"{var}: {titel} har {len(sidor)} sidor, inte sidan {sida}")
    text = _text(text, var, "citatet")
    if not star_pa_sidan(text, sidor[sida - 1:sida + 1]):
        raise Ogiltig(f"{var}: citatet står inte ordagrant på sidan {sida} i {titel}")
    return text, sida


def kontrollera_sammanfattning(v: Any, var: str) -> str | None:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    text = _text(v, var, "sammanfattningen")
    if m := _VARDERANDE.search(text):
        raise Ogiltig(f"{var}: sammanfattningen innehåller det värderande ordet \"{m[0]}\". Återge vad rapporten säger")
    if len(_MENING.findall(text)) > 2:
        raise Ogiltig(f"{var}: sammanfattningen är längre än två meningar")
    return text


def _dokument(conn: psycopg.Connection, ref: Any, var: str, cache: dict) -> dict:
    """En rapport eller ett publicerat svar i sin senaste version, efter sitt id på kommunens sida."""
    ref = _text(ref, var, "dokumentets id på kommunens sida, till exempel 18.580e43d7163221b2781b73fe")
    if ref not in cache:
        cache[ref] = conn.execute(
            """
            SELECT d.id, d.granskning_id, d.slag, d.titel, d.organ, v.version, v.sidor, g.typ,
                   coalesce(CASE WHEN d.slag = 'rapport' THEN g.rapportdatum END, d.publicerad) AS datum
            FROM revisionsdokument d
            JOIN LATERAL (SELECT version, sidor FROM revisionsdokument_version WHERE dokument_id = d.id
                          ORDER BY version DESC LIMIT 1) v ON true
            LEFT JOIN revisionsgranskning g ON g.id = d.granskning_id
            WHERE d.sitevision_id = %s ORDER BY d.borttagen NULLS FIRST, d.id LIMIT 1
            """, (ref,)).fetchone()
    if cache[ref] is None:
        raise Ogiltig(f"{var}: dokumentet {ref} finns inte bland revisionens rapporter och svar")
    return cache[ref]


def _protokollet(conn: psycopg.Connection, k: dict, var: str) -> dict:
    organ, datum = _organ(k.get("organ"), var), k.get("datum")
    try:
        dag = date.fromisoformat(datum)
    except (TypeError, ValueError):
        raise Ogiltig(f"{var}: ange sammanträdets datum, till exempel 2026-12-01") from None
    rader = conn.execute(
        "SELECT s.id, s.datum, s.dokument_id, d.organ, t.sidor, CASE WHEN t.sidor IS NULL THEN d.innehall END AS innehall "
        "FROM sammantrade s JOIN dokument d ON d.id = s.dokument_id LEFT JOIN dokumenttext t ON t.dokument_id = d.id "
        "WHERE s.organ = %s AND s.datum = %s", (organ, dag)).fetchall()
    if len(rader) != 1:
        raise Ogiltig(f"{var}: plattformen har {'inget protokoll' if not rader else 'flera protokoll'} från "
                      f"{ORGANNAMN[organ].lower()} {dag}")
    r = rader[0]
    if not r["sidor"]:
        try:
            r["sidor"] = (protokolltolkning.las_protokolltexter(bytes(r["innehall"]), layout=False, organ=r["organ"])[0]
                          if r["innehall"] else [])
        except protokolltolkning.EjLasbar as e:
            raise Ogiltig(f"{var}: protokollet går inte att läsa: {e}") from None
    return r


def _kalla(conn: psycopg.Connection, v: Any, var: str, organ: str, granskning_id: int, cache: dict,
           las_sidor: Sidlasare) -> dict:
    """Källan till ett svar eller en åtgärd. Datumet är källans."""
    if v is None:
        raise Ogiltig(f"{var}: källan saknas. Ange typ, sida och ett ordagrant citat")
    k = _objekt(v, f"{var}, källan", {"typ", "dokument", "organ", "datum", "url", "sida", "text"},
                "ett objekt med typ, sida och text")
    var, typ = f"{var}, källan", k.get("typ")
    ut = dict.fromkeys(("revisionsdokument_id", "version", "sammantrade_id", "dokument_id", "url"))
    if typ in ("rapport", "svar"):
        d = _dokument(conn, k.get("dokument"), var, cache)
        if d["slag"] != typ:
            raise Ogiltig(f"{var}: {d['titel']} är {'en rapport' if d['slag'] == 'rapport' else 'ett svar'}, inte {typ}")
        if typ == "svar" and (d["granskning_id"], d["organ"]) != (granskning_id, organ):
            raise Ogiltig(f"{var}: {d['titel']} är inte {ORGANNAMN[organ].lower()}s svar på granskningen")
        if d["datum"] is None:
            raise Ogiltig(f"{var}: {d['titel']} saknar datum")
        text, sida = _citat(k.get("text"), k.get("sida"), var, d["sidor"], d["titel"])
        ut |= {"revisionsdokument_id": d["id"], "version": d["version"], "datum": d["datum"]}
    elif typ == "protokoll":
        p = _protokollet(conn, k, var)
        text, sida = _citat(k.get("text"), k.get("sida"), var, p["sidor"], "protokollet")
        ut |= {"sammantrade_id": p["id"], "dokument_id": p["dokument_id"], "datum": p["datum"]}
    elif typ == "handlingar":
        url = _text(k.get("url"), var, "adressen till handlingarna")
        # Bara filer som insamlingen har hittat på organens sidor hämtas.
        h = conn.execute("SELECT organ, datum FROM kallelse WHERE url = %s", (url,)).fetchone()
        if h is None:
            raise Ogiltig(f"{var}: plattformen känner inte till handlingarna {url}")
        if h["organ"] != organ:
            raise Ogiltig(f"{var}: handlingarna är inte {ORGANNAMN[organ].lower()}s")
        s = conn.execute(
            "SELECT s.id FROM revision_koppling k JOIN sammantrade s ON s.id = k.sammantrade_id WHERE k.granskning_id = %s "
            "AND k.status = 'bekraftad' AND s.organ = %s AND s.datum = %s ORDER BY k.paragraf LIMIT 1",
            (granskning_id, organ, h["datum"])).fetchone()
        if s is None:
            raise Ogiltig(f"{var}: ingen redaktör har bekräftat att {ORGANNAMN[organ].lower()} svarade på granskningen "
                          f"{h['datum']}. Bekräfta kopplingen under Redaktion → Kopplingar först")
        sida, text = _sidan(k.get("sida"), var), _text(k.get("text"), var, "citatet")
        try:
            sidor = [utelamnanden.kallelsetext(x, organ) for x in las_sidor(url, sida)]
        except Ogiltig as e:
            raise Ogiltig(f"{var}: {e}") from None
        if not sidor:
            raise Ogiltig(f"{var}: handlingarna har inte sidan {sida}")
        if not star_pa_sidan(text, sidor):
            raise Ogiltig(f"{var}: citatet står inte ordagrant på sidan {sida} i handlingarna")
        ut |= {"sammantrade_id": s["id"], "url": url, "datum": h["datum"]}
    else:
        raise Ogiltig(f"{var}: okänd typ {typ!r}. Typerna är rapport, svar, protokoll och handlingar")
    return ut | {"kalltyp": typ, "citat": text, "sida": sida}


def _organ(v: Any, var: str) -> str:
    if v not in ORGANNAMN:
        raise Ogiltig(f"{var}: okänt organ {v!r}. Organen är {', '.join(ORGANNAMN)}")
    return v


_NAMNDER = re.compile(r"\bnämnder(?:na)?\b", re.IGNORECASE)


def _rekommendation(conn: psycopg.Connection, v: Any, var: str, rapport: dict, cache: dict, las_sidor: Sidlasare) -> dict:
    r = _objekt(v, var, {"text", "sida", "riktad_till", "organ", "svar", "atgarder"},
                "ett objekt med text, sida, riktad_till och organ")
    text, sida = _citat(r.get("text"), r.get("sida"), var, rapport["sidor"], rapport["titel"])
    organ = [_organ(o, var) for o in _lista(r.get("organ"), var, "organ")]
    if not organ:
        raise Ogiltig(f"{var}: organet som rekommendationen är riktad till saknas")
    if len(set(organ)) != len(organ):
        raise Ogiltig(f"{var}: samma organ står två gånger")
    riktad_till = _text(r.get("riktad_till"), var, "riktad_till, rapportens ord om vem rekommendationen är riktad till,")
    # Orden kan stå på sidan före, när punktlistan fortsätter på en ny sida.
    if not any(star_pa_sidan(riktad_till, rapport["sidor"][s - 1:s + 1]) for s in (sida, sida - 1) if s >= 1):
        raise Ogiltig(f"{var}: \"{riktad_till}\" står inte på sidan {sida} eller sidan före i {rapport['titel']}")
    namnda = organ_i(riktad_till)
    if saknas := [o for o in namnda if o not in organ]:
        raise Ogiltig(f"{var}: rekommendationen är riktad till {_namn(saknas)}, som saknas bland organen")
    if namnda and not _NAMNDER.search(riktad_till) and (fler := [o for o in organ if o not in namnda]):
        raise Ogiltig(f"{var}: rekommendationen är inte riktad till {_namn(fler)}")

    uppgifter = []

    def lagg_till(o: str, uv: str, kalla: Any, atgard: int | None = None, status: str | None = None) -> None:
        if o not in organ:
            raise Ogiltig(f"{uv}: rekommendationen är inte riktad till {_namn([o])}")
        uppgifter.append({"organ": o, "atgard": atgard, "status": status}
                         | _kalla(conn, kalla, uv, o, rapport["granskning_id"], cache, las_sidor))

    for i, s in enumerate(_lista(r.get("svar"), var, "svar"), 1):
        sv = f"{var}, svar {i}"
        _objekt(s, sv, {"organ", "kalla"}, "ett objekt med organ och källa")
        lagg_till(_organ(s.get("organ"), sv), sv, s.get("kalla"))
    for i, a in enumerate(_lista(r.get("atgarder"), var, "åtgärder"), 1):
        av = f"{var}, åtgärd {i}"
        _objekt(a, av, {"organ", "uppgifter"}, "ett objekt med organ och uppgifter")
        o, delar = _organ(a.get("organ"), av), _lista(a.get("uppgifter"), av, "uppgifter")
        if not delar:
            raise Ogiltig(f"{av}: uppgifterna saknas. Ange status och källa")
        for u in delar:
            _objekt(u, av, {"status", "kalla"}, "ett objekt med status och källa")
            if u.get("status") not in ATGARDSSTATUS:
                raise Ogiltig(f"{av}: okänd status {u.get('status')!r}. Statusarna är {', '.join(ATGARDSSTATUS)}")
            lagg_till(o, av, u.get("kalla"), i, u["status"])
    return {"citat": text, "sida": sida, "riktad_till": riktad_till, "organ": organ, "uppgifter": uppgifter}


def _namn(organ: list[str]) -> str:
    return ", ".join(ORGANNAMN[o].lower() for o in organ)


def tolka(conn: psycopg.Connection, data: Any, las_sidor: Sidlasare) -> list[dict]:
    """Kontrollerar skillens fil och ger analyserna. Ogiltig med analysens och rekommendationens nummer."""
    if not isinstance(data, dict) or not isinstance(data.get("analyser"), list):
        raise Ogiltig("Filen ska ha formen {\"analyser\": [...]}")
    cache: dict = {}
    ut: list[dict] = []
    for i, a in enumerate(data["analyser"], 1):
        var = f"Analys {i}"
        a = _objekt(a, var, {"rapport", "syfte", "bedomning", "sammanfattning", "tidigare", "rekommendationer"},
                    "ett objekt")
        rapport = _dokument(conn, a.get("rapport"), var, cache)
        if rapport["slag"] != "rapport":
            raise Ogiltig(f"{var}: {rapport['titel']} är ett svar, inte en rapport")
        var = f"{var} ({rapport['titel']})"
        if rapport["typ"] not in ANALYSERAS:
            raise Ogiltig(f"{var}: bara fördjupade och uppföljande granskningar analyseras")
        if any(u["granskning_id"] == rapport["granskning_id"] for u in ut):
            raise Ogiltig(f"{var}: granskningen finns två gånger i filen")

        def stalle(falt: str, namn: str) -> tuple[str, int]:
            v = f"{var}, {namn}"
            if a.get(falt) is None:
                raise Ogiltig(f"{v} saknas")
            s = _objekt(a[falt], v, {"text", "sida"}, "ett objekt med text och sida")
            return _citat(s.get("text"), s.get("sida"), v, rapport["sidor"], rapport["titel"])

        syfte, syfte_sida = stalle("syfte", "syftet")
        bedomning, bedomning_sida = stalle("bedomning", "bedömningen")
        tidigare = []
        for ref in _lista(a.get("tidigare"), var, "tidigare"):
            d = _dokument(conn, ref, f"{var}, tidigare granskning", cache)
            if rapport["typ"] != "uppfoljande":
                raise Ogiltig(f"{var}: bara en uppföljande granskning följer upp en tidigare")
            if d["slag"] != "rapport" or d["datum"] is None or rapport["datum"] is None or d["datum"] >= rapport["datum"]:
                raise Ogiltig(f"{var}: {d['titel']} är inte en tidigare granskning")
            tidigare.append(d["granskning_id"])
        rek = [_rekommendation(conn, r, f"{var}, rekommendation {j}", rapport, cache, las_sidor)
               for j, r in enumerate(_lista(a.get("rekommendationer"), var, "rekommendationer"), 1)]
        if not rek:
            raise Ogiltig(f"{var}: rekommendationerna saknas")
        if len({(jamforbar(r["citat"]), r["riktad_till"]) for r in rek}) != len(rek):
            raise Ogiltig(f"{var}: samma rekommendation står två gånger. Ange organen på en och samma rekommendation")
        analys = {
            "granskning_id": rapport["granskning_id"], "version": rapport["version"], "syfte": syfte,
            "syfte_sida": syfte_sida, "bedomning": bedomning, "bedomning_sida": bedomning_sida,
            "sammanfattning": kontrollera_sammanfattning(a.get("sammanfattning"), var),
            "tidigare": sorted(set(tidigare)), "rekommendationer": rek,
        }
        analys["nyckel"] = hashlib.sha256(
            json.dumps(analys, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:24]
        ut.append(analys)
    return ut


_ANALYSFALT = ("version", "syfte", "syfte_sida", "bedomning", "bedomning_sida", "sammanfattning", "nyckel")
_UPPGIFTSFALT = ("organ", "atgard", "status", "datum", "citat", "sida", "kalltyp", "revisionsdokument_id", "version",
                 "sammantrade_id", "dokument_id", "url")


def las_in(conn: psycopg.Connection, data: Any, redaktor: str, nu: datetime, las_sidor: Sidlasare) -> dict:
    """Läser in skillens analyser som utkast. Ett väntande utkast för samma granskning får det nya innehållet och granskas
    på nytt. En publicerad analys ligger kvar tills den nya publiceras. Committar inte."""
    antal = {"nya": 0, "oforandrade": 0}
    for a in sorted(tolka(conn, data, las_sidor), key=lambda a: a["granskning_id"]):
        FLODE.sparra_samma(conn, granskning_id=a["granskning_id"])
        galler = {r["status"]: r for r in conn.execute(
            "SELECT id, status, nyckel FROM revisionsanalys WHERE granskning_id = %s "
            "AND status IN ('utkast', 'granskad', 'publicerad')", (a["granskning_id"],))}
        vantar = galler.get("utkast") or galler.get("granskad")
        if (vantar or galler.get("publicerad") or {"nyckel": None})["nyckel"] == a["nyckel"]:
            antal["oforandrade"] += 1
            continue
        varden = {k: a[k] for k in _ANALYSFALT} | {"redaktor": redaktor, "nu": nu}
        if vantar:
            aid = vantar["id"]
            conn.execute(
                f"UPDATE revisionsanalys SET {', '.join(f'{k} = %({k})s' for k in _ANALYSFALT)}, status = 'utkast', "
                "skapad = %(nu)s, dokument_andrat = NULL, granskad_av = NULL, granskad = NULL, redaktorer = CASE WHEN "
                "%(redaktor)s = ANY(redaktorer) THEN redaktorer ELSE array_append(redaktorer, %(redaktor)s) END "
                "WHERE id = %(id)s", varden | {"id": aid})
            conn.execute("DELETE FROM revisionsrekommendation WHERE analys_id = %s", (aid,))
            conn.execute("DELETE FROM revisionsanalys_tidigare WHERE analys_id = %s", (aid,))
        else:
            aid = conn.execute(
                f"INSERT INTO revisionsanalys (granskning_id, {', '.join(_ANALYSFALT)}, redaktorer, skapad) VALUES "
                f"(%(granskning_id)s, {', '.join(f'%({k})s' for k in _ANALYSFALT)}, ARRAY[%(redaktor)s::text], %(nu)s) "
                "RETURNING id", varden | {"granskning_id": a["granskning_id"]}).fetchone()["id"]
        for gid in a["tidigare"]:
            conn.execute("INSERT INTO revisionsanalys_tidigare (analys_id, granskning_id) VALUES (%s, %s)", (aid, gid))
        for n, r in enumerate(a["rekommendationer"], 1):
            rid = conn.execute(
                "INSERT INTO revisionsrekommendation (analys_id, ordning, citat, sida, riktad_till, organ) "
                "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                (aid, n, r["citat"], r["sida"], r["riktad_till"], r["organ"])).fetchone()["id"]
            for m, u in enumerate(r["uppgifter"], 1):
                conn.execute(
                    f"INSERT INTO revisionsuppgift (rekommendation_id, ordning, {', '.join(_UPPGIFTSFALT)}) "
                    f"VALUES (%s, %s, {', '.join(['%s'] * len(_UPPGIFTSFALT))})", (rid, m, *(u[k] for k in _UPPGIFTSFALT)))
        antal["nya"] += 1
    return antal


# Nya versioner av citerade dokument

def markera_andrat(conn: psycopg.Connection, dokument_id: int, dag: date) -> None:
    """Rapporten eller svaret har fått en ny version: analyserna som citerar det märks "Dokumentet har ändrats"."""
    conn.execute(
        """
        UPDATE revisionsanalys a SET dokument_andrat = %(dag)s
        WHERE a.dokument_andrat IS NULL AND a.status IN ('utkast', 'granskad', 'publicerad') AND (
            EXISTS (SELECT 1 FROM revisionsdokument d WHERE d.id = %(id)s AND d.slag = 'rapport'
                    AND d.granskning_id = a.granskning_id)
            OR EXISTS (SELECT 1 FROM revisionsrekommendation r JOIN revisionsuppgift u ON u.rekommendation_id = r.id
                       WHERE r.analys_id = a.id AND u.revisionsdokument_id = %(id)s))
        """, {"dag": dag, "id": dokument_id})


def ta_stallning(conn: psycopg.Connection, aid: int, redaktor: str) -> dict:
    """En redaktör har läst den nya versionen och analysen håller: märkningen tas bort. Alla citat ur rapporterna och
    svaren ska stå kvar på sina sidor. Annars läses en ny analys in."""
    FLODE.sparra(conn, aid)
    a = _rad(conn, aid)
    if a["dokument_andrat"] is None:
        raise Konflikt("Dokumenten som analysen citerar har inte ändrats")
    senaste = {r["id"]: r for r in conn.execute(
        "SELECT DISTINCT ON (d.id) d.id, d.titel, d.slag, d.granskning_id, v.version, v.sidor FROM revisionsdokument d "
        "JOIN revisionsdokument_version v ON v.dokument_id = d.id ORDER BY d.id, v.version DESC")}
    rapport = next(d for d in senaste.values() if d["slag"] == "rapport" and d["granskning_id"] == a["granskning_id"])
    citat = [(rapport, a["syfte"], a["syfte_sida"]), (rapport, a["bedomning"], a["bedomning_sida"])]
    citat += [(rapport, r["citat"], r["sida"]) for r in conn.execute(
        "SELECT citat, sida FROM revisionsrekommendation WHERE analys_id = %s ORDER BY ordning", (aid,))]
    uppgifter = conn.execute(
        "SELECT u.id, u.citat, u.sida, u.revisionsdokument_id AS dokument_id FROM revisionsuppgift u "
        "JOIN revisionsrekommendation r ON r.id = u.rekommendation_id WHERE r.analys_id = %s "
        "AND u.revisionsdokument_id IS NOT NULL ORDER BY r.ordning, u.ordning", (aid,)).fetchall()
    citat += [(senaste[u["dokument_id"]], u["citat"], u["sida"]) for u in uppgifter]
    for d, text, sida in citat:
        sidor = d["sidor"][sida - 1:sida + 1]
        if not sidor or not star_pa_sidan(text, sidor):
            raise Konflikt(f"Ett citat står inte längre på sidan {sida} i {d['titel']}, version {d['version']}. "
                           "Kör skillen för granskningen och läs in en ny analys")
    conn.execute("UPDATE revisionsanalys SET dokument_andrat = NULL, version = %s WHERE id = %s", (rapport["version"], aid))
    for u in uppgifter:
        conn.execute("UPDATE revisionsuppgift SET version = %s WHERE id = %s", (senaste[u["dokument_id"]]["version"], u["id"]))
    conn.commit()
    return las(conn, aid)


# Granskning

# Rekommendationerna och uppgifterna ingår i innehållet, i ordning och utan sina id:n. Sammanträdet ingår inte, eftersom det
# kan slås ihop med ett annat (#327) utan att källan ändras: protokollet, adressen och datumet är desamma.
FLODE = Flode(
    "revisionsanalys", redaktor="redaktorer", avvisas=True, samma=("granskning_id",),
    innehall=("granskning_id", "version", "syfte", "syfte_sida", "bedomning", "bedomning_sida", "sammanfattning",
              "dokument_andrat"),
    ovrigt=("nyckel",),
    tillhorande="""(SELECT jsonb_build_array(
        (SELECT jsonb_agg(g.granskning_id ORDER BY g.granskning_id) FROM revisionsanalys_tidigare g WHERE g.analys_id = {t}.id),
        (SELECT jsonb_agg(jsonb_build_array(r.ordning, r.citat, r.sida, r.riktad_till, r.organ,
            (SELECT jsonb_agg(jsonb_build_array(u.ordning, u.organ, u.atgard, u.status, u.datum, u.citat, u.sida, u.kalltyp,
                                                u.revisionsdokument_id, u.version, u.dokument_id, u.url) ORDER BY u.ordning)
             FROM revisionsuppgift u WHERE u.rekommendation_id = r.id)) ORDER BY r.ordning)
         FROM revisionsrekommendation r WHERE r.analys_id = {t}.id)))""",
    las=lambda conn, i: las(conn, i),
    texter=Texter("analysen", "en publicerad analys", "en granskad analys",
                  "Ingen godkänner en analys som hen själv har läst in"),
)


def _rad(conn: psycopg.Connection, aid: int) -> dict:
    r = conn.execute(f"SELECT *, {FLODE.markor()} AS versionsmarkor FROM revisionsanalys WHERE id = %s", (aid,)).fetchone()
    if r is None:
        raise LookupError(f"Analysen {aid} finns inte")
    return r


# Läsning

def organet(organ_id: str) -> dict:
    """Organet i API:t. `protokoll` säger om plattformen läser organets protokoll (beslut 1 i #337)."""
    return {"id": organ_id, "namn": ORGANNAMN.get(organ_id, organ_id), "protokoll": organ_id in ORGAN}


def _kopia(dokument_id: int, version: int, sida: int) -> str:
    return f"/api/revision/dokument/{dokument_id}/versioner/{version}#page={sida}"


def _uppgifter(conn: psycopg.Connection, rek_ids: list[int]) -> dict[int, list[dict]]:
    ut: dict[int, list[dict]] = defaultdict(list)
    for u in conn.execute(
        """
        SELECT u.*, d.titel, d.granskning_id, s.organ AS motesorgan, p.paragraf, k.url IS NOT NULL AS finns_kvar
        FROM revisionsuppgift u
        JOIN revisionsrekommendation r ON r.id = u.rekommendation_id JOIN revisionsanalys a ON a.id = r.analys_id
        LEFT JOIN revisionsdokument d ON d.id = u.revisionsdokument_id
        LEFT JOIN sammantrade s ON s.id = u.sammantrade_id
        -- Paragrafen där organet svarade, när en redaktör har bekräftat den.
        LEFT JOIN LATERAL (SELECT min(x.paragraf) AS paragraf FROM revision_koppling x WHERE x.granskning_id = a.granskning_id
                           AND x.sammantrade_id = u.sammantrade_id AND x.status = 'bekraftad') p ON true
        -- Handlingarna länkas så länge de syns på kommunens sida, som i kallelseunderlag.
        LEFT JOIN kallelse k ON k.url = u.url
             AND k.senast_sedd >= (SELECT max(x.senast_sedd) FROM kallelse x WHERE x.organ = k.organ)
        WHERE u.rekommendation_id = ANY(%s) ORDER BY u.rekommendation_id, u.ordning
        """, (rek_ids,)):
        lank = {"rapport": lambda: _kopia(u["revisionsdokument_id"], u["version"], u["sida"]),
                "svar": lambda: _kopia(u["revisionsdokument_id"], u["version"], u["sida"]),
                "protokoll": lambda: f"/api/dokument/{u['dokument_id']}#page={u['sida']}",
                "handlingar": lambda: f"{u['url']}#page={u['sida']}" if u["finns_kvar"] else None}[u["kalltyp"]]()
        ut[u["rekommendation_id"]].append({
            "organ": u["organ"], "atgard": u["atgard"], "status": u["status"], "datum": u["datum"], "citat": u["citat"],
            "kalla": {
                "typ": u["kalltyp"], "sida": u["sida"], "lank": lank, "titel": u["titel"],
                "granskning_id": u["granskning_id"] if u["kalltyp"] == "rapport" else None,
                "sammantrade": {"id": u["sammantrade_id"], "datum": u["datum"], "organ": organet(u["motesorgan"])}
                if u["sammantrade_id"] else None,
                "paragraf": u["paragraf"],
            },
        })
    return ut


def _per_organ(organ: list[str], uppgifter: list[dict]) -> list[dict]:
    """Rekommendationens organ, vart och ett med sina svar, sina åtgärder i tidsordning och sin uppföljningsstatus."""
    ut = []
    for o in organ:
        egna = [{k: v for k, v in u.items() if k != "organ"} for u in uppgifter if u["organ"] == o]
        atgarder: dict[int, list[dict]] = defaultdict(list)
        for u in egna:
            if u["atgard"] is not None:
                atgarder[u["atgard"]].append(u)
        # Den senaste uppgiften gäller. Sorteringen är stabil, så vid samma datum gäller den som står sist i analysen.
        ordnade = [sorted(a, key=lambda u: u["datum"]) for _, a in sorted(atgarder.items())]
        status = uppfoljningsstatus([a[-1]["status"] for a in ordnade])
        ut.append({
            "organ": organet(o), "status": status, "statusnamn": STATUSNAMN[status],
            "svar": [u for u in egna if u["atgard"] is None],
            "atgarder": [[u | {"statusnamn": STATUSNAMN[u["status"]]} for u in a] for a in ordnade],
        })
    return ut


def _ut(conn: psycopg.Connection, rader: list[dict], redaktion: bool) -> list[dict]:
    ids = [r["id"] for r in rader]
    rek: dict[int, list[dict]] = defaultdict(list)
    for r in conn.execute("SELECT * FROM revisionsrekommendation WHERE analys_id = ANY(%s) ORDER BY analys_id, ordning", (ids,)):
        rek[r["analys_id"]].append(r)
    uppgifter = _uppgifter(conn, [r["id"] for rr in rek.values() for r in rr])
    tidigare: dict[int, list[dict]] = defaultdict(list)
    for t in conn.execute(
        "SELECT t.analys_id, g.id, g.titel, g.ar FROM revisionsanalys_tidigare t JOIN revisionsgranskning g "
        "ON g.id = t.granskning_id WHERE t.analys_id = ANY(%s) ORDER BY g.ar, g.id", (ids,)):
        tidigare[t.pop("analys_id")].append(t)
    rapporter = {r["granskning_id"]: r for r in conn.execute(
        "SELECT g.id AS granskning_id, g.titel, g.typ, g.ar, d.id AS dokument_id FROM revisionsgranskning g "
        "JOIN revisionsdokument d ON d.granskning_id = g.id AND d.slag = 'rapport' WHERE g.id = ANY(%s)",
        ([r["granskning_id"] for r in rader],))}
    ut = []
    for a in rader:
        rapport = rapporter[a["granskning_id"]]

        def stalle(text: str, sida: int) -> dict:
            return {"text": text, "sida": sida, "lank": _kopia(rapport["dokument_id"], a["version"], sida)}

        d = {
            "id": a["id"], "publicerad": a["publicerad"], "dokument_andrat": a["dokument_andrat"],
            "syfte": stalle(a["syfte"], a["syfte_sida"]), "bedomning": stalle(a["bedomning"], a["bedomning_sida"]),
            "sammanfattning": a["sammanfattning"], "tidigare": tidigare[a["id"]],
            "rekommendationer": [{
                **stalle(r["citat"], r["sida"]), "id": r["id"], "riktad_till": r["riktad_till"],
                "organ": _per_organ(r["organ"], uppgifter[r["id"]])} for r in rek[a["id"]]],
        }
        if redaktion:
            d |= {"granskning": a["status"], "versionsmarkor": a["versionsmarkor"],
                  "om": {"id": a["granskning_id"], "titel": rapport["titel"], "ar": rapport["ar"],
                         "typnamn": TYPNAMN.get(rapport["typ"])}}
            d |= {k: a[k] for k in ("redaktorer", "skapad", "granskad_av", "granskad", "publicerad_av", "avvisad_av",
                                    "avvisad", "avvisning", "aterkallad_av", "aterkallad", "aterkallelse")}
        ut.append(d)
    return ut


def las(conn: psycopg.Connection, aid: int) -> dict:
    """Analysen som redaktionen ser den."""
    return _ut(conn, [_rad(conn, aid)], True)[0]


def publicerad(conn: psycopg.Connection, granskning_id: int) -> dict | None:
    """Granskningens publicerade analys, som läsaren ser den."""
    rader = conn.execute("SELECT * FROM revisionsanalys WHERE granskning_id = %s AND status = 'publicerad'",
                         (granskning_id,)).fetchall()
    return next(iter(_ut(conn, rader, False)), None)


def foljs_upp_av(conn: psycopg.Connection, granskning_id: int) -> list[dict]:
    """De uppföljande granskningarna av granskningen, med revisionens egen bedömning, ur publicerade analyser."""
    return [{"id": r["granskning_id"], "titel": r["titel"], "ar": r["ar"],
             "bedomning": {"text": r["bedomning"], "sida": r["bedomning_sida"],
                           "lank": _kopia(r["dokument_id"], r["version"], r["bedomning_sida"])}}
            for r in conn.execute(
        "SELECT a.granskning_id, a.bedomning, a.bedomning_sida, a.version, g.titel, g.ar, d.id AS dokument_id "
        "FROM revisionsanalys_tidigare t JOIN revisionsanalys a ON a.id = t.analys_id AND a.status = 'publicerad' "
        "JOIN revisionsgranskning g ON g.id = a.granskning_id "
        "JOIN revisionsdokument d ON d.granskning_id = g.id AND d.slag = 'rapport' "
        "WHERE t.granskning_id = %s ORDER BY g.ar, g.id", (granskning_id,))]


def uppfoljning(conn: psycopg.Connection) -> dict[int, dict]:
    """För varje granskning med en publicerad analys: antalet rekommendationer och de uppföljningsstatusar som finns, i
    statusarnas ordning. För listan och dess filter."""
    rek: dict[int, dict] = {}
    for r in conn.execute("SELECT r.id, r.organ, a.granskning_id FROM revisionsrekommendation r JOIN revisionsanalys a "
                          "ON a.id = r.analys_id WHERE a.status = 'publicerad' ORDER BY r.id"):
        rek[r["id"]] = r
    uppgifter = _uppgifter(conn, list(rek))
    ut: dict[int, dict] = {}
    for rid, r in rek.items():
        g = ut.setdefault(r["granskning_id"], {"rekommendationer": 0, "statusar": set()})
        g["rekommendationer"] += 1
        g["statusar"] |= {o["status"] for o in _per_organ(r["organ"], uppgifter[rid])}
    for g in ut.values():
        g["statusar"] = [{"id": s, "namn": namn} for s, namn in STATUSNAMN.items() if s in g["statusar"]]
    return ut


def redaktionen(conn: psycopg.Connection) -> dict:
    """Redaktionens vy: analyserna i alla granskningsstatusar. Publicerade med ändrade dokument står för sig."""
    rader = conn.execute(
        f"SELECT *, {FLODE.markor()} AS versionsmarkor FROM revisionsanalys "
        "ORDER BY array_position(%s::text[], status), skapad DESC, id DESC", (list(GRANSKNING),)).fetchall()
    alla = _ut(conn, rader, True)
    return {"analyser": alla,
            "andrade": [a for a in alla if a["granskning"] == "publicerad" and a["dokument_andrat"]]}


# Underlaget till skillen

def underlag(conn: psycopg.Connection, rapport: str | None = None) -> dict:
    """Granskningarna som analyseras, med var organens svar finns. Med `rapport` (id på kommunens sida) bara den, med
    sidornas text. Bara läsning."""
    ut = []
    for g in conn.execute(
        """
        SELECT g.id, g.titel, g.ar, g.typ, g.organ, g.rapportdatum, d.id AS dokument_id, d.sitevision_id, v.version, v.sidor,
               (SELECT string_agg(a.status, ', ' ORDER BY a.id) FROM revisionsanalys a WHERE a.granskning_id = g.id
                AND a.status IN ('utkast', 'granskad', 'publicerad')) AS analys,
               EXISTS (SELECT 1 FROM revisionsanalys a WHERE a.granskning_id = g.id AND a.status = 'publicerad'
                       AND a.dokument_andrat IS NOT NULL) AS dokument_andrat
        FROM revisionsgranskning g JOIN revisionsdokument d ON d.granskning_id = g.id AND d.slag = 'rapport'
        JOIN LATERAL (SELECT version, sidor FROM revisionsdokument_version WHERE dokument_id = d.id
                      ORDER BY version DESC LIMIT 1) v ON true
        WHERE g.typ = ANY(%s) AND (%s::text IS NULL OR d.sitevision_id = %s) ORDER BY g.ar DESC, g.id
        """, (list(ANALYSERAS), rapport, rapport)).fetchall():
        rad = {"rapport": g["sitevision_id"], "titel": g["titel"], "ar": g["ar"], "typ": g["typ"], "organ": g["organ"],
               "rapportdatum": g["rapportdatum"], "version": g["version"], "analys": g["analys"],
               "dokument_andrat": g["dokument_andrat"],
               "svar_i_protokollen": conn.execute(
                   """
                   SELECT s.organ, s.datum, k.paragraf,
                          (SELECT coalesce(array_agg(x.url ORDER BY x.typ <> 'handlingar', x.id), '{}') FROM kallelse x
                           WHERE x.organ = s.organ AND x.datum = s.datum AND x.ersatt_av IS NULL) AS handlingar
                   FROM revision_koppling k JOIN sammantrade s ON s.id = k.sammantrade_id
                   WHERE k.granskning_id = %s AND k.status = 'bekraftad' ORDER BY s.datum, k.paragraf
                   """, (g["id"],)).fetchall(),
               "publicerade_svar": [], "obekraftade_forslag": conn.execute(
                   "SELECT count(*) AS n FROM revision_koppling WHERE granskning_id = %s AND status = 'forslag'",
                   (g["id"],)).fetchone()["n"]}
        for s in conn.execute(
            "SELECT DISTINCT ON (d.id) d.sitevision_id AS dokument, d.organ, v.sidor FROM revisionsdokument d "
            "JOIN revisionsdokument_version v ON v.dokument_id = d.id WHERE d.granskning_id = %s AND d.slag = 'svar' "
            "ORDER BY d.id, v.version DESC", (g["id"],)):
            rad["publicerade_svar"].append(s if rapport else {k: s[k] for k in ("dokument", "organ")})
        if rapport:
            rad["sidor"] = g["sidor"]
        ut.append(rad)
    return {"granskningar": ut}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m app.revisionsanalys",
                                description="Läser in skillens analyser av revisionens granskningar som utkast.")
    p.add_argument("fil", nargs="?", help="JSON-filen, eller - för stdin")
    p.add_argument("--redaktor", help="E-post till redaktören som läser in")
    p.add_argument("--prova", action="store_true", help="Kontrollera filen och visa resultatet utan att spara")
    p.add_argument("--underlag", nargs="?", const="", metavar="RAPPORT",
                   help="Skriv granskningarna som JSON. Med en rapports id också sidornas text. Inget sparas")
    a = p.parse_args(argv)
    url = os.environ["DATABASE_URL"]
    if a.underlag is not None:
        with db.connect(url) as conn:
            print(json.dumps(underlag(conn, a.underlag or None), ensure_ascii=False, indent=1, default=str))
        return
    if not a.fil or not a.redaktor:
        p.error("ange filen och --redaktor")
    data = json.load(sys.stdin if a.fil == "-" else open(a.fil, encoding="utf-8"))
    db.migrate(url)
    with db.connect(url) as conn, Handlingar() as handlingar:
        try:
            res = las_in(conn, data, a.redaktor, datetime.now(timezone.utc), handlingar.sidor)
        except (Ogiltig, Konflikt) as e:
            raise SystemExit(str(e)) from None
        if a.prova:
            conn.rollback()
        else:
            conn.commit()
    print(f"{res['nya'] + res['oforandrade']} analyser: {res['nya']} nya utkast, {res['oforandrade']} oförändrade."
          + (" Provet sparades inte." if a.prova else ""))


if __name__ == "__main__":
    main()
