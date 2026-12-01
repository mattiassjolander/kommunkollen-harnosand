"""Flera budgetbehandlingar per budgetår (#247).

Efter valet 2026 lägger en ny majoritet (M+S) fram en ny årsplan för 2027 i en undermapp, `2027/november/`.
Årsmappen är budgetårets första budgetbehandling (juni, med den antagna Årsplan 2027). Den nya årsplanen läses in
som ett vanligt förslag och blir gällande först när en redaktör markerar den som antagen och en utgivare
publicerar den.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import psycopg
import pytest
from test_budgetforslag import FIXTURER, api, las_in, logga_in, publicera_alla  # noqa: F401 – fixturen api

from app import budgetforslag
from app import planforutsattningar as pf

NOVEMBER = {
    "behandling": {"organ": "KF", "datum": "2026-12-14", "paragraf": 200},
    "forslag": {
        "M+S.pdf": {
            "titel": "Årsplan 2027 November",
            "skattesats": {"ore": 0},
            "resultat": {"procent": 2.0, "sida": 1},
            "ramar": [{"organ": "Skolnämnden", "mnkr": 670.0, "sida": 1},
                      {"organ": "Kommunstyrelsen", "mnkr": 180.0, "sida": 1}],
        },
    },
}


def mapp_med_november(tmp_path: Path, november: dict = NOVEMBER, egna_planforutsattningar: bool = False) -> Path:
    mapp = tmp_path / "budgetforslag"
    shutil.copytree(FIXTURER, mapp)
    under = mapp / "2027" / "november"
    under.mkdir()
    shutil.copy(FIXTURER / "2027" / "M.pdf", under / "M+S.pdf")
    (under / "budget.json").write_text(json.dumps(november), encoding="utf-8")
    if egna_planforutsattningar:
        shutil.copy(FIXTURER / "planforutsattningar.xlsx", under / "planforutsattningar.xlsx")
    return mapp


def test_undermappen_ar_en_egen_budgetbehandling(tmp_path):
    mapp = mapp_med_november(tmp_path)
    [plan] = pf.las_excel(FIXTURER / "planforutsattningar.xlsx")
    nt = pf.nyckeltal(plan.uppgifter)
    forslag = budgetforslag.las_mapp(mapp, {(2027, ""): nt})
    juni = [f for f in forslag if f.budgetbehandling == ""]
    [nov] = [f for f in forslag if f.budgetbehandling == "november"]
    assert {f.nyckel for f in juni} == {"majoritet", "L", "M", "SD"}
    # Nyckeln får undermappen som prefix, så samma partier i olika budgetbehandlingar krockar inte.
    assert (nov.nyckel, nov.filnamn, nov.partier, nov.antagen) == ("november/M+S", "M+S.pdf", ["M", "S"], False)
    # Budgetbehandlingens egen behandling i fullmäktige.
    assert nov.uppgifter["behandling"] == {"organ": "KF", "datum": "2026-12-14", "paragraf": 200}


def test_planforutsattningar_arvs_eller_ar_egna():
    budgetaret, egna = {"skattesats": 23.34}, {"skattesats": 23.5}
    assert budgetforslag._nt({(2027, ""): budgetaret, (2027, "november"): egna}, 2027, "november") is egna
    assert budgetforslag._nt({(2027, ""): budgetaret}, 2027, "november") is budgetaret
    assert budgetforslag._nt({(2027, ""): budgetaret, (2027, "november"): egna}, 2027) is budgetaret
    assert budgetforslag._nt({}, 2027, "november") is None


def test_egen_planforutsattning_i_undermappen_galler_bara_budgetaret(tmp_path):
    [plan] = pf.las_excel(FIXTURER / "planforutsattningar.xlsx", 2027, "november")
    assert (plan.budgetar, plan.budgetbehandling) == (2027, "november")
    with pytest.raises(pf.Ogiltig, match="ingen flik heter 2028"):
        pf.las_excel(FIXTURER / "planforutsattningar.xlsx", 2028, "november")


def test_uppfoljningens_mapp_ar_ingen_budgetbehandling(tmp_path):
    (tmp_path / "2027" / "uppfoljning").mkdir(parents=True)
    (tmp_path / "2027" / "uppfoljning" / "delarsrapport-2027.pdf").write_bytes(b"%PDF")
    assert budgetforslag.las_mapp(tmp_path) == []


@pytest.mark.parametrize("namn", ["November", "dec 2026", "_extra"])
def test_undermapp_med_fel_namn_avbryter(tmp_path, namn):
    (tmp_path / "2027" / namn).mkdir(parents=True)
    with pytest.raises(budgetforslag.Ogiltig, match="en budgetbehandling ska ha en mapp med små bokstäver"):
        budgetforslag.las_mapp(tmp_path)


def test_befintliga_forslag_hamnar_i_arets_forsta_budgetbehandling(api, database_url, monkeypatch, capsys):
    las_in(database_url, monkeypatch, capsys)
    with psycopg.connect(database_url) as conn:
        rader = conn.execute("SELECT DISTINCT budgetbehandling FROM budgetforslag").fetchall()
        planer = conn.execute("SELECT DISTINCT budgetbehandling FROM planforutsattningar").fetchall()
    assert rader == [("",)] and planer == [("",)]
    publicera_alla(api)
    j = api.get("/api/budget/2027").json()
    # Ett år med en budgetbehandling ser ut som tidigare: ingen tidigare årsplan och inga ändringar.
    assert j["budgetbehandling"] == "" and [x["namn"] for x in j["budgetbehandlingar"]] == ["Juni 2026"]
    assert j["budgetbehandlingar"][0]["gallande"] is True
    assert j["andringar"] is None and all(f["ersattes_av"] is None for f in j["forslag"])
    assert j["arvda_planforutsattningar"] is False


def test_ny_arsplan_blir_gallande_forst_nar_den_ar_antagen_och_publicerad(api, database_url, monkeypatch, capsys, tmp_path):
    mapp = mapp_med_november(tmp_path)
    ut = las_in(database_url, monkeypatch, capsys, mapp)
    assert "5 budgetförslag: 5 nya utkast" in ut
    publicera_alla(api)

    # Före antagandet är juni gällande och visas som standard. Decemberbehandlingen har den nya årsplanen som
    # ett vanligt förslag.
    j = api.get("/api/budget/2027").json()
    assert j["budgetbehandling"] == ""
    assert [(x["budgetbehandling"], x["namn"], x["gallande"]) for x in j["budgetbehandlingar"]] == [
        ("", "Juni 2026", True), ("november", "December 2026", False)]
    assert "november/M+S" not in {f["nyckel"] for f in j["forslag"]}
    juni_id = j["antagen"]
    assert j["andringar"] is None

    d = api.get("/api/budget/2027?budgetbehandling=november").json()
    [nov] = d["forslag"]
    assert (d["budgetbehandling"], nov["nyckel"], nov["antagen"], d["antagen"]) == ("november", "november/M+S", False, None)
    # Budgetårets planförutsättningar ärvs.
    assert d["arvda_planforutsattningar"] is True and d["planforutsattningar"]["budgetbehandling"] == ""
    assert {"organ": "Skolnämnden", "mnkr": 670.0} == {k: v for k, v in nov["berakning"]["ramar"][0].items()
                                                       if k in ("organ", "mnkr")}
    assert nov["berakning"]["ramar"][0]["forandring"] is not None
    # Inget byts efter ett datum: utan antagande är juni fortfarande gällande.
    assert api.get("/api/budget").json() == [{"budgetar": 2027, "forslag": 5, "antagen": True}]

    # En budgetbehandling som inte finns.
    assert api.get("/api/budget/2027?budgetbehandling=mars").status_code == 404
    assert api.get("/api/budget/2027?budgetbehandling=Mars").status_code == 422

    # Redaktören markerar den nya årsplanen som antagen efter fullmäktiges beslut, i en ny version med hänvisning
    # till behandlingen. Den går utkast → granskad → publicerad, och ingen godkänner sitt eget.
    logga_in(api, "redaktor")
    ny = api.post(f"/api/budgetforslag/{nov['id']}/versioner", json={"motivering": "Antagen i KF 2026-12-14 § 200."})
    assert ny.status_code == 201
    svar = api.patch(f"/api/budgetforslag/{ny.json()['id']}", json={"antagen": True})
    assert svar.status_code == 200 and svar.json()["status"] == "utkast"
    assert api.post(f"/api/budgetforslag/{ny.json()['id']}/granskning").status_code == 403
    # Medan den nya versionen är ett utkast är juni fortfarande gällande.
    logga_in(api, None)
    assert api.get("/api/budget/2027").json()["budgetbehandling"] == ""
    publicera_alla(api, planforutsattningar=False)

    j = api.get("/api/budget/2027").json()
    assert j["budgetbehandling"] == "november"
    assert [(x["budgetbehandling"], x["gallande"]) for x in j["budgetbehandlingar"]] == [("", False), ("november", True)]
    [nov] = j["forslag"]
    assert j["antagen"] == nov["id"] and nov["ersattes_av"] is None

    # Den tidigare årsplanen är fortfarande antagen och syns, märkt med den som ersatte den.
    juni = api.get("/api/budget/2027?budgetbehandling=").json()
    [maj] = [f for f in juni["forslag"] if f["id"] == juni_id]
    assert maj["antagen"] is True
    assert maj["ersattes_av"] == {"id": nov["id"], "nyckel": "november/M+S", "titel": "Årsplan 2027 November",
                                  "partier": ["M", "S"], "budgetbehandling": "november", "namn": "December 2026",
                                  "behandling": {"organ": "KF", "datum": "2026-12-14", "paragraf": 200}}
    # Varje budgetbehandling jämförs mot sin egen årsplan.
    assert juni["antagen"] == juni_id and juni["andringar"] is None
    [l] = [f for f in juni["forslag"] if f["nyckel"] == "L"]
    assert l["differens"] is not None

    # Ändringar mot tidigare årsplan, räknade ur de lagrade uppgifterna.
    a = j["andringar"]
    assert (a["tidigare"]["id"], a["gallande"]["id"]) == (juni_id, nov["id"])
    sk = next(r for r in a["ramar"] if r["organ"] == "Skolnämnden")
    assert sk["gallande"] == 670.0 and sk["differens"] == round(670.0 - sk["tidigare"], 1)
    # En nämnd som den nya årsplanen inte anger har ingen skillnad.
    sn = next(r for r in a["ramar"] if r["organ"] == "Socialnämnden")
    assert sn["gallande"] is None and sn["differens"] is None and sn["tidigare"] is not None
    assert a["skattesats"] == {"tidigare": 23.34, "gallande": 23.34, "differens_ore": 0}
    r = a["resultat"]
    assert (r["tidigare_procent"], r["gallande_procent"]) == (2.3, 2.0)
    assert r["differens"] == round(r["gallande"] - r["tidigare"], 1) and r["differens"] < 0

    # Budgetåret har fortfarande en antagen budget, och originalet har budgetbehandlingen i filnamnet.
    assert api.get("/api/budget").json() == [{"budgetar": 2027, "forslag": 5, "antagen": True}]
    svar = api.get(nov["original"])
    assert 'filename="2027-november-M+S.pdf"' in svar.headers["content-disposition"]


def test_gallande_arsplan_raknas_pa_fullmaktiges_datum(api, database_url, monkeypatch, capsys, tmp_path):
    """Två ytterligare budgetbehandlingar: den med senast datum i fullmäktige är gällande, oavsett inläsningsordning."""
    mapp = mapp_med_november(tmp_path, {**NOVEMBER, "forslag": {"M+S.pdf": {**NOVEMBER["forslag"]["M+S.pdf"],
                                                                             "antagen": True}}})
    under = mapp / "2027" / "april"
    under.mkdir()
    shutil.copy(FIXTURER / "2027" / "L.pdf", under / "M+S.pdf")
    (under / "budget.json").write_text(json.dumps({
        "behandling": {"organ": "KF", "datum": "2027-04-12", "paragraf": 40},
        "forslag": {"M+S.pdf": {"titel": "Reviderad årsplan 2027", "antagen": True, "resultat": {"procent": 1.5, "sida": 1},
                                "ramar": [{"organ": "Skolnämnden", "mnkr": 675.0, "sida": 1}]}}}), encoding="utf-8")
    las_in(database_url, monkeypatch, capsys, mapp)
    publicera_alla(api)

    j = api.get("/api/budget/2027").json()
    assert [(x["namn"], x["gallande"]) for x in j["budgetbehandlingar"]] == [
        ("Juni 2026", False), ("December 2026", False), ("April 2027", True)]
    assert j["budgetbehandling"] == "april"
    # Ändringarna räknas mot årsplanen närmast före, och den ersattes av årsplanen närmast efter.
    assert j["andringar"]["tidigare"]["nyckel"] == "november/M+S"
    d = api.get("/api/budget/2027?budgetbehandling=november").json()
    assert d["forslag"][0]["ersattes_av"]["nyckel"] == "april/M+S"
    assert d["andringar"]["tidigare"]["nyckel"] == "majoritet"

    # Budget jämfört med utfall och andra översikter använder den gällande årsplanen.
    from app import uppfoljning

    with psycopg.connect(database_url, row_factory=psycopg.rows.dict_row) as conn:
        assert uppfoljning._antagen(conn, 2027, publicerade=True)["titel"] == "Reviderad årsplan 2027"


def test_egna_planforutsattningar_for_budgetbehandlingen(api, database_url, monkeypatch, capsys, tmp_path):
    mapp = mapp_med_november(tmp_path, egna_planforutsattningar=True)
    ut = las_in(database_url, monkeypatch, capsys, mapp)
    assert "2 planförutsättningar: 2 nya utkast" in ut
    logga_in(api, "redaktor")
    planer = api.get("/api/planforutsattningar?status=utkast").json()
    assert sorted(p["budgetbehandling"] for p in planer) == ["", "november"]
    # Källorna i budgetbehandlingens planförutsättningar länkar till förslagen i samma budgetbehandling.
    publicera_alla(api)
    d = api.get("/api/budget/2027?budgetbehandling=november").json()
    assert d["arvda_planforutsattningar"] is False and d["planforutsattningar"]["budgetbehandling"] == "november"
    # Planförutsättningarna för juni påverkas inte.
    j = api.get("/api/budget/2027?budgetbehandling=").json()
    assert j["planforutsattningar"]["budgetbehandling"] == ""
    # En andra inläsning ändrar inget.
    assert "2 planförutsättningar: 0 nya utkast, 0 uppdaterade, 2 oförändrade." in las_in(
        database_url, monkeypatch, capsys, mapp)
