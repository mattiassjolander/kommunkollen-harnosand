"""Detaljplaner och planprogram (#237): lagring, historik över skedena, planhandlingar och kopplingsförslag.

Begreppen finns i GLOSSARY.md, avsnitt Detaljplaner. Hur kommunens sidor läses står i app.sources.detaljplaner.

**Lagringen.** En plan känns igen på sin sida (`sokvag`). Det som lästes från sidan senast står på planen. När planens
skede skiljer sig från det senast lästa sparas skedet i historiken. Ett skede som inte gick att läsa (en avvikelse)
sparas inte i historiken. En plan som inte längre står i listan finns kvar, märkt "inte längre under framtagande" med
datum och sitt senast kända skede. Står den i listan igen tas märkningen bort. En plansida som inte gick att hämta
ändrar ingenting på planen.

**Kopplingsförslagen** (ADR-0002) görs mellan en plan och behandlingar i protokollen, när behandlingens rubrik

- har ett diarienummer som planens sida anger (`grund` diarienummer), eller
- är om en plan (innehåller detaljplan, planprogram, planbesked, planuppdrag eller planändring) och innehåller planens
  namn (`namn`) eller en fastighetsbeteckning ur planens namn eller rubrik, till exempel Fastlandet 2:64
  (`fastighetsbeteckning`). En behandling som innehåller en plans namn får inga förslag om andra planer genom bara
  fastighetsbeteckningen.

"m.fl." i slutet av namnet räknas inte. Förslagen räknas om efter varje insamling. En redaktör bekräftar eller avvisar
dem i Redaktion › Kopplingar. Bara bekräftade kopplingar visas på planens sida.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from datetime import date, datetime, timezone

import psycopg
from psycopg.types.json import Jsonb

from .sources.detaljplaner import SIDA, SKEDESNAMN, Planlista
from .sources.harnosand import organ_ref
from . import behandlingar as behandlingar_, radval
from .gallande_uppgifter import satt_rubriker
from .styrande_dokument import normalisera_diarienummer

DATAKALLA = "harnosand-detaljplaner"
TYPNAMN = {"detaljplan": "Detaljplan", "planprogram": "Planprogram"}


# Lagring

def kanda_dokument(conn: psycopg.Connection) -> set[str]:
    """Dokumentens adresser som redan är hämtade."""
    return {r["url"] for r in conn.execute("SELECT url FROM detaljplan_dokument WHERE innehall IS NOT NULL")}


def _skeden_json(sida) -> list[dict]:
    return [{"skede": s.skede, "rubrik": s.rubrik, "datum": s.datum.isoformat() if s.datum else None, "text": s.text}
            for s in sida.skeden]


def _lagra_dokument(conn: psycopg.Connection, plan_id: int, plan, korning_id: int, hamtad: datetime,
                    idag: date) -> bool:
    """Planhandlingarna på sidan. True om något ändrades."""
    andrad = False
    befintliga = {r["url"]: r for r in conn.execute(
        "SELECT id, url, titel, grupp, ordning, borttagen, innehall IS NOT NULL AS hamtad FROM detaljplan_dokument "
        "WHERE plan_id = %s", (plan_id,))}
    pa_sidan = set()
    for i, d in enumerate(plan.sida.dokument):
        pa_sidan.add(d.url)
        innehall = plan.filer.get(d.url)
        b = befintliga.get(d.url)
        if b is None:
            conn.execute(
                """
                INSERT INTO detaljplan_dokument (plan_id, url, titel, grupp, ordning, forst_sedd, senast_sedd)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (plan_id, d.url, d.titel, d.grupp, i, hamtad, hamtad),
            )
            andrad = True
        else:
            andrad |= (b["titel"], b["grupp"], b["ordning"], b["borttagen"]) != (d.titel, d.grupp, i, None)
            conn.execute(
                "UPDATE detaljplan_dokument SET titel = %s, grupp = %s, ordning = %s, senast_sedd = %s, borttagen = NULL "
                "WHERE id = %s", (d.titel, d.grupp, i, hamtad, b["id"]))
        if innehall is not None and not (b and b["hamtad"]):
            conn.execute(
                """
                UPDATE detaljplan_dokument SET innehall = %s, sha256 = %s, storlek = %s, hamtad = %s, korning_id = %s
                WHERE plan_id = %s AND url = %s
                """,
                (innehall, hashlib.sha256(innehall).hexdigest(), len(innehall), hamtad, korning_id, plan_id, d.url),
            )
            andrad = True
    for url, b in befintliga.items():
        if url not in pa_sidan and b["borttagen"] is None:
            conn.execute("UPDATE detaljplan_dokument SET borttagen = %s WHERE id = %s", (idag, b["id"]))
            andrad = True
    return andrad


