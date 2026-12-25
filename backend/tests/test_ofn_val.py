"""Överförmyndarnämnden och valnämnden (#355).

Protokollen i inspelningarna och fixturen är valda så att ingen enskild går att peka ut. Överförmyndarnämndens och
valnämndens inspelade sidor är nedkortade till de inspelade filerna. Facit är kontrollerat för hand mot protokollen.
"""

from __future__ import annotations

from pathlib import Path

import httpx
import psycopg
import pytest
from conftest import INSPELNINGAR, Klient, skapa_app
from fastapi.testclient import TestClient
from test_rattelser import logga_in

from app import protokollgranskning
from app.arenden import serie
from app.protokolltolkning import _beslutar, _beslutsrubrik, _sekretess, tolka
from app.recorded import InspeladTransport
from app.sources.foredragningslista import las
from app.sources.harnosand import ORGAN, Protokollkalla, utanfor_summor
from app.sources.sammantradesplaner import Sammantradesplaner, tolka_sida

FIXTUR = Path(__file__).parent / "fixtures" / "protokoll" / "ofn-2026-12-18.pdf"


def inspelad(del_av_namnet: str):
    [fil] = (INSPELNINGAR / "harnosand").glob(f"*{del_av_namnet}.pdf")
    return fil.read_bytes()


def sidan(organ: str) -> str:
    namn = {"OFN": "overformyndarnamnden", "VAL": "valnamnden"}[organ]
    return (INSPELNINGAR / "harnosand" / f"kommun_styrning_politik_och_demokrati_namnder_{namn}.html").read_text("utf-8")


# Insamlingen


def _datum(organ: str) -> set[str]:
    with httpx.Client(transport=InspeladTransport(INSPELNINGAR)) as client:
        filer, _, fel = Protokollkalla(organ, anrop_per_sekund=None)._lista(client)
    assert fel == []
    return {f[1].removesuffix(".pdf").strip()[-10:] for f in filer}


def test_protokollen_hittas_fran_2022_och_valnamnden_2021_hoppas_over():
    assert "2021-10-20" in sidan("VAL")  # utan mappar: alla år i samma lista
    assert _datum("VAL") == {"2022-11-24", "2026-09-16"}
    assert _datum("OFN") == {"2023-01-27", "2023-10-20", "2024-02-23", "2024-10-25", "2025-03-21", "2025-09-26",
                             "2026-03-27", "2026-09-25"}


def test_organens_ordning_och_egenskaper():
    assert list(ORGAN) == ["KF", "KS", "SAM", "SOC", "SKOL", "VAL", "OFN"]
    assert [o for o in ORGAN if not ORGAN[o].i_summor] == ["OFN"]
    assert [o for o in ORGAN if not ORGAN[o].sammantradesplan] == ["VAL"]
    assert (utanfor_summor(), utanfor_summor("OFN"), utanfor_summor("KF")) == (["OFN"], [], [])


# Tolkningen


def test_narvaron_och_besluten_i_formatet_fran_2026():
    t = tolka(FIXTUR.read_bytes())
    assert (str(t.datum), t.starttid, t.sluttid, t.avvikelser) == ("2026-12-18", "09:30", "12:00", [])
    per = {k: [n for n in t.narvaro if n.kategori == k] for k in ("beslutande", "ovrig", "ej_tjanstgorande")}
    # De sju ordinarie platserna är beslutande, de tre föredragande övriga närvarande.
    assert {k: len(v) for k, v in per.items()} == {"beslutande": 7, "ovrig": 3, "ej_tjanstgorande": 5}
    assert {n.roll for n in per["ovrig"]} == {"Föredragande"}
    assert [n.roll for n in per["beslutande"]][:2] == ["Ordförande", "1:e vice ordförande"]
    # Protokollet anger inte vem en ersättare tjänstgör för, så ingen räknas som beslutande.
    assert {n.roll for n in per["ej_tjanstgorande"]} == {"Ersättare"}

    b = {x.paragraf: x for x in t.behandlingar}
    assert list(b) == list(range(86, 96))
    assert [p for p, x in b.items() if x.beslut] == [86, 87, 89, 92, 93, 94]
    assert [p for p, x in b.items() if x.sekretess] == [90, 91]
    assert b[93].rubrik == "Överförmyndarnämnden Härnösand-Kramfors sammanträdesdatum 2027"
    assert b[93].beslut.startswith("Överförmyndarnämnden Härnösand Kramfors beslutar")
    assert not [x.rubrik for x in t.behandlingar if "beslutar" in x.rubrik]
    # Punkter utan beslut har paragrafens text i stället.
    assert b[88].paragraftext == "Inga ledamöter anmäler JÄV"


