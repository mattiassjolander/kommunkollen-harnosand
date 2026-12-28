"""Användarmanualen för redaktionen (#241): bara redaktörer och utgivare får läsa den, även bilderna."""

import re

from app import hjalp


def test_redaktor_och_utgivare_far_manualen_med_innehallsforteckning(api):
    for roll in ("redaktor", "utgivare"):
        api.post("/api/auth/logga-ut")
        assert api.post(f"/api/auth/test/{roll}").status_code == 200
        svar = api.get("/api/redaktion/hjalp")
        assert svar.status_code == 200, roll
        manual = svar.json()
        assert "<h2" in manual["html"]
        rubriker = [r["rubrik"] for r in manual["innehall"]]
        assert "Roller och granskningsflödet" in rubriker
        assert "Datainsamlingen" in rubriker
        # Varje rubrik i förteckningen har ett ankare i texten.
        for r in manual["innehall"]:
            assert f'id="{r["id"]}"' in manual["html"]


def test_lasare_far_403_och_oinloggad_401(api):
    assert api.get("/api/redaktion/hjalp").status_code == 401
    assert api.post("/api/auth/test/lasare").status_code == 200
    assert api.get("/api/redaktion/hjalp").status_code == 403
    [bild, *_] = hjalp.bilder()
    assert api.get(f"/api/redaktion/hjalp/bilder/{bild}").status_code == 403


def test_bilderna_som_manualen_visar_finns_och_serveras_till_redaktionen(redaktor):
    html = redaktor.get("/api/redaktion/hjalp").json()["html"]
    kallor = re.findall(r'<img [^>]*src="([^"]+)"', html)
    assert kallor, "manualen har skärmbilder"
    for kalla in kallor:
        svar = redaktor.get(kalla)
        assert svar.status_code == 200, kalla
        assert svar.headers["content-type"] == "image/png"
        assert svar.content.startswith(b"\x89PNG")
    # Varje bild har en alternativtext.
    assert not re.search(r'<img (?![^>]*alt="[^"]+")', html)


def test_bara_bilder_i_manualens_mapp_kan_hamtas(redaktor):
    for namn in ("finns-inte.png", "..%2Fhjalp.md", "hjalp.md", "x.svg"):
        assert redaktor.get(f"/api/redaktion/hjalp/bilder/{namn}").status_code == 404, namn


def test_lankarna_i_manualen_ar_interna():
    """Manualen länkar till plattformens egna sidor, aldrig till en extern resurs (#198)."""
    html = hjalp.las()["html"]
    for href in re.findall(r'href="([^"]+)"', html):
        assert href.startswith(("/", "#")), href
    assert "@" not in re.sub(r"<[^>]+>", "", html), "inga e-postadresser i manualen"


def test_manualen_har_inga_stilar_i_html():
    """CSP:n stoppar <style> och style="…" (#385). En tabell med justerade kolumner (|---:|) ger till exempel style."""
    assert re.findall(r"<style\b|<[^>]*\sstyle\s*=", hjalp.las()["html"], re.IGNORECASE) == []
