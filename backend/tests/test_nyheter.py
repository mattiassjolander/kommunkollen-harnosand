"""Nyheter från kommunen och länkar till tidningsartiklar (#238).

Söm 1: kommunens RSS-flöde "Kommun & styrning" är inspelat 2026-12-02 och förkortat till de åtta senaste nyheterna
(`tests/fixtures/nyheter`). Testerna som behöver ett annat flöde serverar det själva (`Flode`). Länkarna till
tidningsartiklar läggs på kommunfullmäktiges sammanträde 2026-06-15 (inspelat), som har § 109 Planprogram Skeppsbron.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from conftest import INSPELNINGAR, skapa_app
from fastapi.testclient import TestClient
from test_protokoll import kf, kor

from app.recorded import InspeladTransport
from app.sources.nyheter import Kommunnyheter, las_flode

FLODE = (Path(__file__).parent / "fixtures" / "nyheter" / "kommun-och-styrning.xml").read_bytes()
NYCKEL = "harnosand.se/4.3b6a16b21670afbdb4baddcd/12.3b6a16b21670afbdb4badddb.portlet"
SE_ALERT = ("https://harnosand.se/kommun--styrning/nyheter-fran-kommun--styrning/nyheter-fran-kommun--styrning/"
            "2026-12-01-test-av-sveriges-nya-varningssystem-se-alert.html")


class Flode(httpx.BaseTransport):
    """Inspelningarna, med ett eget innehåll i flödet."""

    def __init__(self, innehall: bytes = FLODE) -> None:
        self.inspelad = InspeladTransport(INSPELNINGAR)
        self.innehall = innehall

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if f"{request.url.host}{request.url.path}" == NYCKEL:
            return httpx.Response(200, content=self.innehall, request=request)
        return self.inspelad.handle_request(request)


def nyhetsapp(database_url: str, google, transport: httpx.BaseTransport | None = None) -> TestClient:
    a = TestClient(skapa_app(database_url, google, kallor=[Kommunnyheter(anrop_per_sekund=None)],
                             transport=transport, anonym_lasning=True))
    assert a.post("/api/auth/test/redaktor").status_code == 200
    return a


def kor_nyheter(api: TestClient) -> dict:
    svar = api.post("/api/insamlingar")
    assert svar.status_code == 200, svar.text
    return next(k for k in svar.json()["kallor"] if k["datakalla_id"] == "harnosand-nyheter")


# Tolkningen av flödet

def test_flodet_tolkas_till_titel_datum_beskrivning_och_lank():
    flode = las_flode(FLODE)
    assert flode.fel == []
    assert len(flode.nyheter) == 8
    n = flode.nyheter[0]
    assert (n.guid, n.url, n.titel) == (SE_ALERT, SE_ALERT, "Test av Sveriges nya varningssystem SE-Alert")
    assert n.publicerad == datetime(2026, 12, 1, 10, 8, 23, tzinfo=timezone(timedelta(hours=1)))
    assert n.beskrivning.startswith("Den 7 december klockan 15.00 skickas ett testmeddelande ut")
    # Blanksteg slås ihop, och &amp; blir &.
    assert all("  " not in (x.beskrivning or "") for x in flode.nyheter)


def test_poster_utan_titel_datum_eller_lank_lagras_inte_och_blir_fel():
    flode = FLODE.decode()
    forsta = flode.index("<item>")
    trasig = ("<item><title>Utan datum</title><link>https://harnosand.se/a.html</link></item>"
              "<item><title>Fel datum</title><pubDate>igår</pubDate><link>https://harnosand.se/b.html</link></item>"
              "<item><title>Farlig länk</title><pubDate>Tue, 01 Dec 2026 10:08:23 +0100</pubDate>"
              "<link>javascript:alert(1)</link></item>"
              "<item><pubDate>Tue, 01 Dec 2026 10:08:23 +0100</pubDate><link>https://harnosand.se/c.html</link></item>")
    resultat = las_flode((flode[:forsta] + trasig + flode[forsta:]).encode())
    assert len(resultat.nyheter) == 8
    assert resultat.fel == [
        "Nyhet 1 i flödet (Utan datum) saknar datum",
        "Nyhet 2 i flödet (Fel datum) saknar datum",
        "Nyhet 3 i flödet (Farlig länk) saknar länk",
        "Nyhet 4 i flödet (https://harnosand.se/c.html) saknar titel",
    ]


def test_utan_guid_ar_lanken_nyckeln_och_samma_nyhet_tva_ganger_blir_en():
    flode = FLODE.decode()
    utan_guid = flode.replace(f"<guid>{SE_ALERT}</guid>", "")
    start, slut = flode.index("<item>"), flode.index("</item>") + len("</item>")
    dubbel = flode[:start] + flode[start:slut] + flode[start:]
    for innehall in (utan_guid, dubbel):
        resultat = las_flode(innehall.encode())
        assert len(resultat.nyheter) == 8
        assert resultat.nyheter[0].guid == SE_ALERT


def test_ett_flode_med_doctype_eller_annat_innehall_avvisas():
    with pytest.raises(ValueError):
        las_flode(b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "x">]><rss><channel/></rss>')
    with pytest.raises(ValueError):
        las_flode(b"<html><body>Sidan finns inte</body></html>")


# Insamlingen och API:t

def test_insamlingen_lagrar_nyheterna_utan_dubbletter(database_url, google):
    api = nyhetsapp(database_url, google)
    forsta = kor_nyheter(api)
    assert (forsta["status"], forsta["antal_nya"]) == ("lyckad", 8)
    assert forsta["senaste_publicering"] == "2026-12-01"

    # Samma guid igen ger ingen dubblett.
    andra = kor_nyheter(api)
    assert (andra["status"], andra["antal_nya"], andra["antal_oforandrade"]) == ("inga_nya", 0, 8)

    svar = api.get("/api/nyheter").json()
    assert svar["totalt"] == 8
    nyheter = svar["nyheter"]
    assert [n["publicerad"] for n in nyheter] == sorted((n["publicerad"] for n in nyheter), reverse=True)
    assert nyheter[0] == {
        "id": nyheter[0]["id"], "titel": "Test av Sveriges nya varningssystem SE-Alert",
        "publicerad": "2026-12-01T09:08:23+00:00", "andrad": None, "url": SE_ALERT, "beskrivning": nyheter[0]["beskrivning"]}
    assert svar["kalla"]["url"] == "https://harnosand.se/kommun--styrning/nyheter-fran-kommun--styrning.html"
    assert svar["kalla"]["kontrollerad"]

    # Översikten visar de fem senaste.
    fem = api.get("/api/nyheter", params={"antal": 5}).json()
    assert [n["id"] for n in fem["nyheter"]] == [n["id"] for n in nyheter[:5]]
    assert fem["totalt"] == 8
    assert api.get("/api/nyheter", params={"antal": 0}).status_code == 422


def test_en_andrad_nyhet_uppdateras_och_en_som_forsvinner_ur_flodet_finns_kvar(database_url, google):
    flode = Flode()
    api = nyhetsapp(database_url, google, transport=flode)
    kor_nyheter(api)

    text = FLODE.decode().replace("<title>Test av Sveriges nya varningssystem SE-Alert</title>",
                                  "<title>Uppdaterat: Test av SE-Alert</title>")
    start = text.index("<item>", text.index("</item>"))  # nyhet 2
    slut = text.index("</item>", start) + len("</item>")
    flode.innehall = (text[:start] + text[slut:]).encode()
    res = kor_nyheter(api)
    assert (res["antal_nya"], res["antal_andrade"], res["antal_oforandrade"]) == (0, 1, 6)

    nyheter = api.get("/api/nyheter").json()
    assert nyheter["totalt"] == 8
    forsta = nyheter["nyheter"][0]
    assert forsta["titel"] == "Uppdaterat: Test av SE-Alert"
    # API:t säger när kommunen ändrade nyheten (#271). De oförändrade har inget datum.
    assert forsta["andrad"] is not None
    assert datetime.fromisoformat(forsta["andrad"]) > datetime.fromisoformat(forsta["publicerad"])
    assert all(n["andrad"] is None for n in nyheter["nyheter"][1:])


def test_trasiga_poster_ger_delvis_fel_och_ett_trasigt_flode_misslyckas(database_url, google):
    trasig = "<item><title>Utan datum</title><link>https://harnosand.se/a.html</link></item>"
    text = FLODE.decode()
    forsta = text.index("<item>")
    flode = Flode((text[:forsta] + trasig + text[forsta:]).encode())
    api = nyhetsapp(database_url, google, transport=flode)
    res = kor_nyheter(api)
    assert (res["status"], res["antal_nya"]) == ("delvis_fel", 8)
    assert "Utan datum" in res["fel"]

    flode.innehall = b"<html>Underhall</html>"
    res = kor_nyheter(api)
    assert res["status"] == "misslyckad"
    assert api.get("/api/nyheter").json()["totalt"] == 8


def test_nyheterna_ar_en_datakalla_och_lasbara_for_lasaren(database_url, google):
    api = nyhetsapp(database_url, google)
    kor_nyheter(api)
    api.post("/api/auth/logga-ut")
    assert api.get("/api/nyheter").status_code == 200
    kallor = {k["id"]: k for k in api.get("/api/datakallor").json()}
    assert "harnosand-nyheter" in kallor


# Länkar till tidningsartiklar

@pytest.fixture
def kfapi(database_url: str, google) -> TestClient:
    a = TestClient(skapa_app(database_url, google, kallor=kf(), anonym_lasning=True))
    kor(a)
    a.post("/api/auth/logga-ut")
    return a


def logga_in(api: TestClient, roll: str | None) -> None:
    api.post("/api/auth/logga-ut")
    if roll:
        assert api.post(f"/api/auth/test/{roll}").status_code == 200


def sammantrade_id(api: TestClient, datum: str) -> int:
    [s] = [s for s in api.get("/api/sammantraden?organ=KF").json() if s["datum"] == datum]
    return s["id"]


def test_lank_fran_utkast_till_publicerad_och_ingen_godkanner_sin_egen(kfapi):
    api = kfapi
    s = sammantrade_id(api, "2026-06-15")
    lank = {"sammantrade_id": s, "paragraf": 109, "url": "https://www.allehanda.se/artikel/planprogram-skeppsbron",
            "titel": "Fullmäktige antog planprogrammet för Skeppsbron", "kalla": "Tidningen Ångermanland",
            "datum": "2026-06-16"}

    # Bara redaktörer lägger till länkar.
    assert api.post("/api/artikellankar", json=lank).status_code == 401
    logga_in(api, "utgivare")
    assert api.post("/api/artikellankar", json=lank).status_code == 403

    # En person med båda rollerna lägger till en länk men kan inte godkänna den själv.
    logga_in(api, "redaktor+utgivare")
    svar = api.post("/api/artikellankar", json=lank)
    assert svar.status_code == 201, svar.text
    r = svar.json()
    assert (r["status"], r["titel"], r["kalla"], r["datum"], r["paragraf"], r["rubrik"]) == (
        "utkast", lank["titel"], "Tidningen Ångermanland", "2026-06-16", 109, "Planprogram Skeppsbron")
    egen = api.post(f"/api/artikellankar/{r['id']}/granskning")
    assert (egen.status_code, egen.json()["detail"]) == (403, "Ingen godkänner sin egen länk")
    # Samma artikel två gånger på samma behandling avvisas.
    assert api.post("/api/artikellankar", json=lank).status_code == 409

    # Ett utkast syns inte för läsaren.
    logga_in(api, None)
    assert api.get(f"/api/sammantraden/{s}/behandlingar/109").json()["artikellankar"] == []
    assert api.get("/api/artikellankar").status_code == 401

    # En annan utgivare granskar och publicerar, i den ordningen.
    logga_in(api, "utgivare")
    assert api.post(f"/api/artikellankar/{r['id']}/publicering").status_code == 409
    g = api.post(f"/api/artikellankar/{r['id']}/granskning").json()
    assert (g["status"], g["granskad_av"]) == ("granskad", "test-utgivare@kommunkollen.test")
    p = api.post(f"/api/artikellankar/{r['id']}/publicering").json()
    assert (p["status"], p["publicerad_av"]) == ("publicerad", "test-utgivare@kommunkollen.test")

    # Läsaren ser länken på behandlingen och på ärendet, utan redaktionens uppgifter.
    logga_in(api, None)
    behandling = api.get(f"/api/sammantraden/{s}/behandlingar/109").json()
    [visad] = behandling["artikellankar"]
    assert (visad["url"], visad["titel"], visad["kalla"], visad["datum"]) == (
        lank["url"], lank["titel"], "Tidningen Ångermanland", "2026-06-16")
    assert "redaktor" not in visad and "status" not in visad
    arende = api.get(f"/api/arenden/{behandling['arende']['id']}").json()
    assert [a["id"] for a in arende["artikellankar"]] == [r["id"]]
    # Sammanträdet visar också länken på behandlingen, med paragrafen den gäller (#273).
    [pa] = api.get(f"/api/sammantraden/{s}").json()["artikellankar"]
    assert (pa["id"], pa["behandlingar"]) == (r["id"], [{"paragraf": 109, "rubrik": "Planprogram Skeppsbron"}])

    # En utgivare återkallar den med motivering, och då försvinner den för läsaren.
    logga_in(api, "utgivare")
    assert api.post(f"/api/artikellankar/{r['id']}/aterkallelse", json={}).status_code == 422
    a = api.post(f"/api/artikellankar/{r['id']}/aterkallelse", json={"motivering": "Fel artikel"}).json()
    assert (a["status"], a["aterkallelse"]) == ("aterkallad", "Fel artikel")
    logga_in(api, None)
    assert api.get(f"/api/sammantraden/{s}/behandlingar/109").json()["artikellankar"] == []


def publicera(api: TestClient, lank: dict) -> dict:
    """Redaktören skriver länken och en utgivare granskar och publicerar den."""
    logga_in(api, "redaktor")
    svar = api.post("/api/artikellankar", json=lank)
    assert svar.status_code == 201, svar.text
    lank_id = svar.json()["id"]
    logga_in(api, "utgivare")
    api.post(f"/api/artikellankar/{lank_id}/granskning")
    return api.post(f"/api/artikellankar/{lank_id}/publicering").json()


def test_antalet_artiklar_per_sammantrade_och_behandling(kfapi):
    """#273: bara publicerade räknas, hela sammanträdet och paragraferna, och en artikel en gång per adress."""
    api = kfapi
    s = sammantrade_id(api, "2026-06-15")
    andra = next(b["paragraf"] for b in api.get(f"/api/sammantraden/{s}").json()["behandlingar"] if b["paragraf"] != 109)
    bas = {"sammantrade_id": s, "kalla": "Tidningen Ångermanland", "datum": "2026-06-16"}
    # Samma artikel på hela sammanträdet, § 109 och den andra paragrafen.
    budget = bas | {"url": "https://example.se/budget", "titel": "Budgeten klubbad"}
    for paragraf in (None, 109, andra):
        publicera(api, budget | {"paragraf": paragraf})
    publicera(api, bas | {"paragraf": 109, "url": "https://example.se/skeppsbron", "titel": "Skeppsbron",
                          "datum": "2026-06-17"})
    publicera(api, bas | {"paragraf": None, "url": "https://example.se/sammantradet", "titel": "Sammanträdet"})
    # Ett utkast och en återkallad länk räknas inte.
    logga_in(api, "redaktor")
    api.post("/api/artikellankar", json=bas | {"paragraf": 109, "url": "https://example.se/utkast", "titel": "Utkast"})
    aterkallad = publicera(api, bas | {"paragraf": andra, "url": "https://example.se/fel", "titel": "Fel"})
    logga_in(api, "utgivare")
    api.post(f"/api/artikellankar/{aterkallad['id']}/aterkallelse", json={"motivering": "Fel artikel"})

    logga_in(api, None)
    rad = next(x for x in api.get("/api/sammantraden?organ=KF").json() if x["id"] == s)
    assert rad["tidningsartiklar"] == 3
    assert all(x["tidningsartiklar"] == 0 for x in api.get("/api/sammantraden?organ=KF").json() if x["id"] != s)
    sammantradet = api.get(f"/api/sammantraden/{s}").json()
    assert sammantradet["tidningsartiklar"] == 3
    per = {b["paragraf"]: b["tidningsartiklar"] for b in sammantradet["behandlingar"]}
    assert (per[109], per[andra]) == (2, 1)
    assert sum(per.values()) == 3

    # Listan på sammanträdet har varje artikel en gång, nyast först, med paragraferna den gäller.
    lankar = sammantradet["artikellankar"]
    assert len(lankar) == sammantradet["tidningsartiklar"]
    assert [(x["titel"], [b["paragraf"] for b in x["behandlingar"]]) for x in lankar] == [
        ("Skeppsbron", [109]), ("Sammanträdet", []), ("Budgeten klubbad", sorted([109, andra]))]


