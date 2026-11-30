"""Kassera en väntande inläsning av budgetförslag (#206), uppföljningar (#207) och planförutsättningar (#208).

Ett utkast eller en granskad inläsning som inte ska publiceras, till exempel fel fil, kasseras av en utgivare med
motivering. Det blir återkallat men har aldrig publicerats: läsaren ser det inte och ingen notis, redaktionen ser
det i historiken, och nästa inläsning av filen skapar ett nytt utkast.
"""

from __future__ import annotations

import json
import shutil

from test_budgetforslag import FIXTURER, api, las_in, logga_in, publicera_alla  # noqa: F401 – fixturen api

MOTIVERING = "Fel fil inläst."


def vantande(api, nyckel: str) -> dict:
    logga_in(api, "redaktor")
    [f] = [f for f in api.get("/api/budgetforslag").json() if f["nyckel"] == nyckel and f["status"] in ("utkast", "granskad")]
    return f


def kassera(api, id_: int, motivering: str = MOTIVERING):
    return api.post(f"/api/budgetforslag/{id_}/kassering", json={"motivering": motivering})


def test_en_utgivare_kasserar_ett_utkast_eller_ett_granskat_forslag(api, database_url, monkeypatch, capsys):
    las_in(database_url, monkeypatch, capsys)
    l, m = vantande(api, "L"), vantande(api, "M")
    logga_in(api, "utgivare")
    assert api.post(f"/api/budgetforslag/{m['id']}/granskning").status_code == 200

    # Redaktören kan inte kassera, och en motivering krävs.
    logga_in(api, "redaktor")
    assert kassera(api, l["id"]).status_code == 403
    logga_in(api, "utgivare")
    svar = kassera(api, m["id"], " ")
    assert (svar.status_code, svar.json()["detail"]) == (422, "Ange varför förslaget kasseras")
    assert kassera(api, 999999).status_code == 404

    for f in (l, m):
        svar = kassera(api, f["id"])
        assert svar.status_code == 200, svar.text
        k = svar.json()
        assert (k["status"], k["aterkallelse"], k["aterkallad_av"]) == ("aterkallad", MOTIVERING,
                                                                        "test-utgivare@kommunkollen.test")
        assert k["aterkallad"] is not None and k["publicerad"] is None
    # Ett kasserat förslag kan inte kasseras igen, publiceras eller få en ny version.
    svar = kassera(api, m["id"])
    assert (svar.status_code, svar.json()["detail"]) == (
        409, "Bara ett utkast eller ett granskat förslag kan kasseras, det här är aterkallad")
    assert api.post(f"/api/budgetforslag/{m['id']}/publicering").status_code == 409
    logga_in(api, "redaktor")
    svar = api.post(f"/api/budgetforslag/{m['id']}/versioner", json={"motivering": "x"})
    assert (svar.status_code, svar.json()["detail"]) == (
        409, "Förslaget är kasserat. Bara en publicerad eller återkallad version får en ny version")

    # Redaktionen ser dem i historiken men inte bland det väntande.
    assert {f["nyckel"] for f in api.get("/api/budgetforslag?status=aterkallad").json()} == {"L", "M"}
    assert {f["nyckel"] for f in api.get("/api/budgetforslag?status=utkast").json()} == {"majoritet", "SD"}

    # Läsaren ser inte de kasserade förslagen och ingen notis om dem.
    publicera_alla(api)
    assert api.get("/api/budget").json() == [{"budgetar": 2027, "forslag": 2, "antagen": True}]
    j = api.get("/api/budget/2027").json()
    assert [f["nyckel"] for f in j["forslag"]] == ["majoritet", "SD"]
    assert j["aterkallat"] == {"planforutsattningar": False, "forslag": []}
    assert api.get(l["original"]).status_code == 404

    # Nästa inläsning av filerna skapar nya utkast, som inte är märkta som ändrade efter publicering.
    assert "budgetförslag: 2 nya utkast, 0 uppdaterade, 2 oförändrade" in las_in(database_url, monkeypatch, capsys)
    nytt = vantande(api, "L")
    assert (nytt["status"], nytt["andring"]) == ("utkast", None)
    assert nytt["id"] != l["id"]


def test_ett_ar_med_bara_kasserade_forslag_syns_inte(api, database_url, monkeypatch, capsys):
    las_in(database_url, monkeypatch, capsys)
    logga_in(api, "utgivare")
    for f in api.get("/api/budgetforslag?status=utkast").json():
        assert kassera(api, f["id"]).status_code == 200
    logga_in(api, None)
    assert api.get("/api/budget").json() == []


