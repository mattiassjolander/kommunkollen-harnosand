"""Notiser till enheten (#376): en påminnelse kl. 17.00 svensk tid dagen före sammanträden i organ som läsaren följer.

- **Samtycke.** Notiser är avstängda tills läsaren själv slår på dem på sidan Mitt konto, enhet för enhet. Då sparas
  enhetens adress hos webbläsarens notistjänst och dess krypteringsnycklar, under kontots pseudonyma kod.
- **En notis.** Alla följda organ som sammanträder nästa dag står i samma notis. Ett inställt eller borttaget
  sammanträde ger ingen påminnelse.
- **Tiden.** Mellan kl. 17.00 och 21.00 dagen före, aldrig senare. Var tjänsten nere kl. 17.00 skickas påminnelsen när
  den är uppe igen. Notisen får en giltighetstid till kl. 21.00, så att notistjänsten inte levererar den för sent.
  Bara enheter som hade notiser påslagna kl. 17.00 får den.
- **Aldrig två gånger.** Utskicket till enheten skrivs i databasen innan notisen skickas. Avbryts tjänsten däremellan
  uteblir notisen hellre än att den kommer två gånger. Den skickas igen bara när det är säkert att notistjänsten inte
  tog emot den: den svarade med ett fel, eller gick inte att ansluta till.
- **Bara kända notistjänster.** Adressen kommer från läsarens webbläsare och går att hitta på. Därför godtas bara
  https-adresser hos kända notistjänster, både när adressen sparas och när notisen skickas, och omdirigeringar följs
  inte.
- **Inget i loggen.** Adresser, nycklar och pseudonyma koder loggas aldrig. Fel från notistjänsten och från biblioteken
  kan innehålla adressen, så bara felets sort och antalet loggas.

Utan NOTIS_PRIVAT_NYCKEL och en https-adress i PUBLIK_URL är funktionen avstängd (docs/drift.md). Den publika nyckeln
räknas fram ur den privata.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import threading
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from datetime import time as klockslag
from urllib.parse import urlsplit

import psycopg
import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid
from pywebpush import WebPushException, webpush
from urllib3.exceptions import NewConnectionError

from . import db, kalender, lasarval
from .klocka import TZ

log = logging.getLogger("kommunkollen.enhetsnotiser")
# urllib3 skriver hela adressen på nivån DEBUG. Den ska inte hamna i loggen ens när felsökning är påslagen.
logging.getLogger("urllib3").setLevel(logging.WARNING)

PAMINNELSE = "paminnelse"  # sorten i tabellerna. Fler sorter kommer med #377.
FRAN, TILL = klockslag(17, 0), klockslag(21, 0)
MAX_ENHETER = 20  # per konto
SPARAS = "7 days"  # utskicken, som bara behövs för att samma notis inte ska skickas igen
SAMTIDIGA = 8
TIDSGRANS = (5, 10)  # sekunder för anslutningen och för svaret


# Inställningarna


@dataclass(frozen=True)
class Nycklar:
    """Nycklarna för utskicket (VAPID, RFC 8292). Den privata syns inte när objektet skrivs ut."""

    privat: Vapid = field(repr=False)
    publik: str
    kontakt: str  # webbplatsens adress, som notistjänsten kan använda för att nå avsändaren


def nycklar_fran_miljo() -> Nycklar | None:
    """Nycklarna ur miljön, eller None när funktionen är avstängd."""
    text = os.environ.get("NOTIS_PRIVAT_NYCKEL", "").strip()
    if not text:
        return None
    adress = urlsplit(os.environ.get("PUBLIK_URL", ""))
    if adress.scheme != "https" or not adress.hostname:
        log.error("Notiser till enheten är avstängda: PUBLIK_URL är inte en https-adress")
        return None
    try:
        privat = Vapid.from_string(text)
        punkt = privat.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        if len(punkt) != 65:
            raise ValueError
    except Exception:  # felet kan innehålla nyckeln och loggas därför inte
        log.error("Notiser till enheten är avstängda: NOTIS_PRIVAT_NYCKEL går inte att läsa")
        return None
    return Nycklar(privat, base64.urlsafe_b64encode(punkt).decode().rstrip("="), f"https://{adress.hostname}")


# Enheterna


class Ogiltig(ValueError):
    """Enheten går inte att spara (422)."""


class Nekad(PermissionError):
    """Kontot får inte slå på notiser på enheten (409)."""


# Notistjänsterna i Chrome (och andra webbläsare som bygger på den), Firefox, Edge och Safari.
TJANSTER = {"fcm.googleapis.com", "jmt17.google.com", "updates.push.services.mozilla.com"}
TJANSTEDOMANER = (".notify.windows.com", ".push.apple.com")
# Hela adressen kontrolleras tecken för tecken, så att den inte kan läsas på olika sätt här och i biblioteket som
# skickar: inget användarnamn, ingen annan port, inget omvänt snedstreck och ingen procentkodning i värdnamnet.
_ADRESS = re.compile(r"https://((?:[a-z0-9-]+\.)+[a-z]+)(?::443)?/[A-Za-z0-9._~:/?&=%+,;@!$'()*-]+")
_NYCKEL = re.compile(r"[A-Za-z0-9_-]+={0,2}")


def kand_adress(adress) -> bool:
    """Sant när adressen hör till en känd notistjänst."""
    if not isinstance(adress, str) or len(adress) > 2000:
        return False
    m = _ADRESS.fullmatch(adress)
    return bool(m) and (m[1] in TJANSTER or m[1].endswith(TJANSTEDOMANER))


def _avkodad(varde) -> bytes:
    if not isinstance(varde, str) or len(varde) > 200 or not _NYCKEL.fullmatch(varde):
        raise ValueError
    varde = varde.rstrip("=")
    return base64.urlsafe_b64decode(varde + "=" * (-len(varde) % 4))


def _kontrollera(adress, p256dh, auth) -> None:
    # Felen innehåller aldrig det som skickades in.
    if not kand_adress(adress):
        raise Ogiltig("Webbläsarens notistjänst stöds inte")
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _avkodad(p256dh))
        if len(_avkodad(auth)) != 16:
            raise ValueError
    except ValueError:
        raise Ogiltig("Enhetens nycklar är ogiltiga") from None


def sla_pa(conn: psycopg.Connection, kod: str, adress, p256dh, auth, ersatter=None) -> None:
    """Sparar enheten. Finns adressen redan på ett annat konto, eftersom två personer delar webbläsare, flyttas den.
    `ersatter` är enhetens tidigare adress, som tas bort, så att enheten inte räknas två gånger."""
    _kontrollera(adress, p256dh, auth)
    if not lasarval.foljda(conn, kod):
        raise Nekad("Välj först minst ett organ att följa")
    if isinstance(ersatter, str) and ersatter != adress:
        conn.execute("DELETE FROM notisenhet WHERE adress = %s", (ersatter,))
    andra = conn.execute("SELECT count(*) AS n FROM notisenhet WHERE kod = %s AND adress <> %s", (kod, adress))
    if andra.fetchone()["n"] >= MAX_ENHETER:
        raise Nekad(f"Ett konto kan ha notiser på högst {MAX_ENHETER} enheter. Stäng av dem på alla enheter först")
    conn.execute(
        """INSERT INTO notisenhet (kod, adress, p256dh, auth) VALUES (%s, %s, %s, %s)
           ON CONFLICT (adress) DO UPDATE SET kod = EXCLUDED.kod, p256dh = EXCLUDED.p256dh, auth = EXCLUDED.auth,
               skapad = CASE WHEN notisenhet.kod = EXCLUDED.kod THEN notisenhet.skapad ELSE now() END""",
        (kod, adress, p256dh, auth),
    )
    conn.commit()


def stang_av(conn: psycopg.Connection, kod: str, adress) -> None:
    """Stänger av notiserna på en enhet, på sidan Mitt konto."""
    if isinstance(adress, str):
        conn.execute("DELETE FROM notisenhet WHERE kod = %s AND adress = %s", (kod, adress))
        conn.commit()


def stang_av_alla(conn: psycopg.Connection, kod: str) -> None:
    conn.execute("DELETE FROM notisenhet WHERE kod = %s", (kod,))
    conn.commit()


def logga_ut(conn: psycopg.Connection, adress: str) -> None:
    """Stänger av notiserna på enheten som loggar ut, oavsett konto. Bara enheten själv känner till sin adress, och
    sessionen kan redan ha gått ut."""
    conn.execute("DELETE FROM notisenhet WHERE adress = %s", (adress,))
    conn.commit()


def status(conn: psycopg.Connection, kod: str, nycklar: Nycklar | None, adress=None) -> dict:
    """För sidan Mitt konto: den publika nyckeln (null = avstängt), antalet enheter och om den här är en av dem."""
    rader = [r["adress"] for r in conn.execute("SELECT adress FROM notisenhet WHERE kod = %s", (kod,))]
    return {"publik_nyckel": nycklar and nycklar.publik, "antal": len(rader), "denna": adress in rader}


def gallra(conn: psycopg.Connection) -> None:
    """Tar bort uppgifterna om gamla utskick."""
    conn.execute(f"DELETE FROM enhetsutskick WHERE tid < now() - interval '{SPARAS}'")
    conn.execute(f"DELETE FROM utskickstillfalle WHERE klart < now() - interval '{SPARAS}'")


# Notisen


def morgondagens(conn: psycopg.Connection, dag: date) -> list[dict]:
    """Sammanträdena som ska hållas `dag`, i tidsordning. Inställda och borttagna ingår inte."""
    return [h for h in kalender.handelser(conn, fran=dag)
            if h["datum"] == dag.isoformat() and h["status"] == "planerat"]


def notis(sammantraden: list[dict], dag: date) -> dict:
    """Notisens innehåll. `tagg` gör att en notis om samma dag ersätter en tidigare på enheten."""
    delar = [h["organ"]["namn"] + (f" kl. {h['starttid'].replace(':', '.')}" if h["starttid"] else "")
             for h in sammantraden]
    ett = len(sammantraden) == 1
    return {
        "titel": "Påminnelse om sammanträde" if ett else "Påminnelse om sammanträden",
        "text": f"I morgon: {', '.join(delar)}",
        "till": kalender.sida(sammantraden[0]) if ett else f"/politik/kalender?vy=dag&datum={dag.isoformat()}",
        "tagg": f"{PAMINNELSE}-{dag.isoformat()}",
    }


# Utskicket


@dataclass(frozen=True)
class Svar:
    utfall: str  # skickad, borta (adressen gäller inte längre), senare (säkert inte mottagen) eller misslyckad
    skal: str = ""  # till loggen: svarskoden eller felets sort, aldrig adressen
    vanta: int = 0  # sekunder som notistjänsten ber oss vänta


class _Session(requests.Session):
    """Följer inga omdirigeringar och läser inga proxyinställningar eller lösenord ur miljön."""

    def __init__(self) -> None:
        super().__init__()
        self.trust_env = False

    def request(self, *args, **kwargs):
        kwargs["allow_redirects"] = False
        return super().request(*args, **kwargs)


def _inte_ansluten(e: requests.RequestException) -> bool:
    """Sant när anslutningen aldrig kom till stånd, så att notisen säkert inte är mottagen."""
    orsak = getattr(e.args[0], "reason", None) if e.args else None
    return isinstance(e, requests.ConnectTimeout) or isinstance(orsak, NewConnectionError)


def skicka(nycklar: Nycklar, enhet: dict, innehall: dict, giltig: int) -> Svar:
    """Krypterar notisen och skickar den till enhetens notistjänst. `giltig` är giltighetstiden i sekunder."""
    if not kand_adress(enhet["adress"]):
        return Svar("borta", "okänd notistjänst")
    try:
        with _Session() as session:
            webpush(
                {"endpoint": enhet["adress"], "keys": {"p256dh": enhet["p256dh"], "auth": enhet["auth"]}},
                json.dumps(innehall, ensure_ascii=False),
                vapid_private_key=nycklar.privat,
                vapid_claims={"sub": nycklar.kontakt},
                ttl=giltig,
                timeout=TIDSGRANS,
                headers={"Urgency": "high"},  # annars kan en telefon i viloläge vänta i timmar
                requests_session=session,
            )
        return Svar("skickad")
    except WebPushException as e:
        kod = e.status_code
        if kod in (404, 410):
            return Svar("borta", str(kod))
        if kod is not None and (kod == 429 or kod >= 500):
            vanta = e.retry_after or ""
            return Svar("senare", str(kod), int(vanta) if vanta.isascii() and vanta.isdigit() else 0)
        return Svar("misslyckad", str(kod or "ogiltig enhet"))
    except requests.RequestException as e:
        return Svar("senare" if _inte_ansluten(e) else "misslyckad", type(e).__name__)


Avsandare = Callable[[dict, dict, int], Svar]


def _nu() -> datetime:
    return datetime.now(TZ)


def _kvar(nu: datetime, dag: date) -> int:
    """Sekunder kvar tills påminnelsen inför `dag` inte får skickas längre. 0 utanför tiden."""
    nu = nu.astimezone(timezone.utc)
    dagen_fore = dag - timedelta(days=1)
    start, slut = (datetime.combine(dagen_fore, t, TZ).astimezone(timezone.utc) for t in (FRAN, TILL))
    return int((slut - nu).total_seconds()) if start <= nu < slut else 0


def _till_enhet(database_url: str, enhet_id: int, dag: date, sammantraden: list[dict], avsandare: Avsandare,
                klocka: Callable[[], datetime]) -> Svar | None:
    """Skickar påminnelsen till en enhet, om den inte redan är skickad. None = inget att skicka."""
    nyckel = dag.isoformat()
    with db.connect(database_url) as conn:
        enhet = conn.execute("SELECT * FROM notisenhet WHERE id = %s", (enhet_id,)).fetchone()
        if enhet is None:
            return None
        foljda = lasarval.foljda(conn, enhet["kod"])
        valda = [h for h in sammantraden if h["organ"]["id"] in foljda]
        nu = klocka()
        if not valda or _kvar(nu, dag) <= 0:
            return None
        # Raden är löftet att skicka. Bara den process som får skriva den skickar.
        tagen = conn.execute(
            """INSERT INTO enhetsutskick (enhet_id, sort, nyckel, status, tid)
               SELECT id, %(sort)s, %(nyckel)s, 'pagar', %(nu)s FROM notisenhet WHERE id = %(id)s
               ON CONFLICT (enhet_id, sort, nyckel) DO UPDATE
               SET status = 'pagar', forsok = enhetsutskick.forsok + 1, tid = %(nu)s, nasta_forsok = NULL
               WHERE enhetsutskick.status = 'vantar' AND enhetsutskick.nasta_forsok <= %(nu)s
               RETURNING forsok""",
            {"id": enhet_id, "sort": PAMINNELSE, "nyckel": nyckel, "nu": nu},
        ).fetchone()
        conn.commit()
        if tagen is None:
            return None
        try:
            svar = avsandare(enhet, notis(valda, dag), max(_kvar(klocka(), dag), 1))
        except Exception as e:  # ett fel för en enhet stoppar inte de andra
            svar = Svar("misslyckad", type(e).__name__)
        if svar.utfall == "borta":
            conn.execute("DELETE FROM notisenhet WHERE id = %s AND adress = %s", (enhet_id, enhet["adress"]))
        else:
            # Väntan fördubblas: 1, 2, 4 … högst 30 minuter, eller så länge som notistjänsten ber om.
            vanta = max(svar.vanta, 60 * min(2 ** (tagen["forsok"] - 1), 30))
            conn.execute(
                """UPDATE enhetsutskick SET status = %s, nasta_forsok = %s
                   WHERE enhet_id = %s AND sort = %s AND nyckel = %s""",
                ("vantar" if svar.utfall == "senare" else svar.utfall,
                 nu + timedelta(seconds=min(vanta, 86400)) if svar.utfall == "senare" else None,
                 enhet_id, PAMINNELSE, nyckel),
            )
        conn.commit()
        return svar


def kor(database_url: str, avsandare: Avsandare, klocka: Callable[[], datetime] = _nu) -> Counter | None:
    """Skickar påminnelserna som ska skickas nu. Returnerar antalet per utfall, eller None utanför tiden.

    Anropas varje minut. Första gången gås alla enheter igenom. Därefter bara de som väntar på ett nytt försök."""
    nu = klocka().astimezone(TZ)
    dag = nu.date() + timedelta(days=1)
    if not _kvar(nu, dag):
        return None
    nyckel = dag.isoformat()
    with db.connect(database_url) as conn:
        klart = conn.execute("SELECT 1 FROM utskickstillfalle WHERE sort = %s AND nyckel = %s",
                             (PAMINNELSE, nyckel)).fetchone() is not None
        vantar = conn.execute(
            """SELECT 1 FROM enhetsutskick WHERE sort = %s AND nyckel = %s AND status = 'vantar' AND nasta_forsok <= %s
               LIMIT 1""", (PAMINNELSE, nyckel, nu)).fetchone()
        if klart and not vantar:
            return Counter()
        sammantraden = morgondagens(conn, dag)
        enheter = [r["id"] for r in conn.execute(
            """SELECT e.id FROM notisenhet e
               LEFT JOIN enhetsutskick u ON u.enhet_id = e.id AND u.sort = %(sort)s AND u.nyckel = %(nyckel)s
               WHERE e.skapad < %(start)s
                 AND CASE WHEN u.enhet_id IS NULL THEN NOT %(klart)s
                          ELSE u.status = 'vantar' AND u.nasta_forsok <= %(nu)s END
                 AND EXISTS (SELECT 1 FROM foljt_organ f WHERE f.kod = e.kod AND f.organ = ANY(%(organ)s))
               ORDER BY e.id""",
            {"sort": PAMINNELSE, "nyckel": nyckel, "klart": klart, "nu": nu,
             "start": datetime.combine(nu.date(), FRAN, TZ), "organ": [h["organ"]["id"] for h in sammantraden]},
        )]

    def en(enhet_id: int) -> Svar | None:
        try:
            return _till_enhet(database_url, enhet_id, dag, sammantraden, avsandare, klocka)
        except Exception as e:  # databasen svarade inte: enheten tas nästa gång, om inget hann skickas
            return Svar("avbruten", type(e).__name__)

    with ThreadPoolExecutor(max_workers=SAMTIDIGA) as pool:
        svar = [s for s in pool.map(en, enheter) if s]
    antal = Counter(s.utfall for s in svar)
    if not klart and not antal["avbruten"]:
        with db.connect(database_url) as conn:
            conn.execute("INSERT INTO utskickstillfalle (sort, nyckel, klart) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                         (PAMINNELSE, nyckel, nu))
            conn.commit()
    if svar:
        skal = Counter(s.skal for s in svar if s.skal)
        log.info("Påminnelser inför %s: %s%s", nyckel, ", ".join(f"{n} {u}" for u, n in sorted(antal.items())),
                 f" ({', '.join(f'{s}: {n}' for s, n in sorted(skal.items()))})" if skal else "")
    return antal


def starta(database_url: str, nycklar: Nycklar | None = None) -> threading.Thread | None:
    """Startar utskicket i en egen tråd, så att en pågående insamling inte fördröjer det. None = avstängt."""
    nycklar = nycklar or nycklar_fran_miljo()
    if nycklar is None:
        log.info("Notiser till enheten är avstängda")
        return None

    def slinga() -> None:
        while True:
            try:
                kor(database_url, lambda enhet, innehall, giltig: skicka(nycklar, enhet, innehall, giltig))
            except Exception as e:  # felets text kan innehålla uppgifter om en enhet och loggas inte
                log.error("Utskicket av notiser misslyckades (%s), försöker igen om en minut", type(e).__name__)
            time.sleep(60 - time.time() % 60)  # till nästa hela minut, så att notisen kommer kl. 17.00

    trad = threading.Thread(target=slinga, name="enhetsnotiser", daemon=True)
    trad.start()
    log.info("Notiser till enheten är påslagna")
    return trad
