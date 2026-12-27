"""Sorterna av notiser till enheten: vad som står i dem och vem som får dem (#376, #377).

Utskicket, enheterna och notistjänsterna finns i enhetsnotiser.py. Tiderna är svensk tid.

- **Påminnelse** kl. 17.00 dagen före sammanträden i följda organ, i en samlad notis.
- **Rättelse** kl. 08.00 på mötesdagen, om ett sammanträde i påminnelsen har ställts in, tagits bort, flyttats eller fått
  en ny starttid. Den går bara till enheter som fick påminnelsen, och hör till samma val.
- **Nya kallelser** kl. 08.00, i en samlad notis för de följda organen. Handlingar är inte kallelser.
- **Bevakade ärenden** kl. 08.00: nya behandlingar och nya kallelsepunkter i ärenden som kontot bevakar. Varken rubrik
  eller diarienummer står i notisen, eftersom texten kan synas på låst skärm.

**Aldrig två gånger.** Varje kallelse och behandling har en nyckel i tabellen `notishandelse` som inte ändras när ett
dokument tolkas om, får en ny version eller adress, eller när två sammanträden slås ihop. En gång om dagen läggs det som
saknas till (`samla`), och bara det skickas. Vid ett organs två sammanträden samma dag ger därför bara den första
kallelsen en notis.

**Inget gammalt.** En händelse skickas bara när plattformen fick den de senaste tre dygnen, och när sammanträdet är
kommande (kallelser) eller hölls för högst 60 dagar sedan (behandlingar). Det som fanns när funktionen infördes skickas
inte. Den som slår på en sort, eller notiser på en ny enhet, får bara det som plattformen har fått därefter.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from datetime import time as klockslag

import psycopg

from . import kalender, lasarval, radval
from .arenden import serie
from .klocka import TZ
from .sources.harnosand import ORGAN

# Valen på sidan Mitt konto, och om de är på för den som inte har valt. Den som slog på notiser innan de nya sorterna
# fanns har bara samtyckt till påminnelsen.
VAL = {"paminnelse": True, "kallelser": False, "bevakade": False}

FARSK = timedelta(days=3)  # så länge efter hämtningen skickas en händelse, om tjänsten har varit nere
PROTOKOLL_DAGAR = 60  # så gammalt får sammanträdet vara när protokollet kommer

_MANADER = ("januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober", "november",
            "december")


# Valen


def lasval(conn: psycopg.Connection, kod: str) -> dict[str, tuple[bool, datetime | None]]:
    """Kontots val: om sorten är på och när valet ändrades."""
    rader = {r["sort"]: (r["pa"], r["andrad"])
             for r in conn.execute("SELECT sort, pa, andrad FROM enhetsnotisval WHERE kod = %s", (kod,))}
    return {v: rader.get(v, (standard, None)) for v, standard in VAL.items()}


def paslagna(conn: psycopg.Connection, kod: str) -> list[str]:
    return [v for v, (pa, _) in lasval(conn, kod).items() if pa]


def spara_val(conn: psycopg.Connection, kod: str, val) -> list[str]:
    """Sparar de påslagna sorterna. Bara ett val som ändras får en ny tid."""
    if not isinstance(val, list) or not all(isinstance(v, str) for v in val):
        raise lasarval.Ogiltigt("De påslagna sorterna ska vara en lista")
    if okanda := sorted(set(val) - set(VAL)):
        raise lasarval.Ogiltigt(f"Sorten {okanda[0]} finns inte")
    for v, (pa, _) in lasval(conn, kod).items():
        if pa != (v in val):
            conn.execute(
                """INSERT INTO enhetsnotisval (kod, sort, pa) VALUES (%s, %s, %s)
                   ON CONFLICT (kod, sort) DO UPDATE SET pa = EXCLUDED.pa, andrad = now()""", (kod, v, v in val))
    conn.commit()
    return paslagna(conn, kod)


def _koder(conn: psycopg.Connection, val: str) -> set[str]:
    """Kontona med notiser på någon enhet som har sorten påslagen."""
    return {r["kod"] for r in conn.execute(
        """SELECT DISTINCT e.kod FROM notisenhet e LEFT JOIN enhetsnotisval v ON v.kod = e.kod AND v.sort = %s
           WHERE coalesce(v.pa, %s)""", (val, VAL[val]))}


def _foljer(conn: psycopg.Connection, organ: set[str]) -> set[str]:
    return {r["kod"] for r in conn.execute("SELECT DISTINCT kod FROM foljt_organ WHERE organ = ANY(%s)", (list(organ),))}


# Händelserna

_KANDIDATER = """
    SELECT 'kallelse:' || organ || ':' || datum AS nyckel, 'kallelse' AS sort, organ, datum, NULL::integer AS paragraf,
           NULL::text AS diarienummer, min(forst_sedd) AS tid
    FROM kallelse WHERE typ <> 'handlingar' GROUP BY organ, datum
    UNION ALL
    SELECT 'punkt:' || k.organ || ':' || k.datum || ':' || d, 'punkt', k.organ, k.datum, NULL, d, min(k.forst_sedd)
    FROM kallelse k JOIN kallelsepunkt p ON p.kallelse_id = k.id CROSS JOIN unnest(p.diarienummer) AS d
    GROUP BY k.organ, k.datum, d
    UNION ALL
    -- Paragraferna numreras per organ och år, så numret pekar ut behandlingen också när sammanträdets dag rättas.
    SELECT 'behandling:' || s.organ || ':' || extract(year FROM s.datum) || ':' || b.paragraf, 'behandling', s.organ,
           max(s.datum), b.paragraf, NULL, min(h.hamtad)
    FROM behandling b JOIN sammantrade s ON s.id = b.sammantrade_id
    JOIN dokument d ON d.id = coalesce(b.dokument_id, s.dokument_id)
    JOIN (SELECT url, min(hamtad) AS hamtad FROM dokument GROUP BY url) h ON h.url = d.url
    WHERE s.datum IS NOT NULL
    GROUP BY s.organ, extract(year FROM s.datum), b.paragraf