def test_en_kasserad_ny_version_lamnar_det_publicerade_kvar(api, database_url, monkeypatch, capsys, tmp_path):
    las_in(database_url, monkeypatch, capsys)
    publicera_alla(api)
    publicerat = [f for f in api.get("/api/budget/2027").json()["forslag"] if f["nyckel"] == "L"][0]

    # En ändrad fil ger en ny version, som kasseras.
    mapp = tmp_path / "budgetforslag"
    shutil.copytree(FIXTURER, mapp)
    besk = mapp / "2027" / "budget.json"
    data = json.loads(besk.read_text(encoding="utf-8"))
    data["forslag"]["L.pdf"]["resultat"] = {"procent": 4.0, "sida": 1}
    besk.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    las_in(database_url, monkeypatch, capsys, mapp)
    ny = vantande(api, "L")
    assert ny["andring"]["tidigare"] == publicerat["id"]
    logga_in(api, "utgivare")
    assert kassera(api, ny["id"]).status_code == 200

    # Det publicerade förslaget gäller som förut, utan notis.
    logga_in(api, None)
    j = api.get("/api/budget/2027").json()
    [l] = [f for f in j["forslag"] if f["nyckel"] == "L"]
    assert (l["id"], l["uppgifter"]["resultat"]["procent"], j["aterkallat"]["forslag"]) == (publicerat["id"], 3.608, [])
    # Det kan få en ny version, och nästa inläsning av den ändrade filen ger en ny version av det publicerade.
    logga_in(api, "redaktor")
    assert api.post(f"/api/budgetforslag/{publicerat['id']}/versioner", json={"motivering": "Rättning."}).status_code == 201
    ny = vantande(api, "L")
    logga_in(api, "utgivare")
    assert kassera(api, ny["id"]).status_code == 200
    assert "1 nya utkast" in las_in(database_url, monkeypatch, capsys, mapp)
    assert vantande(api, "L")["andring"]["tidigare"] == publicerat["id"]


def test_utgivaren_kasserar_sin_egen_inlasning(api, database_url, monkeypatch, capsys):
    """Att kassera är inget godkännande, så den som läste in filen får kassera den."""
    las_in(database_url, monkeypatch, capsys, redaktor="test-utgivare@kommunkollen.test")
    l = vantande(api, "L")
    logga_in(api, "utgivare")
    assert kassera(api, l["id"]).json()["status"] == "aterkallad"


def uppfoljningen(api, status: str = "utkast") -> dict:
    logga_in(api, "redaktor")
    [u] = api.get(f"/api/uppfoljning?status={status}").json()
    return u


def test_en_utgivare_kasserar_en_uppfoljning(api, database_url, monkeypatch, capsys):
    """#207: en uppföljning som väntar går att få bort, och läsaren ser varken den eller någon notis."""
    las_in(database_url, monkeypatch, capsys)
    publicera_alla(api)  # förslagen och planförutsättningarna, inte uppföljningen
    u = uppfoljningen(api)
    assert api.post(f"/api/uppfoljning/{u['id']}/kassering", json={"motivering": MOTIVERING}).status_code == 403
    logga_in(api, "utgivare")
    assert api.post(f"/api/uppfoljning/{u['id']}/granskning").status_code == 200
    svar = api.post(f"/api/uppfoljning/{u['id']}/kassering", json={})
    assert (svar.status_code, svar.json()["detail"]) == (422, "Ange varför uppföljningen kasseras")
    svar = api.post(f"/api/uppfoljning/{u['id']}/kassering", json={"motivering": MOTIVERING})
    assert svar.status_code == 200, svar.text
    k = svar.json()
    assert (k["status"], k["aterkallelse"], k["aterkallad_av"], k["publicerad"]) == (
        "aterkallad", MOTIVERING, "test-utgivare@kommunkollen.test", None)
    svar = api.post(f"/api/uppfoljning/{u['id']}/kassering", json={"motivering": MOTIVERING})
    assert (svar.status_code, svar.json()["detail"]) == (
        409, "Bara ett utkast eller en granskad uppföljning kan kasseras, den här är aterkallad")
    assert api.post(f"/api/uppfoljning/{u['id']}/publicering").status_code == 409

    # Redaktionen ser den i historiken. Läsaren ser inget år och ingen notis.
    assert uppfoljningen(api, "aterkallad")["id"] == u["id"]
    assert api.get("/api/uppfoljning?status=utkast").json() == []
    logga_in(api, None)
    assert api.get("/api/budget-och-utfall").json() == []
    assert api.get("/api/budget-och-utfall/2027").status_code == 404

    # Nästa inläsning av filen skapar ett nytt utkast, som inte är märkt som ändrat efter publicering.
    assert "1 uppföljningar: 1 nya utkast" in las_in(database_url, monkeypatch, capsys)
    ny = uppfoljningen(api)
    assert ny["id"] != u["id"] and ny["andring"] is None