def test_ofn_2025_med_partier_ersattare_och_sekretess():
    t = tolka(inspelad("Protokoll_verf_rmyndarn_mnden_H_rn_sand_Kramfors_2025_09_26"))
    assert t.avvikelser == []
    b = {x.paragraf: x for x in t.behandlingar}
    assert list(b) == list(range(55, 66))
    assert [p for p, x in b.items() if x.sekretess] == [59, 60, 61, 62]
    for p in (59, 60, 61, 62):
        assert (b[p].rubrik, b[p].beslut) == ("Ärendet omfattas av sekretess", None)
    assert all(b[p].beslut for p in b if p not in (59, 60, 61, 62))
    assert b[63].rubrik == "Delårsrapport 2025" and b[63].diarienummer == ["2025-000063"]
    [e] = [n for n in t.narvaro if n.tjanstgor_for and n.tjanstgor_for.startswith("Susanne")]
    assert (e.kategori, e.parti, e.roll) == ("beslutande", "S", "Ersättare")


def test_valnamnden_tolkas_med_beslut():
    t = tolka(inspelad("Protokoll_valn_mnden_2022_11_24"))
    assert (str(t.datum), t.avvikelser) == ("2022-11-24", [])
    assert [x.paragraf for x in t.behandlingar] == list(range(34, 40))
    assert all(x.beslut.startswith("Valnämnden beslutar") for x in t.behandlingar)


@pytest.mark.parametrize("namn", [
    "Överförmyndarnämnden Härnösand-Kramfors", "Överförmyndarnämnden Härnösand Kramfors",
    "Överförmyndarnämnden Härnösands-Kramfors", "Överförmyndarnämnden Härnösand - Kramfors", "Överförmyndarnämnden"])
def test_beslutsrubrikens_varianter(namn):
    assert _beslutsrubrik(f"{namn} beslut")
    assert _beslutar(f"{namn} beslutar")
    assert not _beslutsrubrik(f"{namn} sammanträdesdatum 2027")


def test_sekretess_med_kommunens_rubrik_och_aldrig_nar_det_finns_beslut():
    assert _sekretess(["Ansökan om uttag", "Ärendet omfattas av sekretess"]) == 1
    assert _sekretess(["Ärendet omfattas av sekretess"]) == 1
    assert _sekretess(["Ansökan om uttag", "Ärendet omfattas av sekretess",
                       "Överförmyndarnämnden Härnösand-Kramfors beslutar", "att bevilja ansökan"]) is None
    assert _sekretess(["Policy för sekretess"]) is None


# Kallelser och sammanträdesplan


def test_sammantradesplanen_2027_och_kallelserna():
    p = tolka_sida("OFN", "https://harnosand.se/x.html", sidan("OFN"))
    assert (p.ar, p.fel) == ([2027], [])
    assert len(p.rader) == 11 and {(r.starttid, r.status) for r in p.rader} == {("09:30", "planerat")}

    lista = las(inspelad("Kallelse_verf_rmyndarn_mnden_H_rn_sand_Kramfors_2026_12_18"), "OFN")
    assert lista.status == "last" and lista.punkter
    # Den äldre listan har inga paragrafnummer och läses inte.
    assert las(inspelad("Kallelse_verf_rmyndarn_mnden_H_rn_sand_Kramfors_2026_03_27"), "OFN").punkter == ()


# API:t


@pytest.fixture
def api(database_url: str, google, monkeypatch) -> TestClient:
    monkeypatch.setenv("KOMMUNKOLLEN_IDAG", "2026-11-20")
    kallor = [*(Protokollkalla(o, urval=2, anrop_per_sekund=None) for o in ("OFN", "VAL")),
              Sammantradesplaner(anrop_per_sekund=None)]
    a = Klient(skapa_app(database_url, google, kallor=kallor, anonym_lasning=True))
    logga_in(a, "redaktor")
    svar = a.post("/api/insamlingar")
    assert svar.json()["status"] == "lyckad", svar.text
    logga_in(a, None)
    return a


