"""Lagvarningar (#243): uppgifterna tyder på att något *kan* avvika från en bestämd paragraf i kommunallagen.

Varningarna är redaktionens verktyg och visas aldrig för läsare. Plattformen gör ingen rättslig bedömning: en
varning anger lagrummet, de uppgifter den bygger på med källa och sida, och formuleringen "kan avvika". En
redaktör bedömer saken och sätter status.

Bara kommunallagen (SFS 2017:725) och bara regelbaserade kontroller av uppgifter som plattformen redan har läst in.
Varje lagrum är kontrollerat mot lagtexten på riksdagen.se (ändrad t.o.m. SFS 2026:1991). Det som inte säkert
har lästs in kontrolleras inte, så ingen varning bygger på en gissning:

- **jav**: en ledamot som närvarolistan anger som jävig i en paragraf har en röst (ja, nej eller avstår) i
  voteringslistan för samma paragraf. Namnen ska vara exakt lika, och samma namn får inte stå två gånger i
  närvarolistan. En publicerad rättelse av rösten gör uppgiften osäker, och då kontrolleras den inte.
  Fullmäktige 5 kap. 47 §, nämnder 6 kap. 30 §.
- **beslutforhet**: i kommunfullmäktige anger närvarolistan högst hälften så många beslutande som fullmäktige har
  ledamöter. Antalet ledamöter är antalet mandat i Valmyndighetens uppgifter (#65) för mandatperioden, som börjar
  den 15 oktober valåret (5 kap. 9 §). Jäviga räknas som närvarande. Kontrollen görs inte när tolkningen har
  flaggat närvarolistan, när protokollet är OCR-läst eller när ingen beslutande har lästs in. 5 kap. 45 §.
  Nämndernas antal ledamöter finns inte i datan, så nämnderna (6 kap. 27 §) kontrolleras inte.
- **motion**: en motion som kommunfullmäktige har överlämnat för beredning har inte besvarats inom ett år, eller
  besvarades senare än ett år efter att den väcktes. Bara motioner där det säkert står när de väcktes räknas, inte
  en osäker koppling på rubriken. Medborgarförslag räknas inte, eftersom protokollen inte anger när de väcktes.
  5 kap. 35 §. Den tidigare markeringen "Mer än ett år" i statistiken har flyttats hit.

Justeringen (5 kap. 69 §, 8 kap. 12 §), budgeten, balanskravet och årsredovisningen (11 kap.) kontrolleras inte:
justeringsdatum och anslag läses inte in, och kapitel 11 är inte verifierat.
"""

from __future__ import annotations

import argparse
import os
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

import psycopg
from psycopg.types.json import Jsonb

from . import kalender, motioner, radval
from .sokindex import paragrafsida
from .sources.harnosand import organ_ref

# Lagrummen, med id "kapitel:paragraf".
LAGRUM = {
    "5:35": "5 kap. 35 §",
    "5:45": "5 kap. 45 §",
    "5:47": "5 kap. 47 §",
    "6:30": "6 kap. 30 §",
}

KONTROLLER = {
    "jav": "Jävig ledamot röstar",
    "beslutforhet": "Högst hälften av ledamöterna närvarande",
    "motion": "Motion inte besvarad inom ett år",
}

# En kort förklaring per lagrum. Den återger lagens krav, inte någon bedömning av fallet.
FORKLARING = {
    "5:47": "En ledamot i fullmäktige får inte delta i handläggningen av ett ärende som personligen rör ledamoten "
            "eller en närstående (kommunallagen 5 kap. 47 §). Protokollet anger ledamoten som jävig i paragrafen, "
            "men voteringslistan anger en röst från ledamoten.",
    "6:30": "Den som är jävig får inte delta eller närvara vid nämndens handläggning av ärendet (kommunallagen "
            "6 kap. 30 §). Protokollet anger ledamoten som jävig i paragrafen, men voteringslistan anger en röst "
            "från ledamoten.",
    "5:45": "Fullmäktige får handlägga ett ärende bara om mer än hälften av ledamöterna är närvarande "
            "(kommunallagen 5 kap. 45 §). Närvarolistan kan vara ofullständig, och ledamöter som inte står i den "
            "kan ha varit närvarande.",
    "5:35": "En motion bör beredas så att fullmäktige kan fatta beslut inom ett år från det att den väcktes. Går "
            "det inte ska det anmälas till fullmäktige inom samma tid, och fullmäktige får då avskriva motionen "
            "(kommunallagen 5 kap. 35 §). Plattformen ser inte om en sådan anmälan har gjorts.",
}

