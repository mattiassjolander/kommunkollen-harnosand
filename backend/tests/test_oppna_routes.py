"""Med ANONYM_LASNING=false går ingenting att läsa utan inloggning (#220).

Testet anropar varje route i appen utan inloggning och listar de som inte svarar 401. Listan ska vara
exakt OPPNA: inloggningens endpoints och hälsokontrollen. En ny route som glömmer `krav_roll` hamnar
utanför listan, och testet fallerar.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from conftest import skapa_app

OPPNA = {
    ("GET", "/api/halsa"),
    ("GET", "/api/auth/metod"),
    ("POST", "/api/auth/logga-ut"),
    ("GET", "/api/auth/google/start"),
    ("GET", "/api/auth/google/callback"),
    # Testinloggningen finns bara med TESTENV. Utan den svarar den 404.
    ("POST", "/api/auth/test/{roll}"),
}


def _anrop(app) -> list[tuple[str, str]]:
    # OpenAPI-schemat listar alla routes, även de i inkluderade routrar. Ingen route är dold ur schemat.
    # FastAPI:s egna /docs, /redoc och /openapi.json når man inte genom nginx, som bara skickar /api/ och
    # /kalender/*.ics vidare.
    return sorted(
        (metod.upper(), sokvag)
        for sokvag, metoder in app.openapi()["paths"].items()
        for metod in metoder
    )


def _oppna(app) -> set[tuple[str, str]]:
    klient = TestClient(app)
    oppna = set()
    for metod, sokvag in _anrop(app):
        # Inloggningen kontrolleras före sökvägens och kroppens parametrar, så "1" räcker överallt.
        adress = re.sub(r"\{[^}]+\}", "1", sokvag)
        svar = klient.request(metod, adress, follow_redirects=False)
        if svar.status_code != 401:
            oppna.add((metod, sokvag))
    return oppna


def test_bara_inloggningen_och_halsokontrollen_ar_oppna(database_url, google):
    app = skapa_app(database_url, google, kallor=[], testenv=False, anonym_lasning=False)
    assert len(_anrop(app)) > 100  # alla routes räknas, inte bara några
    assert _oppna(app) == OPPNA


def test_kalenderflodena_och_status_ar_stangda(database_url, google):
    app = skapa_app(database_url, google, kallor=[], testenv=False, anonym_lasning=False)
    klient = TestClient(app)
    for adress in ("/kalender/alla.ics", "/kalender/sammantraden/1.ics", "/api/status", "/api/sok?q=budget"):
        assert klient.get(adress).status_code == 401, adress
