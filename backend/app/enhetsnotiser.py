"""Notiser till enheten (#376, #377): enheterna, utskicket och notistjänsterna. Vad som skickas står i notissorter.py.

- **Samtycke.** Notiser är avstängda tills läsaren själv slår på dem på sidan Mitt konto, enhet för enhet. Då sparas
  enhetens adress hos webbläsarens notistjänst och dess krypteringsnycklar, under kontots pseudonyma kod.
- **Tiden.** Påminnelsen skickas mellan kl. 17.00 och 21.00 dagen före, de andra sorterna mellan kl. 08.00 och 12.00.
  Var tjänsten nere skickas de när den är uppe igen, men aldrig senare. Notisen får en giltighetstid till samma klockslag,
  så att notistjänsten inte levererar den för sent. Bara enheter som hade notiser påslagna när tiden började får den.
- **Högst en notis** per sort, enhet och dag.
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
import string
import threading
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

import psycopg
import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid
from pywebpush import WebPushException, webpush
from psycopg.types.json import Jsonb
from urllib3.exceptions import NewConnectionError

from . import db, lasarval, notissorter
from .klocka import TZ
from .notissorter import Sort

log = logging.getLogger("kommunkollen.enhetsnotiser")
# urllib3 skriver hela adressen på nivån DEBUG. Den ska inte hamna i loggen ens när felsökning är påslagen.
logging.getLogger("urllib3").setLevel(logging.WARNING)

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
_NYCKELTECKEN = frozenset(string.ascii_letters + string.digits + "_-")


def kand_adress(adress) -> bool:
    """Sant när adressen hör till en känd notistjänst."""
    if not isinstance(adress, str) or len(adress) > 2000:
        return False
    m = _ADRESS.fullmatch(adress)
    return bool(m) and (m[1] in TJANSTER or m[1].endswith(TJANSTEDOMANER))


def _avkodad(varde) -> bytes:
    if not isinstance(varde, str) or len(varde) > 200:
        raise ValueError
    tecken = varde.rstrip("=")
    if not tecken or len(varde) - len(tecken) > 2 or not _NYCKELTECKEN.issuperset(tecken):
        raise ValueError
    return base64.urlsafe_b64decode(tecken + "=" * (-len(tecken) % 4))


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
    if not lasarval.foljda(conn, kod) and not lasarval.nycklar(conn, kod):
        raise Nekad("Följ först minst ett organ eller bevaka ett ärende")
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
    """För sidan Mitt konto: den publika nyckeln (null = avstängt), antalet enheter, om den här är en av dem och
    sorterna som är påslagna."""
    rader = [r["adress"] for r in conn.execute("SELECT adress FROM notisenhet WHERE kod = %s", (kod,))]
    return {"publik_nyckel": nycklar and nycklar.publik, "antal": len(rader), "denna": adress in rader,
            "val": notissorter.paslagna(conn, kod)}


def gallra(conn: psycopg.Connection) -> None:
    """Tar bort uppgifterna om gamla utskick."""
    conn.execute(f"DELETE FROM enhetsutskick WHERE tid < now() - interval '{SPARAS}'")
    conn.execute(f"DELETE FROM utskickstillfalle WHERE klart < now() - interval '{SPARAS}'")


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


def _kvar(nu: datetime, sort: Sort, sandningsdag: date) -> int:
    """Sekunder kvar tills sorten inte får skickas längre den dagen. 0 utanför tiden."""
    nu = nu.astimezone(timezone.utc)
    start, slut = (datetime.combine(sandningsdag, t, TZ).astimezone(timezone.utc) for t in (sort.fran, sort.till))
    return int((slut - nu).total_seconds()) if start <= nu < slut else 0


def _till_enhet(database_url: str, enhet_id: int, sort: Sort, sandningsdag: date, underlag, avsandare: Avsandare,
                klocka: Callable[[], datetime]) -> Svar | None:
    """Skickar sortens notis till en enhet, om den inte redan är skickad. None = inget att skicka."""
    dag = sandningsdag + timedelta(days=sort.dagar_fore)
    nyckel = dag.isoformat()
    with db.connect(database_url) as conn:
        enhet = conn.execute("SELECT * FROM notisenhet WHERE id = %s", (enhet_id,)).fetchone()
        if enhet is None:
            return None
        pa, andrad = notissorter.lasval(conn, enhet["kod"])[sort.val]
        nu = klocka()
        if not pa or _kvar(nu, sort, sandningsdag) <= 0:
            return None
        bygd = sort.bygg(conn, enhet, underlag, dag, max(enhet["skapad"], andrad or enhet["skapad"]))
        if bygd is None:
            return None
        innehall, sammantraden = bygd
        # `tagg` gör att en notis av samma sort om samma dag ersätter en tidigare på enheten.
        innehall["tagg"] = f"{sort.namn}-{nyckel}"
        # Raden är löftet att skicka. Bara den process som får skriva den skickar.
        tagen = conn.execute(
            """INSERT INTO enhetsutskick (enhet_id, sort, nyckel, status, tid, sammantraden)
               SELECT id, %(sort)s, %(nyckel)s, 'pagar', %(nu)s, %(sammantraden)s FROM notisenhet WHERE id = %(id)s
               ON CONFLICT (enhet_id, sort, nyckel) DO UPDATE
               SET status = 'pagar', forsok = enhetsutskick.forsok + 1, tid = %(nu)s, nasta_forsok = NULL,
                   sammantraden = EXCLUDED.sammantraden
               WHERE enhetsutskick.status = 'vantar' AND enhetsutskick.nasta_forsok <= %(nu)s
               RETURNING forsok""",
            {"id": enhet_id, "sort": sort.namn, "nyckel": nyckel, "nu": nu,
             "sammantraden": None if sammantraden is None else Jsonb(sammantraden)},
        ).fetchone()
        conn.commit()
        if tagen is None:
            return None
        try:
            svar = avsandare(enhet, innehall, max(_kvar(klocka(), sort, sandningsdag), 1))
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
                 enhet_id, sort.namn, nyckel),
            )
        conn.commit()
        return svar


def kor(database_url: str, avsandare: Avsandare, klocka: Callable[[], datetime] = _nu) -> Counter | None:
    """Skickar notiserna som ska skickas nu. Returnerar antalet per utfall, eller None utanför tiderna.

    Anropas varje minut. Första gången gås alla enheter igenom. Därefter bara de som väntar på ett nytt försök."""
    nu = klocka().astimezone(TZ)
    nu_aktuella = [s for s in notissorter.SORTER if _kvar(nu, s, nu.date())]
    if not nu_aktuella:
        return None
    if any(s.dagar_fore == 0 for s in nu_aktuella):
        with db.connect(database_url) as conn:
            notissorter.samla(conn, nu)
    antal, fel = Counter(), None
    for sort in nu_aktuella:
        try:
            antal += _kor_sort(database_url, sort, nu, avsandare, klocka)
        except Exception as e:  # en sort som inte går att förbereda stoppar inte de andra
            fel = e
    if fel:
        raise fel
    return antal


def _kor_sort(database_url: str, sort: Sort, nu: datetime, avsandare: Avsandare,
              klocka: Callable[[], datetime]) -> Counter:
    sandningsdag = nu.date()
    dag = sandningsdag + timedelta(days=sort.dagar_fore)
    nyckel = dag.isoformat()
    with db.connect(database_url) as conn:
        klart = conn.execute("SELECT 1 FROM utskickstillfalle WHERE sort = %s AND nyckel = %s",
                             (sort.namn, nyckel)).fetchone() is not None
        vantar = conn.execute(
            """SELECT 1 FROM enhetsutskick WHERE sort = %s AND nyckel = %s AND status = 'vantar' AND nasta_forsok <= %s
               LIMIT 1""", (sort.namn, nyckel, nu)).fetchone()
        if klart and not vantar:
            return Counter()
        underlag, koder = sort.koder(conn, dag)
        enheter = [r["id"] for r in conn.execute(
            """SELECT e.id FROM notisenhet e
               LEFT JOIN enhetsutskick u ON u.enhet_id = e.id AND u.sort = %(sort)s AND u.nyckel = %(nyckel)s
               WHERE e.skapad < %(start)s AND e.kod = ANY(%(koder)s)
                 AND CASE WHEN u.enhet_id IS NULL THEN NOT %(klart)s
                          ELSE u.status = 'vantar' AND u.nasta_forsok <= %(nu)s END
               ORDER BY e.id""",
            {"sort": sort.namn, "nyckel": nyckel, "klart": klart, "nu": nu, "koder": list(koder),
             "start": datetime.combine(sandningsdag, sort.fran, TZ)},
        )]

    def en(enhet_id: int) -> Svar | None:
        try:
            return _till_enhet(database_url, enhet_id, sort, sandningsdag, underlag, avsandare, klocka)
        except Exception as e:  # databasen svarade inte: enheten tas nästa gång, om inget hann skickas
            return Svar("avbruten", type(e).__name__)

    with ThreadPoolExecutor(max_workers=SAMTIDIGA) as pool:
        svar = [s for s in pool.map(en, enheter) if s]
    antal = Counter(s.utfall for s in svar)
    if not klart and not antal["avbruten"]:
        with db.connect(database_url) as conn:
            conn.execute("INSERT INTO utskickstillfalle (sort, nyckel, klart) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                         (sort.namn, nyckel, nu))
            conn.commit()
    if svar:
        skal = Counter(s.skal for s in svar if s.skal)
        log.info("%s %s: %s%s", sort.loggnamn, nyckel, ", ".join(f"{n} {u}" for u, n in sorted(antal.items())),
                 f" ({', '.join(f'{s}: {n}' for s, n in sorted(skal.items()))})" if skal else "")
    return antal


def starta(database_url: str, nycklar: Nycklar | None = None) -> threading.Thread | None:
    """Startar utskicket i en egen tråd, så att en pågående insamling inte fördröjer det. None = avstängt."""
    nycklar = nycklar or nycklar_fran_miljo()
    if nycklar is None:
        log.info("Notiser till enheten är avstängda")
        return None

    def slinga() -> None:
        grundat = False
        while True:
            try:
                if not grundat:
                    with db.connect(database_url) as conn:
                        notissorter.grunda(conn, _nu())
                        conn.commit()
                    grundat = True
                kor(database_url, lambda enhet, innehall, giltig: skicka(nycklar, enhet, innehall, giltig))
            except Exception as e:  # felets text kan innehålla uppgifter om en enhet och loggas inte
                log.error("Utskicket av notiser misslyckades (%s), försöker igen om en minut", type(e).__name__)
            time.sleep(60 - time.time() % 60)  # till nästa hela minut, så att notisen kommer i tid

    trad = threading.Thread(target=slinga, name="enhetsnotiser", daemon=True)
    trad.start()
    log.info("Notiser till enheten är påslagna")
    return trad
