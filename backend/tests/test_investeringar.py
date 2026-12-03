"""Investeringsbudget per nämnd i budgetförslagen och jämförelse av två förslag (#266).

Söm 1: investeringarna läses in ur `budget.json`, räknas om mot planförutsättningens investeringsbudget, rättas av
en redaktör och granskas och publiceras av en utgivare. Läsaren jämför två förslag, A och B, mot sina egna
planförutsättningar och ser skillnaden B − A. Fixturen: Moderaterna minskar Samhällsnämndens investeringar med
16 mnkr (s. 2), Sverigedemokraternas investeringar är avlästa utan ändringar och Liberalernas är inte avlästa.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from test_budgetbehandlingar import NOVEMBER, mapp_med_november
from test_budgetforslag import FIXTURER, api, las_in, logga_in, publicera_alla, utkast  # noqa: F401 – fixturen api

from app import budgetforslag
from app import planforutsattningar as pf


def nyckeltal() -> dict:
    [plan] = pf.las_excel(FIXTURER / "planforutsattningar.xlsx")
    return pf.nyckeltal(plan.uppgifter)


def test_planforutsattningarnas_investeringsbudget_per_namnd():
    nt = nyckeltal()
    # Raden Totalt är en summa, inte en nämnd.
    assert nt["investeringar"] == {"Kommunstyrelsen": 25.0, "Kommungemensam verksamhet": 0.0, "Kommunfullmäktige": 0.0,
                                   "Samhällsnämnden": 112.0, "Skolnämnden": 5.0, "Socialnämnden": 5.0}


def test_investeringar_lases_in_och_raknas_om():
    forslag = {f.nyckel: f for f in budgetforslag.las_mapp(FIXTURER, {2027: nyckeltal()})}
    m = forslag["M"].uppgifter["investeringar"]
    # Förändringen räknas om till mnkr mot planförutsättningen: 112 − 16.
    assert m == {"namnder": [{"organ": "Samhällsnämnden", "mnkr": 96.0, "sida": 2, "projekt": [
        {"text": "Investeringsnivån sänks i samhällsnämnden.", "mnkr": -16.0, "sida": 2}]}],
        "totalt": {"mnkr": 131.0, "sida": 2}}
    assert forslag["SD"].uppgifter["investeringar"] == {"namnder": []}
    assert "investeringar" not in forslag["L"].uppgifter

    b = budgetforslag.investeringsberakning(forslag["M"].uppgifter, nyckeltal())
    assert (b["avlast"], b["mnkr"], b["plan"], b["forandring"], b["avvikelse"]) == (True, 131.0, 147.0, -16.0, 0.0)
    sam = next(n for n in b["namnder"] if n["organ"] == "Samhällsnämnden")
    assert sam == {"organ": "Samhällsnämnden", "mnkr": 96.0, "plan": 112.0, "anges": True, "forandring": -16.0,
                   "projekt": {"antal": 1, "mnkr": -16.0}}
    # En avläst nämnd som förslaget inte tar upp är oförändrad.
    ks = next(n for n in b["namnder"] if n["organ"] == "Kommunstyrelsen")
    assert (ks["mnkr"], ks["anges"], ks["forandring"]) == (25.0, False, 0.0)

    # Avlästa utan ändringar: planförutsättningens investeringar, oförändrade.
    sd = budgetforslag.investeringsberakning(forslag["SD"].uppgifter, nyckeltal())
    assert (sd["avlast"], sd["mnkr"], sd["forandring"], sd["angivet"]) == (True, 147.0, 0.0, None)
    assert all(not n["anges"] for n in sd["namnder"])
    # Inte avlästa: inget antas.
    l_ = budgetforslag.investeringsberakning(forslag["L"].uppgifter, nyckeltal())
    assert (l_["avlast"], l_["namnder"], l_["mnkr"], l_["forandring"], l_["plan"]) == (False, [], None, None, 147.0)


def test_investeringar_utan_planforutsattningar():
    u = budgetforslag.uppgifter({"investeringar": {"namnder": [{"organ": "Skolnämnden", "mnkr": 3, "sida": 1}]}}, 2022)
    b = budgetforslag.berakning(u, None)["investeringar"]
    assert (b["mnkr"], b["plan"], b["forandring"]) == (3.0, None, None)
    assert b["namnder"][0]["forandring"] is None


def _inv(**kw) -> dict:
    return {"investeringar": {"namnder": [{"organ": "Samhällsnämnden", "forandring": -6, "sida": 5} | kw]}}


@pytest.mark.parametrize(
    "fil,post,fel",
    [
        ("S.pdf", {"investeringar": [{"organ": "Samhällsnämnden", "mnkr": 1, "sida": 1}]}, "investeringar ska vara ett objekt"),
        ("S.pdf", {"investeringar": {"namnder": [], "summa": 1}}, "investeringar: okända fält: summa"),
        ("S.pdf", _inv(belopp=3), "investering 1: okända fält: belopp"),
        ("S.pdf", _inv(organ="Gatunämnden"), "investering 1: okänd nämnd Gatunämnden"),
        ("S.pdf", _inv(sida=None), "investering 1: sidan ska vara ett heltal"),
        ("S.docx", _inv(), "investering 1: ett Word-dokument har inga fasta sidor"),
        ("S.pdf", {"investeringar": {"namnder": [{"organ": "Samhällsnämnden", "sida": 5}]}}, "ange mnkr eller forandring"),
        ("S.pdf", _inv(projekt=[{"text": "Ny förskola", "mnkr": 6}]), r"Samhällsnämnden\), projekt 1: sidan ska vara"),
        ("S.pdf", _inv(projekt=[{"mnkr": 6, "sida": 5}]), "projekt 1: text saknas"),
        ("S.pdf", _inv(projekt=[{"text": "Ny förskola", "kostnad": 6, "sida": 5}]), "projekt 1: okända fält: kostnad"),
        ("S.pdf", {"investeringar": {"namnder": [{"organ": "Skolnämnden", "mnkr": 1, "sida": 1}] * 2}},
         "samma nämnd står flera gånger"),
        ("S.pdf", {"investeringar": {"namnder": [], "totalt": {"sida": 1}}}, "totalt ska vara"),
    ],
)
def test_ogiltig_investering_stoppar_inlasningen(tmp_path, fil, post, fel):
    ar = tmp_path / "2027"
    ar.mkdir()
    (ar / fil).write_bytes(b"%PDF-1.4")
    (ar / "budget.json").write_text(json.dumps({"forslag": {fil: post}}), encoding="utf-8")
    with pytest.raises(budgetforslag.Ogiltig, match=rf"2027/{fil}: .*{fel}"):
        budgetforslag.las_mapp(tmp_path, {2027: nyckeltal()})


def test_forandring_utan_investeringsbudget_i_planforutsattningarna(tmp_path):
    nt = nyckeltal() | {"investeringar": {}}
    with pytest.raises(budgetforslag.Ogiltig, match="har ingen investeringsbudget i planförutsättningarna"):
        budgetforslag.uppgifter(_inv(), 2027, True, nt)
    with pytest.raises(budgetforslag.Ogiltig, match="förändringen räknas bara om när planförutsättningarna"):
        budgetforslag.uppgifter(_inv(), 2027, True, None)


def test_redaktor_rattar_investeringarna_och_utgivaren_publicerar(api, database_url, monkeypatch, capsys):
    las_in(database_url, monkeypatch, capsys)
    alla = utkast(api)
    m, l_ = alla["M"], alla["L"]
    # Utgivaren ser investeringarna med belopp, sida och täckning före granskningen.
    b = m["berakning"]["investeringar"]
    assert (b["avlast"], b["forandring"]) == (True, -16.0)
    assert l_["berakning"]["investeringar"]["avlast"] is False

    # Redaktören läser av Liberalernas investeringar: Kommunstyrelsen +5 mnkr med ett projekt, och markerar dem avlästa.
    logga_in(api, "redaktor")
    inv = {"namnder": [{"organ": "Kommunstyrelsen", "forandring": 5, "sida": 1,
                        "projekt": [{"text": "Upprustning av stadshuset", "mnkr": 5, "sida": 1}]}]}
    svar = api.patch(f"/api/budgetforslag/{l_['id']}", json={"uppgifter": {**l_["uppgifter"], "investeringar": inv}})
    assert svar.status_code == 200, svar.text
    ny = svar.json()
    assert ny["status"] == "utkast"
    assert ny["uppgifter"]["investeringar"]["namnder"][0]["mnkr"] == 30.0
    ks = next(n for n in ny["berakning"]["investeringar"]["namnder"] if n["organ"] == "Kommunstyrelsen")
    assert (ks["forandring"], ks["projekt"]) == (5.0, {"antal": 1, "mnkr": 5.0})
    # Ändrar och tar bort ett projekt, och en okänd nämnd stoppas.
    inv["namnder"][0]["projekt"] = []
    svar = api.patch(f"/api/budgetforslag/{l_['id']}", json={"uppgifter": {**l_["uppgifter"], "investeringar": inv}})
    assert svar.json()["uppgifter"]["investeringar"]["namnder"][0]["projekt"] == []
    fel = api.patch(f"/api/budgetforslag/{l_['id']}", json={"uppgifter": {
        **l_["uppgifter"], "investeringar": {"namnder": [{"organ": "Hamnen", "mnkr": 1, "sida": 1}]}}})
    assert fel.status_code == 422 and "okänd nämnd Hamnen" in fel.json()["detail"]

    # Redaktören som ändrade godkänner inte sitt eget. Utgivaren granskar och publicerar.
    logga_in(api, "redaktor")
    assert api.post(f"/api/budgetforslag/{l_['id']}/granskning").status_code == 403
    publicera_alla(api)
    j = api.get("/api/budget/2027").json()
    [lp] = [f for f in j["forslag"] if f["nyckel"] == "L"]
    assert lp["berakning"]["investeringar"]["forandring"] == 5.0
    [mp] = [f for f in j["forslag"] if f["nyckel"] == "M"]
    assert mp["berakning"]["investeringar"]["mnkr"] == 131.0


def test_jamforelse_av_tva_forslag(api, database_url, monkeypatch, capsys):
    las_in(database_url, monkeypatch, capsys)
    publicera_alla(api)
    j = api.get("/api/budget/2027/jamfor", params={"a": "M", "b": "SD"}).json()
    assert [x["nyckel"] for x in j["alternativ"]] == ["majoritet", "L", "M", "SD"]
    assert (j["a"]["nyckel"], j["b"]["nyckel"], j["saknas"], j["olika_planforutsattningar"]) == ("M", "SD", [], False)
    assert j["planforutsattningar"]["a"]["id"] == j["planforutsattningar"]["b"]["id"]
    s = j["skillnad"]
    # B − A: SD minus M.
    assert s["ramar"]["Kommunstyrelsen"] == pytest.approx(184.3 - 150.0)
    assert s["investeringar"]["Samhällsnämnden"] == 16.0
    assert s["investeringar_totalt"] == 16.0
    assert s["skattesats_ore"] == 10
    assert s["resultat_procent"] == -0.5
    assert j["organ"][0] == "Kommunstyrelsen" and "Samhällsnämnden" in j["investeringsorgan"]

    # Investeringar som inte är avlästa har ingen skillnad.
    j = api.get("/api/budget/2027/jamfor", params={"a": "L", "b": "M"}).json()
    assert all(v is None for v in j["skillnad"]["investeringar"].values())
    assert j["skillnad"]["investeringar_totalt"] is None

    # Bara ett förslag valt, eller en nyckel som inte finns.
    j = api.get("/api/budget/2027/jamfor", params={"a": "M", "b": "X"}).json()
    assert (j["b"], j["saknas"], j["skillnad"]) == (None, ["X"], None)
    assert api.get("/api/budget/2027/jamfor").json()["a"] is None
    assert api.get("/api/budget/2019/jamfor", params={"a": "M"}).status_code == 404


def test_jamforelse_mellan_budgetbehandlingar_med_olika_planforutsattningar(api, database_url, monkeypatch, capsys,
                                                                            tmp_path):
    mapp = mapp_med_november(tmp_path, egna_planforutsattningar=True)
    # Novembers planförutsättningar har en annan investeringsbudget för Samhällsnämnden.
    import openpyxl

    fil = mapp / "2027" / "november" / pf.FILNAMN
    bok = openpyxl.load_workbook(fil)
    flik = bok["2027"]
    for rad in flik.iter_rows():
        if rad[0].value == "Investeringar" and rad[1].value == "Samhällsnämnden":
            rad[2].value = 120
    bok.save(fil)
    nov = json.loads(json.dumps(NOVEMBER))
    nov["forslag"]["M+S.pdf"]["investeringar"] = {"namnder": [{"organ": "Samhällsnämnden", "forandring": 10, "sida": 1}]}
    (mapp / "2027" / "november" / "budget.json").write_text(json.dumps(nov), encoding="utf-8")
    las_in(database_url, monkeypatch, capsys, mapp)
    publicera_alla(api)

    j = api.get("/api/budget/2027/jamfor", params={"a": "M", "b": "november/M+S"}).json()
    assert j["b"]["nyckel"] == "november/M+S" and j["b"]["namn"] == "December 2026"
    assert j["b"]["planforutsattningar_fran"] == "november"
    # Varje förslag mäts mot sin egen behandlings planförutsättningar.
    assert j["olika_planforutsattningar"] is True
    [sam_b] = [n for n in j["b"]["berakning"]["investeringar"]["namnder"] if n["organ"] == "Samhällsnämnden"]
    assert (sam_b["mnkr"], sam_b["plan"], sam_b["forandring"]) == (130.0, 120.0, 10.0)
    assert j["skillnad"]["investeringar"]["Samhällsnämnden"] == 34.0
    assert [x["budgetbehandling"] for x in j["alternativ"]][-1] == "november"


def test_kontrollskriptet_kontrollerar_investeringarna(tmp_path, capsys):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "kontroll", Path(__file__).parents[2] / ".claude" / "skills" / "harnosandskollen-budgetforslag" / "kontroll.py")
    kontroll = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kontroll)
    mapp = tmp_path / "budgetforslag"
    shutil.copytree(FIXTURER, mapp)
    besk = json.loads((mapp / "2027" / "budget.json").read_text(encoding="utf-8"))
    # Projekten förklarar 10 av −16, och totalsumman avviker från summan per nämnd.
    m = besk["forslag"]["M.pdf"]["investeringar"]
    m["namnder"][0]["projekt"][0]["mnkr"] = -10
    m["totalt"]["mnkr"] = 140
    (mapp / "2027" / "budget.json").write_text(json.dumps(besk), encoding="utf-8")
    kontroll.main([str(mapp), "--ar", "2027"])
    ut = capsys.readouterr().out
    assert "investeringar: 131.0 mnkr, plan 147.0, förändring -16.0" in ut
    assert "Samhällsnämnden: 96.0, plan 112.0, förändring -16.0, 1 projekt för -10.0  AVVIKER" in ut
    assert "angiven totalsumma 140.0 mot summan per nämnd 131.0  AVVIKER" in ut
    assert "investeringarna är inte avlästa  AVVIKER" in ut  # Liberalerna
