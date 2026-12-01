"""Inloggningsloggen (#227): vem som loggat in och när, utan e-postadresser."""

from app import db, inloggningslogg

from test_inloggning import logga_in_med_google


def poster(database_url: str) -> list[dict]:
    with db.connect(database_url) as conn:
        return conn.execute("SELECT * FROM inloggningslogg ORDER BY id").fetchall()


def utan_epost(rad: dict) -> None:
    text = repr(rad).lower()
    assert "@" not in text
    assert "example.se" not in text


def test_lyckad_inloggning_ger_en_post_utan_epostadress(api, google, database_url):
    logga_in_med_google(api, google, email="Anna@Example.se")

    [post] = poster(database_url)
    assert post["utfall"] == "lyckad"
    assert post["namn"] == "Anna Andersson"
    assert post["roller"] == ["lasare", "redaktor", "utgivare"]
    assert post["metod"] == "google"
    assert len(post["kod"]) == 12
    utan_epost(post)


def test_koden_ar_samma_for_samma_konto_och_olika_for_olika_konton(api, google, database_url):
    logga_in_med_google(api, google, email="anna@example.se")
    api.post("/api/auth/logga-ut")
    logga_in_med_google(api, google, email="ANNA@example.se", name="Anna Nyttnamn")
    api.post("/api/auth/logga-ut")
    logga_in_med_google(api, google, email="bo@example.se", name="Anna Andersson")

    forsta, andra, tredje = poster(database_url)
    assert forsta["kod"] == andra["kod"]
    assert forsta["kod"] != tredje["kod"]
    # Utloggningar loggas inte.
    assert len(poster(database_url)) == 3


def test_koden_ar_en_hmac_med_hemligheten():
    assert inloggningslogg.kod("hemlighet", "anna@example.se") != inloggningslogg.kod("annan", "anna@example.se")
    assert inloggningslogg.kod("hemlighet", " Anna@Example.se ") == inloggningslogg.kod("hemlighet", "anna@example.se")


def test_nekat_forsok_ger_en_post_utan_identitet(api, google, database_url):
    logga_in_med_google(api, google, email="okand@example.se")
    logga_in_med_google(api, google, email="anna@example.se", aud="nagon-annan")

    ej_behorig, misslyckad = poster(database_url)
    assert ej_behorig["utfall"] == "ej-behorig"
    assert misslyckad["utfall"] == "misslyckad"
    for post in (ej_behorig, misslyckad):
        assert post["tid"] is not None
        assert (post["kod"], post["namn"], post["roller"], post["metod"]) == (None, None, None, None)
        utan_epost(post)


def test_testinloggning_loggas_med_metoden_test(api, database_url):
    api.post("/api/auth/test/redaktor+utgivare")

    [post] = poster(database_url)
    assert post["metod"] == "test"
    assert post["namn"] == "Test (redaktor+utgivare)"
    assert post["roller"] == ["lasare", "redaktor", "utgivare"]
    utan_epost(post)


def test_gallringen_tar_bort_poster_aldre_an_tre_manader(database_url):
    with db.connect(database_url) as conn:
        for dagar in (200, 93, 80, 0):
            conn.execute(
                "INSERT INTO inloggningslogg (tid, utfall) VALUES (now() - make_interval(days => %s), 'ej-behorig')",
                (dagar,),
            )
        assert inloggningslogg.gallra(conn) == 2
        conn.commit()
    assert len(poster(database_url)) == 2


def test_bara_utgivare_far_lasa_loggen(api):
    assert api.get("/api/inloggningar").status_code == 401
    for roll in ("lasare", "redaktor"):
        api.post(f"/api/auth/test/{roll}")
        assert api.get("/api/inloggningar").status_code == 403
    api.post("/api/auth/test/utgivare")
    assert api.get("/api/inloggningar").status_code == 200


def test_utgivaren_ser_konton_inloggningar_och_nekade_forsok_per_dag(api, google, database_url):
    logga_in_med_google(api, google, email="okand@example.se")
    logga_in_med_google(api, google, email="okand@example.se")
    logga_in_med_google(api, google, email="anna@example.se")
    api.post("/api/auth/test/utgivare")
    with db.connect(database_url) as conn:
        # En gammal post visas inte: den gallras när loggen läses.
        conn.execute("INSERT INTO inloggningslogg (tid, utfall) VALUES (now() - interval '4 months', 'misslyckad')")
        conn.commit()

    logg = api.get("/api/inloggningar").json()
    utan_epost(logg)
    assert logg["sparas_manader"] == 3
    assert [k["namn"] for k in logg["konton"]] == ["Test (utgivare)", "Anna Andersson"]
    assert logg["konton"][1]["roller"] == ["lasare", "redaktor", "utgivare"]
    assert logg["konton"][1]["antal"] == 1
    assert [i["metod"] for i in logg["inloggningar"]] == ["test", "google"]
    [dag] = logg["nekade"]
    assert (dag["ej_behorig"], dag["misslyckad"]) == (2, 0)
