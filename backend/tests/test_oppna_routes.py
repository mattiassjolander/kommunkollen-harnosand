"""Med ANONYM_LASNING=false går ingenting att läsa utan inloggning (#220), utom kalenderflödena (#291) och
jävsdeklarationen på Om-sidan (#367).

Testet anropar varje route i appen utan inloggning och listar de som inte svarar 401. Listan ska vara
exakt OPPNA: inloggningens endpoints, hälsokontrollen, jävsdeklarationen och ics-routerna i OPPNA_ICS. En ny route som glömmer
`krav_roll` hamnar utanför listan, och testet fallerar.
"""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from conftest import skapa_app

# Kalenderappar kan inte logga in, så kalenderflödena och ics-filen för ett sammanträde är öppna (#291).
# De innehåller bara uppgifter som kommunen själv publicerar. /api/kalender och sidan Kalender är stängda.
OPPNA_ICS = {
    ("GET", "/kalender/{flode}.ics"),
    ("GET", "/kalender/sammantraden/{sammantrade_id}.ics"),
}

OPPNA = {
    ("GET", "/api/halsa"),
    # Om-sidan går att läsa före inloggningen (#367). Svaret har inga e-postadresser (test_konton.py).
    ("GET", "/api/redaktionen"),
    ("GET", "/api/auth/metod"),
    ("POST", "/api/auth/logga-ut"),
    ("GET", "/api/auth/google/start"),
    ("GET", "/api/auth/google/callback"),
    # Testinloggningen finns bara med TESTENV. Utan den svarar den 404.
    ("POST", "/api/auth/test/{roll}"),
} | OPPNA_ICS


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


def test_bara_inloggningen_halsokontrollen_om_sidan_och_kalenderflodena_ar_oppna(database_url, google):
    app = skapa_app(database_url, google, kallor=[], testenv=False, anonym_lasning=False)
    assert len(_anrop(app)) > 100  # alla routes räknas, inte bara några
    assert _oppna(app) == OPPNA


def test_kalenderflodena_ar_oppna_men_api_kalender_och_status_ar_stangda(database_url, google):
    app = skapa_app(database_url, google, kallor=[], testenv=False, anonym_lasning=False)
    klient = TestClient(app)
    assert klient.get("/kalender/alla.ics").status_code == 200
    # Okända flöden och sammanträden ger 404, inte 401.
    assert klient.get("/kalender/finns-inte.ics").status_code == 404
    assert klient.get("/kalender/sammantraden/1.ics").status_code == 404
    for adress in ("/api/kalender", "/api/status", "/api/sok?q=budget"):
        assert klient.get(adress).status_code == 401, adress