def lagra(conn: psycopg.Connection, lista: Planlista, korning_id: int, hamtad: datetime, idag: date) -> dict:
    """Lagrar planerna från en kontroll. Ger antal nya, ändrade och oförändrade planer."""
    antal = {"nya": 0, "andrade": 0, "oforandrade": 0}
    alla = {r["sokvag"]: r for r in conn.execute("SELECT * FROM detaljplan")}
    i_listan = {p.lank.sokvag for p in lista.planer}
    borta = [r for s, r in alla.items() if s not in i_listan and r["inte_under_framtagande"] is None]
    aktiva = sum(1 for r in alla.values() if r["inte_under_framtagande"] is None)
    if len(borta) > max(5, aktiva // 2):
        # Så många planer borta på en gång tyder på en ändrad sida. Kontrollen misslyckas och inget lagras.
        raise ValueError(f"{len(borta)} av {aktiva} planer saknas i listan, sidan kan ha ändrats")

    for plan in lista.planer:
        lank, sida = plan.lank, plan.sida
        fore = alla.get(lank.sokvag)
        if fore is None:
            if sida is None:
                continue  # en ny plan vars sida inte gick att hämta läses vid nästa kontroll
            plan_id = conn.execute(
                "INSERT INTO detaljplan (sokvag, url, namn, forst_sedd, senast_sedd) VALUES (%s, %s, %s, %s, %s) "
                "RETURNING id", (lank.sokvag, lank.url, lank.namn, hamtad, hamtad)).fetchone()["id"]
            andrad = True
        else:
            plan_id = fore["id"]
            andrad = fore["inte_under_framtagande"] is not None or (fore["url"], fore["namn"]) != (lank.url, lank.namn)
            conn.execute("UPDATE detaljplan SET url = %s, namn = %s, senast_sedd = %s, inte_under_framtagande = NULL "
                         "WHERE id = %s", (lank.url, lank.namn, hamtad, plan_id))
        if sida is None:
            antal["andrade" if andrad else "oforandrade"] += 1
            continue
        datum = next((s.datum for s in sida.skeden if s.skede == sida.skede), None)
        varden = (sida.rubrik, sida.typ, sida.skede, datum, _skeden_json(sida), sida.diarienummer, sida.avvikelser,
                  sida.uppdaterad)
        if fore is None or varden != (fore["rubrik"], fore["typ"], fore["skede"], fore["skede_datum"], fore["skeden"],
                                      fore["diarienummer"], fore["avvikelser"], fore["sidan_uppdaterad"]):
            andrad = True
        conn.execute(
            """
            UPDATE detaljplan SET rubrik = %s, typ = %s, skede = %s, skede_datum = %s, skeden = %s, diarienummer = %s,
                avvikelser = %s, sidan_uppdaterad = %s, senast_last = %s WHERE id = %s
            """,
            (*varden[:4], Jsonb(varden[4]), *varden[5:], hamtad, plan_id),
        )
        if sida.skede is not None:
            senaste = conn.execute(
                "SELECT id, skede, datum FROM detaljplan_skede WHERE plan_id = %s ORDER BY sedd DESC, id DESC LIMIT 1",
                (plan_id,)).fetchone()
            if senaste is None or senaste["skede"] != sida.skede:
                conn.execute("INSERT INTO detaljplan_skede (plan_id, skede, datum, sedd, korning_id) "
                             "VALUES (%s, %s, %s, %s, %s)", (plan_id, sida.skede, datum, hamtad, korning_id))
            elif senaste["datum"] != datum:
                conn.execute("UPDATE detaljplan_skede SET datum = %s WHERE id = %s", (datum, senaste["id"]))
        andrad |= _lagra_dokument(conn, plan_id, plan, korning_id, hamtad, idag)
        antal["nya" if fore is None else "andrade" if andrad else "oforandrade"] += 1

    for r in borta:
        conn.execute("UPDATE detaljplan SET inte_under_framtagande = %s WHERE id = %s", (idag, r["id"]))
        antal["andrade"] += 1
    foresla_kopplingar(conn)
    return antal


# Kopplingsförslag

_PLANORD = re.compile(r"detaljplan|planprogram|planbesked|planuppdrag|planändring", re.IGNORECASE)
_BETECKNING = re.compile(r"(?<![\wÅÄÖåäö])([A-ZÅÄÖ][A-Za-zÅÄÖåäö-]+\s+\d+:\d+)(?!\d)")
_MFL = re.compile(r"\s*m\.\s?fl\.?\s*$", re.IGNORECASE)


def _hel_fras(fras: str) -> re.Pattern:
    return re.compile(rf"(?<![\wÅÄÖåäö]){re.escape(' '.join(fras.split()))}(?![\wÅÄÖåäö]|:\d)", re.IGNORECASE)


def _namn(plan: dict) -> str:
    return _MFL.sub("", plan["namn"]).strip(" .")


def _beteckningar(plan: dict) -> set[str]:
    return {" ".join(b.split()) for t in (plan["namn"], plan["rubrik"] or "") for b in _BETECKNING.findall(t)}


def forslag(planer: list[dict], behandlingar: list[dict]) -> dict[tuple[int, int, int], tuple[str, str]]:
    """{(plan_id, sammantrade_id, paragraf): (grund, underlag)} enligt reglerna i modulens beskrivning."""
    regler = []
    for p in planer:
        dnr = {n for d in p["diarienummer"] if (n := normalisera_diarienummer(d, None))}
        regler.append((p, dnr, _hel_fras(_namn(p)), [(b, _hel_fras(b)) for b in sorted(_beteckningar(p))]))
    ut: dict[tuple[int, int, int], tuple[str, str]] = {}
    for b in behandlingar:
        rubrik = " ".join(b["rubrik"].split())
        om_plan = bool(_PLANORD.search(rubrik))
        bdnr = {n for d in b["diarienummer"] or [] if (n := normalisera_diarienummer(d, b["organ"]))}
        starka: dict[int, tuple[str, str]] = {}
        svaga: dict[int, tuple[str, str]] = {}
        for p, dnr, namn, beteckningar in regler:
            if dnr & bdnr:
                starka[p["id"]] = ("diarienummer", next(d for d in p["diarienummer"]
                                                         if normalisera_diarienummer(d, None) in bdnr))
            elif om_plan and (m := namn.search(rubrik)):
                starka[p["id"]] = ("namn", m[0])
            elif om_plan:
                for bet, monster in beteckningar:
                    if m := monster.search(rubrik):
                        svaga[p["id"]] = ("fastighetsbeteckning", m[0])
                        break
        valda = starka or svaga
        for plan_id, grund in valda.items():
            ut[(plan_id, b["sammantrade_id"], b["paragraf"])] = grund
    return ut


def foresla_kopplingar(conn: psycopg.Connection) -> dict[str, int]:
    """Räknar om förslagen. Redaktörens beslut står kvar."""
    planer = conn.execute("SELECT id, namn, rubrik, diarienummer FROM detaljplan").fetchall()
    # Rubrikerna och diarienumren med publicerade rättelser (#101).
    behandlingar = behandlingar_.las(conn) if planer else []
    nya = forslag(planer, behandlingar) if planer else {}
    antal = {"nya": 0, "borttagna": 0}
    for r in conn.execute("SELECT id, plan_id, sammantrade_id, paragraf, status, grund, underlag "
                          "FROM detaljplan_koppling").fetchall():
        nyckel = (r["plan_id"], r["sammantrade_id"], r["paragraf"])
        grund = nya.pop(nyckel, None)
        if r["status"] != "forslag":
            continue
        if grund is None:
            conn.execute("DELETE FROM detaljplan_koppling WHERE id = %s", (r["id"],))
            antal["borttagna"] += 1
        elif grund != (r["grund"], r["underlag"]):
            conn.execute("UPDATE detaljplan_koppling SET grund = %s, underlag = %s WHERE id = %s", (*grund, r["id"]))
    for (plan_id, sammantrade_id, paragraf), (grund, underlag) in nya.items():
        conn.execute(
            "INSERT INTO detaljplan_koppling (plan_id, sammantrade_id, paragraf, grund, underlag, status) "
            "VALUES (%s, %s, %s, %s, %s, 'forslag')", (plan_id, sammantrade_id, paragraf, grund, underlag))
        antal["nya"] += 1
    return antal


def _kopplingar(conn: psycopg.Connection, villkor: str, parametrar: dict) -> list[dict]:
    rader = conn.execute(
        f"""
        SELECT k.*, p.namn AS plan_namn, p.typ AS plan_typ, s.organ, s.datum, b.rubrik
        FROM detaljplan_koppling k
        JOIN detaljplan p ON p.id = k.plan_id
        JOIN sammantrade s ON s.id = k.sammantrade_id
        LEFT JOIN LATERAL (SELECT rubrik FROM behandling WHERE sammantrade_id = k.sammantrade_id
                           AND paragraf = k.paragraf ORDER BY {radval.forst()} LIMIT 1) b ON true
        {villkor}
        ORDER BY s.datum DESC NULLS LAST, k.paragraf, k.id
        """,
        parametrar,
    ).fetchall()
    satt_rubriker(conn, rader)
    ut = [{
        "id": r["id"], "status": r["status"], "grund": r["grund"], "underlag": r["underlag"],
        "redaktor": r["redaktor"], "beslutad": r["beslutad"],
        "plan": {"id": r["plan_id"], "namn": r["plan_namn"], "typ": r["plan_typ"]},
        "behandling": {"sammantrade": {"id": r["sammantrade_id"], "datum": r["datum"], "organ": organ_ref(r["organ"])},
                       "paragraf": r["paragraf"], "rubrik": r["rubrik"]},
    } for r in rader if r["rubrik"] is not None]
    historik: dict[int, list[dict]] = defaultdict(list)
    if ut:
        for h in conn.execute(
            "SELECT koppling_id, status, redaktor, tid, motivering FROM detaljplan_kopplingsbeslut "
            "WHERE koppling_id = ANY(%s) ORDER BY tid, id", ([k["id"] for k in ut],),
        ):
            historik[h["koppling_id"]].append({"status": h["status"], "redaktor": h["redaktor"], "tid": h["tid"],
                                                "motivering": h["motivering"]})
    for k in ut:
        k["historik"] = historik[k["id"]]
    return ut


def lista_kopplingar(conn: psycopg.Connection, status: str, redaktor: str | None = None) -> list[dict]:
    if redaktor is None:
        return _kopplingar(conn, "WHERE k.status = %(s)s", {"s": status})
    return _kopplingar(conn, "WHERE k.status = %(s)s AND k.redaktor = %(r)s", {"s": status, "r": redaktor})


class OgiltigtBeslut(ValueError):
    """Beslutet går inte att fatta, t.ex. att ändra ett beslut utan motivering."""


def besluta(conn: psycopg.Connection, koppling_id: int, status: str, redaktor: str,
            motivering: str | None = None) -> dict:
    """En redaktör bekräftar eller avvisar ett förslag, eller ändrar ett tidigare beslut med motivering."""
    rad = conn.execute("SELECT status FROM detaljplan_koppling WHERE id = %s FOR UPDATE", (koppling_id,)).fetchone()
    if rad is None:
        raise LookupError(f"Kopplingen {koppling_id} finns inte")
    fore = rad["status"]
    motivering = (motivering or "").strip() or None
    if status not in ("forslag", "bekraftad", "avvisad"):
        raise OgiltigtBeslut(f"Okänt beslut: {status}")
    if status == fore:
        raise OgiltigtBeslut("Kopplingen har redan det beslutet")
    if fore != "forslag" and motivering is None:
        raise OgiltigtBeslut("Att ändra ett beslut kräver en motivering")
    nu = datetime.now(timezone.utc)
    if status == "forslag":
        conn.execute("UPDATE detaljplan_koppling SET status = 'forslag', redaktor = NULL, beslutad = NULL WHERE id = %s",
                     (koppling_id,))
    else:
        conn.execute("UPDATE detaljplan_koppling SET status = %s, redaktor = %s, beslutad = %s WHERE id = %s",
                     (status, redaktor, nu, koppling_id))
    conn.execute("INSERT INTO detaljplan_kopplingsbeslut (koppling_id, status, redaktor, tid, motivering) "
                 "VALUES (%s, %s, %s, %s, %s)", (koppling_id, status, redaktor, nu, motivering))
    # Ett förslag som lagts tillbaka och inte längre stämmer tas bort.
    foresla_kopplingar(conn)
    rader = _kopplingar(conn, "WHERE k.id = %(id)s", {"id": koppling_id})
    if not rader:
        return {"id": koppling_id, "status": "borttagen"}
    return rader[0]


# Läsning

def kontrollerad(conn: psycopg.Connection) -> str | None:
    """När listan senast kontrollerades utan att kontrollen misslyckades."""
    rad = conn.execute(
        "SELECT max(avslutad) AS t FROM kallkorning WHERE datakalla_id = %s AND status <> 'misslyckad'",
        (DATAKALLA,)).fetchone()
    return rad["t"].isoformat() if rad and rad["t"] else None


def _kalla(conn: psycopg.Connection) -> dict:
    return {"titel": "Detaljplaner under framtagande", "url": SIDA, "kontrollerad": kontrollerad(conn)}


def _iso(d) -> str | None:
    return d.isoformat() if d else None


def _senast_kanda(conn: psycopg.Connection) -> dict[int, dict]:
    """Det senast lästa skedet per plan, ur historiken."""
    return {r["plan_id"]: {"skede": r["skede"], "namn": SKEDESNAMN[r["skede"]], "datum": _iso(r["datum"]),
                           "sedd": r["sedd"].isoformat()}
            for r in conn.execute("SELECT DISTINCT ON (plan_id) plan_id, skede, datum, sedd FROM detaljplan_skede "
                                  "ORDER BY plan_id, sedd DESC, id DESC")}


def _rad(r: dict, senast: dict | None) -> dict:
    return {
        "id": r["id"], "namn": r["namn"], "rubrik": r["rubrik"], "typ": r["typ"],
        "skede": ({"skede": r["skede"], "namn": SKEDESNAMN[r["skede"]], "datum": _iso(r["skede_datum"])}
                  if r["skede"] else None),
        # När skedet inte gick att läsa nu: det senast lästa skedet, ur historiken.
        "senast_kanda_skede": senast if not r["skede"] else None,
        "avvikelser": list(r["avvikelser"]),
        "under_framtagande": r["inte_under_framtagande"] is None,
        "inte_under_framtagande": _iso(r["inte_under_framtagande"]),
        "kommunens_url": r["url"],
    }


def lista(conn: psycopg.Connection) -> dict:
    senast = _senast_kanda(conn)
    rader = conn.execute("SELECT * FROM detaljplan ORDER BY namn COLLATE \"C\", id").fetchall()
    planer = sorted((_rad(r, senast.get(r["id"])) for r in rader), key=lambda p: p["namn"].casefold())
    return {"planer": planer, "kalla": _kalla(conn)}


def las(conn: psycopg.Connection, plan_id: int) -> dict | None:
    r = conn.execute("SELECT * FROM detaljplan WHERE id = %s", (plan_id,)).fetchone()
    if r is None:
        return None
    historik = [{"skede": h["skede"], "namn": SKEDESNAMN[h["skede"]], "datum": _iso(h["datum"]),
                 "sedd": h["sedd"].isoformat()}
                for h in conn.execute("SELECT skede, datum, sedd FROM detaljplan_skede WHERE plan_id = %s "
                                      "ORDER BY sedd, id", (plan_id,))]
    dokument = [{"id": d["id"], "titel": d["titel"], "grupp": d["grupp"], "kommunens_url": d["url"],
                 "kopia": f"/api/detaljplaner/{plan_id}/dokument/{d['id']}" if d["sparad"] else None,
                 "storlek": d["storlek"], "borttagen": _iso(d["borttagen"])}
                for d in conn.execute(
                    "SELECT id, titel, grupp, url, storlek, borttagen, innehall IS NOT NULL AS sparad "
                    "FROM detaljplan_dokument WHERE plan_id = %s ORDER BY borttagen NULLS FIRST, ordning, id",
                    (plan_id,))]
    kopplingar = _kopplingar(conn, "WHERE k.plan_id = %(p)s AND k.status = 'bekraftad'", {"p": plan_id})
    return {
        **_rad(r, historik[-1] if historik else None),
        "skeden": [{**s, "namn": SKEDESNAMN[s["skede"]]} for s in r["skeden"]],
        "diarienummer": list(r["diarienummer"]),
        "sidan_uppdaterad": _iso(r["sidan_uppdaterad"]),
        "forst_sedd": r["forst_sedd"].isoformat(), "senast_last": _iso(r["senast_last"]),
        "historik": historik,
        "dokument": dokument,
        "behandlingar": [{**k["behandling"], "grund": k["grund"], "underlag": k["underlag"]} for k in kopplingar],
        "kalla": _kalla(conn),
    }


def fil(conn: psycopg.Connection, plan_id: int, dokument_id: int) -> dict | None:
    return conn.execute(
        "SELECT innehall, sha256, titel, url FROM detaljplan_dokument WHERE plan_id = %s AND id = %s "
        "AND innehall IS NOT NULL", (plan_id, dokument_id)).fetchone()


def for_behandling(conn: psycopg.Connection, sammantrade_id: int, paragraf: int) -> list[dict]:
    """De planer som en redaktör har kopplat till behandlingen."""
    return [{"id": r["id"], "namn": r["namn"], "typ": r["typ"]} for r in conn.execute(
        """
        SELECT p.id, p.namn, p.typ FROM detaljplan_koppling k JOIN detaljplan p ON p.id = k.plan_id
        WHERE k.sammantrade_id = %s AND k.paragraf = %s AND k.status = 'bekraftad' ORDER BY p.namn
        """,
        (sammantrade_id, paragraf))]
