"""Söm 1: backendens HTTP-API mot riktig Postgres, med källorna utbytta mot inspelade svar.

Postgres tas från `TEST_DATABASE_URL` om den är satt (CI), annars startas en inbäddad
Postgres via pgserver. Varje test får en egen databas, kopierad från en mall där alla migreringar
redan är körda.

Testerna kan köras parallellt med pytest-xdist (`pytest -n auto`): varje process har sin egen mall
och varje test sin egen databas.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import re
import tempfile
import uuid
from datetime import date
from pathlib import Path

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from app.auth import Inloggning, las_anvandare
from app.main import create_app
from app.recorded import InspeladTransport
from app.robust import Robusthet
from app.sources.revision import INSPELADE

INSPELNINGAR = Path(__file__).parent / "recordings"


def kopiera_inspelningar(mal: Path) -> Path:
    """Kopierar inspelningarna till `mal`, för tester som ändrar i en. Manifestet pekar också på fixturerna för
    detaljplanerna (../fixtures/detaljplaner), kommunens nyheter (../fixtures/nyheter) och revisionen
    (../fixtures/revision), så de kopieras bredvid."""
    import shutil

    shutil.copytree(INSPELNINGAR, mal)
    for mapp in ("detaljplaner", "nyheter", "revision"):
        shutil.copytree(INSPELNINGAR.parent / "fixtures" / mapp, mal.parent / "fixtures" / mapp, dirs_exist_ok=True)
    return mal

GOOGLE_CLIENT_ID = "test-klient.apps.googleusercontent.com"
TILLATNA = "anna@example.se=redaktor+utgivare; Bo@Example.se=lasare"


@pytest.fixture(autouse=True)
def utan_anropsgrans(monkeypatch):
    # Inspelade svar behöver ingen anropsgräns. Testerna av gränsen sätter den själva.
    monkeypatch.setenv("KOLADA_ANROP_PER_SEKUND", "0")
    monkeypatch.setenv("SCB_ANROP_PER_SEKUND", "0")
    monkeypatch.setenv("VALMYNDIGHETEN_ANROP_PER_SEKUND", "0")
    monkeypatch.setenv("PROTOKOLL_ANROP_PER_SEKUND", "0")
    monkeypatch.setenv("RANKNINGAR_ANROP_PER_SEKUND", "0")
    # Inspelningarna har två protokoll per sida och årsmapp (spela_in med PROTOKOLL_URVAL=2).
    monkeypatch.setenv("PROTOKOLL_URVAL", "2")
    # Föredragningslistan läses bara ur de små kallelserna, som finns i inspelningarna (#109).
    monkeypatch.setenv("KALLELSE_MAX_STORLEK_FOR_LISTA", "2000000")
    # Inspelningarna har en fil per rubrik på sidan med kommunens styrande dokument (#63).
    monkeypatch.setenv("STYRANDE_URVAL", "1")
    # Inspelningarna har plansidorna men inte planhandlingarna (#237).
    monkeypatch.setenv("DETALJPLAN_UTAN_DOKUMENT", "1")
    # Inspelningarna har sex av revisionens rapporter och det publicerade svaret (#337).
    monkeypatch.setenv("REVISION_URVAL", INSPELADE)


# Dagen som Kolada-inspelningarna läses mot. De har publiceringsdatum (2026-08-28 och 2026-12-15) och planerade
# publiceringar (2027), och ett datum räknas som publicerat först när dagen har kommit. Utan låst dag ändras
# resultatet när den riktiga dagen passerar ett av datumen. Samma dag som e2e-testerna (playwright.config.ts).
KOLADA_IDAG = date(2026, 11, 20)


@pytest.fixture(autouse=True)
def kolada_last_dag(monkeypatch):
    # Ett test som sätter KOMMUNKOLLEN_IDAG själv får den dagen också för Kolada.
    from app import klocka
    from app.sources import kolada

    monkeypatch.setattr(kolada, "idag", lambda: klocka.idag() if os.environ.get("KOMMUNKOLLEN_IDAG") else KOLADA_IDAG)


@pytest.fixture(autouse=True)
def testmodell_for_sokningen():
    # Vektorsökningen (#69) med en deterministisk modell. test_sok_betydelse använder den riktiga.
    from app import sokvektorer

    sokvektorer.satt_modell(sokvektorer.Testmodell())
    yield
    sokvektorer.satt_modell(sokvektorer.Testmodell())


# Text ur de inspelade PDF:erna, per PDF (sha256) och läge. Att läsa texten med pypdf är det som tar
# längst tid i en insamling, och samma inspelade PDF:er läses i många tester.
_SIDTEXTER: dict[tuple[bytes, bool], tuple[list[str], list[str]]] = {}


@pytest.fixture(autouse=True)
def pdftexten_lases_en_gang(monkeypatch):
    """Sparar texten ur varje PDF så att den bara läses en gång per testkörning.

    Bara text som pypdf har läst sparas. Fel och text som lästs med OCR går alltid genom den
    vanliga läsningen, så testerna av dem påverkas inte.
    """
    from app import protokolltolkning

    las = protokolltolkning.las_sidtexter

    def cachad(pdf: bytes, layout: bool = True):
        h = hashlib.sha256(pdf).digest()
        if (h, layout) in _SIDTEXTER or (not layout and (h, True) in _SIDTEXTER):
            lop, lay = _SIDTEXTER.get((h, layout)) or _SIDTEXTER[(h, True)]
            return list(lop), list(lay) if layout else [], False
        lop, lay, ocr = las(pdf, layout)
        if not ocr:
            _SIDTEXTER[(h, layout)] = (list(lop), list(lay))
        return lop, lay, ocr

    monkeypatch.setattr(protokolltolkning, "las_sidtexter", cachad)


# SKR:s prognos omräknad med LibreOffice, per fil (sha256) och kommun. Omräkningen tar flera sekunder.
_PROGNOSER: dict[tuple[bytes, str], dict] = {}


@pytest.fixture(autouse=True)
def prognosen_raknas_om_en_gang(monkeypatch):
    """Sparar SKR-prognosen som LibreOffice har räknat om, så att varje fil bara räknas om en gång.

    Fel sparas inte, så testerna av dem går alltid genom den vanliga omräkningen.
    """
    from app import skatteunderlag

    prognos = skatteunderlag.prognos

    def cachad(innehall: bytes, kommun: str = skatteunderlag.KOMMUN) -> dict:
        nyckel = (hashlib.sha256(innehall).digest(), kommun)
        if nyckel not in _PROGNOSER:
            _PROGNOSER[nyckel] = prognos(innehall, kommun)
        return copy.deepcopy(_PROGNOSER[nyckel])

    monkeypatch.setattr(skatteunderlag, "prognos", cachad)


@pytest.fixture(scope="session")
def postgres_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    import pgserver

    server = pgserver.get_server(tempfile.mkdtemp(prefix="kommunkollen-test-"), cleanup_mode="delete")
    return server.get_uri()


@pytest.fixture(scope="session")
def malldatabas(postgres_url: str):
    """En databas där alla migreringar är körda. Varje test får en kopia av den."""
    from app import db

    namn = f"mall_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(postgres_url, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{namn}"')
    bas, _, _ = postgres_url.rpartition("/")
    db.migrate(f"{bas}/{namn}")
    yield namn
    with psycopg.connect(postgres_url, autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{namn}" WITH (FORCE)')


@pytest.fixture
def database_url(postgres_url: str, malldatabas: str):
    namn = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(postgres_url, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{namn}" TEMPLATE "{malldatabas}"')
    bas, _, _ = postgres_url.rpartition("/")
    yield f"{bas}/{namn}"
    with psycopg.connect(postgres_url, autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{namn}" WITH (FORCE)')


class FalskGoogle:
    """Googles token-endpoint. `nasta_id_token` styr vad nästa inloggning returnerar."""

    def __init__(self) -> None:
        self.nasta_id_token: dict = {}
        self.anrop: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.anrop.append(request)
        if request.url.host != "oauth2.googleapis.com":
            raise httpx.ConnectError(f"Oväntat anrop till {request.url}", request=request)
        def b64(d: dict) -> str:
            return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
        token = f"{b64({'alg': 'RS256'})}.{b64(self.nasta_id_token)}.signatur"
        return httpx.Response(200, json={"id_token": token, "access_token": "x"})


@pytest.fixture
def google() -> FalskGoogle:
    return FalskGoogle()


def skapa_app(database_url: str, google: FalskGoogle, kallor=None, inspelningar: Path = INSPELNINGAR, schema=None,
              transport: httpx.BaseTransport | None = None, robusthet=None, **inloggning):
    standard = {
        "google_client_id": GOOGLE_CLIENT_ID,
        "google_client_secret": "hemligt",
        "anvandare": las_anvandare(TILLATNA),
        "testenv": True,
    }
    inst = Inloggning(**(standard | inloggning))
    return create_app(
        database_url=database_url,
        kallor=kallor,
        schema=schema,
        transport=transport or InspeladTransport(inspelningar),
        # Inga riktiga pauser i testerna.
        robusthet=robusthet or Robusthet(sov=lambda s: None),
        inloggning=inst,
        auth_transport=httpx.MockTransport(google),
    )


# Adressen till ett steg i publiceringsflödet, eller till ett utkast som redaktören sparar, och var typens uppgifter läses.
_STEG = re.compile(
    r"/api/(?P<vag>rattelser|partitillhorighet|budgetforslag|planforutsattningar|uppfoljning|sammansattning/uppgifter|"
    r"artikellankar|motstridigheter|processer|revision/analyser)/(?P<batch>batcher/)?(?P<id>\d+)"
    r"(?P<steg>/(?:granskning|publicering|aterkallelse|kassering|avvisning))?")
_LISTOR = {"motstridigheter": [f"/api/motstridigheter/forslag?granskning={g}" for g in
                               ("utkast", "granskad", "publicerad", "avvisad", "aterkallad")],
           "processer": ["/api/processer/redaktion"]}


class Klient(TestClient):
    """En klient som har läst uppgiften precis innan den granskar, publicerar, återkallar eller kasserar den (#330).

    Servern kräver versionsmarkören för den version som utgivaren såg. Testerna av annat än själva versionskontrollen
    bryr sig inte om den, så klienten läser uppgiften och skickar med markören när testet inte anger någon. Ett test
    av versionskontrollen anger `versionsmarkor` (eller `versioner` för en batch) själv, också när den ska saknas."""

    def request(self, method, url, **kw):
        m = _STEG.fullmatch(str(url))
        data = kw.get("json") or {}
        if (m and (m["steg"] and method == "POST" or method == "PATCH" and m["vag"] in ("budgetforslag", "planforutsattningar"))
                and not {"versionsmarkor", "versioner"} & set(data)):
            kw["json"] = data | self._last(m)
        return super().request(method, url, **kw)

    def _last(self, m: re.Match) -> dict:
        uppgifter = []
        for adress in _LISTOR.get(m["vag"], [f"/api/{m['vag']}"]):
            svar = super().request("GET", adress)
            if svar.status_code != 200:
                return {}  # oinloggad eller utan roll: steget nekas av det skälet
            svar = svar.json()
            uppgifter += svar if isinstance(svar, list) else svar.get("forslag") or svar.get("processer") or svar.get("analyser") or []
        if m["batch"]:
            versioner = {str(u["id"]): u["versionsmarkor"] for u in uppgifter if u["batch"] == int(m["id"])}
            return {"versioner": versioner}
        return {"versionsmarkor": next((u["versionsmarkor"] for u in uppgifter if u["id"] == int(m["id"])), "")}


@pytest.fixture
def api(database_url: str, google: FalskGoogle) -> TestClient:
    """Oinloggad klient. Testinloggning finns (TESTENV)."""
    return Klient(skapa_app(database_url, google))


@pytest.fixture
def redaktor(api: TestClient) -> TestClient:
    assert api.post("/api/auth/test/redaktor").status_code == 200
    return api
