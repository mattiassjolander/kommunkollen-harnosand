"""Nytt sedan senast (#239, #258): det nya efter inloggning, med "Rensa alla"."""

from fastapi.testclient import TestClient

from app import db


def kor(database_url: str, sql: str, params=()):
    """Kör `sql`. Ger första raden för RETURNING, alla rader för SELECT."""
    with db.connect(database_url) as conn:
        cur = conn.execute(sql, params)
        rader = cur.fetchall() if cur.description else None
        conn.commit()
    return rader[0] if "RETURNING" in sql else rader


def logga_in(api: TestClient, roll: str, database_url: str, for_dagar_sedan: int | None = None) -> None:
    """Testinloggning. Med `for_dagar_sedan` flyttas inloggningen bakåt i loggen."""
    assert api.post(f"/api/auth/test/{roll}").status_code == 200
    if for_dagar_sedan is not None:
        kor(database_url,
            "UPDATE inloggningslogg SET tid = now() - make_interval(days => %s) "
            "WHERE id = (SELECT max(id) FROM inloggningslogg)", (for_dagar_sedan,))


def protokoll(database_url: str, organ: str, datum: str, dagar_sedan: int, paragraf: int = 1,
              votering: bool = False) -> int:
    """Ett sammanträde med ett protokoll som hämtades för `dagar_sedan` dagar sedan, och en behandling med beslut."""
    kor(database_url, "INSERT INTO datakalla (id, titel, url) VALUES ('protokoll', 'Protokoll', 'https://x') "
                      "ON CONFLICT DO NOTHING")
    korning = kor(database_url, "INSERT INTO insamlingskorning (utlosare) VALUES ('manuell') RETURNING id")["id"]
    dok = kor(database_url,
              """INSERT INTO dokument (datakalla_id, url, version, filnamn, typ, organ, sha256, storlek, innehall,
                                       hamtad, korning_id)
                 VALUES ('protokoll', %s, 1, 'p.pdf', 'protokoll', %s, 'x', 1, '\\x00',
                         now() - make_interval(days => %s), %s) RETURNING id""",
              (f"https://harnosand.se/{organ}-{datum}.pdf", organ, dagar_sedan, korning))["id"]
    sid = kor(database_url,
              """INSERT INTO sammantrade (organ, nyckel, datum, dokument_id, tolkning, tolkad)
                 VALUES (%s, %s, %s, %s, 'tolkad', now()) RETURNING id""",
              (organ, datum, datum, dok))["id"]
    bid = kor(database_url,
              """INSERT INTO behandling (sammantrade_id, ordning, paragraf, rubrik, beslut)
                 VALUES (%s, 1, %s, 'Motion om cykelvägar', 'Motionen avslås') RETURNING id""",
              (sid, paragraf))["id"]
    if votering:
        kor(database_url, "INSERT INTO votering (behandling_id, ordning) VALUES (%s, 1)", (bid,))
    return sid


def kallelse(database_url: str, organ: str, datum: str, dagar_sedan: int) -> None:
    kor(database_url,
        """INSERT INTO kallelse (organ, datum, typ, titel, url, forst_sedd, senast_sedd)
           VALUES (%s, %s, 'kallelse', 'Kallelse', %s, now() - make_interval(days => %s), now())""",
        (organ, datum, f"https://harnosand.se/kallelse-{organ}-{datum}.pdf", dagar_sedan))


def rattelse(database_url: str, sid: int, status: str, dagar_sedan: int) -> None:
    publicerad = "now() - make_interval(days => %s)" if status == "publicerad" else "NULL"
    kor(database_url,
        f"""INSERT INTO rattelse (sammantrade_id, objekt, paragraf, falt, nytt, motivering, status, redaktor,
                                  skapad, publicerad)
            VALUES (%s, 'behandling', 1, 'rubrik', '"Ny rubrik"', 'Fel i protokollet', %s, 'red@example.se',
                    now() - make_interval(days => %s), {publicerad})""",
        (sid, status, dagar_sedan, *((dagar_sedan,) if status == "publicerad" else ())))


def grupper(api: TestClient) -> dict:
    svar = api.get("/api/nytt")
    assert svar.status_code == 200
    return {g["typ"]: g for g in svar.json()["grupper"]}