STATUSAR = {
    "ny": "Ny",
    "avvikelse": "Bedömd som avvikelse",
    "inte_avvikelse": "Inte en avvikelse",
    "anmald": "Anmäld",
}


class Ogiltig(ValueError):
    pass


@dataclass
class Varning:
    kontroll: str
    # Identifierar varningen inom kontrollen och sammanträdet, också efter en omtolkning: paragrafen och namnet. Tom
    # när varningen gäller hela sammanträdet. Sammanträdets datum och tid ingår inte, eftersom de kan ändras (#327).
    nyckel: str
    lagrum: str
    organ: str
    sammantrade_id: int | None
    datum: date | None
    paragraf: int | None
    text: str
    paragrafer: list[int] = field(default_factory=list)
    sida: int | None = None
    dokument_id: int | None = None
    underlag: list[dict] = field(default_factory=list)


# Hjälpfunktioner

class _Kallor:
    """Sammanträdenas datum och protokoll, och sidan där en paragraf börjar. Protokolltexten läses en gång."""

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn
        self._sammantraden: dict[int, dict] = {}
        self._sidor: dict[int, list[str]] = {}

    def sammantrade(self, sammantrade_id: int) -> dict:
        if sammantrade_id not in self._sammantraden:
            self._sammantraden[sammantrade_id] = self.conn.execute(
                "SELECT id, organ, datum, dokument_id FROM sammantrade WHERE id = %s", (sammantrade_id,)
            ).fetchone()
        return self._sammantraden[sammantrade_id]

    def sidor(self, dokument_id: int | None) -> list[str]:
        if dokument_id is None:
            return []
        if dokument_id not in self._sidor:
            r = self.conn.execute("SELECT sidor FROM dokumenttext WHERE dokument_id = %s", (dokument_id,)).fetchone()
            self._sidor[dokument_id] = r["sidor"] if r else []
        return self._sidor[dokument_id]

    def dokument(self, sammantrade_id: int, paragraf: int | None) -> int | None:
        """Protokollet där paragrafen står: ett eget paragrafprotokoll (#229), annars sammanträdets protokoll."""
        if paragraf is not None:
            r = self.conn.execute(
                "SELECT dokument_id FROM behandling WHERE sammantrade_id = %s AND paragraf = %s "
                f"ORDER BY {radval.forst()} LIMIT 1",
                (sammantrade_id, paragraf)).fetchone()
            if r and r["dokument_id"]:
                return r["dokument_id"]
        return self.sammantrade(sammantrade_id)["dokument_id"]

    def kalla(self, text: str, sammantrade_id: int, paragraf: int | None, sida: int | None = None) -> dict:
        """En uppgift som varningen bygger på, med länk till sammanträdet, paragrafen och protokollsidan."""
        s = self.sammantrade(sammantrade_id)
        dok = self.dokument(sammantrade_id, paragraf)
        if sida is None and paragraf is not None:
            sida = paragrafsida(self.sidor(dok), paragraf)
        return {
            "text": text,
            "sammantrade": {"id": s["id"], "datum": s["datum"].isoformat() if s["datum"] else None,
                            "organ": organ_ref(s["organ"])},
            "paragraf": paragraf,
            "sida": sida,
            "dokument": None if dok is None else f"/api/dokument/{dok}" + (f"#page={sida}" if sida else ""),
        }


def _sida_med(sidor: list[str], text: str) -> int | None:
    sokt = " ".join(text.split())
    return next((i for i, s in enumerate(sidor, 1) if sokt in " ".join(s.split())), None)


def _datum(d: date) -> str:
    return d.isoformat()


def _ett_ar_efter(d: date) -> date:
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # 29 februari
        return date(d.year + 1, 3, 1)


def _paragrafer(lista: list[int]) -> str:
    """"§ 3–5, 8"."""
    delar: list[str] = []
    for p in sorted(set(lista)):
        if delar and delar[-1][1] == p - 1:
            delar[-1] = (delar[-1][0], p)
        else:
            delar.append((p, p))
    return "§ " + ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in delar)


# Kontrollerna

