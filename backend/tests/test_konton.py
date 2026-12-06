"""Konton och redaktionen (#270): inläsningen från AUTH_ANVANDARE, roller ur tabellen, skydden mot utelåsning,
historiken, jävsdeklarationen och Senast aktiv. E-postadresser får aldrig hamna i historiken eller på Om-sidan."""

from fastapi.testclient import TestClient

from app import db, inloggningslogg, konton
from conftest import skapa_app
from test_inloggning import SERIE, logga_in_med_google

KONTON = "/api/redaktion/konton"
JAV = {"partimedlemskap": "Inget parti", "politiska_uppdrag": "Inga", "anstallning_i_kommunen": "Inga"}


def utan_epost(data) -> None:
    text = repr(data).lower()
    assert "@" not in text
    assert "example.se" not in text


def rader(database_url: str, sql: str) -> list[dict]:
    with db.connect(database_url) as conn:
        return conn.execute(sql).fetchall()


def konto(api: TestClient, namn: str) -> dict:
    return next(k for k in api.get(KONTON).json()["konton"] if k["namn"] == namn)


def ny(api: TestClient, epost: str, namn: str, roller: list[str], **extra) -> dict:
    data = {"epost": epost, "namn": namn, "roller": roller, **(JAV if set(roller) - {"lasare"} else {}), **extra}
    svar = api.post(KONTON, json=data)
    assert svar.status_code == 200, svar.text
    return svar.json()


def som_utgivare(database_url: str, google) -> TestClient:
    """Testutgivaren finns inte i tabellen, så den kan ändra alla konton."""
    api = TestClient(skapa_app(database_url, google))
    assert api.post("/api/auth/test/utgivare").status_code == 200
    return api


# Inläsningen och rollerna


def test_auth_anvandare_lases_in_en_gang_nar_tabellen_ar_tom(api, database_url, google):
    konton_ = rader(database_url, "SELECT epost, namn, roller FROM konto ORDER BY epost")
    assert [(k["epost"], k["roller"]) for k in konton_] == [
        ("anna@example.se", ["lasare", "redaktor", "utgivare"]),
        ("bo@example.se", ["lasare"]),
    ]
    # Namnet och jävsuppgifterna fylls i av utgivaren. Till dess är de tomma.
    assert {k["namn"] for k in konton_} == {None}
    historik = rader(database_url, "SELECT * FROM kontohistorik")
    assert [h["handelse"] for h in historik] == ["tillagd", "tillagd"]
    assert {h["utford_av"] for h in historik} == {konton.INLASNINGEN}
    utan_epost(historik)

    # En ny start med en annan lista läser inte in något: tabellen är källan.
    skapa_app(database_url, google, anvandare={"cecilia@example.se": frozenset({"lasare", "utgivare"})})
    assert len(rader(database_url, "SELECT * FROM konto")) == 2


def test_google_inloggningen_tar_rollerna_ur_tabellen(api, google, database_url):
    with db.connect(database_url) as conn:
        conn.execute("UPDATE konto SET roller = '{lasare,redaktor}' WHERE epost = 'bo@example.se'")
        conn.commit()
    assert logga_in_med_google(api, google, email="bo@example.se") == "/"
    assert api.get("/api/auth/jag").json()["roller"] == ["lasare", "redaktor"]


def test_andrade_roller_galler_direkt_och_en_borttagen_person_forlorar_atkomsten(api, google, database_url):
    logga_in_med_google(api, google, email="bo@example.se")
    assert api.post("/api/insamlingar").status_code == 403

    utgivare = som_utgivare(database_url, google)
    bo = next(k for k in utgivare.get(KONTON).json()["konton"] if k["epost"] == "bo@example.se")
    svar = utgivare.put(f"{KONTON}/{bo['id']}", json={**bo, "namn": "Bo Berg", "roller": ["redaktor"], **JAV})
    assert svar.status_code == 200, svar.text
    assert api.get("/api/auth/jag").json()["roller"] == ["lasare", "redaktor"]

    assert utgivare.delete(f"{KONTON}/{bo['id']}").status_code == 200
    assert api.get(SERIE).status_code == 401
    # Och han kommer inte in igen.
    assert logga_in_med_google(api, google, email="bo@example.se") == "/?fel=ej-behorig"


