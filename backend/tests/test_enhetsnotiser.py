"""Notiser till enheten (#376): påminnelsen kl. 17.00 dagen före sammanträden i organ som kontot följer.

Notistjänsterna är utbytta. Kryptering, signatur och HTTP-anropet testas mot biblioteket på riktigt, med nycklar som
testet själv skapar."""

import base64
import json
import logging
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import http_ece
import pytest
import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
from fastapi.testclient import TestClient
from py_vapid import Vapid
from requests.adapters import HTTPAdapter
from urllib3.exceptions import MaxRetryError, NewConnectionError

from app import db, enhetsnotiser, inloggningslogg, schemalaggare
from app.enhetsnotiser import Svar
from app.klocka import TZ
from conftest import skapa_app
from test_inloggning import logga_in_med_google
from test_nytt import kor as sql

HEMLIGHET = "testhemlighet"
EVA = "eva@example.se"
FCM = "https://fcm.googleapis.com/fcm/send/"
DAG = date(2026, 12, 8)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def ny_nyckel() -> str:
    privat = ec.generate_private_key(ec.SECP256R1())
    return b64(privat.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption()))


ENHETSNYCKEL = ec.generate_private_key(ec.SECP256R1())
P256DH = b64(ENHETSNYCKEL.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))
AUTH_BYTES = bytes(range(16))
AUTH = b64(AUTH_BYTES)