def test_nytt_sedan_foregaende_inloggning(api, database_url):
    logga_in(api, "lasare", database_url, for_dagar_sedan=5)
    gammalt = protokoll(database_url, "KS", "2026-10-01", dagar_sedan=10)
    nytt = protokoll(database_url, "KF", "2026-11-24", dagar_sedan=2, paragraf=7, votering=True)
    kallelse(database_url, "KF", "2026-12-14", dagar_sedan=1)
    kallelse(database_url, "KS", "2026-10-20", dagar_sedan=20)
    rattelse(database_url, gammalt, "publicerad", dagar_sedan=1)
    rattelse(database_url, nytt, "utkast", dagar_sedan=1)
    logga_in(api, "lasare", database_url)

    g = grupper(api)
    assert list(g) == ["protokoll", "kallelser", "beslut", "voteringar", "publicerat"]
    [p] = g["protokoll"]["poster"]
    assert p["organ"] == {"id": "KF", "namn": "Kommunfullmäktige"}
    assert p["datum"] == "2026-11-24"
    assert p["till"] == f"/politik/sammantraden/{nytt}"
    assert g["kallelser"]["antal"] == 1
    assert g["kallelser"]["poster"][0]["url"] == "https://harnosand.se/kallelse-KF-2026-12-14.pdf"
    assert [b["till"] for b in g["beslut"]["poster"]] == [f"/politik/sammantraden/{nytt}/paragraf/7"]
    assert g["voteringar"]["poster"][0]["text"] == "§ 7 Motion om cykelvägar"
    # Den publicerade rättelsen av det gamla protokollet är ny. Utkastet syns inte för en läsare.
    [r] = g["publicerat"]["poster"]
    assert r["text"] == "Rättelse i § 1"
    assert r["till"] == f"/politik/sammantraden/{gammalt}/paragraf/1"


def test_ny_version_av_ett_protokoll_ar_inte_ett_nytt_sammantrade(api, database_url):
    logga_in(api, "lasare", database_url, for_dagar_sedan=5)
    sid = protokoll(database_url, "KF", "2026-10-01", dagar_sedan=10)
    kor(database_url,
        """INSERT INTO dokument (datakalla_id, url, version, filnamn, typ, organ, sha256, storlek, innehall, hamtad,
                                 korning_id)
           SELECT datakalla_id, url, 2, filnamn, typ, organ, 'y', 1, '\\x01', now() - interval '1 day', korning_id
           FROM dokument WHERE id = (SELECT dokument_id FROM sammantrade WHERE id = %s)""", (sid,))
    kor(database_url, "UPDATE sammantrade SET dokument_id = (SELECT max(id) FROM dokument) WHERE id = %s", (sid,))
    logga_in(api, "lasare", database_url)
    assert grupper(api) == {}


def test_rensa_satter_markeringen(api, database_url):
    logga_in(api, "lasare", database_url, for_dagar_sedan=5)
    protokoll(database_url, "KF", "2026-11-24", dagar_sedan=2)
    logga_in(api, "lasare", database_url)
    assert "protokoll" in grupper(api)

    svar = api.post("/api/nytt/rensning")
    assert svar.status_code == 200
    [markering] = kor(database_url, "SELECT kod, rensad FROM lasmarkering")
    assert "@" not in markering["kod"]
    assert api.get("/api/nytt").json()["grupper"] == []

    # Det som kommer efter markeringen är nytt igen.
    kallelse(database_url, "KF", "2026-12-14", dagar_sedan=0)
    assert list(grupper(api)) == ["kallelser"]


def test_inget_nytt_ger_en_tom_lista(api, database_url):
    protokoll(database_url, "KF", "2026-11-24", dagar_sedan=2)
    # Första inloggningen: det finns inget "senast".
    logga_in(api, "lasare", database_url)
    assert api.get("/api/nytt").json() == {"sedan": None, "grupper": [], "dolda": [], "organ": None}
    # Andra inloggningen, utan något nytt sedan den första.
    logga_in(api, "lasare", database_url)
    svar = api.get("/api/nytt").json()
    assert svar["sedan"] is not None
    assert svar["grupper"] == []


