"""Budgetdebatten i kommunfullmäktige 2026-12-14 § 229, med egna rubriker för anföranden och yrkanden (#366).

`kf-2026-12-14-par-229-urval.pdf` är första sidan och sidorna 31–33 ur protokollet, med hela beslutet, debatten,
propositionsordningen och reservationerna.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pytest
from conftest import Klient, skapa_app
from test_sammantradesplaner import kor

from app import db
from app.budgetforslag import _forslagets_yrkanden, koppling
from app.protokolltolkning import _beslutstext, _sektioner, _yrkanden, tolka
from app.sources.base import Dokument, Hamtning

PDF = Path(__file__).parent / "fixtures" / "protokoll" / "kf-2026-12-14-par-229-urval.pdf"

S_OCH_M = [("Jonas Bergström", "S"), ("Eva-Clara Viklund", "M")]
YRKANDEN = [
    (S_OCH_M, "majoritetens Årsplan 2027."),
    ([("Helena Elfvendal", "MP")], "Miljöpartiets Årsplan 2027."),
    ([("Johan Wester", "C")], "Centerpartiets budgetförslag."),
    ([("Emil Karlsson", "V")], "Miljöpartiets Årsplan 2027 med ändringen"),
    ([("Olle Löfgren", "L")], "majoritetens Årsplan 2027."),
    # Under debatten. "Årplan" är felskrivet i protokollet.
    ([("Osman Saidabdala", "S")], "majoritetens Årplan 2027."),
    ([("Christina Lindberg", "C"), ("Per-Eric Norberg", "C")], "Centerpartiets budgetförslag."),
    ([("Hans Rosengren", "S")], "majoritetens Årsplan 2027."),
    ([("Helena Elfvendal", "MP")], "miljöpartiets budgetförslag och ett tillägg att avsätta 1,2 miljoner för "
                                   "subventionerade busskort för barn och unga."),
]


@pytest.fixture(scope="module")
def par_229():
    [b] = [b for b in tolka(PDF.read_bytes(), "KF").behandlingar if b.paragraf == 229]
    return b


def test_beslutet_slutar_vid_debattens_forsta_rubrik(par_229):
    rader = par_229.beslut.split("\n")
    assert rader[:2] == ["Kommunfullmäktige beslutar", "att anta majoritetens Årsplan 2027,"]
    assert len(rader) == 9 and all(r.startswith("att ") for r in rader[1:])
    assert rader[-1].endswith("förfaller till betalning under 2027.")


def test_yrkandena_lases_ur_bada_avsnitten_i_protokollets_ordning(par_229):
    assert [(y.personer, y.inledning.split("yrkar bifall till ")[1]) for y in par_229.yrkanden] == YRKANDEN


def test_punktlistan_hor_till_vansterpartiets_yrkande(par_229):
    assert {y.personer[0]: y.att_satser for y in par_229.yrkanden if y.att_satser} == {("Emil Karlsson", "V"): [
        "att tillsätta en utredning att ta bort delade turer inom vård och omsorg",
        "att finansiera skolfrukost genom att flytta 10 miljoner från cykel infrastruktur till skolfrukost",
        "att kompetenshöjande insatser utförs för personal vid krig och kris",
    ]}


def test_yttrande_utan_yrkande_ar_inget_yrkande(par_229):
    # Sverigedemokraterna "tolererar" majoritetens budget och Norrlandspartiet yttrar sig bara.
    assert {parti for y in par_229.yrkanden for _, parti in y.personer} == {"S", "M", "MP", "C", "V", "L"}
    assert not [y for y in par_229.yrkanden if "tolererar" in y.text or "i ärendet" in y.text]


def test_fyra_partier_reserverar_sig(par_229):
    assert [({p for _, p in r.personer}, len(r.personer)) for r in par_229.reservationer] == [
        ({"MP"}, 5), ({"C"}, 3), ({"V"}, 3), ({"NP"}, 3)]
    mp, c, v, np = (r.text for r in par_229.reservationer)
    assert mp.endswith("Miljöpartiets förslag till budget och tilläggsyrkande.")
    assert c.endswith("Centerpartiets förslag till årsplan och budget.")
    assert v.endswith("Miljöpartiets förslag till budget med Vänsterpartiets tilläggsyrkande.")
    assert np.endswith("reserverar sig mot beslutet.")


def test_propositionsordningen_ar_oforandrad(par_229):
    assert par_229.propositionsordning.startswith("Ordföranden finner att det finns fyra förslag till beslut")
    assert par_229.voteringar == []


@pytest.mark.parametrize("rubrik", ["Partiernas inledande anföranden och yrkanden", "Yttranden under debatten",
                                    "Yrkanden under debatten"])
def test_varje_rubrik_avslutar_beslutet(rubrik):
    kropp = ["Kommunfullmäktige beslutar", "att anta budgeten.", rubrik, "Anna Ek (S) yttrar sig och yrkar bifall."]
    assert _beslutstext(kropp) == "Kommunfullmäktige beslutar\natt anta budgeten."
    assert ("yrkande" in _sektioner(kropp)) == ("yrkanden" in rubrik.lower())


def test_yttrar_sig_som_radbryts_efter_en_punktlista():
    y = _yrkanden(["Anna Ek (S) yrkar bifall med ändringen", "• att bygga en bro", "Bo Berg (NorrP) och Cia Dal",
                   "(M) yttrar sig i ärendet.", "Eva Falk (C) yttrar sig och föreslår avslag."])
    assert [(x.personer, x.att_satser) for x in y] == [
        ([("Anna Ek", "S")], ["att bygga en bro"]), ([("Eva Falk", "C")], [])]


def _yrkandelista(b) -> list[dict]:
    return [{"text": y.text, "personer": [{"namn": n, "parti": p} for n, p in y.personer]} for y in b.yrkanden]


@pytest.mark.parametrize("partier, namn", [
    (["M", "S"], ["Jonas Bergström", "Eva-Clara Viklund", "Olle Löfgren", "Hans Rosengren"]),
    (["C"], ["Johan Wester", "Christina Lindberg", "Per-Eric Norberg"]),
    # Vänsterpartiet yrkar bifall med en ändring, och Miljöpartiets andra yrkande har ett tillägg.
    (["MP"], ["Helena Elfvendal"]),
    (["V"], ["Emil Karlsson"]),
    (["SD"], []),
])
def test_yrkandena_vid_partiernas_budgetforslag(par_229, partier, namn):
    valda = _forslagets_yrkanden(_yrkandelista(par_229), partier)
    # Osman Saidabdala yrkar bifall till "majoritetens Årplan", som är felskrivet men samma förslag.
    assert [p["namn"] for y in valda for p in y["personer"] if p["namn"] != "Osman Saidabdala"] == namn
    assert ("Osman Saidabdala" in str(valda)) == (partier == ["M", "S"])


class Kalla:
    id, titel, url, anrop_per_sekund = "test-kf", "Kommunfullmäktige (test)", "https://harnosand.se", None

    def hamta(self, client: httpx.Client, sedan) -> Hamtning:
        h = Hamtning()
        namn = "Protokoll kommunfullmäktige 2026-12-14.pdf"
        h.dokument.append(Dokument(f"https://harnosand.se/download/x/{namn}", namn, "protokoll", "KF", PDF.read_bytes()))
        return h


def test_paragrafen_och_budgetforslaget_visar_yrkandena(database_url, google):
    api = Klient(skapa_app(database_url, google, kallor=[Kalla()], anonym_lasning=True))
    kor(api)
    [s] = api.get("/api/sammantraden?organ=KF").json()
    b = api.get(f"/api/sammantraden/{s['id']}/behandlingar/229").json()
    assert [[(p["namn"], p["parti"]) for p in y["personer"]] for y in b["yrkanden"]] == [p for p, _ in YRKANDEN]
    assert "yrkar" not in b["beslut"]
    assert len(b["reservationer"]) == 4
    with db.connect(database_url) as conn:
        k = koppling(conn, {"organ": "KF", "datum": date(2026, 12, 14), "paragraf": 229}, ["M", "S"])
    assert k["hittad"] and k["sammantrade_id"] == s["id"]
    assert [(p["namn"], p["parti"]) for p in k["yrkanden"][0]["personer"]] == S_OCH_M
    assert len(k["yrkanden"]) == 4