def test_ofn_raknas_inte_i_summor_men_gar_att_valja(api):
    alla = api.get("/api/statistik/behandlingar").json()
    assert {r["organ"]["id"] for r in alla["rader"]} == {"VAL"}
    assert alla["utanfor"] == [{"id": "OFN", "namn": "Överförmyndarnämnden"}]
    assert alla["tillgangliga_ar"][0] == 2022
    ofn = api.get("/api/statistik/behandlingar", params={"organ": "OFN"}).json()
    assert ofn["utanfor"] == []
    assert ofn["summa"]["sammantraden"] == 8

    # Listan bakom en siffra räknar likadant.
    for q in ({}, {"organ": "OFN"}):
        svar = alla if not q else ofn
        for typ, antal in svar["summa"]["antal"].items():
            rader = api.get(f"/api/statistik/behandlingar/{typ}", params=q).json()
            assert len(rader) == antal, (typ, q)

    t = api.get("/api/topplistor", params={"ar": 2026}).json()
    assert t["utanfor"] == alla["utanfor"] and t["underlag"]["sammantraden"] == 1
    v = api.get("/api/voteringar", params={"organ": "alla"}).json()
    assert v["utanfor"] == alla["utanfor"]
    assert api.get("/api/voteringar", params={"organ": "OFN"}).json()["utanfor"] == []
    for sida in ("motioner", "aterkommande"):
        assert api.get(f"/api/statistik/{sida}").json()["utanfor"] == alla["utanfor"]
        assert api.get(f"/api/statistik/{sida}", params={"organ": "OFN"}).json()["utanfor"] == []


def test_sekretess_i_api_och_i_fingeravtrycket(api, database_url):
    [s] = [x for x in api.get("/api/sammantraden", params={"organ": "OFN"}).json() if x["datum"] == "2025-09-26"]
    per = {b["paragraf"]: b for b in api.get(f"/api/sammantraden/{s['id']}").json()["behandlingar"]}
    assert (per[59]["sekretess"], per[59]["beslut"]) == (True, None)
    assert "sekretess" not in per[63]
    assert api.get(f"/api/sammantraden/{s['id']}/behandlingar/59").json()["sekretess"] is True

    # Kolumnen ändrar fingeravtrycket bara när den är satt.
    with psycopg.connect(database_url, row_factory=psycopg.rows.dict_row) as conn:
        fore = protokollgranskning.fingeravtryck(conn, s["id"], skal=True)
        conn.execute("UPDATE behandling SET sekretess = false WHERE sammantrade_id = %s", (s["id"],))
        assert protokollgranskning.fingeravtryck(conn, s["id"], skal=True) != fore


def test_kalendern_har_ofn_med_eget_flode_och_val_utan(api):
    k = api.get("/api/kalender").json()
    floden = {f["organ"]: f["flode"] for f in k["floden"]}
    assert floden["OFN"] == "overformyndarnamnden" and floden["VAL"] is None
    ofn = [h for h in k["handelser"] if h["organ"]["id"] == "OFN" and h["datum"] > "2027"]
    assert len(ofn) == 11
    assert {(h["starttid"], h["sluttid"], h["sluttid_ungefarlig"]) for h in ofn} == {("09:30", "12:00", True)}

    eget = api.get("/kalender/overformyndarnamnden.ics").text
    alla = api.get("/kalender/alla.ics").text
    assert eget.count("BEGIN:VEVENT") >= 11
    assert "Överförmyndarnämnden – sammanträde" in alla and "Valnämnden – sammanträde" in alla
    assert api.get("/kalender/valnamnden.ics").status_code == 404
    [val] = [h for h in k["handelser"] if h["organ"]["id"] == "VAL" and h["datum"] == "2026-09-16"]
    svar = api.get(f"/kalender/sammantraden/{val['id']}.ics")
    assert svar.headers["content-disposition"] == 'attachment; filename="val-2026-09-16.ics"'


def test_diarienummer_hor_till_namndens_egen_serie():
    # Samma nummer i olika organ är olika ärenden.
    assert serie("OFN", "2025-000002") == "OFN" and serie("VAL", "2025-000002") == "VAL"
    assert serie("KS", "2025-000002") == "KS"
