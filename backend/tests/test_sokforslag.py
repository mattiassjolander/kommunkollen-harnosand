"""Sökförslag (#246): den kompakta listan som sökrutorna filtrerar i webbläsaren.

Söm 1: insamlingen med skolnämndens protokoll och kallelse (se test_sok) och kommunens styrande dokument.
"""

from __future__ import annotations

from conftest import skapa_app
from fastapi.testclient import TestClient
from test_diarienummer_ur_kallelsen import Kalla
from test_sok import api  # noqa: F401  (fixturen)
from test_styrande_dokument import GEMENSAMT, REGLEMENTEN, SAMHALLSNAMNDEN, Sida, app_med
from test_styrande_dokument import kor as kor_styrande

from app import sokindex


def forslag(api: TestClient) -> list[dict]:
    svar = api.get("/api/sok/forslag")
    assert svar.status_code == 200, svar.text
    return svar.json()["forslag"]


def test_ledamoter_organ_och_arenden_med_diarienummer_nyast_forst(api):  # noqa: F811
    lista = forslag(api)
    assert {f["typ"] for f in lista} == {"ledamot", "organ", "arende"}
    # Typerna kommer i förslagens ordning: ledamöter, organ, styrande dokument och ärenden.
    typer = [f["typ"] for f in lista]
    assert typer == sorted(typer, key=sokindex.FORSLAGSTYPER.index)

    assert {"typ": "ledamot", "rubrik": "Mattias Sjölander", "lank": next(
        f["lank"] for f in lista if f["rubrik"] == "Mattias Sjölander")} in lista
    assert {"typ": "organ", "rubrik": "Skolnämnden", "lank": "/politik?organ=SKOL"} in lista

    arenden = [f for f in lista if f["typ"] == "arende"]
    [a] = [f for f in arenden if "SKN/2026-717" in f.get("diarienummer", [])]
    assert a["rubrik"] == "Svar på motion om kontinuitet i allmän förskola"
    assert a["lank"].startswith("/politik/arenden/") and a["datum"] == "2026-10-01"
    assert [f["datum"] for f in arenden if "datum" in f] == sorted(
        (f["datum"] for f in arenden if "datum" in f), reverse=True)
    # Bara en rad per sida: inga behandlingar, protokollsidor eller kallelsepunkter, och inga texter.
    assert all(set(f) <= {"typ", "rubrik", "lank", "diarienummer", "datum"} for f in lista)


def test_listan_cachas_i_en_timme_med_etag(api):  # noqa: F811
    svar = api.get("/api/sok/forslag")
    assert svar.headers["Cache-Control"] == "private, max-age=3600"
    etag = svar.headers["ETag"]
    assert etag.startswith('"') and etag.endswith('"')

    igen = api.get("/api/sok/forslag", headers={"If-None-Match": etag})
    assert igen.status_code == 304 and igen.content == b""
    assert igen.headers["ETag"] == etag
    assert api.get("/api/sok/forslag", headers={"If-None-Match": '"annan"'}).status_code == 200
    # Samma innehåll ger samma ETag.
    assert api.get("/api/sok/forslag").headers["ETag"] == etag


def test_ett_forslag_per_styrande_dokument(database_url, google):
    api = app_med(database_url, google, Sida({REGLEMENTEN: [GEMENSAMT, SAMHALLSNAMNDEN]}))
    kor_styrande(api)
    dokument = [f for f in forslag(api) if f["typ"] == "styrande_dokument"]
    assert [f["rubrik"] for f in dokument] == [
        "Delegationsordning för samhällsnämnden",
        "Gemensamt reglemente för kommunstyrelse och nämnder i Härnösands kommun",
    ]
    assert all(f["lank"].startswith("/politik/styrande-dokument/") for f in dokument)


def test_samma_atkomst_som_sokningen(database_url, google):
    stangd = TestClient(skapa_app(database_url, google, kallor=[Kalla()]))
    assert stangd.get("/api/sok/forslag").status_code == 401
    assert stangd.get("/api/sok", params={"q": "förskola"}).status_code == 401