"""


def _lagg_till(conn: psycopg.Connection, nu: datetime, dag: date | None) -> None:
    conn.execute(
        f"""INSERT INTO notishandelse (nyckel, sort, organ, datum, paragraf, diarienummer, tid, dag)
            SELECT nyckel, sort, organ, datum, paragraf, diarienummer, tid,
                   CASE WHEN tid > %(farsk)s AND datum >= CASE WHEN sort = 'behandling' THEN %(protokoll)s ELSE %(idag)s END
                        THEN %(dag)s::date END
            FROM ({_KANDIDATER}) k
            WHERE NOT EXISTS (SELECT 1 FROM notishandelse n WHERE n.nyckel = k.nyckel)
            ON CONFLICT (nyckel) DO NOTHING""",
        {"farsk": nu - FARSK, "idag": nu.date(), "protokoll": nu.date() - timedelta(days=PROTOKOLL_DAGAR), "dag": dag})


def grunda(conn: psycopg.Connection, nu: datetime) -> bool:
    """Första gången: allt som redan finns räknas som känt och skickas aldrig. Sant om det gjordes nu.
    Anroparen avslutar transaktionen."""
    ny = conn.execute("INSERT INTO notishandelse (nyckel, sort, tid) VALUES ('grund', 'grund', %s) "
                      "ON CONFLICT DO NOTHING RETURNING nyckel", (nu,)).fetchone()
    if ny:
        _lagg_till(conn, nu, None)
    return bool(ny)


def samla(conn: psycopg.Connection, nu: datetime) -> None:
    """Dagens nya händelser, en gång per dag. Raden i utskickstillfalle är låset om två processer samlar
    samtidigt, så den andra väntar tills händelserna är sparade."""
    dag = nu.date()
    if not conn.execute("INSERT INTO utskickstillfalle (sort, nyckel, klart) VALUES ('handelser', %s, %s) "
                        "ON CONFLICT DO NOTHING RETURNING sort", (dag.isoformat(), nu)).fetchone():
        conn.commit()
        return
    if not grunda(conn, nu):
        _lagg_till(conn, nu, dag)
    conn.commit()


# Texterna


def _dagen(datum: date) -> str:
    return f"{datum.day} {_MANADER[datum.month - 1]}"


def _kl(starttid: str | None) -> str:
    return f" kl. {starttid.replace(':', '.')}" if starttid else ""


# Sorterna. `forbered` körs en gång per utskick och ger underlaget och kontona det gäller. `bygg` ger enhetens notis och
# det som ska sparas om den, eller None när enheten inte ska ha någon.

Bygd = tuple[dict, list | None] | None


def _paminnelse_underlag(conn: psycopg.Connection, dag: date) -> tuple[list[dict], set[str]]:
    """Sammanträdena som ska hållas `dag`, i tidsordning. Inställda och borttagna ingår inte."""
    sammantraden = [h for h in kalender.handelser(conn, fran=dag)
                    if h["datum"] == dag.isoformat() and h["status"] == "planerat"]
    return sammantraden, _foljer(conn, {h["organ"]["id"] for h in sammantraden})


def _paminnelse(conn: psycopg.Connection, enhet: dict, sammantraden: list[dict], dag: date, sedan: datetime) -> Bygd:
    foljda = lasarval.foljda(conn, enhet["kod"])
    valda = [h for h in sammantraden if h["organ"]["id"] in foljda]
    if not valda:
        return None
    ett = len(valda) == 1
    return {
        "titel": "Påminnelse om sammanträde" if ett else "Påminnelse om sammanträden",
        "text": f"I morgon: {', '.join(h['organ']['namn'] + _kl(h['starttid']) for h in valda)}",
        "till": kalender.sida(valda[0]) if ett else f"/politik/kalender?vy=dag&datum={dag.isoformat()}",
    }, [{"id": h["id"], "starttid": h["starttid"]} for h in valda]


def _nu_varande_id(conn: psycopg.Connection, sammantrade_id: int) -> int:
    """Sammanträdet, eller det som det har slagits ihop med."""
    sedda = set()
    while sammantrade_id not in sedda:
        sedda.add(sammantrade_id)
        r = conn.execute("SELECT till_id FROM sammantradesomdirigering WHERE fran_id = %s", (sammantrade_id,)).fetchone()
        sammantrade_id = r["till_id"] if r else sammantrade_id
    return sammantrade_id


def _andring(conn: psycopg.Connection, sammantrade_id: int, starttid: str | None, dag: date) -> dict | None:
    """Vad som har ändrats sedan påminnelsen, eller None."""
    rader = kalender.handelser(conn, sammantrade_id=_nu_varande_id(conn, sammantrade_id))
    if not rader:
        return None
    [h] = rader
    datum = date.fromisoformat(h["datum"])
    if h["status"] == "installt":
        text = "sammanträdet i dag är inställt."
    elif h["status"] == "borttaget":
        text = "sammanträdet i dag är borttaget ur kommunens plan."
        # På kommunens sida är ett flyttat sammanträde en rad som försvinner och en ny. Det går inte att veta att de hör
        # ihop, så notisen säger bara att det finns ett nytt.
        nya = conn.execute(
            """SELECT s.datum, s.plan_starttid FROM sammantrade s JOIN planversion v ON v.sammantrade_id = s.id
               WHERE s.organ = %s AND s.datum > %s AND s.plan_status = 'planerat' AND v.version = 1 AND v.hamtad > %s""",
            (h["organ"]["id"], dag, datetime.combine(dag - timedelta(days=1), klockslag(17), TZ))).fetchall()
        if len(nya) == 1:
            text += f" Ett nytt är planerat {_dagen(nya[0]['datum'])}{_kl(nya[0]['plan_starttid'])}."
    elif h["status"] == "planerat" and datum != dag:
        text = f"sammanträdet är flyttat till {_dagen(datum)}{_kl(h['starttid'])}."
    elif h["status"] == "planerat" and h["starttid"] and h["starttid"] != starttid:
        text = f"sammanträdet i dag börjar{_kl(h['starttid'])}."
    else:
        return None
    return {"text": f"{h['organ']['namn']}: {text}", "till": kalender.sida(h)}


def _paminnelser(conn: psycopg.Connection, dag: date, enhet_id: int | None = None) -> list[dict]:
    return conn.execute(
        """SELECT e.kod, u.sammantraden FROM enhetsutskick u JOIN notisenhet e ON e.id = u.enhet_id
           WHERE u.sort = 'paminnelse' AND u.nyckel = %(nyckel)s AND u.status = 'skickad' AND u.sammantraden IS NOT NULL
             AND (%(id)s::bigint IS NULL OR e.id = %(id)s)""", {"nyckel": dag.isoformat(), "id": enhet_id}).fetchall()


def _rattelse_underlag(conn: psycopg.Connection, dag: date) -> tuple[dict, set[str]]:
    rader = _paminnelser(conn, dag)
    alla = {(s["id"], s["starttid"]) for r in rader for s in r["sammantraden"]}
    andringar = {n: a for n in alla if (a := _andring(conn, *n, dag))}
    return andringar, {r["kod"] for r in rader if any((s["id"], s["starttid"]) in andringar for s in r["sammantraden"])}


def _rattelse(conn: psycopg.Connection, enhet: dict, andringar: dict, dag: date, sedan: datetime) -> Bygd:
    mina = [andringar[n] for r in _paminnelser(conn, dag, enhet["id"]) for s in r["sammantraden"]
            if (n := (s["id"], s["starttid"])) in andringar]
    if not mina:
        return None
    ett = len(mina) == 1
    return {
        "titel": "Ändrat sammanträde" if ett else "Ändrade sammanträden",
        "text": " ".join(a["text"] for a in mina),
        "till": mina[0]["till"] if ett else f"/politik/kalender?vy=dag&datum={dag.isoformat()}",
    }, None


def _kallelse_underlag(conn: psycopg.Connection, dag: date) -> tuple[list[dict], set[str]]:
    kallelser = conn.execute(
        "SELECT organ, datum, tid FROM notishandelse WHERE dag = %s AND sort = 'kallelse' ORDER BY datum, organ",
        (dag,)).fetchall()
    if not kallelser:
        return [], set()
    per_dag: dict[tuple[str, str], list[dict]] = {}
    for h in kalender.handelser(conn, fran=dag):
        per_dag.setdefault((h["organ"]["id"], h["datum"]), []).append(h)
    ut = []
    for k in kallelser:
        dagens = per_dag.get((k["organ"], k["datum"].isoformat()), [])
        kvar = [h for h in dagens if h["status"] not in ("installt", "borttaget")]
        if dagens and not kvar:
            continue  # sammanträdet är redan inställt
        till = kalender.sida(kvar[0]) if len(kvar) == 1 else f"/politik/kalender?vy=dag&datum={k['datum'].isoformat()}"
        ut.append({**k, "till": till})
    return ut, _foljer(conn, {k["organ"] for k in ut})


def _kallelser(conn: psycopg.Connection, enhet: dict, kallelser: list[dict], dag: date, sedan: datetime) -> Bygd:
    foljda = lasarval.foljda(conn, enhet["kod"])
    mina = [k for k in kallelser if k["organ"] in foljda and k["tid"] > sedan]
    if not mina:
        return None
    ett = len(mina) == 1
    return {
        "titel": "Ny kallelse" if ett else "Nya kallelser",
        "text": ", ".join(f"{ORGAN[k['organ']].namn} {_dagen(k['datum'])}" for k in mina),
        "till": mina[0]["till"] if ett else "/politik/kalender?vy=lista",
    }, None


def _bevakade_underlag(conn: psycopg.Connection, dag: date) -> tuple[list[dict], set[str]]:
    """Dagens behandlingar med sina ärenden, och dagens kallelsepunkter med sina diarienummer."""
    ut = conn.execute(
        f"""SELECT n.tid, a.arende_id, NULL AS organ, NULL AS diarienummer
            FROM notishandelse n
            JOIN sammantrade s ON s.organ = n.organ AND extract(year FROM s.datum) = extract(year FROM n.datum)
            JOIN behandling b ON b.sammantrade_id = s.id AND b.paragraf = n.paragraf AND {radval.inte_skuggrad('b')}
            JOIN arende_behandling a ON a.sammantrade_id = s.id AND a.paragraf = b.paragraf
            WHERE n.dag = %(dag)s AND n.sort = 'behandling'
            UNION
            SELECT tid, NULL, organ, diarienummer FROM notishandelse WHERE dag = %(dag)s AND sort = 'punkt'""",
        {"dag": dag}).fetchall()
    if not ut:
        return [], set()
    return ut, {r["kod"] for r in conn.execute("SELECT DISTINCT kod FROM bevakning")}


def _bevakade(conn: psycopg.Connection, enhet: dict, nytt: list[dict], dag: date, sedan: datetime) -> Bygd:
    nytt = [n for n in nytt if n["tid"] > sedan]
    if not nytt:
        return None
    arenden = lasarval.bevakade_arenden(conn, lasarval.nycklar(conn, enhet["kod"]))
    behandlade = {n["arende_id"] for n in nytt if n["arende_id"]}
    punkter = {(serie(n["organ"], n["diarienummer"]), n["diarienummer"]) for n in nytt if n["diarienummer"]}
    mina = [a for a, nycklar in arenden.items() if a in behandlade or nycklar & punkter]
    if not mina:
        return None
    ett = len(mina) == 1
    return {
        "titel": "Nytt i ett ärende du bevakar" if ett else f"Nytt i {len(mina)} ärenden du bevakar",
        "text": "Öppna notisen för att läsa mer.",
        "till": f"/politik/arenden/{mina[0]}" if ett else "/nytt",
    }, None


@dataclass(frozen=True)
class Sort:
    namn: str  # i tabellerna enhetsutskick och utskickstillfalle, och i notisens tagg
    val: str  # valet på Mitt konto
    loggnamn: str
    fran: klockslag
    till: klockslag
    dagar_fore: int  # notisen gäller en dag så här långt fram
    forbered: Callable[[psycopg.Connection, date], tuple[object, set[str]]]
    bygg: Callable[[psycopg.Connection, dict, object, date, datetime], Bygd]

    def koder(self, conn: psycopg.Connection, dag: date) -> tuple[object, set[str]]:
        underlag, koder = self.forbered(conn, dag)
        return underlag, koder & _koder(conn, self.val) if koder else set()


KVALL, MORGON = (klockslag(17), klockslag(21)), (klockslag(8), klockslag(12))
SORTER = (
    Sort("paminnelse", "paminnelse", "Påminnelser inför", *KVALL, 1, _paminnelse_underlag, _paminnelse),
    Sort("rattelse", "paminnelse", "Rättelser", *MORGON, 0, _rattelse_underlag, _rattelse),
    Sort("kallelser", "kallelser", "Nya kallelser", *MORGON, 0, _kallelse_underlag, _kallelser),
    Sort("bevakade", "bevakade", "Bevakade ärenden", *MORGON, 0, _bevakade_underlag, _bevakade),
)
