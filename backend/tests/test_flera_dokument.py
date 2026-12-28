"""Ett sammanträde med flera dokument (#229): protokollet, paragrafprotokoll och delar av protokollet.

Fixturerna är kommunens egna PDF:er (tests/fixtures/protokoll):
- sam-2026-11-26-urval.pdf: försättsbladet, ärendelistan och §§ 154 och 156 ur samhällsnämndens protokoll
  2026-11-26. Protokollet har §§ 147–166 men inte § 155.
- sam-2026-11-26-par-155.pdf: paragrafprotokollet för § 155 (direktjustering), med närvaron.
- sam-2022-06-16-urval.pdf: försättsbladet, ärendelistan och början av § 122 ur protokollet 2022-06-16.
- sam-2022-06-16-par-122.pdf: paragrafprotokollet för § 122, som också finns i protokollet.
- sam-2022-06-16-forsta-sidan.pdf: kommunens fil "…justerat.pdf", sida 1 av protokollets 58.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from conftest import Klient, skapa_app
from fastapi.testclient import TestClient
from test_sammantradesplaner import kor

from app import db
from app.protokoll import tolka_om
from app.sources.base import Dokument, Hamtning

FIXTURER = Path(__file__).parent / "fixtures" / "protokoll"
BAS = "https://harnosand.se/download/x/"

PROTOKOLL_2026 = ("Protokoll samhällsnämnden 2026-11-26.pdf", "protokoll", "sam-2026-11-26-urval.pdf")
PP_155 = ("Protokoll samhällsnämnden 2026-11-26 § 155 direktjustering.pdf", "paragrafprotokoll",
          "sam-2026-11-26-par-155.pdf")
PROTOKOLL_2022 = ("Protokoll samhällsnämnden 2022-06-16.pdf", "protokoll", "sam-2022-06-16-urval.pdf")
PP_122 = ("Protokoll samhällsnämnden 2022-06-16 § 122.pdf", "paragrafprotokoll", "sam-2022-06-16-par-122.pdf")
JUSTERAT = ("Protokoll samhällsnämnden 2022-06-16 justerat.pdf", "protokoll", "sam-2022-06-16-forsta-sidan.pdf")


class Kalla:
    """Samhällsnämndens protokoll. `dokument` är det som publiceras vid nästa hämtning."""

    id = "test-sam"
    titel = "Samhällsnämnden (test)"
    url = "https://harnosand.se"
    anrop_per_sekund = None

    def __init__(self) -> None:
        self.dokument: list[tuple[str, str, str]] = []

    def hamta(self, client: httpx.Client, sedan: datetime | None) -> Hamtning:
        h = Hamtning()
        for filnamn, typ, fixtur in self.dokument:
            h.dokument.append(Dokument(BAS + filnamn, filnamn, typ, "SAM", (FIXTURER / fixtur).read_bytes()))
        return h


@pytest.fixture
def kalla() -> Kalla:
    return Kalla()


@pytest.fixture
def api(database_url, google, kalla) -> TestClient:
    return Klient(skapa_app(database_url, google, kallor=[kalla], anonym_lasning=True))


def publicera(api: TestClient, kalla: Kalla, *dokument) -> None:
    kalla.dokument = list(dokument)
    kor(api)


def sammantraden(api: TestClient) -> list[dict]:
    return api.get("/api/sammantraden?organ=SAM").json()


def sammantrade(api: TestClient, datum: str) -> dict:
    [s] = [s for s in sammantraden(api) if s["datum"] == datum]
    return api.get(f"/api/sammantraden/{s['id']}").json()


def planera(database_url: str, datum: str, starttid: str | None = None) -> int:
    """Ett planerat sammanträde, som ur sammanträdesplanen."""
    nyckel = f"{datum} {starttid}" if starttid else datum
    with db.connect(database_url) as conn:
        return conn.execute(
            """
            INSERT INTO sammantrade (organ, nyckel, plan_nyckel, plan_datum, plan_starttid, plan_status, plan_version,
                                     plan_kalla)
            VALUES ('SAM', %s, %s, %s, %s, 'planerat', 1, 'webbsidan') RETURNING id
            """,
            (nyckel, nyckel, datum, starttid),
        ).fetchone()["id"]


def test_paragraf_som_bara_finns_i_paragrafprotokollet(api, kalla):
    publicera(api, kalla, PROTOKOLL_2026)
    publicera(api, kalla, PROTOKOLL_2026, PP_155)
    [s] = sammantraden(api)
    s = api.get(f"/api/sammantraden/{s['id']}").json()
    assert s["protokoll"]["filnamn"] == PROTOKOLL_2026[0]
    assert [(d["text"], d["filnamn"], d["huvudkalla"]) for d in s["dokument"]] == [
        ("Protokoll", PROTOKOLL_2026[0], True), ("Paragrafprotokoll § 155", PP_155[0], False)]
    # § 155 tolkas in ur paragrafprotokollet, mellan protokollets §§ 154 och 156.
    assert [b["paragraf"] for b in s["behandlingar"]] == [154, 155, 156]
    [b155] = [b for b in s["behandlingar"] if b["paragraf"] == 155]
    assert b155["rubrik"] == "Tilldelningsbeslut Upphandling Livsmedel – Mejeriprodukter"
    assert b155["dokument"] == {"dokument_id": s["dokument"][1]["dokument_id"], "text": "Paragrafprotokoll § 155"}
    assert s["avvikelser"] == []
    assert s["antal_behandlingar"] == 3

    # Behandlingssidan visar paragrafprotokollet som källa, och närvaron i det.
    b = api.get(f"/api/sammantraden/{s['id']}/behandlingar/155").json()
    assert b["kalla"]["filnamn"] == PP_155[0]
    assert b["kalla"]["text"] == "Paragrafprotokoll § 155"
    assert b["beslut"].startswith("Samhällsnämnden beslutar")
    assert len(b["beslutande"]) == 11
    assert [(p["namn"], p["parti"], p["roll"]) for p in b["beslutande"][:2]] == [
        ("Helena Elfvendal", "MP", "Ordförande"), ("Hans Rosengren", "S", "1:e vice ordförande")]
    assert (b["foregaende"], b["nasta"]) == (154, 156)
    # En behandling ur protokollet har protokollet som källa.
    assert api.get(f"/api/sammantraden/{s['id']}/behandlingar/154").json()["kalla"] is None


def test_paragrafprotokollet_fore_protokollet_hangs_pa_det_planerade_sammantradet(api, kalla, database_url):
    planerat = planera(database_url, "2026-11-26")
    publicera(api, kalla, PP_155)
    [s] = sammantraden(api)
    assert s["id"] == planerat
    assert s["protokoll"]["typ"] == "paragrafprotokoll"

    # Protokollet hamnar sedan på samma ställe.
    publicera(api, kalla, PROTOKOLL_2026, PP_155)
    [s] = sammantraden(api)
    assert s["id"] == planerat
    s = api.get(f"/api/sammantraden/{planerat}").json()
    assert s["protokoll"]["filnamn"] == PROTOKOLL_2026[0]
    assert [d["text"] for d in s["dokument"]] == ["Protokoll", "Paragrafprotokoll § 155"]
    assert [b["paragraf"] for b in s["behandlingar"]] == [154, 155, 156]


def test_protokollet_galler_vid_samma_paragraf(api, kalla):
    publicera(api, kalla, PROTOKOLL_2022, PP_122)
    [s] = sammantraden(api)
    s = api.get(f"/api/sammantraden/{s['id']}").json()
    assert [d["text"] for d in s["dokument"]] == ["Protokoll", "Paragrafprotokoll § 122"]
    # § 122 finns i båda: protokollet gäller, och paragrafprotokollet blir bara en länk.
    assert [b["paragraf"] for b in s["behandlingar"]] == [122]
    assert "dokument" not in s["behandlingar"][0]
    assert api.get(f"/api/sammantraden/{s['id']}/behandlingar/122").json()["kalla"] is None


@pytest.mark.parametrize("ordning", ["protokollet_forst", "delen_forst"])
def test_del_av_protokollet_hangs_pa_utan_egna_avvikelser(api, kalla, ordning):
    if ordning == "delen_forst":
        publicera(api, kalla, JUSTERAT)
        [s] = sammantraden(api)
        assert s["tolkning"] == "ej_tolkad"
    publicera(api, kalla, PROTOKOLL_2022, JUSTERAT)
    [s] = sammantraden(api)
    s = api.get(f"/api/sammantraden/{s['id']}").json()
    assert s["protokoll"]["filnamn"] == PROTOKOLL_2022[0]
    assert [(d["text"], d["filnamn"]) for d in s["dokument"]] == [
        ("Protokoll", PROTOKOLL_2022[0]), ("Protokoll, sida 1 av 58", JUSTERAT[0])]
    # Delen tolkas inte och ger inga avvikelser: bara urvalets egna (paragrafer som saknas i urvalet).
    assert [a["text"] for a in s["avvikelser"]] == [
        "Paragraferna stämmer inte med protokollets paragrafintervall (saknas: 110, 111, 112, 113, 114, 115, 116, "
        "117, 118, 119, 120, 121, 123, 124, 125, 126, 127, 128, 129, 130, 131, 132)"]
    assert [b["paragraf"] for b in s["behandlingar"]] == [122]


def test_flera_sammantraden_samma_dag_ger_ett_eget_sammantrade_med_avvikelse(api, kalla, database_url):
    # Två planerade sammanträden samma dag: delen kan höra till vilket som helst av dem.
    planerade = {planera(database_url, "2022-06-16", "09:00"), planera(database_url, "2022-06-16", "13:00")}
    publicera(api, kalla, JUSTERAT)
    [delen] = sammantraden(api)
    assert delen["id"] not in planerade
    assert delen["protokoll"]["filnamn"] == JUSTERAT[0]
    texter = [a["text"] for a in delen["avvikelser"]]
    assert "Organet har 2 sammanträden 2022-06-16, så dokumentet har inte kopplats till något av dem" in texter
    assert "PDF:en har 1 av protokollets 58 sidor" in texter


def skilj_ut(database_url: str, filnamn: str, datum: str) -> int:
    """Gör dokumentet till ett eget sammanträde utan tolkning, som före #229."""
    with db.connect(database_url) as conn:
        d = conn.execute("SELECT id FROM dokument WHERE filnamn = %s", (filnamn,)).fetchone()["id"]
        conn.execute("DELETE FROM behandling WHERE dokument_id = %s", (d,))
        conn.execute("DELETE FROM dokumentnarvaro WHERE dokument_id = %s", (d,))
        sid = conn.execute(
            """
            INSERT INTO sammantrade (organ, nyckel, datum, dokument_id, tolkning, avvikelser, tolkad)
            VALUES ('SAM', %s, %s, %s, 'ej_tolkad', '["Inga behandlingar hittades"]', now()) RETURNING id
            """,
            (f"fil:{filnamn}", datum, d),
        ).fetchone()["id"]
        conn.execute("UPDATE sammantradesdokument SET sammantrade_id = %s WHERE dokument_id = %s", (sid, d))
        return sid


