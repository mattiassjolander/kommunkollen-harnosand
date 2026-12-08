"""Kallelser och handlingar som bytt adress hos kommunen ersätts av den nya (#303).

Skolnämndens protokoll 2026-10-01 och kallelsen med föredragningslistan (se test_diarienummer_ur_kallelsen).
Mellan insamlingarna byter kommunen adress på kallelsen, eller tar bort den ur listan.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

import httpx
import pytest
from conftest import skapa_app
from fastapi.testclient import TestClient
from icalendar import Calendar
from test_diarienummer_ur_kallelsen import KALLELSER, PROTOKOLL, SKOL_URL
from test_sammantradesplaner import kor
from test_sok import sok

from app import db, nytt
from app.sources import foredragningslista as fl
from app.sources.base import Dokument, Hamtning
from app.sources.kallelser import Kallelse

TITEL = "Kallelse skolnämnden 2026-10-01, med bilagor"
NY_URL = "https://harnosand.se/download/18.5559ceaa1a0f4ef04c4f0000/1796066818901/Kallelse%20skoln%C3%A4mnden%202026-10-01,%20med%20bilagor.pdf"


class Kalla:
    """Skolnämndens protokoll och kommunens lista med kallelser, som testet ändrar mellan insamlingarna."""

    id = "test-skolnamnden"
    titel = "Skolnämnden (test)"
    url = "https://harnosand.se"
    anrop_per_sekund = None

    def __init__(self, typ: str = "kallelse") -> None:
        self.kallelser: list[tuple[str, str]] = [(TITEL, SKOL_URL)]  # (titel, adress)
        self.typ = typ

    def hamta(self, client: httpx.Client, sedan: datetime | None) -> Hamtning:
        h = Hamtning()
        h.dokument.append(Dokument("https://harnosand.se/download/x/Protokoll Skolnämnden 2026-10-01.pdf",
                                   "Protokoll Skolnämnden 2026-10-01.pdf", "protokoll", "SKOL",
                                   (PROTOKOLL / "skol-2026-10-01.pdf").read_bytes()))
        for titel, url in self.kallelser:
            h.kallelser.append(Kallelse("SKOL", date(2026, 10, 1), None, self.typ, titel, url, 17_400_000,
                                        foredragningslista=fl.las(KALLELSER / "skol-2026-10-01-foredragningslista.pdf",
                                                                  "SKOL")))
        return h


@pytest.fixture(autouse=True)
def lasta_datum(monkeypatch):
    monkeypatch.setenv("KOMMUNKOLLEN_IDAG", "2026-10-05")


@pytest.fixture
def kalla(request) -> Kalla:
    return Kalla(getattr(request, "param", "kallelse"))


@pytest.fixture
def api(database_url, google, kalla) -> TestClient:
    a = TestClient(skapa_app(database_url, google, kallor=[kalla], anonym_lasning=True))
    [forsta] = kor(a)["kallor"]
    assert forsta["antal_ersatta"] == 0
    return a


def rader(database_url: str) -> list[dict]:
    with db.connect(database_url) as conn:
        return conn.execute("SELECT id, url, ersatt_av, (SELECT count(*) FROM kallelsepunkt p WHERE p.kallelse_id = k.id)"
                            " AS punkter FROM kallelse k ORDER BY id").fetchall()


def skol(api: TestClient) -> int:
    [s] = [s for s in api.get("/api/sammantraden?organ=SKOL").json() if s["datum"] == "2026-10-01"]
    return s["id"]


def handelse(api: TestClient) -> dict:
    [h] = [h for h in api.get("/api/kalender", params={"organ": "SKOL"}).json()["handelser"]
           if h["datum"] == "2026-10-01"]
    return h


def ics_beskrivning(api: TestClient) -> str:
    cal = Calendar.from_ical(api.get("/kalender/skolnamnden.ics").content)
    [e] = [e for e in cal.walk("VEVENT") if e.decoded("DTSTART").isoformat().startswith("2026-10-01")]
    return str(e["DESCRIPTION"])


def nya_kallelser(database_url: str) -> list[str]:
    with db.connect(database_url) as conn:
        return [p["url"] for p in nytt._kallelser(conn, datetime(2000, 1, 1, tzinfo=timezone.utc))]


@pytest.mark.parametrize("kalla", ["handlingar"], indirect=True)
def test_den_gamla_adressen_ersatts_nar_listan_bara_har_den_nya(api, kalla, database_url):
    # Som "Handlingar kommunstyrelsen 2026-12-01": sammanträdet visade båda adresserna under Handlingar.
    assert [x["url"] for x in handelse(api)["handlingar"]] == [SKOL_URL]

    kalla.kallelser = [(TITEL, NY_URL)]
    [andra] = kor(api)["kallor"]
    assert (andra["status"], andra["antal_nya"], andra["antal_ersatta"]) == ("lyckad", 1, 1)

    # Den gamla raden och dess punkter ligger kvar som historik, med den nya som ersättare.
    gammal, ny = rader(database_url)
    assert (gammal["url"], gammal["ersatt_av"], ny["url"], ny["ersatt_av"]) == (SKOL_URL, ny["id"], NY_URL, None)
    assert gammal["punkter"] == ny["punkter"] > 0

    # Kalendern och ics-flödet.
    h = handelse(api)
    assert (h["kallelse"], h["handlingar"]) == (None, [{"titel": TITEL, "url": NY_URL, "storlek": 17_400_000}])
    assert NY_URL in ics_beskrivning(api) and SKOL_URL not in ics_beskrivning(api)
    # Paragraferna.
    s = skol(api)
    b = api.get(f"/api/sammantraden/{s}/behandlingar/105").json()
    assert b["diarienummer_kallelse"]["url"] == f"{NY_URL}#page=13"
    assert all(a["lank"]["url"].startswith(NY_URL) for a in api.get(f"/api/sammantraden/{s}").json()["avvikelser"]
               if a["lank"])
    # Nytt och sökningen.
    assert nya_kallelser(database_url) == [NY_URL]
    [k] = sok(api, "förskola", typ="kallelsepunkt")["traffar"]
    assert k["dokument"] == f"{NY_URL}#page=13"

    # Nästa insamling ersätter inget nytt, och körningsloggen har räkningen.
    [tredje] = kor(api)["kallor"]
    assert (tredje["status"], tredje["antal_ersatta"]) == ("inga_nya", 0)
    assert [r["ersatt_av"] for r in rader(database_url)] == [ny["id"], None]
    [logg, *_] = [k for k in api.get("/api/insamlingar").json() if k["kallor"]][1:]
    assert logg["kallor"][0]["antal_ersatta"] == 1


def test_en_kallelse_som_forsvinner_utan_ersattare_ligger_kvar(api, kalla, database_url):
    kalla.kallelser = []
    [andra] = kor(api)["kallor"]
    assert andra["antal_ersatta"] == 0
    assert [r["ersatt_av"] for r in rader(database_url)] == [None]
    assert handelse(api)["kallelse"]["url"] == SKOL_URL
    assert nya_kallelser(database_url) == [SKOL_URL]


def test_ingen_gissning_nar_titeln_skiljer_sig_eller_flera_har_samma_titel(api, kalla, database_url):
    # En annan titel: ingen ersättare.
    kalla.kallelser = [(TITEL + " (rättad)", NY_URL)]
    assert kor(api)["kallor"][0]["antal_ersatta"] == 0
    assert [r["ersatt_av"] for r in rader(database_url)] == [None, None]

    # Två kallelser i listan med samma titel: ingen ersättare.
    kalla.kallelser = [(TITEL, NY_URL), (TITEL, NY_URL + "?2")]
    assert kor(api)["kallor"][0]["antal_ersatta"] == 0
    assert rader(database_url)[0]["ersatt_av"] is None


def test_en_ersatt_kallelse_som_kommer_tillbaka_i_listan_ar_inte_langre_ersatt(api, kalla, database_url):
    kalla.kallelser = [(TITEL, NY_URL)]
    assert kor(api)["kallor"][0]["antal_ersatta"] == 1
    kalla.kallelser = [(TITEL, SKOL_URL), (TITEL, NY_URL)]
    assert kor(api)["kallor"][0]["antal_ersatta"] == 0
    assert [r["ersatt_av"] for r in rader(database_url)] == [None, None]