def _jav(conn: psycopg.Connection, k: _Kallor) -> list[Varning]:
    """En ledamot som är antecknad som jävig i en paragraf har en röst i voteringen i samma paragraf."""
    rader = conn.execute(
        """
        SELECT s.id AS sammantrade_id, s.organ, s.datum, b.paragraf, b.rubrik, v.ordning AS votering,
               n.namn, n.parti, r.rost
        FROM narvaro n
        JOIN sammantrade s ON s.id = n.sammantrade_id
        JOIN behandling b ON b.sammantrade_id = s.id AND b.paragraf = ANY(n.jav)
        JOIN votering v ON v.behandling_id = b.id
        JOIN rost r ON r.votering_id = v.id AND r.namn = n.namn
        WHERE s.tolkning = 'tolkad' AND r.rost IN ('ja', 'nej', 'avstar')
          -- Samma namn två gånger i närvarolistan: det går inte att veta vem som röstade.
          AND (SELECT count(*) FROM narvaro m WHERE m.sammantrade_id = s.id AND m.namn = n.namn) = 1
          -- En publicerad rättelse av rösten gör uppgiften osäker.
          AND NOT EXISTS (SELECT 1 FROM rattelse x WHERE x.sammantrade_id = s.id AND x.objekt = 'rost'
                          AND x.paragraf = b.paragraf AND x.namn = n.namn AND x.status = 'publicerad')
        ORDER BY s.datum, s.id, b.paragraf, v.ordning, n.namn
        """
    ).fetchall()
    rost = {"ja": "ja", "nej": "nej", "avstar": "avstår"}
    per: dict[tuple, list[dict]] = defaultdict(list)
    for r in rader:
        per[(r["sammantrade_id"], r["paragraf"], r["namn"])].append(r)
    ut = []
    for (sid, paragraf, namn), rr in per.items():
        r = rr[0]
        lagrum = "5:47" if r["organ"] == "KF" else "6:30"
        dok = k.dokument(sid, paragraf)
        sidor = k.sidor(dok)
        parti = f" ({r['parti']})" if r["parti"] else ""
        roster = ", ".join(f"votering {x['votering'] + 1}: {rost[x['rost']]}" for x in rr)
        ut.append(Varning(
            kontroll="jav", nyckel=f"{paragraf}|{namn}", lagrum=lagrum, organ=r["organ"],
            sammantrade_id=sid, datum=r["datum"], paragraf=paragraf, paragrafer=[paragraf],
            sida=paragrafsida(sidor, paragraf), dokument_id=dok,
            text=f"{namn}{parti} står som jävig vid § {paragraf} i närvarolistan och har en röst i voteringslistan "
                 f"för samma paragraf ({roster}).",
            underlag=[
                k.kalla(f"Närvarolistan: {namn}{parti} jävig vid § {paragraf}", sid, None, _sida_med(sidor, namn)),
                k.kalla(f"Voteringslistan § {paragraf}: {namn} {roster}", sid, paragraf),
            ],
        ))
    return ut


def mandat(conn: psycopg.Connection) -> dict[int, int]:
    """Antalet mandat i kommunfullmäktige per valår, ur Valmyndighetens uppgifter (#65)."""
    return {r["valar"]: r["antal"] for r in conn.execute(
        """SELECT valar, count(DISTINCT (parti, mandat)) AS antal FROM valledamot
           WHERE valar IN (SELECT valar FROM valfil WHERE fil = 'ledamoter_med_historik') GROUP BY valar""")}


def mandatperiod(datum: date, valar: list[int]) -> int | None:
    """Valåret för mandatperioden som datumet ligger i. Perioden är fyra år från den 15 oktober valåret (5 kap. 9 §).
    None när perioden inte finns i datan."""
    return next((v for v in valar if date(v, 10, 15) <= datum < date(v + 4, 10, 15)), None)