def test_redaktionens_forslag_visas_bara_for_redaktor_och_utgivare(api, database_url):
    # Processerna som migreringen 0050 lägger in som utkast är inte nya här.
    kor(database_url, "UPDATE process SET skapad = now() - interval '1 year'")
    sid = protokoll(database_url, "KF", "2026-10-01", dagar_sedan=10)
    for roll in ("lasare", "redaktor", "utgivare"):
        logga_in(api, roll, database_url, for_dagar_sedan=5)
    rattelse(database_url, sid, "utkast", dagar_sedan=1)
    rattelse(database_url, sid, "granskad", dagar_sedan=1)

    logga_in(api, "lasare", database_url)
    assert "forslag" not in grupper(api)
    for roll in ("redaktor", "utgivare"):
        logga_in(api, roll, database_url)
        g = grupper(api)
        assert g["forslag"]["antal"] == 2
        assert {p["till"] for p in g["forslag"]["poster"]} == {"/redaktion/rattelser"}


def test_varje_konto_har_sin_egen_markering(api, database_url):
    for roll in ("lasare", "redaktor"):
        logga_in(api, roll, database_url, for_dagar_sedan=5)
    protokoll(database_url, "KF", "2026-11-24", dagar_sedan=2)
    logga_in(api, "lasare", database_url)
    api.post("/api/nytt/rensning")
    logga_in(api, "redaktor", database_url)
    assert "protokoll" in grupper(api)


def test_kraver_inloggning(api):
    assert api.get("/api/nytt").status_code == 401
    assert api.post("/api/nytt/rensning").status_code == 401


def test_gamla_markeringar_gallras(api, database_url):
    logga_in(api, "lasare", database_url)
    api.post("/api/nytt/rensning")
    kor(database_url, "UPDATE lasmarkering SET rensad = now() - interval '4 months'")
    logga_in(api, "lasare", database_url)
    assert kor(database_url, "SELECT count(*) AS n FROM lasmarkering")[0]["n"] == 0


def test_nyheter_fran_kommunen_och_publicerade_tidningslankar(api, database_url):
    logga_in(api, "lasare", database_url, for_dagar_sedan=5)
    sid = protokoll(database_url, "KF", "2026-10-01", dagar_sedan=10)
    kor(database_url,
        """INSERT INTO nyhet (guid, titel, publicerad, url, forst_sedd) VALUES
           ('ny', 'Ny cykelbana invigd', '2026-11-30 23:30+00', 'https://harnosand.se/nyheter/ny', now() - interval '1 day'),
           ('gammal', 'Äldre nyhet', '2026-11-01 08:00+01', 'https://harnosand.se/nyheter/gammal',
            now() - interval '20 days')""")
    kor(database_url,
        """INSERT INTO artikellank (sammantrade_id, paragraf, url, titel, kalla, datum, status, redaktor, skapad,
                                    publicerad)
           VALUES (%s, 1, 'https://tidning.se/a', 'Fullmäktige sa nej', 'Tidningen', '2026-10-02', 'publicerad',
                   'red@example.se', now() - interval '2 days', now() - interval '1 day')""", (sid,))
    logga_in(api, "lasare", database_url)

    g = grupper(api)
    [n] = g["nyheter"]["poster"]
    assert n["text"] == "Ny cykelbana invigd"
    assert n["url"] == "https://harnosand.se/nyheter/ny"
    assert n["datum"] == "2026-12-01"  # publiceringsdagen i svensk tid
    [a] = g["publicerat"]["poster"]
    assert a["text"] == "Tidningsartikel: Fullmäktige sa nej"
    assert a["till"] == f"/politik/sammantraden/{sid}/paragraf/1"


def test_panelen_far_de_senaste_och_vyn_alla(api, database_url):
    """Notispanelen (#258) ber om 3 poster per grupp, vyn Nytt sedan senast om alla. Antalet räknar alltid alla."""
    logga_in(api, "lasare", database_url, for_dagar_sedan=5)
    for dag in range(1, 6):
        kallelse(database_url, "KS", f"2026-12-0{dag}", dagar_sedan=1)
    logga_in(api, "lasare", database_url)

    panel = api.get("/api/nytt", params={"poster": 3}).json()["grupper"][0]
    assert panel["antal"] == 5
    assert [p["datum"] for p in panel["poster"]] == ["2026-12-05", "2026-12-04", "2026-12-03"]
    vy = api.get("/api/nytt").json()["grupper"][0]
    assert vy["antal"] == 5
    assert len(vy["poster"]) == 5
    assert api.get("/api/nytt", params={"poster": 0}).status_code == 422
