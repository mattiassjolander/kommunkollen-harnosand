"""Läsarkonton (#306): med LASARKONTON=true får en ny Google-användare ett läsarkonto. Läsaren tar själv bort sitt
konto på sidan Mitt konto, och ett läsarkonto som inte har loggat in på 12 månader gallras. Sidan Redaktionen visar
bara redaktionens konton och antalet läsarkonton."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import db, inloggningslogg, konton, schemalaggare
from conftest import skapa_app
from test_inloggning import SERIE, logga_in_med_google
from test_konton import JAV, KONTON, rader

HEMLIGHET = "testhemlighet"
EVA = "eva@example.se"


@pytest.fixture(autouse=True)
def fast_hemlighet(monkeypatch):
    # Den pseudonyma koden räknas med SESSION_SECRET. Med en fast hemlighet kan testerna räkna fram den.
    monkeypatch.setenv("SESSION_SECRET", HEMLIGHET)


def app_med_lasarkonton(database_url, google) -> TestClient:
    return TestClient(skapa_app(database_url, google, lasarkonton=True))


def kontorad(database_url, epost: str) -> dict | None:
    with db.connect(database_url) as conn:
        return conn.execute("SELECT * FROM konto WHERE epost = %s", (epost,)).fetchone()


# Inloggningen


def test_en_ny_google_anvandare_far_ett_lasarkonto_med_lasarkonton_true(database_url, google):
    api = app_med_lasarkonton(database_url, google)
    assert api.get("/api/auth/metod").json()["lasarkonton"] is True
    # Den nya läsaren kommer direkt till sidan i djuplänken (#367).
    mal = "/politik/arenden/7"
    assert logga_in_med_google(api, google, mal=mal, email="Eva@Example.se", name="Eva Ek") == mal
    assert api.get("/api/auth/jag").json() == {"epost": EVA, "namn": "Eva Ek", "roller": ["lasare"]}
    assert api.get(SERIE).status_code in (200, 404)  # läsare: släpps in
    assert api.post("/api/insamlingar").status_code == 403

    rad = kontorad(database_url, EVA)
    assert rad["roller"] == ["lasare"]
    assert rad["namn"] == "Eva Ek"
    assert rad["skapad"] == rad["senast_inloggad"] == date.today()
    # Inga jävsuppgifter och ingen historik om läsarkonton.
    assert [rad[f] for f in konton.JAVSFALT] == [None, None, None]
    assert [h["handelse"] for h in rader(database_url, "SELECT handelse FROM kontohistorik")] == ["tillagd", "tillagd"]

    # Nästa inloggning skapar inget nytt konto.
    logga_in_med_google(api, google, email=EVA, name="Eva Ek")
    assert len(rader(database_url, "SELECT 1 FROM konto WHERE epost = 'eva@example.se'")) == 1


def test_med_lasarkonton_false_nekas_en_ny_google_anvandare_som_i_dag(api, google, database_url):
    assert logga_in_med_google(api, google, email=EVA) == "/?fel=ej-behorig"
    assert api.get("/api/auth/jag").status_code == 401
    assert kontorad(database_url, EVA) is None


def test_lasarkonton_ar_avstangt_som_standard(monkeypatch):
    from app.auth import Inloggning

    monkeypatch.delenv("LASARKONTON", raising=False)
    assert Inloggning.fran_miljo().lasarkonton is False
    monkeypatch.setenv("LASARKONTON", "true")
    assert Inloggning.fran_miljo().lasarkonton is True


def test_overifierad_epost_far_inget_lasarkonto(database_url, google):
    api = app_med_lasarkonton(database_url, google)
    assert logga_in_med_google(api, google, email=EVA, email_verified=False) == "/?fel=ej-behorig"
    assert kontorad(database_url, EVA) is None


def test_redaktionens_konton_behaller_roller_och_namn_och_far_senaste_inloggning(database_url, google):
    api = app_med_lasarkonton(database_url, google)
    with db.connect(database_url) as conn:
        conn.execute("UPDATE konto SET namn = 'Anna Andersson' WHERE epost = 'anna@example.se'")
        conn.commit()
    logga_in_med_google(api, google, email="anna@example.se", name="Ett annat namn")
    assert api.get("/api/auth/jag").json()["roller"] == ["lasare", "redaktor", "utgivare"]
    rad = kontorad(database_url, "anna@example.se")
    assert rad["namn"] == "Anna Andersson"
    assert rad["senast_inloggad"] == date.today()


# Mitt konto


def test_ta_bort_mitt_konto_raderar_kontot_och_allt_som_hor_till_det(database_url, google):
    api = app_med_lasarkonton(database_url, google)
    logga_in_med_google(api, google, email=EVA, name="Eva Ek")
    kod = inloggningslogg.kod(HEMLIGHET, EVA)

    mitt = api.get("/api/konto").json()
    assert mitt == {"epost": EVA, "namn": "Eva Ek", "roller": ["lasare"], "skapad": date.today().isoformat(),
                    "senast_inloggad": date.today().isoformat(), "lasarkonto": True}
    # Läsmarkeringen (#239) och Senast aktiv (#270) sparas under den pseudonyma koden.
    assert api.post("/api/nytt/rensning").status_code == 200
    assert rader(database_url, f"SELECT 1 FROM lasmarkering WHERE kod = '{kod}'")
    assert rader(database_url, f"SELECT 1 FROM senast_aktiv WHERE kod = '{kod}'")

    assert api.delete("/api/konto").status_code == 200
    assert kontorad(database_url, EVA) is None
    assert rader(database_url, f"SELECT 1 FROM lasmarkering WHERE kod = '{kod}'") == []
    assert rader(database_url, f"SELECT 1 FROM senast_aktiv WHERE kod = '{kod}'") == []
    # Inloggningsloggen behåller sina rader med den pseudonyma koden och gallras som förut efter 3 månader.
    assert rader(database_url, f"SELECT 1 FROM inloggningslogg WHERE kod = '{kod}'")
    # Läsaren är utloggad.
    assert api.get("/api/auth/jag").status_code == 401
    assert api.get("/api/konto").status_code == 401


def test_redaktionens_konton_tas_inte_bort_pa_mitt_konto(database_url, google):
    api = app_med_lasarkonton(database_url, google)
    logga_in_med_google(api, google, email="anna@example.se")
    assert api.get("/api/konto").json()["lasarkonto"] is False
    svar = api.delete("/api/konto")
    assert svar.status_code == 409
    assert kontorad(database_url, "anna@example.se") is not None
    assert api.get("/api/auth/jag").status_code == 200


def test_mitt_konto_kraver_inloggning(api):
    assert api.get("/api/konto").status_code == 401
    assert api.delete("/api/konto").status_code == 401


def test_testlasaren_kan_ta_bort_det_som_sparas_om_den(api, database_url):
    # Testanvändarna (TESTENV) finns inte i tabellen. Sidan Mitt konto fungerar ändå, för e2e.
    api.post("/api/auth/test/lasare")
    assert api.get("/api/konto").json()["lasarkonto"] is True
    api.post("/api/nytt/rensning")
    assert api.delete("/api/konto").status_code == 200
    assert rader(database_url, "SELECT 1 FROM lasmarkering") == []
    assert api.get("/api/auth/jag").status_code == 401

    api.post("/api/auth/test/redaktor")
    assert api.get("/api/konto").json()["lasarkonto"] is False
    assert api.delete("/api/konto").status_code == 409


# Gallringen


def test_lasarkonton_gallras_efter_12_manader_utan_inloggning(database_url, google):
    TestClient(skapa_app(database_url, google))  # migreringarna och inläsningen
    with db.connect(database_url) as conn:
        conn.execute(
            """INSERT INTO konto (epost, roller, skapad, senast_inloggad) VALUES
               ('gammal@example.se', '{lasare}', current_date - interval '2 years', current_date - interval '13 months'),
               ('ny@example.se', '{lasare}', current_date - interval '2 years', current_date - interval '11 months'),
               ('aldrig@example.se', '{lasare}', current_date - interval '13 months', NULL),
               ('nyss@example.se', '{lasare}', current_date - interval '1 month', NULL),
               ('red@example.se', '{lasare,redaktor}', current_date - interval '2 years',
                current_date - interval '13 months')"""
        )
        conn.commit()
        assert schemalaggare.gallra(conn) == 2
    kvar = {r["epost"] for r in rader(database_url, "SELECT epost FROM konto")}
    assert {"ny@example.se", "nyss@example.se", "red@example.se"} <= kvar
    assert not {"gammal@example.se", "aldrig@example.se"} & kvar


# Sidan Redaktionen


def test_redaktionen_visar_bara_antalet_lasarkonton(database_url, google):
    api = app_med_lasarkonton(database_url, google)
    logga_in_med_google(api, google, email=EVA, name="Eva Ek")
    eva = kontorad(database_url, EVA)

    utgivare = TestClient(skapa_app(database_url, google, lasarkonton=True))
    utgivare.post("/api/auth/test/utgivare")
    lista = utgivare.get(KONTON).json()
    # Bo (läsare från tillåtelselistan) och Eva räknas, men syns inte.
    assert lista["antal_lasarkonton"] == 2
    assert lista["lasarkonton_dolda"] is True
    assert [k["epost"] for k in lista["konton"]] == ["anna@example.se"]
    assert "eva" not in repr(lista).lower() and "bo@" not in repr(lista).lower()
    # Läsarkontona går inte att ändra eller ta bort på sidan Redaktionen.
    assert utgivare.put(f"{KONTON}/{eva['id']}", json={"epost": EVA, "namn": "Eva", "roller": ["lasare"]}).status_code == 404
    assert utgivare.delete(f"{KONTON}/{eva['id']}").status_code == 404

    # Utgivaren ger läsaren rollen redaktör genom att lägga till ett konto med adressen. Det blir samma konto.
    svar = utgivare.post(KONTON, json={"epost": EVA, "namn": "Eva Ek", "roller": ["redaktor"], **JAV})
    assert svar.status_code == 200, svar.text
    assert svar.json()["id"] == eva["id"]
    lista = utgivare.get(KONTON).json()
    assert lista["antal_lasarkonton"] == 1
    assert EVA in [k["epost"] for k in lista["konton"]]
    assert api.get("/api/auth/jag").json()["roller"] == ["lasare", "redaktor"]
    # Ett konto som redan är redaktionens läggs inte till två gånger.
    svar = utgivare.post(KONTON, json={"epost": EVA, "namn": "Eva Ek", "roller": ["redaktor"], **JAV})
    assert svar.status_code == 422


def test_med_lasarkonton_false_syns_lasarna_pa_redaktionen_som_forut(api, database_url, google):
    api.post("/api/auth/test/utgivare")
    lista = api.get(KONTON).json()
    assert lista["lasarkonton_dolda"] is False
    assert lista["antal_lasarkonton"] == 1
    assert sorted(k["epost"] for k in lista["konton"]) == ["anna@example.se", "bo@example.se"]