def test_en_kasserad_ny_uppfoljning_lamnar_den_publicerade_kvar(api, database_url, monkeypatch, capsys, tmp_path):
    las_in(database_url, monkeypatch, capsys)
    publicera_alla(api)
    u = uppfoljningen(api)
    logga_in(api, "utgivare")
    assert api.post(f"/api/uppfoljning/{u['id']}/granskning").status_code == 200
    assert api.post(f"/api/uppfoljning/{u['id']}/publicering").status_code == 200

    mapp = tmp_path / "budgetforslag"
    shutil.copytree(FIXTURER, mapp)
    fil = mapp / "2027" / "uppfoljning.json"
    d = json.loads(fil.read_text(encoding="utf-8"))
    d["resultat"]["utfall"]["mnkr"] = 38.4
    fil.write_text(json.dumps(d), encoding="utf-8")
    las_in(database_url, monkeypatch, capsys, mapp)
    ny = uppfoljningen(api)
    logga_in(api, "utgivare")
    assert api.post(f"/api/uppfoljning/{ny['id']}/kassering", json={"motivering": MOTIVERING}).status_code == 200

    # Den publicerade gäller som förut, utan notis.
    logga_in(api, None)
    assert api.get("/api/budget-och-utfall").json() == [{"budgetar": 2027, "publicerad": True}]
    j = api.get("/api/budget-och-utfall/2027").json()
    assert (j["id"], j["aterkallad"]) == (u["id"], False)


def planen(api, status: str = "utkast") -> dict:
    logga_in(api, "redaktor")
    [p] = api.get(f"/api/planforutsattningar?status={status}").json()
    return p


def test_en_utgivare_kasserar_planforutsattningarna(api, database_url, monkeypatch, capsys):
    """#208: planförutsättningar som väntar går att få bort, och läsaren ser varken dem eller någon notis."""
    las_in(database_url, monkeypatch, capsys)
    publicera_alla(api, planforutsattningar=False)
    p = planen(api)
    assert api.post(f"/api/planforutsattningar/{p['id']}/kassering", json={"motivering": MOTIVERING}).status_code == 403
    logga_in(api, "utgivare")
    assert api.post(f"/api/planforutsattningar/{p['id']}/granskning").status_code == 200
    svar = api.post(f"/api/planforutsattningar/{p['id']}/kassering", json={"motivering": ""})
    assert (svar.status_code, svar.json()["detail"]) == (422, "Ange varför planförutsättningarna kasseras")
    svar = api.post(f"/api/planforutsattningar/{p['id']}/kassering", json={"motivering": MOTIVERING})
    assert svar.status_code == 200, svar.text
    k = svar.json()
    assert (k["status"], k["aterkallelse"], k["aterkallad_av"], k["publicerad"]) == (
        "aterkallad", MOTIVERING, "test-utgivare@kommunkollen.test", None)
    svar = api.post(f"/api/planforutsattningar/{p['id']}/kassering", json={"motivering": MOTIVERING})
    assert (svar.status_code, svar.json()["detail"]) == (
        409, "Bara ett utkast eller granskade planförutsättningar kan kasseras, de här är aterkallad")
    assert api.post(f"/api/planforutsattningar/{p['id']}/publicering").status_code == 409
    logga_in(api, "redaktor")
    svar = api.post(f"/api/planforutsattningar/{p['id']}/versioner", json={"motivering": "x"})
    assert (svar.status_code, svar.json()["detail"]) == (
        409, "Planförutsättningarna är kasserade. Bara en publicerad eller återkallad version får en ny version")

    # Redaktionen ser dem i historiken. Läsaren ser året utan planförutsättningar, men ingen notis.
    assert planen(api, "aterkallad")["id"] == p["id"]
    assert api.get("/api/planforutsattningar?status=utkast").json() == []
    logga_in(api, None)
    j = api.get("/api/budget/2027").json()
    assert j["planforutsattningar"] is None
    assert j["aterkallat"] == {"planforutsattningar": False, "forslag": []}

    # Nästa inläsning av filen skapar ett nytt utkast, som inte är märkt som ändrat efter publicering.
    assert "planförutsättningar: 1 nya utkast" in las_in(database_url, monkeypatch, capsys)
    ny = planen(api)
    assert ny["id"] != p["id"] and ny["andring"] is None


def test_kasserade_nya_planforutsattningar_lamnar_de_publicerade_kvar(api, database_url, monkeypatch, capsys):
    las_in(database_url, monkeypatch, capsys)
    publicera_alla(api)
    p = planen(api, "publicerad")
    logga_in(api, "redaktor")
    ny = api.post(f"/api/planforutsattningar/{p['id']}/versioner", json={"motivering": "Rättning."}).json()
    logga_in(api, "utgivare")
    assert api.post(f"/api/planforutsattningar/{ny['id']}/kassering", json={"motivering": MOTIVERING}).status_code == 200

    # De publicerade gäller som förut, utan notis, och kan få en ny version igen.
    logga_in(api, None)
    j = api.get("/api/budget/2027").json()
    assert j["planforutsattningar"]["id"] == p["id"]
    assert j["aterkallat"]["planforutsattningar"] is False
    logga_in(api, "redaktor")
    assert api.post(f"/api/planforutsattningar/{p['id']}/versioner", json={"motivering": "Rättning."}).status_code == 201