def _beslutforhet(conn: psycopg.Connection, k: _Kallor) -> list[Varning]:
    """I kommunfullmäktige anger närvarolistan högst hälften så många beslutande som det finns ledamöter."""
    antal = mandat(conn)
    if not antal:
        return []
    sammantraden = conn.execute(
        """
        SELECT s.id, s.datum, s.dokument_id FROM sammantrade s
        WHERE s.organ = 'KF' AND s.tolkning = 'tolkad' AND s.datum IS NOT NULL AND NOT s.ocr
          AND NOT EXISTS (SELECT 1 FROM jsonb_array_elements_text(s.avvikelser) a WHERE a LIKE 'Närvarolistan%%')
        ORDER BY s.datum, s.id
        """
    ).fetchall()
    ut = []
    for s in sammantraden:
        valar = mandatperiod(s["datum"], sorted(antal))
        if valar is None:
            continue
        ledamoter = antal[valar]
        narvaro = conn.execute(
            "SELECT namn, paragrafer FROM narvaro WHERE sammantrade_id = %s AND kategori = 'beslutande' ORDER BY ordning",
            (s["id"],)).fetchall()
        if not narvaro:
            continue
        paragrafer = sorted({r["paragraf"] for r in conn.execute(
            "SELECT paragraf FROM behandling WHERE sammantrade_id = %s", (s["id"],))})
        if not paragrafer:
            continue
        # Jäviga räknas som närvarande: det ger färre varningar, aldrig fler.
        per = {p: sum(1 for n in narvaro if n["paragrafer"] is None or p in n["paragrafer"]) for p in paragrafer}
        for_fa = [p for p, n in per.items() if 2 * n <= ledamoter]
        if not for_fa:
            continue
        minst = min(per[p] for p in for_fa)
        hela = len(for_fa) == len(paragrafer)
        sidor = k.sidor(s["dokument_id"])
        sida = _sida_med(sidor, narvaro[0]["namn"])
        vid = "under sammanträdet" if hela else f"vid {_paragrafer(for_fa)}"
        ut.append(Varning(
            kontroll="beslutforhet", nyckel="", lagrum="5:45", organ="KF", sammantrade_id=s["id"],
            datum=s["datum"], paragraf=None if hela else for_fa[0], paragrafer=for_fa, sida=sida,
            dokument_id=s["dokument_id"],
            text=f"Närvarolistan anger {'högst ' if len(set(per[p] for p in for_fa)) > 1 else ''}{minst} beslutande "
                 f"{vid}. Kommunfullmäktige har {ledamoter} ledamöter under mandatperioden {valar}–{valar + 4}, och "
                 f"mer än hälften är minst {ledamoter // 2 + 1}.",
            underlag=[
                k.kalla(f"Närvarolistan: {minst} beslutande {vid}", s["id"], None, sida),
                {"text": f"Valmyndigheten: {ledamoter} mandat i kommunfullmäktige efter valet {valar}",
                 "sammantrade": None, "paragraf": None, "sida": None, "dokument": None,
                 "till": "/politik/sammansattning"},
            ],
        ))
    return ut


def _motioner(conn: psycopg.Connection, k: _Kallor, idag: date) -> list[Varning]:
    """En motion som inte besvarats inom ett år från att den väcktes, eller som besvarades senare."""
    rader = motioner.daterade(conn)
    if not rader:
        return []
    fran = min(r["datum"] for r in rader).year
    lista = motioner.berakna(rader, fran, idag.year, None, idag)["motioner"]["lista"]
    ut = []
    for m in lista:
        v = m["vackt"]
        if not v or v["osaker"]:
            continue
        grans = _ett_ar_efter(v["datum"])
        b = m["besvarad"]
        if b is not None:
            besvarad = b["sammantrade"]["datum"]
            if besvarad <= grans:
                continue
            dagar = (besvarad - v["datum"]).days
            text = (f"Motionen väcktes {_datum(v['datum'])} och besvarades {_datum(besvarad)}, {dagar} dagar senare.")
        else:
            if idag <= grans:
                continue
            text = (f"Motionen väcktes {_datum(v['datum'])} och har inte besvarats i kommunfullmäktige "
                    f"({(idag - v['datum']).days} dagar).")
        titel = v.get("titel") or m["rubrik"]
        nyckel = f"{v['paragraf']}" + (f"|{titel}" if v["grund"] == "samlingspunkt" else "")
        underlag = [k.kalla(f"Väckt: {titel}", v["sammantrade_id"], v["paragraf"])]
        if b is not None:
            underlag.append(k.kalla(f"Besvarad: {b['rubrik']}", b["sammantrade"]["id"], b["paragraf"]))
        ut.append(Varning(
            kontroll="motion", nyckel=nyckel, lagrum="5:35", organ="KF", sammantrade_id=v["sammantrade_id"],
            datum=v["datum"], paragraf=v["paragraf"], paragrafer=[v["paragraf"]], sida=underlag[0]["sida"],
            dokument_id=k.dokument(v["sammantrade_id"], v["paragraf"]), text=f"{titel}. {text}", underlag=underlag,
        ))
    return ut