def test_bara_utgivare_hanterar_konton(api):
    assert api.get(KONTON).status_code == 401
    for roll in ("lasare", "redaktor"):
        api.post(f"/api/auth/test/{roll}")
        assert api.get(KONTON).status_code == 403
        assert api.post(KONTON, json={}).status_code == 403
        assert api.delete(f"{KONTON}/1").status_code == 403


# Validering


def test_falten_ar_obligatoriska_for_redaktion_men_inte_for_lasare(database_url, google):
    api = som_utgivare(database_url, google)
    grund = {"epost": "c@example.se", "namn": "Cecilia", "roller": ["redaktor"], **JAV}
    for fel, meddelande in [
        ({"epost": "inte-en-adress"}, "e-postadress"),
        ({"namn": "  "}, "namnet"),
        ({"roller": []}, "roll"),
        ({"roller": ["chef"]}, "roll"),
        ({"partimedlemskap": "Påhittade partiet"}, "ur listan"),
        ({"politiska_uppdrag": ""}, "politiska uppdrag"),
        ({"anstallning_i_kommunen": None}, "anställning"),
    ]:
        svar = api.post(KONTON, json={**grund, **fel})
        assert svar.status_code == 422, fel
        assert meddelande in svar.json()["detail"]
        utan_epost(svar.json())

    # "Inga" och "Inget parti" är giltiga svar. En läsare behöver inga jävsuppgifter, och de sparas inte.
    assert ny(api, "c@example.se", "Cecilia", ["redaktor"])["partimedlemskap"] == "Inget parti"
    lasare = ny(api, "d@example.se", "Dag", ["lasare"], politiska_uppdrag="Ledamot")
    assert lasare["politiska_uppdrag"] is None
    assert lasare["roller"] == ["lasare"]

    # Samma e-postadress två gånger, oavsett skiftläge.
    svar = api.post(KONTON, json={**grund, "epost": "C@Example.se"})
    assert svar.status_code == 422
    utan_epost(svar.json())


# Skydden mot utelåsning


def test_ingen_andrar_sina_egna_roller_eller_tar_bort_sig_sjalv(api, google, database_url):
    logga_in_med_google(api, google, email="anna@example.se")
    anna = next(k for k in api.get(KONTON).json()["konton"] if k["epost"] == "anna@example.se")
    egen = {**anna, "namn": "Anna Andersson", **JAV}

    svar = api.put(f"{KONTON}/{anna['id']}", json={**egen, "roller": ["redaktor"]})
    assert svar.status_code == 409
    assert "egna roller" in svar.json()["detail"]
    assert api.put(f"{KONTON}/{anna['id']}", json={**egen, "epost": "ny@example.se"}).status_code == 409
    assert api.delete(f"{KONTON}/{anna['id']}").status_code == 409

    # Namnet och jävsuppgifterna får hon ändra.
    assert api.put(f"{KONTON}/{anna['id']}", json=egen).status_code == 200
    assert api.get("/api/auth/jag").json()["roller"] == ["lasare", "redaktor", "utgivare"]


def test_den_sista_utgivaren_kan_inte_tas_bort(database_url, google):
    api = som_utgivare(database_url, google)
    anna = next(k for k in api.get(KONTON).json()["konton"] if k["epost"] == "anna@example.se")
    data = {**anna, "namn": "Anna Andersson", **JAV}

    svar = api.delete(f"{KONTON}/{anna['id']}")
    assert svar.status_code == 409
    assert svar.json()["detail"] == "Den sista utgivaren kan inte tas bort"
    assert api.put(f"{KONTON}/{anna['id']}", json={**data, "roller": ["redaktor"]}).status_code == 409

    ny(api, "e@example.se", "Erik", ["utgivare"])
    assert api.put(f"{KONTON}/{anna['id']}", json={**data, "roller": ["redaktor"]}).status_code == 200
    erik = konto(api, "Erik")
    assert api.delete(f"{KONTON}/{erik['id']}").status_code == 409
    assert api.delete(f"{KONTON}/{konto(api, 'Anna Andersson')['id']}").status_code == 200