@pytest.fixture(autouse=True)
def miljo(monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", HEMLIGHET)
    monkeypatch.setenv("NOTIS_PRIVAT_NYCKEL", ny_nyckel())
    monkeypatch.setenv("PUBLIK_URL", "https://kommunkollen.example/")


def kl(timme: int, minut: int = 0, dag: date = DAG - timedelta(days=1), sekund: int = 0) -> datetime:
    return datetime(dag.year, dag.month, dag.day, timme, minut, sekund, tzinfo=TZ)


def sammantrade(database_url, organ: str, datum: date = DAG, tid: str | None = "13:00", status: str = "planerat") -> int:
    return sql(database_url,
               """INSERT INTO sammantrade (organ, nyckel, datum, plan_nyckel, plan_datum, plan_starttid, plan_status,
                                           plan_version, plan_kalla)
                  VALUES (%s, %s, %s, %s, %s, %s, %s, 1, 'webbsidan') RETURNING id""",
               (organ, f"plan:{datum}{tid}", datum, f"{datum}{tid}", datum, tid, status))["id"]


def enhet(database_url, kod: str = "eva", namn: str = "a", organ=("SKOL",), skapad: datetime | None = None) -> int:
    for o in organ:
        sql(database_url, "INSERT INTO foljt_organ VALUES (%s, %s) ON CONFLICT DO NOTHING", (kod, o))
    return sql(database_url,
               "INSERT INTO notisenhet (kod, adress, p256dh, auth, skapad) VALUES (%s, %s, %s, %s, %s) RETURNING id",
               (kod, FCM + namn, P256DH, AUTH, skapad or datetime(2026, 1, 1, tzinfo=timezone.utc)))["id"]


class Tjanst:
    """En utbytt notistjänst. `svar` anger utfallet per enhet (det sista i adressen)."""

    def __init__(self, **svar):
        self.svar = svar
        self.skickat: list[tuple[str, dict, int]] = []

    def __call__(self, enhet, innehall, giltig):
        namn = enhet["adress"].rsplit("/", 1)[1]
        self.skickat.append((namn, innehall, giltig))
        svar = self.svar.get(namn, Svar("skickad"))
        if isinstance(svar, list):
            svar = svar.pop(0)
        if isinstance(svar, BaseException):
            raise svar
        return svar

    @property
    def namn(self) -> list[str]:
        return sorted(n for n, _, _ in self.skickat)


def kor(database_url, tjanst, nu: datetime) -> Counter | None:
    return enhetsnotiser.kor(database_url, tjanst, lambda: nu)


# När påminnelsen skickas


@pytest.mark.parametrize("dag", [
    date(2026, 3, 29),  # sommartiden börjar på mötesdagen
    date(2026, 3, 30),  # sommartiden började dagen före
    date(2026, 10, 25),  # vintertiden börjar på mötesdagen
    date(2026, 10, 26),
    date(2026, 7, 1),  # månadsskifte
    date(2027, 1, 1),  # årsskifte
    date(2028, 2, 29),  # skottdag
])
def test_paminnelsen_kommer_klockan_17_svensk_tid_dagen_fore(database_url, dag):
    enhet(database_url)
    sammantrade(database_url, "SKOL", dag)
    fore = dag - timedelta(days=1)
    tjanst = Tjanst()
    assert kor(database_url, tjanst, kl(16, 59, fore, 59)) is None
    assert kor(database_url, tjanst, kl(17, 0, dag - timedelta(days=2))) == {}
    assert tjanst.skickat == []
    # Klockan 17 i Sverige, oavsett i vilken tidszon servern räknar.
    timmar = 2 if kl(17, 0, fore).utcoffset() == timedelta(hours=2) else 1
    nu = datetime(fore.year, fore.month, fore.day, 17 - timmar, 0, tzinfo=timezone.utc)
    assert kor(database_url, tjanst, nu) == {"skickad": 1}
    [(_, innehall, giltig)] = tjanst.skickat
    assert innehall["text"] == "I morgon: Skolnämnden kl. 13.00"
    assert giltig == 4 * 3600  # till kl. 21.00


def test_sommartid_och_vintertid_ger_olika_utc_tid(database_url):
    enhet(database_url)
    for dag, utc in ((date(2026, 3, 29), 16), (date(2026, 3, 30), 15), (date(2026, 10, 25), 15), (date(2026, 10, 26), 16)):
        assert kl(17, 0, dag - timedelta(days=1)).astimezone(timezone.utc).hour == utc


def test_var_tjansten_nere_skickas_den_senare_men_aldrig_efter_21_eller_pa_motesdagen(database_url):
    enhet(database_url)
    sammantrade(database_url, "SKOL")
    tjanst = Tjanst()
    for nu in (kl(21, 0), kl(21, 1), kl(23, 59), kl(0, 0, DAG), kl(12, 0, DAG), kl(17, 0, DAG)):
        assert not kor(database_url, tjanst, nu)
    assert tjanst.skickat == []
    assert kor(database_url, tjanst, kl(20, 59, sekund=50)) == {"skickad": 1}
    assert tjanst.skickat[0][2] == 10


def test_klockan_kontrolleras_igen_fore_varje_enhet(database_url):
    enhet(database_url)
    sammantrade(database_url, "SKOL")
    tider = iter([kl(20, 59), kl(21, 0)])  # utskicket började före 21, men enhetens tur kom efter
    tjanst = Tjanst()
    assert enhetsnotiser.kor(database_url, tjanst, lambda: next(tider)) == {}
    assert tjanst.skickat == []


# Vad som står i den och vem som får den


def test_en_samlad_notis_bara_for_foljda_organ_och_en_per_enhet(database_url):
    skol = sammantrade(database_url, "SKOL", tid="13:00")
    sammantrade(database_url, "SOC", tid="13:15")
    sammantrade(database_url, "KS", tid=None)
    enhet(database_url, "eva", "mobil", ("SKOL", "SOC", "KS"))
    enhet(database_url, "eva", "dator", ("SKOL", "SOC", "KS"))
    enhet(database_url, "bo", "bo", ("SKOL",))
    enhet(database_url, "kim", "kim", ("KF",))
    enhet(database_url, "utan-val", "utan-val", ())
    tjanst = Tjanst()
    assert kor(database_url, tjanst, kl(17)) == {"skickad": 3}
    assert tjanst.namn == ["bo", "dator", "mobil"]
    innehall = {n: i for n, i, _ in tjanst.skickat}
    assert innehall["mobil"] == innehall["dator"] == {
        "titel": "Påminnelse om sammanträden",
        "text": "I morgon: Kommunstyrelsen, Skolnämnden kl. 13.00, Socialnämnden kl. 13.15",
        "till": "/politik/kalender?vy=dag&datum=2026-12-08", "tagg": "paminnelse-2026-12-08"}
    assert innehall["bo"] == {
        "titel": "Påminnelse om sammanträde", "text": "I morgon: Skolnämnden kl. 13.00",
        "till": f"/kalender?sammantrade={skol}", "tagg": "paminnelse-2026-12-08"}


def test_ett_tryck_oppnar_sammantradets_sida_nar_kallelsen_ar_last(database_url):
    skol = sammantrade(database_url, "SKOL")
    sql(database_url, """INSERT INTO kallelse (organ, datum, typ, titel, url, forst_sedd, senast_sedd, punkter_status)
                         VALUES ('SKOL', %s, 'kallelse', 'Kallelse', 'https://harnosand.se/k.pdf', now(), now(), 'last')""",
        (DAG,))
    enhet(database_url)
    tjanst = Tjanst()
    kor(database_url, tjanst, kl(17))
    assert tjanst.skickat[0][1]["till"] == f"/politik/sammantraden/{skol}"


def test_installda_och_borttagna_ger_ingen_paminnelse(database_url):
    sammantrade(database_url, "SKOL", status="installt")
    sammantrade(database_url, "SOC", status="borttaget")
    enhet(database_url, "eva", "a", ("SKOL", "SOC"))
    enhet(database_url, "bo", "b", ("SKOL", "KF"))
    sammantrade(database_url, "KF", tid="09:00")
    tjanst = Tjanst()
    assert kor(database_url, tjanst, kl(17)) == {"skickad": 1}
    assert tjanst.skickat[0][:2] == ("b", tjanst.skickat[0][1])
    assert tjanst.skickat[0][1]["text"] == "I morgon: Kommunfullmäktige kl. 09.00"


def test_den_som_slar_pa_eller_borjar_folja_efter_17_far_ingen_paminnelse_samma_kvall(database_url):
    sammantrade(database_url, "SKOL")
    enhet(database_url, "eva", "sen", skapad=kl(17, 0))
    enhet(database_url, "bo", "bo", ("KF",))
    tjanst = Tjanst()
    kor(database_url, tjanst, kl(17, 1))
    sql(database_url, "INSERT INTO foljt_organ VALUES ('bo', 'SKOL')")
    kor(database_url, tjanst, kl(18))
    assert tjanst.skickat == []


# Aldrig två gånger


def test_samma_paminnelse_skickas_en_gang_ocksa_efter_omstart(database_url):
    enhet(database_url)
    sammantrade(database_url, "SKOL")
    tjanst = Tjanst()
    kor(database_url, tjanst, kl(17))
    for minut in (0, 1, 30):
        assert kor(database_url, Tjanst(a=AssertionError()), kl(17, minut)) == {}
    # En omstart mitt i utskicket: det är inte klart, men enheten a har redan fått sin.
    enhet(database_url, "bo", "b")
    sql(database_url, "DELETE FROM utskickstillfalle")
    assert kor(database_url, tjanst, kl(17, 2)) == {"skickad": 1}
    assert tjanst.namn == ["a", "b"]


def test_avbryts_tjansten_mitt_i_ett_utskick_skickas_det_inte_igen(database_url):
    # Notisen kan ha kommit fram. Då uteblir den hellre än att den kommer två gånger.
    eid = enhet(database_url)
    enhet(database_url, "bo", "b")
    sammantrade(database_url, "SKOL")
    sql(database_url, "INSERT INTO enhetsutskick (enhet_id, sort, nyckel, status, tid) VALUES (%s, 'paminnelse', %s, 'pagar', now())",
        (eid, DAG.isoformat()))
    tjanst = Tjanst()
    kor(database_url, tjanst, kl(17, 1))
    assert tjanst.namn == ["b"]


def test_tva_processer_samtidigt_ger_inga_dubbletter(database_url):
    for i in range(12):
        enhet(database_url, f"k{i}", f"e{i}")
    sammantrade(database_url, "SKOL")
    tjanst, start = Tjanst(), threading.Barrier(3)

    def seg(*a):
        time.sleep(0.05)
        return tjanst(*a)

    def process():
        start.wait()
        enhetsnotiser.kor(database_url, seg, lambda: kl(17))

    tradar = [threading.Thread(target=process) for _ in range(3)]
    [t.start() for t in tradar]
    [t.join() for t in tradar]
    assert tjanst.namn == sorted(f"e{i}" for i in range(12))


# Fel


def test_ett_fel_stoppar_inte_de_andra_och_en_adress_som_inte_galler_raderas(database_url):
    for namn in ("borta", "krasch", "nekad", "bra"):
        enhet(database_url, namn, namn)
    sammantrade(database_url, "SKOL")
    tjanst = Tjanst(borta=Svar("borta", "410"), krasch=RuntimeError("x"), nekad=Svar("misslyckad", "403"))
    assert kor(database_url, tjanst, kl(17)) == {"skickad": 1, "borta": 1, "misslyckad": 2}
    assert {r["kod"] for r in sql(database_url, "SELECT kod FROM notisenhet")} == {"krasch", "nekad", "bra"}
    kor(database_url, tjanst, kl(17, 30))
    assert len(tjanst.skickat) == 4


def test_en_notis_som_sakert_inte_togs_emot_skickas_igen_med_langre_vantan(database_url):
    enhet(database_url)
    enhet(database_url, "bo", "b")
    sammantrade(database_url, "SKOL")
    tjanst = Tjanst(a=[Svar("senare", "503"), Svar("senare", "429", 600), Svar("skickad")])
    kor(database_url, tjanst, kl(17))
    kor(database_url, tjanst, kl(17, 0, sekund=30))
    assert tjanst.namn == ["a", "b"]
    kor(database_url, tjanst, kl(17, 1))  # en minut senare
    kor(database_url, tjanst, kl(17, 10))  # tjänsten bad om tio minuter
    assert tjanst.namn == ["a", "a", "b"]
    kor(database_url, tjanst, kl(17, 11))
    kor(database_url, tjanst, kl(17, 30))
    assert tjanst.namn == ["a", "a", "a", "b"]


def test_ett_nytt_forsok_gors_inte_nar_sammantradet_har_stallts_in(database_url):
    enhet(database_url)
    sid = sammantrade(database_url, "SKOL")
    tjanst = Tjanst(a=Svar("senare", "503"))
    kor(database_url, tjanst, kl(17))
    sql(database_url, "UPDATE sammantrade SET plan_status = 'installt' WHERE id = %s", (sid,))
    kor(database_url, tjanst, kl(17, 5))
    assert len(tjanst.skickat) == 1


def test_uppgifterna_om_utskicken_gallras(database_url):
    enhet(database_url)
    sammantrade(database_url, "SKOL")
    kor(database_url, Tjanst(), kl(17))
    for tabell, kolumn in (("enhetsutskick", "tid"), ("utskickstillfalle", "klart")):
        assert len(sql(database_url, f"SELECT 1 FROM {tabell}")) == 1
        sql(database_url, f"UPDATE {tabell} SET {kolumn} = now() - interval '8 days'")
    with db.connect(database_url) as conn:
        schemalaggare.gallra(conn)
    for tabell in ("enhetsutskick", "utskickstillfalle"):
        assert sql(database_url, f"SELECT 1 FROM {tabell}") == []


# Schemaläggaren


def test_en_pagaende_insamling_fordrojer_inte_utskicket(database_url, monkeypatch):
    enhet(database_url)
    sammantrade(database_url, "SKOL")
    pagar, skickat, slut = threading.Event(), threading.Event(), threading.Event()

    class Slut(BaseException):
        pass

    def insamling(conn, *a, **k):
        # Håller en öppen transaktion som har skrivit i tabellen, som en riktig insamling.
        conn.execute("UPDATE sammantrade SET plats = 'Rådhuset'")
        pagar.set()
        slut.wait(20)
        raise Slut

    def skicka(nycklar, e, innehall, giltig):
        assert pagar.wait(20) and not slut.is_set()
        skickat.set()
        return Svar("skickad")

    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr(schemalaggare, "kor_om_dags", insamling)
    monkeypatch.setattr(enhetsnotiser, "skicka", skicka)
    monkeypatch.setattr(enhetsnotiser.kor, "__defaults__", (lambda: kl(17),))
    monkeypatch.setattr(schemalaggare, "standardkallor", lambda: [])
    fel = []

    def huvud():
        try:
            schemalaggare.main()
        except Slut as e:
            fel.append(e)

    trad = threading.Thread(target=huvud)
    trad.start()
    try:
        assert skickat.wait(20)
    finally:
        slut.set()
        trad.join(20)
    assert fel


# Nycklarna och notistjänsterna


@pytest.mark.parametrize("nyckel, publik", [("", "https://k.example"), ("inte-en-nyckel", "https://k.example"),
                                            (None, ""), (None, "http://192.168.1.11")])
def test_utan_nyckel_eller_https_ar_funktionen_avstangd(database_url, google, monkeypatch, caplog, nyckel, publik):
    if nyckel is not None:
        monkeypatch.setenv("NOTIS_PRIVAT_NYCKEL", nyckel)
    monkeypatch.setenv("PUBLIK_URL", publik)
    assert enhetsnotiser.nycklar_fran_miljo() is None
    assert enhetsnotiser.starta(database_url) is None
    assert "inte-en-nyckel" not in caplog.text
    api = TestClient(skapa_app(database_url, google))
    api.post("/api/auth/test/lasare")
    api.put("/api/konto/organ", json={"organ": ["KS"]})
    assert api.post("/api/konto/enheter/status", json={}).json() == {
        "publik_nyckel": None, "antal": 0, "denna": False, "val": ["paminnelse"]}
    assert api.post("/api/konto/enheter", json=prenumeration()).status_code == 404


def test_den_publika_nyckeln_raknas_fram_och_den_privata_syns_inte(monkeypatch):
    nycklar = enhetsnotiser.nycklar_fran_miljo()
    assert len(base64.urlsafe_b64decode(nycklar.publik + "=")) == 65
    assert nycklar.kontakt == "https://kommunkollen.example"
    assert "Vapid" not in repr(nycklar)


KANDA = [FCM + "abc:APA91b-_x", "https://updates.push.services.mozilla.com/wpush/v2/gAAA=",
         "https://web.push.apple.com/QGx", "https://wns2-par02p.notify.windows.com/w/?token=BQY%2ba%3d",
         "https://fcm.googleapis.com:443/wp/x"]
OKANDA = ["http://fcm.googleapis.com/x", "https://example.se/x", "https://fcm.googleapis.com.example.se/x",
          "https://evilnotify.windows.com/x", "https://xpush.apple.com/x", "https://notify.windows.com/x",
          "https://fcm.googleapis.com@example.se/x", "https://example.se/fcm.googleapis.com",
          "https://fcm.googleapis.com:8443/x", "https://example.se\\.push.apple.com/x", "https://127.0.0.1/x",
          "https://example.se#.push.apple.com/x", "https://example.se?.push.apple.com/x", "https://[::1]/x",
          "https://fcm.googleapis.com", "https://fcm.googleapis.com/x\n", "https://fcm.googleapis.com/x y",
          "https://FCM.googleapis.com/x", "https://.push.apple.com/x", "https://a..push.apple.com/x",
          FCM + "x" * 2000, None, 7, ["x"]]


def test_enhetens_nycklar_avkodas_med_och_utan_utfyllnad():
    assert enhetsnotiser._avkodad("_-8") == enhetsnotiser._avkodad("_-8=") == b"\xff\xef"
    for fel in ["", "=", "==", "_-8===", "_=-8", "+/8=", "_-8\n", " _-8", "åäö", "a" * 201, None, 1]:
        with pytest.raises(ValueError):
            enhetsnotiser._avkodad(fel)


def test_bara_kanda_notistjanster_godtas():
    assert [a for a in KANDA if not enhetsnotiser.kand_adress(a)] == []
    assert [a for a in OKANDA if enhetsnotiser.kand_adress(a)] == []


# Anropet till notistjänsten, med biblioteket på riktigt


@pytest.fixture
def natet(monkeypatch):
    """Fångar HTTP-anropen. `natet.svar` är statuskoden och huvudena, eller ett fel."""
    class Natet:
        anrop: list = []
        svar = (201, {})

    n = Natet()
    n.anrop = []

    def send(self, request, **kw):
        n.anrop.append((request, kw))
        if isinstance(n.svar, Exception):
            raise n.svar
        r = requests.Response()
        r.status_code, r.reason, r.request, r.url = n.svar[0], "x", request, request.url
        r.headers.update(n.svar[1])
        r._content = b"svar fran tjansten"
        return r

    monkeypatch.setattr(HTTPAdapter, "send", send)
    return n


def skicka(adress=FCM + "hemlig-adress", giltig=600) -> Svar:
    return enhetsnotiser.skicka(enhetsnotiser.nycklar_fran_miljo(),
                                {"adress": adress, "p256dh": P256DH, "auth": AUTH}, {"text": "I morgon: Å"}, giltig)


def test_notisen_ar_krypterad_signerad_och_har_giltighetstid_och_tidsgrans(natet):
    assert skicka() == Svar("skickad")
    [(request, kw)] = natet.anrop
    assert request.headers["ttl"] == "600"
    assert kw["timeout"] == enhetsnotiser.TIDSGRANS
    assert b"I morgon" not in request.body
    klartext = http_ece.decrypt(request.body, private_key=ENHETSNYCKEL, auth_secret=AUTH_BYTES, version="aes128gcm")
    assert json.loads(klartext) == {"text": "I morgon: Å"}
    signatur = request.headers["authorization"]
    assert Vapid.verify(signatur)
    pastaenden = json.loads(base64.urlsafe_b64decode(signatur.split("t=")[1].split(".")[1] + "=="))
    assert pastaenden["aud"] == "https://fcm.googleapis.com"
    assert pastaenden["sub"] == "https://kommunkollen.example"


def test_omdirigeringar_foljs_inte_och_en_okand_adress_anropas_aldrig(natet):
    natet.svar = (307, {"Location": "https://example.se/internt"})
    assert skicka() == Svar("misslyckad", "307")
    assert len(natet.anrop) == 1
    assert skicka("https://example.se/x").utfall == "borta"
    assert len(natet.anrop) == 1


INGEN_ANSLUTNING = requests.ConnectionError(MaxRetryError(None, "/hemlig-adress", NewConnectionError(None, "nere")))


@pytest.mark.parametrize("svar, vantat", [
    ((404, {}), Svar("borta", "404")),
    ((410, {}), Svar("borta", "410")),
    ((403, {}), Svar("misslyckad", "403")),
    ((429, {"Retry-After": "90"}), Svar("senare", "429", 90)),
    ((503, {"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}), Svar("senare", "503")),
    (requests.ConnectTimeout("hemlig-adress"), Svar("senare", "ConnectTimeout")),
    (INGEN_ANSLUTNING, Svar("senare", "ConnectionError")),
    # Notisen kan ha kommit fram, så den skickas inte igen.
    (requests.ReadTimeout("hemlig-adress"), Svar("misslyckad", "ReadTimeout")),
    (requests.ConnectionError("hemlig-adress"), Svar("misslyckad", "ConnectionError")),
])
def test_svaren_fran_notistjansten(natet, svar, vantat):
    natet.svar = svar
    assert skicka() == vantat


def test_inget_om_enheten_hamnar_i_loggen(database_url, natet, caplog):
    caplog.set_level(logging.DEBUG)
    nycklar = enhetsnotiser.nycklar_fran_miljo()
    sammantrade(database_url, "SKOL")
    for i, svar in enumerate([(201, {}), (403, {}), (410, {}), (503, {}), INGEN_ANSLUTNING,
                              requests.ReadTimeout("hemlig-adress")]):
        enhet(database_url, f"kod-{i}", f"hemlig-adress-{i}")
        sql(database_url, "DELETE FROM utskickstillfalle")
        natet.svar = svar
        enhetsnotiser.kor(database_url, lambda e, x, g: enhetsnotiser.skicka(nycklar, e, x, g), lambda: kl(17))
    assert "Påminnelser inför 2026-12-08: 1 skickad" in caplog.text
    assert "1 misslyckad (403: 1)" in caplog.text
    for hemligt in ("hemlig-adress", P256DH, AUTH, "kod-", "svar fran"):
        assert hemligt not in caplog.text


def test_urllib3_loggar_inte_adressen_ens_vid_felsokning():
    assert not logging.getLogger("urllib3.connectionpool").isEnabledFor(logging.DEBUG)


# API:t och radering


def prenumeration(namn: str = "a", **andra) -> dict:
    return {"adress": FCM + namn, "p256dh": P256DH, "auth": AUTH} | andra


@pytest.fixture
def eva(database_url, google) -> TestClient:
    api = TestClient(skapa_app(database_url, google, lasarkonton=True))
    logga_in_med_google(api, google, email=EVA, name="Eva Ek")
    assert api.put("/api/konto/organ", json={"organ": ["SKOL"]}).status_code == 200
    return api


def enheter(database_url) -> list[str]:
    return sorted(r["adress"].rsplit("/", 1)[1] for r in sql(database_url, "SELECT adress FROM notisenhet"))


def test_enheten_sparas_med_pseudonym_kod_och_bara_efter_att_lasaren_slagit_pa(eva, database_url):
    svar = eva.post("/api/konto/enheter/status", json={"adress": FCM + "a"}).json()
    assert (svar["antal"], svar["denna"]) == (0, False) and svar["publik_nyckel"]
    assert eva.post("/api/konto/enheter", json=prenumeration()).json() | {"publik_nyckel": 0} == {
        "publik_nyckel": 0, "antal": 1, "denna": True, "val": ["paminnelse"]}
    # Samma enhet igen ger ingen dubblett och behåller tiden, så att den inte får samma påminnelse igen.
    fore = sql(database_url, "SELECT * FROM notisenhet")
    eva.post("/api/konto/enheter", json=prenumeration())
    assert sql(database_url, "SELECT * FROM notisenhet") == fore
    assert fore[0]["kod"] == inloggningslogg.kod(HEMLIGHET, EVA)
    assert "@" not in str(fore)
    assert eva.post("/api/konto/enheter", json=prenumeration("b")).json()["antal"] == 2
    assert eva.post("/api/konto/enheter/status", json={"adress": FCM + "annan"}).json()["denna"] is False


def test_en_ny_adress_ersatter_enhetens_tidigare(eva, database_url):
    eva.post("/api/konto/enheter", json=prenumeration())
    assert eva.post("/api/konto/enheter", json=prenumeration("ny", ersatter=FCM + "a")).json()["antal"] == 1
    assert enheter(database_url) == ["ny"]


def test_utan_foljt_organ_gar_det_inte_att_sla_pa(eva, database_url):
    eva.put("/api/konto/organ", json={"organ": []})
    assert eva.post("/api/konto/enheter", json=prenumeration()).status_code == 409
    assert enheter(database_url) == []


@pytest.mark.parametrize("fel", [{"adress": "https://example.se/hemligt"}, {"adress": None}, {"p256dh": "hemligt"},
                                 {"p256dh": b64(b"\x04" + b"1" * 64)}, {"auth": b64(b"kort")}, {"auth": 1}])
def test_en_okand_tjanst_eller_felaktiga_nycklar_nekas(eva, database_url, fel):
    svar = eva.post("/api/konto/enheter", json=prenumeration(**fel))
    assert svar.status_code == 422
    assert "hemligt" not in svar.text
    assert enheter(database_url) == []


def test_antalet_enheter_per_konto_har_ett_tak(eva, database_url):
    for i in range(enhetsnotiser.MAX_ENHETER):
        assert eva.post("/api/konto/enheter", json=prenumeration(f"e{i}")).status_code == 200
    assert eva.post("/api/konto/enheter", json=prenumeration("en-till")).status_code == 409
    assert eva.post("/api/konto/enheter", json=prenumeration("e0")).status_code == 200


def test_enheterna_kraver_inloggning(database_url, google):
    api = TestClient(skapa_app(database_url, google, anonym_lasning=True))
    for vag in ("", "/status", "/borttagning"):
        assert api.post(f"/api/konto/enheter{vag}", json=prenumeration()).status_code == 401


def test_stanga_av_pa_en_enhet_och_pa_alla(eva, database_url):
    enhet(database_url, "bo", "bo")
    for namn in "abc":
        eva.post("/api/konto/enheter", json=prenumeration(namn))
    assert eva.post("/api/konto/enheter/borttagning", json={"adress": FCM + "a"}).json()["antal"] == 2
    eva.post("/api/konto/enheter/borttagning", json={"adress": FCM + "bo"})  # en annans enhet rörs inte
    assert enheter(database_url) == ["b", "bo", "c"]
    assert eva.post("/api/konto/enheter/borttagning", json={"alla": True}).json()["antal"] == 0
    assert enheter(database_url) == ["bo"]


def test_logga_ut_stanger_av_bara_pa_den_enheten(eva, database_url):
    for namn in "ab":
        eva.post("/api/konto/enheter", json=prenumeration(namn))
    assert eva.post("/api/auth/logga-ut", json={"notisadress": FCM + "a"}).status_code == 200
    assert enheter(database_url) == ["b"]
    # Också när sessionen redan har gått ut, och utan notiser fungerar utloggningen som förut.
    assert eva.post("/api/auth/logga-ut", json={"notisadress": FCM + "b"}).status_code == 200
    assert eva.post("/api/auth/logga-ut").status_code == 200
    assert enheter(database_url) == []


def test_nar_inloggningen_gar_ut_fortsatter_notiserna(eva, database_url):
    eva.post("/api/konto/enheter", json=prenumeration())
    eva.cookies.clear()
    sql(database_url, "UPDATE notisenhet SET skapad = '2026-01-01'")
    sammantrade(database_url, "SKOL")
    assert kor(database_url, Tjanst(), kl(17)) == {"skickad": 1}


def test_borttaget_konto_raderar_enheterna_och_utskicken(eva, database_url):
    eva.post("/api/konto/enheter", json=prenumeration())
    sql(database_url, "UPDATE notisenhet SET skapad = '2026-01-01'")
    sammantrade(database_url, "SKOL")
    kor(database_url, Tjanst(), kl(17))
    assert len(sql(database_url, "SELECT 1 FROM enhetsutskick")) == 1
    assert eva.delete("/api/konto").status_code == 200
    assert enheter(database_url) == []
    assert sql(database_url, "SELECT 1 FROM enhetsutskick") == []


def test_utgivaren_tar_bort_ett_konto_och_enheterna_raderas(database_url, google):
    api = TestClient(skapa_app(database_url, google))
    logga_in_med_google(api, google, email="bo@example.se")
    api.put("/api/konto/organ", json={"organ": ["SKOL"]})
    api.post("/api/konto/enheter", json=prenumeration())
    assert enheter(database_url) == ["a"]
    logga_in_med_google(api, google, email="anna@example.se")
    [bo] = sql(database_url, "SELECT id FROM konto WHERE epost = 'bo@example.se'")
    assert api.delete(f"/api/redaktion/konton/{bo['id']}").status_code == 200
    assert enheter(database_url) == []


def test_enheterna_gallras_med_lasarkontot_och_utan_konto(eva, database_url):
    eva.post("/api/konto/enheter", json=prenumeration())
    enhet(database_url, "0123456789ab", "utan-konto")
    with db.connect(database_url) as conn:
        schemalaggare.gallra(conn, HEMLIGHET)
    assert enheter(database_url) == ["a"]
    sql(database_url, "UPDATE konto SET senast_inloggad = current_date - interval '13 months' WHERE epost = %s", (EVA,))
    with db.connect(database_url) as conn:
        schemalaggare.gallra(conn, HEMLIGHET)
    assert enheter(database_url) == []


def test_delar_tva_personer_webblasare_galler_den_som_slog_pa_senast(eva, database_url, google):
    eva.post("/api/konto/enheter", json=prenumeration())
    logga_in_med_google(eva, google, email="bo@example.se")
    assert eva.post("/api/konto/enheter/status", json={"adress": FCM + "a"}).json()["denna"] is False
    eva.put("/api/konto/organ", json={"organ": ["KF"]})
    eva.post("/api/konto/enheter", json=prenumeration())
    [rad] = sql(database_url, "SELECT kod FROM notisenhet")
    assert rad["kod"] == inloggningslogg.kod(HEMLIGHET, "bo@example.se")