def test_omtolkning_slar_ihop_dubbletter_och_omdirigerar_gamla_adresser(api, kalla, database_url):
    publicera(api, kalla, PROTOKOLL_2026, PP_155, PROTOKOLL_2022, JUSTERAT)
    gammal_155 = skilj_ut(database_url, PP_155[0], "2026-11-26")
    gammal_justerat = skilj_ut(database_url, JUSTERAT[0], "2022-06-16")
    assert len(sammantraden(api)) == 4

    with db.connect(database_url) as conn:
        antal = tolka_om(conn, datetime.now(timezone.utc))
    assert antal["sammanslagna"] == 2
    rader = sammantraden(api)
    assert len(rader) == 2
    s2026 = sammantrade(api, "2026-11-26")
    s2022 = sammantrade(api, "2022-06-16")
    assert [d["text"] for d in s2026["dokument"]] == ["Protokoll", "Paragrafprotokoll § 155"]
    assert [d["text"] for d in s2022["dokument"]] == ["Protokoll", "Protokoll, sida 1 av 58"]
    assert [b["paragraf"] for b in s2026["behandlingar"]] == [154, 155, 156]

    # De gamla adresserna leder till det sammanslagna sammanträdet, också paragrafsidorna och kalendern.
    svar = api.get(f"/api/sammantraden/{gammal_155}", follow_redirects=False)
    assert (svar.status_code, svar.headers["location"]) == (308, f"/api/sammantraden/{s2026['id']}")
    svar = api.get(f"/api/sammantraden/{gammal_155}/behandlingar/155", follow_redirects=False)
    assert (svar.status_code, svar.headers["location"]) == (
        308, f"/api/sammantraden/{s2026['id']}/behandlingar/155")
    assert api.get(f"/api/sammantraden/{gammal_155}").json()["id"] == s2026["id"]
    assert api.get(f"/api/sammantraden/{gammal_justerat}").json()["id"] == s2022["id"]
    b = api.get(f"/api/sammantraden/{gammal_155}/behandlingar/155")
    assert b.status_code == 200
    assert b.json()["sammantrade"]["id"] == s2026["id"]
    svar = api.get(f"/kalender/sammantraden/{gammal_155}.ics", follow_redirects=False)
    assert (svar.status_code, svar.headers["location"]) == (308, f"/kalender/sammantraden/{s2026['id']}.ics")
    assert api.get("/api/sammantraden/999999").status_code == 404

    # En omtolkning till ändrar ingenting.
    with db.connect(database_url) as conn:
        assert tolka_om(conn, datetime.now(timezone.utc))["sammanslagna"] == 0
    igen = sammantrade(api, "2026-11-26")
    assert (igen["id"], igen["behandlingar"], [d["text"] for d in igen["dokument"]]) == (
        s2026["id"], s2026["behandlingar"], ["Protokoll", "Paragrafprotokoll § 155"])
