"""Notisinställningar (#308): läsaren väljer på sidan Mitt konto vilka grupper i Nytt sedan senast som räknas.

Allt är påslaget som standard. En avstängd grupp räknas inte i notisikonens antal och syns inte i panelen. I vyn
/nytt står den under raden "Dolt enligt dina inställningar". Valen sparas under kontots pseudonyma kod och raderas
med kontot."""

import pytest
from fastapi.testclient import TestClient

from app import db, inloggningslogg, schemalaggare
from conftest import skapa_app
from test_inloggning import logga_in_med_google
from test_nytt import kallelse, kor, logga_in, protokoll

HEMLIGHET = "testhemlighet"
EVA = "eva@example.se"


@pytest.fixture(autouse=True)
def fast_hemlighet(monkeypatch):
    monkeypatch.setenv("SESSION_SECRET", HEMLIGHET)


def nytt_med_kallelser(api, database_url) -> None:
    logga_in(api, "lasare", database_url, for_dagar_sedan=5)
    protokoll(database_url, "KF", "2026-11-24", dagar_sedan=2, votering=True)
    kallelse(database_url, "KF", "2026-12-14", dagar_sedan=1)
    kallelse(database_url, "KS", "2026-12-15", dagar_sedan=1)
    logga_in(api, "lasare", database_url)


def antal(nytt: dict) -> int:
    """Siffran vid notisikonen: summan av gruppernas antal (frontend/src/nytt.ts, antalNytt)."""
    return sum(g["antal"] for g in nytt["grupper"])


def test_allt_ar_paslaget_som_standard(api, database_url):
    nytt_med_kallelser(api, database_url)
    assert api.get("/api/konto/val").json()["avstangda"] == []
    nytt = api.get("/api/nytt", params={"poster": 3}).json()
    assert [g["typ"] for g in nytt["grupper"]] == ["protokoll", "kallelser", "beslut", "voteringar"]
    assert nytt["dolda"] == []
    assert antal(nytt) == 5


def test_en_avstangd_grupp_raknas_inte_och_syns_inte_i_panelen(api, database_url):
    nytt_med_kallelser(api, database_url)
    svar = api.put("/api/konto/notiser", json={"avstangda": ["kallelser"]})
    assert svar.json() == {"avstangda": ["kallelser"]}

    # Panelen (3 poster per grupp): kallelserna räknas inte och står inte bland grupperna.
    panelen = api.get("/api/nytt", params={"poster": 3}).json()
    assert "kallelser" not in [g["typ"] for g in panelen["grupper"]]
    assert antal(panelen) == 3

    # Protokoll och beslut är ett val.
    api.put("/api/konto/notiser", json={"avstangda": ["protokoll", "kallelser"]})
    panelen = api.get("/api/nytt", params={"poster": 3}).json()
    assert [g["typ"] for g in panelen["grupper"]] == ["voteringar"]
    assert antal(panelen) == 1

    # Påslaget igen räknas allt.
    api.put("/api/konto/notiser", json={"avstangda": []})
    assert antal(api.get("/api/nytt", params={"poster": 3}).json()) == 5


def test_vyn_nytt_far_de_dolda_grupperna_for_sig(api, database_url):
    nytt_med_kallelser(api, database_url)
    api.put("/api/konto/notiser", json={"avstangda": ["kallelser"]})
    nytt = api.get("/api/nytt").json()
    assert [g["typ"] for g in nytt["grupper"]] == ["protokoll", "beslut", "voteringar"]
    assert [(g["typ"], g["antal"]) for g in nytt["dolda"]] == [("kallelser", 2)]
    assert {p["organ"]["id"] for p in nytt["dolda"][0]["poster"]} == {"KF", "KS"}