# Historiken


def test_varje_andring_sparas_i_historiken_med_namn_och_utan_epost(api, google, database_url):
    logga_in_med_google(api, google, email="anna@example.se")
    anna = next(k for k in api.get(KONTON).json()["konton"] if k["epost"] == "anna@example.se")
    api.put(f"{KONTON}/{anna['id']}", json={**anna, "namn": "Anna Andersson", **JAV})
    cecilia = ny(api, "c@example.se", "Cecilia Ceder", ["redaktor"])
    api.put(f"{KONTON}/{cecilia['id']}", json={
        **cecilia, "epost": "cecilia@example.se", "roller": ["redaktor", "utgivare"],
        "politiska_uppdrag": "Ersättare i kommunfullmäktige",
    })
    api.delete(f"{KONTON}/{cecilia['id']}")

    historik = api.get(KONTON).json()["historik"]
    utan_epost(historik)
    borttagen, andrad, tillagd, egen = historik[:4]
    assert (borttagen["handelse"], borttagen["namn"], borttagen["utford_av"]) == (
        "borttagen", "Cecilia Ceder", "Anna Andersson")
    assert andrad["andringar"] == [
        "Roller: läsare, redaktör → läsare, redaktör, utgivare",
        "E-postadressen ändrad",
        "Politiska uppdrag: Inga → Ersättare i kommunfullmäktige",
    ]
    assert tillagd["handelse"] == "tillagd"
    assert "Roller: läsare, redaktör" in tillagd["andringar"]
    # Anna fyllde i sitt eget namn. Ändringen sparas med namnet hon hade från Google.
    assert egen["utford_av"] == "Anna Andersson"
    assert "Namn: inte ifyllt → Anna Andersson" in egen["andringar"]


# Ansvarig utgivare och Om-sidan


def test_ansvarig_utgivare_sitter_pa_exakt_en_person(database_url, google):
    api = som_utgivare(database_url, google)
    forsta = ny(api, "f@example.se", "Frida", ["utgivare"], ansvarig_utgivare=True)
    assert forsta["ansvarig_utgivare"] is True
    andra = ny(api, "g@example.se", "Gustav", ["redaktor"])
    api.put(f"{KONTON}/{andra['id']}", json={**andra, "ansvarig_utgivare": True})

    assert [k["namn"] for k in api.get(KONTON).json()["konton"] if k["ansvarig_utgivare"]] == ["Gustav"]
    assert any(h["namn"] == "Frida" and h["andringar"] == ["Ansvarig utgivare: ja → nej"]
               for h in api.get(KONTON).json()["historik"])
    # En ren läsare kan inte vara ansvarig utgivare, eftersom den inte står på Om-sidan.
    svar = api.post(KONTON, json={"epost": "h@example.se", "namn": "Hans", "roller": ["lasare"],
                                  "ansvarig_utgivare": True})
    assert svar.status_code == 422


def test_javsdeklarationen_ar_oppen_och_har_bara_redaktionen_utan_epost(database_url, google):
    api = som_utgivare(database_url, google)
    ny(api, "f@example.se", "Frida", ["redaktor"], partimedlemskap="Centerpartiet",
       politiska_uppdrag="Ledamot i kommunfullmäktige")
    ny(api, "g@example.se", "Gustav", ["utgivare"], ansvarig_utgivare=True)
    ny(api, "h@example.se", "Hans", ["lasare"])

    oppen = TestClient(skapa_app(database_url, google, anonym_lasning=True))
    jav = oppen.get("/api/redaktionen").json()
    utan_epost(jav)
    # Ansvarig utgivare först, sedan utgivare och redaktörer. Anna är inläst och har inte fyllt i något än.
    assert [(m["namn"], m["ansvarig_utgivare"]) for m in jav] == [("Gustav", True), (None, False), ("Frida", False)]
    assert jav[1]["partimedlemskap"] is None
    assert jav[2]["roller"] == ["lasare", "redaktor"]
    assert jav[2]["partimedlemskap"] == "Centerpartiet"

    stangd = TestClient(skapa_app(database_url, google, anonym_lasning=False))
    assert stangd.get("/api/redaktionen").status_code == 401