def test_lank_pa_sammantradet_kassering_och_eget_utkast(kfapi):
    api = kfapi
    s = sammantrade_id(api, "2026-06-15")
    logga_in(api, "redaktor")
    lank = {"sammantrade_id": s, "paragraf": None, "url": "https://example.se/fullmaktige",
            "titel": "Fullmäktige i juni", "kalla": "Tidningen Ångermanland", "datum": "2026-06-15"}
    r = api.post("/api/artikellankar", json=lank).json()
    t = api.post("/api/artikellankar", json=lank | {"url": "https://example.se/annan"}).json()

    # Redaktören tar bort sitt eget utkast, men inte någon annans.
    logga_in(api, "redaktor+utgivare")
    assert api.delete(f"/api/artikellankar/{t['id']}").status_code == 403
    logga_in(api, "redaktor")
    assert api.delete(f"/api/artikellankar/{t['id']}").status_code == 204

    # En utgivare kasserar ett utkast med motivering. Det publiceras aldrig men finns kvar som historik.
    logga_in(api, "utgivare")
    assert api.post(f"/api/artikellankar/{r['id']}/kassering", json={}).status_code == 422
    k = api.post(f"/api/artikellankar/{r['id']}/kassering", json={"motivering": "Dubblett"}).json()
    assert (k["status"], k["publicerad"], k["aterkallelse"]) == ("aterkallad", None, "Dubblett")
    assert [x["id"] for x in api.get("/api/artikellankar").json()] == [r["id"]]

    # En ny länk på sammanträdet går igenom flödet och visas på sammanträdet.
    logga_in(api, "redaktor")
    n = api.post("/api/artikellankar", json=lank).json()
    logga_in(api, "utgivare")
    api.post(f"/api/artikellankar/{n['id']}/granskning")
    api.post(f"/api/artikellankar/{n['id']}/publicering")
    logga_in(api, None)
    assert [x["titel"] for x in api.get(f"/api/sammantraden/{s}").json()["artikellankar"]] == ["Fullmäktige i juni"]


@pytest.mark.parametrize("andring, fel", [
    ({"url": "javascript:alert(1)"}, 422),
    ({"url": "ftp://example.se/a"}, 422),
    ({"titel": "  "}, 422),
    ({"kalla": ""}, 422),
    ({"datum": "16 juni"}, 422),
    ({"datum": "2999-01-01"}, 422),
    ({"titel": "x" * 301}, 422),
    ({"paragraf": 9999}, 404),
    ({"sammantrade_id": 999999}, 404),
    ({"sammantrade_id": "1"}, 422),
])
def test_ogiltiga_lankar_avvisas(kfapi, andring, fel):
    api = kfapi
    lank = {"sammantrade_id": sammantrade_id(api, "2026-06-15"), "paragraf": 109, "url": "https://example.se/a",
            "titel": "Titel", "kalla": "Tidningen Ångermanland", "datum": "2026-06-16"}
    logga_in(api, "redaktor")
    assert api.post("/api/artikellankar", json=lank | andring).status_code == fel
