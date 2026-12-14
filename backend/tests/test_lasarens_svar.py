"""Det som är öppet för läsare lämnar inte ut vilka i redaktionen som skrev, granskade eller beslutade något.

Redaktionens uppgifter sparas med den inloggades e-postadress. Testet publicerar uppgifter av flera slag och hämtar
sedan varje route som går att läsa utan inloggning. En ny route eller ett nytt fält som lämnar adresserna får
testet att falla.
"""

from __future__ import annotations

import re
from itertools import product

from test_arenden import api, arende  # noqa: F401
from test_nyheter import publicera as publicera_lank
from test_partitillhorighet import period, publicera
from test_rattelser import logga_in, publicerad, sammantrade_id

from app.auth import TESTDOMAN


def besluta_kopplingar(api) -> dict:  # noqa: F811
    """Redaktören bekräftar KS 2025-03-04 § 34 och avvisar § 38 (se test_arenden). Ger ärendena."""
    logga_in(api, "redaktor")
    ko = {(k["fran"]["sammantrade"]["organ"]["id"], k["fran"]["paragraf"], k["till"]["paragraf"]): k["id"]
          for k in api.get("/api/kopplingar").json()}
    assert api.post(f"/api/kopplingar/{ko['KS', 16, 34]}/bekraftelse").status_code == 200
    assert api.post(f"/api/kopplingar/{ko['KF', 13, 38]}/avvisning").status_code == 200
    logga_in(api, None)
    return {p: arende(api, "KS", "2025-03-04", p) for p in (34, 38)}


def koppla_for_hand(api) -> dict:  # noqa: F811
    """Redaktören kopplar KF 2026-03-23 § 38 till KS 2025-03-04 § 34 för hand (#347). Ger ärendet."""
    logga_in(api, "redaktor")
    [ks] = [s["id"] for s in api.get("/api/sammantraden?organ=KS").json() if s["datum"] == "2025-03-04"]
    svar = api.post("/api/kopplingar", json={
        "fran": {"sammantrade_id": sammantrade_id(api, "2026-03-23"), "paragraf": 38},
        "till": {"sammantrade_id": ks, "paragraf": 34}, "motivering": "Redaktionens motivering."})
    assert svar.status_code == 200, svar.text
    logga_in(api, None)
    return arende(api, "KF", "2026-03-23", 38)


def test_en_koppling_for_hand_visas_utan_redaktor_motivering_och_historik(api):  # noqa: F811
    a = koppla_for_hand(api)
    [k] = [k for k in a["kopplingar"] if k["grund"] == "manuell"]
    assert set(k) == {"id", "fran", "till", "grund", "underlag", "status"}
    assert (k["status"], k["underlag"]) == ("bekraftad", "")
    sidan = api.get(f"/api/sammantraden/{sammantrade_id(api, '2026-03-23')}/behandlingar/38").text
    for text in (str(a), sidan):
        assert TESTDOMAN not in text and "Redaktionens motivering" not in text


def test_arendet_lamnar_kopplingarna_utan_redaktor_och_historik(api):  # noqa: F811
    arenden = besluta_kopplingar(api)
    for paragraf, status in ((34, "bekraftad"), (38, "avvisad")):
        [k] = [k for k in arenden[paragraf]["kopplingar"] if k["status"] == status]
        assert set(k) == {"id", "fran", "till", "grund", "underlag", "status"}

    # Redaktionens vy har kvar redaktören och historiken.
    logga_in(api, "redaktor")
    [k] = api.get("/api/kopplingar", params={"status": "avvisad"}).json()
    assert k["redaktor"] == k["historik"][0]["redaktor"] == f"test-redaktor{TESTDOMAN}"


def test_inget_oppet_svar_innehaller_redaktionens_adresser(api):  # noqa: F811
    s = sammantrade_id(api, "2026-03-23")
    person = next(n["ledamot_id"] for n in api.get(f"/api/sammantraden/{s}").json()["narvaro"] if n["ledamot_id"])
    publicera(api, period(api, ledamot_id=person, parti="SD", fran="2026-01-01", till=None)["id"])
    publicerad(api, sammantrade_id=s, objekt="behandling", paragraf=38, falt="beslut",
               nytt="Kommunfullmäktige fastställer borgenstaket.", motivering="Beslutet står på sidan 12.")
    publicera_lank(api, {"sammantrade_id": s, "paragraf": 38, "url": "https://example.se/artikel",
                         "titel": "Borgenstaket", "kalla": "Tidningen", "datum": "2026-03-24"})
    logga_in(api, "utgivare")
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code in (200, 201)
    arenden = {**besluta_kopplingar(api), "för hand": koppla_for_hand(api)}
    assert "manuell" in [k["grund"] for k in arenden["för hand"]["kopplingar"]]
    b = api.get(f"/api/sammantraden/{s}/behandlingar/38").json()

    varden = {
        "ledamot_id": [person], "sammantrade_id": [s], "paragraf": [38],
        "arende_id": [b["arende"]["id"], *(a["id"] for a in arenden.values())],
    }
    lasta, lackor = set(), set()
    for mall, metoder in api.app.openapi()["paths"].items():
        if "get" not in metoder or mall.startswith("/api/auth/"):
            continue
        namn = re.findall(r"\{([^}]+)\}", mall)
        for v in product(*(varden.get(n, [1]) for n in namn)):
            svar = api.get(mall.format(**dict(zip(namn, v))), follow_redirects=False)
            if svar.status_code == 200:
                lasta.add(mall)
                if TESTDOMAN in svar.text:
                    lackor.add(mall)
    # Routerna som visar det som publicerades ovan är verkligen lästa.
    assert {"/api/ledamoter/{ledamot_id}", "/api/arenden/{arende_id}", "/api/sammantraden/{sammantrade_id}",
            "/api/sammantraden/{sammantrade_id}/behandlingar/{paragraf}", "/api/redaktionen"} <= lasta
    assert lackor == set()