def berakna(conn: psycopg.Connection, idag: date | None = None) -> list[Varning]:
    """Alla kontroller mot de lagrade uppgifterna. Läser bara."""
    k = _Kallor(conn)
    varningar = [*_jav(conn, k), *_beslutforhet(conn, k), *_motioner(conn, k, idag or kalender.idag())]
    sedda: set[tuple] = set()
    return [v for v in varningar if not (_id(v) in sedda or sedda.add(_id(v)))]


def _id(v: Varning) -> tuple[str, int | None, str]:
    return v.kontroll, v.sammantrade_id, v.nyckel


def uppdatera(conn: psycopg.Connection, tid: datetime | None = None, idag: date | None = None) -> dict[str, int]:
    """Kör kontrollerna och sparar resultatet. Redaktörens status bevaras. En varning som inte längre hittas tas
    bort om ingen har satt någon status, och sparas annars som "hittas inte längre"."""
    tid = tid or datetime.now(timezone.utc)
    varningar = berakna(conn, idag)
    tidigare = {(r["kontroll"], r["sammantrade_id"], r["nyckel"]): r for r in conn.execute(
        "SELECT id, kontroll, sammantrade_id, nyckel, status FROM lagvarning")}
    for v in varningar:
        conn.execute(
            """
            INSERT INTO lagvarning (kontroll, nyckel, lagrum, organ, sammantrade_id, datum, paragraf, paragrafer, sida,
                                    dokument_id, text, underlag, hittad)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (kontroll, sammantrade_id, nyckel) DO UPDATE SET
                lagrum = EXCLUDED.lagrum, organ = EXCLUDED.organ,
                datum = EXCLUDED.datum, paragraf = EXCLUDED.paragraf, paragrafer = EXCLUDED.paragrafer,
                sida = EXCLUDED.sida, dokument_id = EXCLUDED.dokument_id, text = EXCLUDED.text,
                underlag = EXCLUDED.underlag, hittas = true
            """,
            (v.kontroll, v.nyckel, v.lagrum, v.organ, v.sammantrade_id, v.datum, v.paragraf, v.paragrafer, v.sida,
             v.dokument_id, v.text, Jsonb(v.underlag), tid),
        )
    hittade = {_id(v) for v in varningar}
    borttagna = inaktuella = 0
    for nyckel, r in tidigare.items():
        if nyckel in hittade:
            continue
        if r["status"] == "ny":
            conn.execute("DELETE FROM lagvarning WHERE id = %s", (r["id"],))
            borttagna += 1
        else:
            conn.execute("UPDATE lagvarning SET hittas = false WHERE id = %s", (r["id"],))
            inaktuella += 1
    return {"hittade": len(varningar), "nya": len(hittade - set(tidigare)), "borttagna": borttagna,
            "inaktuella": inaktuella}


def satt_status(conn: psycopg.Connection, varning_id: int, data: dict, redaktor: str) -> dict:
    """Sätter status: {status, datum (ÅÅÅÅ-MM-DD, standard i dag), anteckning}."""
    status = data.get("status")
    if status not in STATUSAR:
        raise Ogiltig(f"Okänd status: {status}")
    try:
        datum = date.fromisoformat(data["datum"]) if data.get("datum") else kalender.idag()
    except (TypeError, ValueError) as e:
        raise Ogiltig("Datumet ska skrivas ÅÅÅÅ-MM-DD") from e
    anteckning = (data.get("anteckning") or "").strip() or None
    rad = conn.execute(
        """
        UPDATE lagvarning SET status = %s, statusdatum = %s, anteckning = %s, status_satt_av = %s, status_satt = now()
        WHERE id = %s RETURNING id
        """,
        (status, datum, anteckning, redaktor, varning_id),
    ).fetchone()
    if rad is None:
        raise LookupError(f"Lagvarningen {varning_id} finns inte")
    conn.execute(
        "INSERT INTO lagvarning_status (lagvarning_id, status, statusdatum, anteckning, satt_av) VALUES (%s, %s, %s, %s, %s)",
        (varning_id, status, datum, anteckning, redaktor),
    )
    return _las(conn, id=varning_id)[0]


