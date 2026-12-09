"""Följ nämnder och bevaka ärenden (#307): läsarens val på sidan Mitt konto.

Nytt sedan senast och kalendern visar bara de följda organen, och allt när inget organ är valt. Nya behandlingar
och kallelsepunkter i ett bevakat ärende kommer i gruppen Bevakade ärenden, oavsett organ. Valen sparas under
kontots pseudonyma kod och raderas med kontot."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import arenden, db, inloggningslogg, schemalaggare
from conftest import skapa_app
from test_inloggning import logga_in_med_google
from test_nytt import grupper, kallelse, kor, logga_in, protokoll

HEMLIGHET = "testhemlighet"
EVA = "eva@example.se"


@pytest.fixture(autouse=True)
def fast_hemlighet(monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", HEMLIGHET)


def med_diarienummer(database_url, sid: int, *dnr: str) -> None:
    kor(database_url, "UPDATE behandling SET diarienummer = %s WHERE sammantrade_id = %s", (list(dnr), sid))


def koppla(database_url) -> None:
    with db.connect(database_url) as conn:
        arenden.koppla(conn)
        conn.commit()


def arende_for(database_url, sid: int) -> int:
    return kor(database_url, "SELECT arende_id FROM arende_behandling WHERE sammantrade_id = %s", (sid,))[0]["arende_id"]


def sammantrade(database_url, organ: str, datum: date) -> None:
    kor(database_url, "INSERT INTO sammantrade (organ, nyckel, datum) VALUES (%s, %s, %s)",
        (organ, f"plan-{organ}-{datum}", datum))


# Följ nämnder


def test_nytt_och_kalendern_visar_bara_de_valda_organen_och_allt_utan_val(api, database_url):
    logga_in(api, "lasare", database_url, for_dagar_sedan=5)
    protokoll(database_url, "KS", "2026-11-24", dagar_sedan=2)
    protokoll(database_url, "SOC", "2026-11-25", dagar_sedan=2)
    kallelse(database_url, "SKOL", "2026-12-14", dagar_sedan=1)
    kor(database_url, """INSERT INTO nyhet (guid, titel, publicerad, url, forst_sedd) VALUES
                         ('n', 'Ny cykelbana', now(), 'https://harnosand.se/n', now() - interval '1 day')""")
    idag = date.today()
    for organ in ("KF", "KS", "SAM", "SOC", "SKOL"):
        sammantrade(database_url, organ, idag + timedelta(days=10))
    logga_in(api, "lasare", database_url)

    # Utan val visas allt.
    assert api.get("/api/konto/val").json() == {"organ": [], "bevakningar": [], "avstangda": []}
    g = grupper(api)
    assert {p["organ"]["id"] for p in g["protokoll"]["poster"]} == {"KS", "SOC"}
    assert "kallelser" in g
    kal = api.get("/api/kalender").json()
    assert kal["urval"] is None
    assert {h["organ"]["id"] for h in kal["handelser"]} == {"KF", "KS", "SAM", "SOC", "SKOL"}

    # Med valda organ visas bara de, i appens ordning. Nyheterna från kommunen hör inte till något organ.
    svar = api.put("/api/konto/organ", json={"organ": ["SOC", "KS"]})
    assert svar.json() == {"organ": ["KS", "SOC"]}
    nytt = api.get("/api/nytt").json()
    assert nytt["organ"] == ["KS", "SOC"]
    g = {x["typ"]: x for x in nytt["grupper"]}
    assert {p["organ"]["id"] for p in g["protokoll"]["poster"]} == {"KS", "SOC"}
    assert "kallelser" not in g
    assert g["nyheter"]["antal"] == 1
    kal = api.get("/api/kalender").json()
    assert kal["urval"] == ["KS", "SOC"]
    assert {h["organ"]["id"] for h in kal["handelser"]} == {"KS", "SOC"}

    # Visa allt gäller bara för anropet och ändrar inte valet.
    assert "kallelser" in {x["typ"] for x in api.get("/api/nytt?alla=true").json()["grupper"]}
    assert len({h["organ"]["id"] for h in api.get("/api/kalender?alla=true").json()["handelser"]}) == 5
    assert api.get("/api/konto/val").json()["organ"] == ["KS", "SOC"]

    # Inget val igen: allt visas.
    api.put("/api/konto/organ", json={"organ": []})
    assert "kallelser" in grupper(api)


def test_okant_organ_kan_inte_valjas(api, database_url):
    logga_in(api, "lasare", database_url)
    assert api.put("/api/konto/organ", json={"organ": ["KS", "PARTI"]}).status_code == 422
    assert api.put("/api/konto/organ", json={"organ": "KS"}).status_code == 422
    assert api.get("/api/konto/val").json()["organ"] == []


def test_valen_kraver_inloggning(database_url, google):
    api = TestClient(skapa_app(database_url, google, anonym_lasning=True))
    assert api.get("/api/konto/val").status_code == 401
    assert api.put("/api/konto/organ", json={"organ": ["KS"]}).status_code == 401
    assert api.post("/api/konto/bevakningar", json={"arende_id": 1}).status_code == 401
    # Kalendern är öppen med anonym läsning och visar då allt.
    assert api.get("/api/kalender").json()["urval"] is None


# Bevaka ärenden


def test_en_ny_behandling_i_ett_bevakat_arende_kommer_med_i_bevakade_arenden(api, database_url):
    logga_in(api, "lasare", database_url, for_dagar_sedan=5)
    # Kommunstyrelsens eget diarienummer står utan prefix. Fullmäktige använder kommunstyrelsens serie.
    ks = protokoll(database_url, "KS", "2026-10-06", dagar_sedan=30, paragraf=12)
    med_diarienummer(database_url, ks, "2026-386")
    koppla(database_url)
    arende = arende_for(database_url, ks)

    assert api.get(f"/api/arenden/{arende}").json()["bevakas"] is False
    assert api.post("/api/konto/bevakningar", json={"arende_id": arende}).json() == {"bevakas": True}
    assert api.get(f"/api/arenden/{arende}").json()["bevakas"] is True
    # Läsaren följer bara socialnämnden, men gruppen visas oavsett organ.
    api.put("/api/konto/organ", json={"organ": ["SOC"]})

    # Fullmäktige behandlar ärendet.
    kf = protokoll(database_url, "KF", "2026-11-24", dagar_sedan=2, paragraf=7)
    med_diarienummer(database_url, kf, "2026-386")
    # Samma nummer i samhällsnämndens serie är ett annat ärende, som inte bevakas.
    annat = protokoll(database_url, "SAM", "2026-11-25", dagar_sedan=2, paragraf=8)
    med_diarienummer(database_url, annat, "2026-386")
    # En kallelse med en punkt i ärendet.
    kallelse(database_url, "KF", "2026-12-14", dagar_sedan=1)
    kor(database_url,
        """INSERT INTO kallelsepunkt (kallelse_id, ordning, paragraf, rubrik, diarienummer, sida)
           VALUES ((SELECT max(id) FROM kallelse), 1, 3, 'Motion om cykelvägar', '{2026-386}', 4)""")
    koppla(database_url)
    logga_in(api, "lasare", database_url)

    nytt = api.get("/api/nytt").json()
    assert nytt["grupper"][0]["typ"] == "bevakade"
    poster = nytt["grupper"][0]["poster"]
    assert [p["text"] for p in poster] == ["Kallelse: Motion om cykelvägar", "§ 7 Motion om cykelvägar"]
    assert poster[0]["url"] == "https://harnosand.se/kallelse-KF-2026-12-14.pdf#page=4"
    assert poster[1]["till"] == f"/politik/sammantraden/{kf}/paragraf/7"
    # Fullmäktige följs inte, så beslutet finns inte i gruppen Nya beslut.
    assert "beslut" not in {g["typ"] for g in nytt["grupper"]}

    [b] = api.get("/api/konto/val").json()["bevakningar"]
    assert b["arende"]["id"] == arende_for(database_url, kf)
    assert b["arende"]["rubrik"] == "Motion om cykelvägar"
    assert b["diarienummer"] == ["2026-386"]
    assert b["nycklar"] == [{"serie": "KS", "diarienummer": "2026-386"}]

    assert api.post("/api/konto/bevakningar/borttagning", json={"arende_id": b["arende"]["id"]}).status_code == 200
    assert api.get("/api/konto/val").json()["bevakningar"] == []
    assert "bevakade" not in grupper(api)


def test_ett_arende_utan_diarienummer_kan_inte_bevakas(api, database_url):
    logga_in(api, "lasare", database_url)
    sid = protokoll(database_url, "KS", "2026-10-06", dagar_sedan=30)
    koppla(database_url)
    arende = arende_for(database_url, sid)
    assert api.get(f"/api/arenden/{arende}").json()["kan_bevakas"] is False
    assert api.post("/api/konto/bevakningar", json={"arende_id": arende}).status_code == 422
    assert api.post("/api/konto/bevakningar", json={"arende_id": 999999}).status_code == 404
    assert api.post("/api/konto/bevakningar", json={}).status_code == 422


def test_ett_diarienummer_utan_arende_kan_tas_bort_pa_mitt_konto(api, database_url):
    logga_in(api, "lasare", database_url)
    kod = kor(database_url, "SELECT kod FROM inloggningslogg ORDER BY id DESC LIMIT 1")[0]["kod"]
    kor(database_url, "INSERT INTO bevakning (kod, serie, diarienummer) VALUES (%s, 'KS', 'KS/2020-1')", (kod,))
    [b] = api.get("/api/konto/val").json()["bevakningar"]
    assert b == {"arende": None, "diarienummer": ["KS/2020-1"],
                 "nycklar": [{"serie": "KS", "diarienummer": "KS/2020-1"}]}
    api.post("/api/konto/bevakningar/borttagning", json={"nycklar": b["nycklar"]})
    assert api.get("/api/konto/val").json()["bevakningar"] == []


def test_utan_inloggning_visar_arendet_ingen_bevakning(database_url, google):
    api = TestClient(skapa_app(database_url, google, anonym_lasning=True))
    sid = protokoll(database_url, "KS", "2026-10-06", dagar_sedan=30)
    med_diarienummer(database_url, sid, "KS/2026-386")
    koppla(database_url)
    svar = api.get(f"/api/arenden/{arende_for(database_url, sid)}").json()
    assert svar["bevakas"] is None
    assert svar["kan_bevakas"] is True


# Lagring: under den pseudonyma koden, och raderas med kontot


def valrader(database_url, kod: str) -> list:
    return (kor(database_url, "SELECT kod FROM foljt_organ WHERE kod = %s", (kod,))
            + kor(database_url, "SELECT kod FROM bevakning WHERE kod = %s", (kod,)))


def eva_med_val(database_url, google) -> tuple[TestClient, str]:
    api = TestClient(skapa_app(database_url, google, lasarkonton=True))
    logga_in_med_google(api, google, email=EVA, name="Eva Ek")
    sid = protokoll(database_url, "KS", "2026-10-06", dagar_sedan=30)
    med_diarienummer(database_url, sid, "KS/2026-386")
    koppla(database_url)
    api.put("/api/konto/organ", json={"organ": ["KS"]})
    api.post("/api/konto/bevakningar", json={"arende_id": arende_for(database_url, sid)})
    kod = inloggningslogg.kod(HEMLIGHET, EVA)
    assert len(valrader(database_url, kod)) == 2
    return api, kod


def test_valen_sparas_utan_e_postadress_och_raderas_med_kontot(database_url, google):
    api, kod = eva_med_val(database_url, google)
    for tabell in ("foljt_organ", "bevakning"):
        assert all("@" not in str(v) for r in kor(database_url, f"SELECT * FROM {tabell}") for v in r.values())
    assert api.delete("/api/konto").status_code == 200
    assert valrader(database_url, kod) == []


def test_valen_gallras_med_lasarkontot(database_url, google):
    _, kod = eva_med_val(database_url, google)
    kor(database_url, "UPDATE konto SET senast_inloggad = current_date - interval '13 months' WHERE epost = %s", (EVA,))
    with db.connect(database_url) as conn:
        assert schemalaggare.gallra(conn, HEMLIGHET) == 1
    assert valrader(database_url, kod) == []


def test_val_utan_konto_gallras(database_url, google):
    # Till exempel när utgivaren har ändrat kontots e-postadress: den gamla koden hör inte längre till något konto.
    _, kod = eva_med_val(database_url, google)
    kor(database_url, "INSERT INTO foljt_organ (kod, organ) VALUES ('0123456789ab', 'KF')")
    with db.connect(database_url) as conn:
        schemalaggare.gallra(conn, HEMLIGHET)
    assert kor(database_url, "SELECT kod FROM foljt_organ WHERE kod = '0123456789ab'") == []
    assert len(valrader(database_url, kod)) == 2
    # Med TESTENV finns testanvändarna inte i tabellen, så deras val gallras inte på det sättet.
    kor(database_url, "INSERT INTO foljt_organ (kod, organ) VALUES ('0123456789ab', 'KF')")
    with db.connect(database_url) as conn:
        schemalaggare.gallra(conn, HEMLIGHET, testenv=True)
    assert kor(database_url, "SELECT kod FROM foljt_organ WHERE kod = '0123456789ab'")


def test_redaktionen_ser_inte_valen(database_url, google):
    api, _ = eva_med_val(database_url, google)
    utgivare = TestClient(skapa_app(database_url, google, lasarkonton=True))
    logga_in_med_google(utgivare, google, email="anna@example.se")
    text = utgivare.get("/api/redaktion/konton").text + utgivare.get("/api/inloggningar").text
    assert "KS/2026-386" not in text and "foljt" not in text and "bevak" not in text


def test_arendet_kan_bevakas_fran_paragrafen(api, database_url):
    # Paragrafens sida har knappen Bevaka ärendet i rutan Ärende, med samma uppgifter som ärendets sida.
    logga_in(api, "lasare", database_url)
    sid = protokoll(database_url, "KS", "2026-10-06", dagar_sedan=30, paragraf=12)
    med_diarienummer(database_url, sid, "KS/2026-386")
    koppla(database_url)
    arende = api.get(f"/api/sammantraden/{sid}/behandlingar/12").json()["arende"]
    assert arende["id"] == arende_for(database_url, sid)
    assert (arende["kan_bevakas"], arende["bevakas"]) == (True, False)
    api.post("/api/konto/bevakningar", json={"arende_id": arende["id"]})
    assert api.get(f"/api/sammantraden/{sid}/behandlingar/12").json()["arende"]["bevakas"] is True

    # Utan diarienummer kan ärendet inte bevakas.
    utan = protokoll(database_url, "KS", "2026-10-20", dagar_sedan=30, paragraf=3)
    koppla(database_url)
    assert api.get(f"/api/sammantraden/{utan}/behandlingar/3").json()["arende"]["kan_bevakas"] is False


def test_utan_inloggning_visar_paragrafen_ingen_bevakning(database_url, google):
    api = TestClient(skapa_app(database_url, google, anonym_lasning=True))
    sid = protokoll(database_url, "KS", "2026-10-06", dagar_sedan=30, paragraf=12)
    med_diarienummer(database_url, sid, "KS/2026-386")
    koppla(database_url)
    arende = api.get(f"/api/sammantraden/{sid}/behandlingar/12").json()["arende"]
    assert arende["bevakas"] is None
    assert arende["kan_bevakas"] is True