def test_de_dolda_foljer_ocksa_de_foljda_organen(api, database_url):
    nytt_med_kallelser(api, database_url)
    api.put("/api/konto/organ", json={"organ": ["KS"]})
    api.put("/api/konto/notiser", json={"avstangda": ["kallelser"]})
    nytt = api.get("/api/nytt").json()
    assert nytt["grupper"] == []
    assert [(g["typ"], g["antal"]) for g in nytt["dolda"]] == [("kallelser", 1)]
    nytt = api.get("/api/nytt", params={"alla": True}).json()
    assert [(g["typ"], g["antal"]) for g in nytt["dolda"]] == [("kallelser", 2)]


def test_redaktionens_grupper_kan_stangas_av(api, database_url):
    logga_in(api, "redaktor", database_url, for_dagar_sedan=5)
    sid = protokoll(database_url, "KF", "2026-11-24", dagar_sedan=10)
    kor(database_url,
        """INSERT INTO rattelse (sammantrade_id, objekt, paragraf, falt, nytt, motivering, status, redaktor, skapad)
           VALUES (%s, 'behandling', 1, 'rubrik', '"Ny"', 'Fel', 'utkast', 'red@example.se', now())""", (sid,))
    logga_in(api, "redaktor", database_url)
    assert "forslag" in [g["typ"] for g in api.get("/api/nytt").json()["grupper"]]
    api.put("/api/konto/notiser", json={"avstangda": ["forslag", "lagvarningar"]})
    nytt = api.get("/api/nytt").json()
    assert nytt["grupper"] == []
    assert [g["typ"] for g in nytt["dolda"]] == ["forslag"]


def test_okand_grupp_kan_inte_valjas(api, database_url):
    logga_in(api, "lasare", database_url)
    assert api.put("/api/konto/notiser", json={"avstangda": ["beslut"]}).status_code == 422
    assert api.put("/api/konto/notiser", json={"avstangda": "kallelser"}).status_code == 422
    # Valen står i sidans ordning, utan dubbletter.
    svar = api.put("/api/konto/notiser", json={"avstangda": ["nyheter", "kallelser", "nyheter"]})
    assert svar.json() == {"avstangda": ["kallelser", "nyheter"]}


def test_installningarna_kraver_inloggning(api):
    assert api.put("/api/konto/notiser", json={"avstangda": []}).status_code == 401


def eva_med_installningar(database_url, google) -> tuple[TestClient, str]:
    api = TestClient(skapa_app(database_url, google, lasarkonton=True))
    logga_in_med_google(api, google, email=EVA, name="Eva Ek")
    assert api.put("/api/konto/notiser", json={"avstangda": ["kallelser", "nyheter"]}).status_code == 200
    kod = inloggningslogg.kod(HEMLIGHET, EVA)
    assert len(kor(database_url, "SELECT * FROM avstangd_notis WHERE kod = %s", (kod,))) == 2
    return api, kod


def test_installningarna_sparas_utan_e_postadress_och_raderas_med_kontot(database_url, google):
    api, kod = eva_med_installningar(database_url, google)
    assert all("@" not in str(v) for r in kor(database_url, "SELECT * FROM avstangd_notis") for v in r.values())
    assert api.delete("/api/konto").status_code == 200
    assert kor(database_url, "SELECT * FROM avstangd_notis WHERE kod = %s", (kod,)) == []


def test_installningarna_gallras_med_lasarkontot_och_utan_konto(database_url, google):
    _, kod = eva_med_installningar(database_url, google)
    kor(database_url, "INSERT INTO avstangd_notis (kod, grupp) VALUES ('0123456789ab', 'kallelser')")
    with db.connect(database_url) as conn:
        schemalaggare.gallra(conn, HEMLIGHET)
    assert kor(database_url, "SELECT * FROM avstangd_notis WHERE kod = '0123456789ab'") == []
    assert len(kor(database_url, "SELECT * FROM avstangd_notis WHERE kod = %s", (kod,))) == 2
    kor(database_url, "UPDATE konto SET senast_inloggad = current_date - interval '13 months' WHERE epost = %s", (EVA,))
    with db.connect(database_url) as conn:
        schemalaggare.gallra(conn, HEMLIGHET)
    assert kor(database_url, "SELECT * FROM avstangd_notis WHERE kod = %s", (kod,)) == []