def lista(conn: psycopg.Connection, lagrum: str | None = None, organ: str | None = None,
          status: str | None = None) -> dict:
    """Lagvarningarna, nyast sammanträde först, med antal per lagrum, organ och status för filtren."""
    alla = _las(conn)
    visade = [v for v in alla if (lagrum is None or v["lagrum"]["id"] == lagrum)
              and (organ is None or v["organ"]["id"] == organ) and (status is None or v["status"] == status)]
    per_lagrum = Counter(v["lagrum"]["id"] for v in alla)
    per_organ = Counter(v["organ"]["id"] for v in alla)
    per_status = Counter(v["status"] for v in alla)
    return {
        "lagrum": [{"id": k, "namn": f"KL {n}", "antal": per_lagrum[k]} for k, n in LAGRUM.items()],
        "organ": [organ_ref(o) | {"antal": n} for o, n in sorted(per_organ.items())],
        "statusar": [{"id": k, "namn": n, "antal": per_status[k]} for k, n in STATUSAR.items()],
        "varningar": visade,
    }


def for_sammantrade(conn: psycopg.Connection, sammantrade_id: int, paragraf: int | None = None) -> list[dict]:
    """Lagvarningarna för ett sammanträde, eller för en paragraf i det."""
    return [v for v in _las(conn, sammantrade_id=sammantrade_id)
            if paragraf is None or paragraf in v["paragrafer"]]


def _las(conn: psycopg.Connection, id: int | None = None, sammantrade_id: int | None = None) -> list[dict]:
    rader = conn.execute(
        f"""
        SELECT v.*, (SELECT rubrik FROM behandling b WHERE b.sammantrade_id = v.sammantrade_id
                     AND b.paragraf = v.paragraf ORDER BY {radval.forst()} LIMIT 1) AS rubrik
        FROM lagvarning v
        WHERE (%(id)s::bigint IS NULL OR v.id = %(id)s)
          AND (%(sid)s::bigint IS NULL OR v.sammantrade_id = %(sid)s)
        ORDER BY v.datum DESC NULLS LAST, v.sammantrade_id, v.paragraf NULLS FIRST, v.kontroll, v.id
        """,
        {"id": id, "sid": sammantrade_id},
    ).fetchall()
    return [{
        "id": r["id"],
        "kontroll": r["kontroll"],
        "kontrollnamn": KONTROLLER[r["kontroll"]],
        "lagrum": {"id": r["lagrum"], "namn": f"KL {LAGRUM[r['lagrum']]}"},
        "forklaring": FORKLARING[r["lagrum"]],
        "organ": organ_ref(r["organ"]),
        "sammantrade": {"id": r["sammantrade_id"], "datum": r["datum"], "organ": organ_ref(r["organ"])}
        if r["sammantrade_id"] else None,
        "paragraf": r["paragraf"],
        "paragrafer": r["paragrafer"],
        "rubrik": r["rubrik"],
        "sida": r["sida"],
        "lank": None if r["dokument_id"] is None else f"/api/dokument/{r['dokument_id']}"
        + (f"#page={r['sida']}" if r["sida"] else ""),
        "text": r["text"],
        "underlag": r["underlag"],
        "hittad": r["hittad"],
        "hittas": r["hittas"],
        "status": r["status"],
        "statusnamn": STATUSAR[r["status"]],
        "statusdatum": r["statusdatum"],
        "anteckning": r["anteckning"],
    } for r in rader]


def main(argv: list[str] | None = None) -> None:
    """`python -m app.lagvarningar`: kör kontrollerna läsande och skriver ut antal och exempel. Inget sparas.
    Med --spara sparas resultatet (som efter en insamling). Kräver DATABASE_URL."""
    p = argparse.ArgumentParser(prog="python -m app.lagvarningar", description=__doc__.splitlines()[0])
    p.add_argument("--spara", action="store_true", help="spara varningarna, med redaktörens status bevarad")
    p.add_argument("--exempel", type=int, default=3, help="antal exempel per kontroll")
    a = p.parse_args(argv)
    from . import db

    with db.connect(os.environ["DATABASE_URL"]) as conn:
        if a.spara:
            print(uppdatera(conn))
            conn.commit()
            return
        varningar = berakna(conn)
    for kontroll, namn in KONTROLLER.items():
        egna = [v for v in varningar if v.kontroll == kontroll]
        print(f"{namn}: {len(egna)}")
        for v in egna[: a.exempel]:
            print(f"  {organ_ref(v.organ)['namn']} {v.datum} (KL {LAGRUM[v.lagrum]}): {v.text}")


if __name__ == "__main__":
    main()