# Senast aktiv


def test_senast_aktiv_sparas_nar_ett_inloggat_konto_anropar_api_t(api, google, database_url):
    api.get("/api/halsa")
    assert rader(database_url, "SELECT * FROM senast_aktiv") == []  # oinloggad: inget sparas

    logga_in_med_google(api, google, email="anna@example.se")
    api.get("/api/auth/jag")
    [rad] = rader(database_url, "SELECT * FROM senast_aktiv")
    assert set(rad) == {"kod", "tid"}  # bara tidpunkten, aldrig vilket anrop
    utan_epost(rad)

    # Redaktionen och Inloggningar visar senaste inloggning och senast aktiv.
    anna = next(k for k in api.get(KONTON).json()["konton"] if k["epost"] == "anna@example.se")
    assert anna["senast_aktiv"] is not None
    assert anna["senaste_inloggning"] is not None
    assert anna["kod"] == rad["kod"]
    [loggkonto] = api.get("/api/inloggningar").json()["konton"]
    assert loggkonto["senast_aktiv"] is not None


def test_senast_aktiv_skrivs_hogst_en_gang_per_5_minuter(database_url):
    with db.connect(database_url) as conn:
        assert konton.markera_aktiv(conn, "abc123") is True
        assert konton.markera_aktiv(conn, "abc123") is False
        conn.execute("UPDATE senast_aktiv SET tid = now() - interval '4 minutes'")
        assert konton.markera_aktiv(conn, "abc123") is False
        conn.execute("UPDATE senast_aktiv SET tid = now() - interval '6 minutes'")
        assert konton.markera_aktiv(conn, "abc123") is True
        conn.commit()

    # Inom processen görs inget anrop till databasen förrän 5 minuter har gått.
    nu = [1000.0]
    k = konton.Konton(database_url, "hemlighet", klocka=lambda: nu[0])
    k.aktiv("anna@example.se")
    kod = inloggningslogg.kod("hemlighet", "anna@example.se")
    with db.connect(database_url) as conn:
        conn.execute("DELETE FROM senast_aktiv WHERE kod = %s", (kod,))
        conn.commit()
    nu[0] += 299
    k.aktiv("anna@example.se")
    assert rader(database_url, f"SELECT * FROM senast_aktiv WHERE kod = '{kod}'") == []
    nu[0] += 2
    k.aktiv("anna@example.se")
    assert len(rader(database_url, f"SELECT * FROM senast_aktiv WHERE kod = '{kod}'")) == 1


def test_senast_aktiv_gallras_efter_tre_manader_och_nar_kontot_tas_bort(database_url, google):
    with db.connect(database_url) as conn:
        conn.execute("INSERT INTO senast_aktiv (kod, tid) VALUES ('gammal', now() - interval '93 days'), "
                     "('ny', now() - interval '80 days')")
        inloggningslogg.gallra(conn)
        conn.commit()
    assert [r["kod"] for r in rader(database_url, "SELECT kod FROM senast_aktiv")] == ["ny"]

    api = som_utgivare(database_url, google)
    cecilia = ny(api, "c@example.se", "Cecilia", ["redaktor"])
    kod = konto(api, "Cecilia")["kod"]
    with db.connect(database_url) as conn:
        konton.markera_aktiv(conn, kod)
        conn.commit()
    api.delete(f"{KONTON}/{cecilia['id']}")
    assert rader(database_url, f"SELECT * FROM senast_aktiv WHERE kod = '{kod}'") == []
