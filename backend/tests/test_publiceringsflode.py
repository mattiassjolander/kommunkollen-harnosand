"""Publiceringsflödet (#330): en utgivare godkänner den version som hen såg, och alla typer går samma väg.

Samma tester körs mot alla tio typerna. `TYPER` har för varje typ ett utkast, hur det ändras på riktigt (av en
redaktör, en inläsning eller insamlingen) och adressen till stegen. Klienten är den vanliga TestClient, så varje test
anger själv vilken version utgivaren såg.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone

import pytest
from conftest import skapa_app
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb
from test_behandlingar import behandling, sammantrade
from test_budgetforslag import FIXTURER
from test_budgetforslag import las_in as las_in_budget
from test_revisionsanalys import UNDERLAG, granskning
from test_revisionsanalys import las_in as las_in_revisionsanalys

from app import (
    artikellankar, budgetforslag, db, ledamoter, motstridigheter, partitillhorighet, planforutsattningar, processer,
    publicering, rattelser, revisionsanalys, sammansattning, uppfoljning,
)

REDAKTOR = "test-redaktor@kommunkollen.test"
UTGIVARE = "test-utgivare@kommunkollen.test"
BADA = "test-redaktor+utgivare@kommunkollen.test"
ANDRAD = "Uppgiften har ändrats sedan du öppnade den. Läs igenom den igen."
NU = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
MOT = {"motivering": "Uppgiften är fel."}


@pytest.fixture
def api(database_url: str, google) -> TestClient:
    return TestClient(skapa_app(database_url, google, kallor=[], anonym_lasning=True))


@pytest.fixture
def conn(database_url: str):
    """En anslutning vid sidan av API:t. Testet committar själv."""
    with db.connect(database_url) as c:
        yield c


def logga_in(api: TestClient, roll: str) -> None:
    api.post("/api/auth/logga-ut")
    assert api.post(f"/api/auth/test/{roll}").status_code == 200


# Typerna


def _mote(conn) -> int:
    s = sammantrade(conn, "KF", date(2026, 6, 15))
    behandling(conn, s, 109, "Planprogram", "Kommunfullmäktige beslutar att anta planprogrammet.")
    return s


def _person(conn, namn: str = "Anna Berg") -> int:
    ledamoter.registrera(conn, [namn])
    return ledamoter.personer_for(conn, [namn])[namn]


def _rattelse(conn, redaktor: str) -> int:
    return rattelser.skapa(conn, {"objekt": "behandling", "sammantrade_id": _mote(conn), "paragraf": 109,
                                  "falt": "rubrik", "nytt": "Planprogram Skeppsbron", "motivering": "Se sidan 12.",
                                  "felet_i": "inlasningen"}, redaktor)["id"]


def _lank(conn, redaktor: str) -> int:
    return artikellankar.skapa(conn, {"sammantrade_id": _mote(conn), "paragraf": 109, "url": "https://tidning.se/1",
                                      "titel": "Artikel", "kalla": "Tidningen", "datum": "2026-06-16"},
                               redaktor, date(2026, 11, 20))["id"]


def _period(conn, redaktor: str, namn: str = "Anna Berg") -> int:
    return partitillhorighet.skapa(conn, {"ledamot_id": _person(conn, namn), "parti": "S", "fran": "2026-01-01",
                                          "till": None, "motivering": "Enligt protokollen."}, redaktor)["id"]


def _personuppgift(conn, redaktor: str) -> int:
    return sammansattning.skapa_uppgift(conn, {"ledamot_id": _person(conn), "kon": "K", "fodelsear": 1970,
                                               "kalla": "Kommunens webbplats"}, redaktor)["id"]


def _budgetforslag(conn, redaktor: str) -> int:
    [plan] = planforutsattningar.las_excel(FIXTURER / planforutsattningar.FILNAMN, 2027)
    nyckeltal = {(2027, ""): planforutsattningar.nyckeltal(plan.uppgifter)}
    f = next(f for f in budgetforslag.las_mapp(FIXTURER, nyckeltal) if f.nyckel == "L")
    budgetforslag.las_in(conn, [f], redaktor, NU)
    return budgetforslag.lista(conn)[0]["id"]


def _andra_budgetforslag(conn, id_: int) -> None:
    markor = budgetforslag.las(conn, id_)["versionsmarkor"]
    budgetforslag.andra(conn, id_, {"anmarkning": "Rättad.", "versionsmarkor": markor}, REDAKTOR, NU)


def _planer(conn, redaktor: str, skattesats: float | None = None) -> int:
    [p] = planforutsattningar.las_excel(FIXTURER / planforutsattningar.FILNAMN, 2027)
    if skattesats:
        p.uppgifter["skattesats"]["procent"] = skattesats
    planforutsattningar.las_in(conn, [p], redaktor, NU)
    return planforutsattningar.lista(conn)[0]["id"]


def _uppfoljning(conn, redaktor: str, prognos: float | None = None) -> int:
    [u] = uppfoljning.las_mapp(FIXTURER)
    if prognos:
        u.uppgifter["resultat"]["prognos"]["mnkr"] = prognos
    uppfoljning.las_in(conn, [u], redaktor, NU)
    return uppfoljning.lista(conn)[0]["id"]


def _dokument(conn) -> int:
    d = conn.execute(
        "INSERT INTO styrande_dokument (sitevision_id, url, filnamn, titel, kategorier, forst_sedd, senast_sedd) "
        "VALUES ('18.abc', 'https://harnosand.se/r.pdf', 'r.pdf', 'Reglemente', %s, %s, %s) RETURNING id",
        ([motstridigheter.OMFANG[0]], NU, NU)).fetchone()["id"]
    conn.execute(
        "INSERT INTO styrande_dokument_version (dokument_id, version, url, sha256, storlek, innehall, hamtad, sidor, "
        "dokumentinformation) VALUES (%s, 1, 'https://harnosand.se/r.pdf', 'x', 1, 'x', %s, %s, %s)",
        (d, NU, ["Kallelsen skickas fem dagar före. Protokollet justeras av ordföranden."], Jsonb({})))
    return d


def _motstridighet(conn, redaktor: str) -> int:
    _dokument(conn)
    motstridigheter.las_in(conn, {"motstridigheter": [{
        "typ": "felaktig_hanvisning", "forklaring": "Reglementet hänvisar till kapitel 9.",
        "citat": [{"dokument": "18.abc", "sida": 1, "text": "Kallelsen skickas fem dagar före."}],
        "uppgift": {"text": "Reglementet har kapitel 1–8.", "dokument": "18.abc", "sida": 1}}]}, redaktor, NU)
    return motstridigheter.forslag(conn)["forslag"][0]["id"]


def _andra_motstridighet(conn, id_: int) -> None:
    """Dokumentet har fått en ny version."""
    d = conn.execute("SELECT dokument_ids FROM motstridighet WHERE id = %s", (id_,)).fetchone()["dokument_ids"][0]
    motstridigheter.markera_andrat(conn, d, date(2026, 11, 20))


def _steg(vad: str) -> dict:
    return {"aktor": "Ordföranden", "vem": "Ordföranden", "vad": vad, "overgangar": [],
            "kalla": {"dokument": "18.abc", "sida": 1, "paragraf": "§ 13", "text": "Kallelsen skickas fem dagar före."}}


def _las_in_steg(conn, redaktor: str, *vad: str) -> dict:
    return processer.las_in(conn, {"processer": [{"process": "Kallelse", "steg": [_steg(v) for v in vad]}]}, redaktor, NU)


def _process(conn, redaktor: str) -> int:
    _dokument(conn)
    pid = processer.lagg_till(conn, {"namn": "Kallelse"}, redaktor, NU)["id"]
    _las_in_steg(conn, redaktor, "Skickar kallelsen.")
    return pid


def _revisionsanalys(conn, redaktor: str) -> int:
    granskning(conn)
    las_in_revisionsanalys(conn, redaktor=redaktor)
    return revisionsanalys.redaktionen(conn)["analyser"][0]["id"]


@dataclass(frozen=True)
class Typ:
    flode: publicering.Flode
    vag: str
    skapa: Callable  # (conn, redaktör) → id för ett utkast
    andra: Callable  # (conn, id): innehållet ändras, av redaktören, en inläsning eller insamlingen


TYPER = {t.flode.tabell: t for t in (
    Typ(rattelser.FLODE, "rattelser", _rattelse,
        lambda c, i: rattelser.andra(c, i, {"nytt": "Planprogram Hamnen"}, REDAKTOR)),
    # En länk och en personuppgift ändras inte i gränssnittet, men kan ändras av en rättelse i databasen.
    Typ(artikellankar.FLODE, "artikellankar", _lank,
        lambda c, i: c.execute("UPDATE artikellank SET titel = 'En annan artikel' WHERE id = %s", (i,))),
    Typ(partitillhorighet.FLODE, "partitillhorighet", _period,
        lambda c, i: partitillhorighet.andra(c, i, {"till": "2026-06-30"}, REDAKTOR)),
    Typ(sammansattning.FLODE, "sammansattning/uppgifter", _personuppgift,
        lambda c, i: c.execute("UPDATE personuppgift SET fodelsear = 1971 WHERE id = %s", (i,))),
    Typ(budgetforslag.FLODE, "budgetforslag", _budgetforslag, _andra_budgetforslag),
    Typ(planforutsattningar.FLODE, "planforutsattningar", _planer, lambda c, i: _planer(c, REDAKTOR, 23.99)),
    Typ(uppfoljning.FLODE, "uppfoljning", _uppfoljning, lambda c, i: _uppfoljning(c, REDAKTOR, -1.5)),
    Typ(motstridigheter.FLODE, "motstridigheter", _motstridighet, _andra_motstridighet),
    Typ(processer.FLODE, "processer", _process, lambda c, i: _las_in_steg(c, REDAKTOR, "Skickar den digitalt.")),
    Typ(revisionsanalys.FLODE, "revision/analyser", _revisionsanalys,
        lambda c, i: las_in_revisionsanalys(c, {"analyser": [UNDERLAG["fil"]["analyser"][0] | {"sammanfattning": None}]})),
)}


@pytest.fixture(params=TYPER, ids=str)
def typ(request) -> Typ:
    return TYPER[request.param]


def sista(typ: Typ) -> str:
    return "avvisning" if typ.flode.avvisas else "kassering"


def raden(conn, typ: Typ, id_: int) -> dict:
    conn.rollback()  # se det som API:t har skrivit
    return conn.execute(f"SELECT *, {typ.flode.markor()} AS versionsmarkor FROM {typ.flode.tabell} WHERE id = %s",
                        (id_,)).fetchone()


def status(conn, typ: Typ, id_: int) -> str:
    return raden(conn, typ, id_)["status"]


def oppna(conn, typ: Typ, id_: int) -> dict:
    """Sparar det testet har gjort och ger det som utgivaren skickar tillbaka."""
    conn.commit()
    return {"versionsmarkor": raden(conn, typ, id_)["versionsmarkor"]}


def steg(api: TestClient, typ: Typ, id_: int, namn: str, data: dict | None):
    return api.post(f"/api/{typ.vag}/{id_}/{namn}", json=data)


# Felet i issuen


def test_ett_utkast_som_andras_efter_lasningen_godkanns_inte(api, database_url, monkeypatch, capsys):
    """Före #330 gick godkännandet igenom: utgivaren läste en version och granskade en annan."""
    las_in_budget(database_url, monkeypatch, capsys)
    logga_in(api, "redaktor")
    last = next(f for f in api.get("/api/budgetforslag?status=utkast").json() if f["nyckel"] == "L")
    markor = {"versionsmarkor": last["versionsmarkor"]}
    svar = api.patch(f"/api/budgetforslag/{last['id']}", json={"anmarkning": "Ändrad efter läsningen."} | markor)
    assert svar.status_code == 200, svar.text

    logga_in(api, "utgivare")
    svar = api.post(f"/api/budgetforslag/{last['id']}/granskning", json=markor)
    assert (svar.status_code, svar.json()) == (409, {"detail": ANDRAD, "kod": "andrad"})


# Samma regler för alla typer


def test_vagen_fran_utkast_till_aterkallad(api, conn, typ):
    id_ = typ.skapa(conn, REDAKTOR)
    sedd = oppna(conn, typ, id_)
    logga_in(api, "utgivare")
    for namn, efter in (("granskning", "granskad"), ("publicering", "publicerad")):
        svar = steg(api, typ, id_, namn, sedd)
        assert svar.status_code == 200, svar.text
        assert status(conn, typ, id_) == efter
        # Ett steg ändrar inte innehållet, så samma markör gäller för nästa.
        assert svar.json()["versionsmarkor"] == sedd["versionsmarkor"]
    rad = raden(conn, typ, id_)
    assert (rad["granskad_av"], rad["publicerad_av"]) == (UTGIVARE, UTGIVARE) and rad["publicerad"] >= rad["granskad"]
    assert steg(api, typ, id_, "aterkallelse", sedd | MOT).status_code == 200
    rad = raden(conn, typ, id_)
    assert (rad["status"], rad["aterkallad_av"], rad["aterkallelse"]) == ("aterkallad", UTGIVARE, MOT["motivering"])


def test_ingen_godkanner_sitt_eget(api, conn, typ):
    id_ = typ.skapa(conn, BADA)
    sedd = oppna(conn, typ, id_)
    logga_in(api, "redaktor+utgivare")
    svar = steg(api, typ, id_, "granskning", sedd)
    assert (svar.status_code, svar.json()["detail"]) == (403, typ.flode.texter.egen)
    logga_in(api, "utgivare")
    assert steg(api, typ, id_, "granskning", sedd).status_code == 200
    logga_in(api, "redaktor+utgivare")
    assert steg(api, typ, id_, "publicering", sedd).status_code == 403
    assert status(conn, typ, id_) == "granskad"
    # Att kassera är inget godkännande.
    assert steg(api, typ, id_, sista(typ), sedd | MOT).status_code == 200


def test_fel_status_nekas(api, conn, typ):
    id_ = typ.skapa(conn, REDAKTOR)
    sedd = oppna(conn, typ, id_)
    logga_in(api, "utgivare")

    def nekas(*stegen: str) -> None:
        for namn in stegen:
            svar = steg(api, typ, id_, namn, sedd | MOT)
            assert svar.status_code == 409 and "kod" not in svar.json(), (namn, svar.text)

    nekas("publicering", "aterkallelse")
    assert steg(api, typ, id_, "granskning", sedd).status_code == 200
    nekas("granskning", "aterkallelse")
    assert steg(api, typ, id_, "publicering", sedd).status_code == 200
    nekas("granskning", "publicering", sista(typ))
    assert status(conn, typ, id_) == "publicerad"


def test_en_uppgift_som_inte_finns(api, typ):
    logga_in(api, "utgivare")
    for namn in ("granskning", "publicering", "aterkallelse", sista(typ)):
        assert steg(api, typ, 4711, namn, {"versionsmarkor": "x"} | MOT).status_code == 404


def test_en_andrad_uppgift_nekas_i_alla_steg_och_galler_efter_ny_lasning(api, conn, typ):
    id_ = typ.skapa(conn, REDAKTOR)
    gammal = oppna(conn, typ, id_)
    typ.andra(conn, id_)
    ny = oppna(conn, typ, id_)
    assert ny != gammal
    logga_in(api, "utgivare")

    def nekas(*stegen: str) -> None:
        for namn in stegen:
            svar = steg(api, typ, id_, namn, gammal | MOT)
            assert (svar.status_code, svar.json()) == (409, {"detail": ANDRAD, "kod": "andrad"}), namn

    nekas("granskning", sista(typ))
    assert status(conn, typ, id_) == "utkast"
    assert steg(api, typ, id_, "granskning", ny).status_code == 200
    nekas("publicering", sista(typ))
    assert steg(api, typ, id_, "publicering", ny).status_code == 200
    nekas("aterkallelse")
    assert status(conn, typ, id_) == "publicerad"


@pytest.mark.parametrize("data", [None, {}, {"versionsmarkor": None}, {"versionsmarkor": ""}, {"versionsmarkor": 1}])
def test_en_saknad_markor_nekas_med_ett_begripligt_besked(api, conn, typ, data):
    """Det en webbläsare med den gamla klienten skickar: inget innehåll, eller bara motiveringen."""
    id_ = typ.skapa(conn, REDAKTOR)
    sedd = oppna(conn, typ, id_)
    logga_in(api, "utgivare")

    def nekas(namn: str, d: dict | None) -> None:
        svar = steg(api, typ, id_, namn, d)
        assert svar.status_code == 422 and "Ladda om sidan" in svar.json()["detail"], (namn, svar.text)

    nekas("granskning", data)
    nekas(sista(typ), (data or {}) | MOT)
    assert steg(api, typ, id_, "granskning", sedd).status_code == 200
    nekas("publicering", data)
    assert steg(api, typ, id_, "publicering", sedd).status_code == 200
    nekas("aterkallelse", (data or {}) | MOT)


def test_saknad_motivering_nekas(api, conn, typ):
    id_ = typ.skapa(conn, REDAKTOR)
    sedd = oppna(conn, typ, id_)
    logga_in(api, "utgivare")
    for tom in ({}, {"motivering": "  "}):
        svar = steg(api, typ, id_, sista(typ), sedd | tom)
        assert svar.status_code == 422 and svar.json()["detail"].startswith("Ange varför"), svar.text
    assert steg(api, typ, id_, "granskning", sedd).status_code == 200
    assert steg(api, typ, id_, "publicering", sedd).status_code == 200
    svar = steg(api, typ, id_, "aterkallelse", sedd)
    assert svar.status_code == 422 and svar.json()["detail"].startswith("Ange varför"), svar.text
    assert status(conn, typ, id_) == "publicerad"


# Samtidigt, med två databasanslutningar


def samtidigt(database_url: str, conn, forst: Callable, sedan: Callable) -> tuple[object, object]:
    """Kör `sedan` på en egen anslutning medan `forst` har gjort sitt men inte committat, och väntar tills `sedan`
    står i kö. Ger båda resultaten, där ett fel hos `sedan` är resultatet."""
    ut: list = []

    def andra() -> None:
        with db.connect(database_url) as c:
            try:
                ut.append(sedan(c))
            except Exception as e:  # noqa: BLE001 – testet kontrollerar felet
                c.rollback()
                ut.append(e)

    with db.connect(database_url) as c1:
        resultat = forst(c1)
        trad = threading.Thread(target=andra)
        trad.start()
        vantade = False
        for _ in range(1000):
            conn.rollback()
            vantade = conn.execute("SELECT 1 FROM pg_stat_activity WHERE datname = current_database() "
                                   "AND wait_event_type = 'Lock'").fetchone() is not None
            if vantade or not trad.is_alive():
                break
            trad.join(0.01)
        c1.commit()
    trad.join(30)
    assert vantade, f"den andra väntade inte på den första: {ut}"
    assert not trad.is_alive()
    return resultat, ut[0]


@pytest.mark.parametrize("namn", ["granska", "publicera"])
def test_tva_samtidiga_godkannanden(database_url, conn, typ, namn):
    id_ = typ.skapa(conn, REDAKTOR)
    sedd = oppna(conn, typ, id_)
    if namn == "publicera":
        typ.flode.granska(conn, id_, sedd, UTGIVARE)
        conn.commit()
    gor = getattr(typ.flode, namn)
    forst, sedan = samtidigt(database_url, conn, lambda c: gor(c, id_, sedd, UTGIVARE),
                             lambda c: gor(c, id_, sedd, "en-annan@kommunkollen.test"))
    assert forst["id"] == id_
    # API:t svarar 409 på en Konflikt (se test_fel_status_nekas).
    assert isinstance(sedan, publicering.Konflikt) and not isinstance(sedan, publicering.Andrad), sedan
    assert raden(conn, typ, id_)["granskad_av" if namn == "granska" else "publicerad_av"] == UTGIVARE


def test_en_andring_som_pagar_under_godkannandet_upptacks(database_url, conn, typ):
    """Godkännandet väntar på ändringen och jämför med det som då står där."""
    id_ = typ.skapa(conn, REDAKTOR)
    sedd = oppna(conn, typ, id_)
    _, sedan = samtidigt(database_url, conn, lambda c: typ.andra(c, id_),
                         lambda c: typ.flode.granska(c, id_, sedd, UTGIVARE))
    assert isinstance(sedan, publicering.Andrad), sedan
    assert status(conn, typ, id_) == "utkast"


# En inläsning


def _mapp(tmp_path, andra: bool):
    mapp = tmp_path / ("andrad" if andra else "samma")
    shutil.copytree(FIXTURER, mapp)
    if andra:
        fil = mapp / "2027" / "budget.json"
        d = json.loads(fil.read_text(encoding="utf-8"))
        d["forslag"]["L.pdf"]["anmarkning"] = "Filen är rättad."
        fil.write_text(json.dumps(d), encoding="utf-8")
    return mapp


def test_en_inlasning_som_andrar_utkastet_ogiltigforklarar_det_utgivaren_oppnade(api, database_url, monkeypatch, capsys,
                                                                                  tmp_path):
    las_in_budget(database_url, monkeypatch, capsys)
    logga_in(api, "utgivare")
    last = {f["nyckel"]: f for f in api.get("/api/budgetforslag?status=utkast").json()}

    def granska(nyckel: str):
        f = last[nyckel]
        return api.post(f"/api/budgetforslag/{f['id']}/granskning", json={"versionsmarkor": f["versionsmarkor"]})

    # Samma filer igen ändrar inget, så det utgivaren öppnade gäller.
    assert "0 uppdaterade, 4 oförändrade" in las_in_budget(database_url, monkeypatch, capsys, _mapp(tmp_path, False))
    svar = granska("M")
    assert svar.status_code == 200, svar.text

    assert "1 uppdaterade, 3 oförändrade" in las_in_budget(database_url, monkeypatch, capsys, _mapp(tmp_path, True))
    svar = granska("L")
    assert (svar.status_code, svar.json()["kod"]) == (409, "andrad")
    # De andra förslagen i samma inläsning ändrades inte.
    svar = granska("SD")
    assert svar.status_code == 200, svar.text


@pytest.mark.parametrize("tabell", ["planforutsattningar", "uppfoljning", "motstridighet", "process"])
def test_en_inlasning_utan_andring_behaller_markoren(conn, tabell):
    typ = TYPER[tabell]
    id_ = typ.skapa(conn, REDAKTOR)
    sedd = oppna(conn, typ, id_)
    if tabell == "process":
        assert _las_in_steg(conn, REDAKTOR, "Skickar kallelsen.") == {"nya": 0, "oforandrade": 1}
    elif tabell == "motstridighet":
        assert motstridigheter.foresla_kandidater(conn, date(2026, 11, 20), NU) == 0
    else:
        assert typ.skapa(conn, REDAKTOR) == id_
    assert oppna(conn, typ, id_) == sedd


def test_en_inlasning_skriver_inte_over_ett_samtidigt_godkannande(database_url, conn):
    """Inläsningen väntar på publiceringen och ger ett nytt utkast, i stället för att göra det publicerade till utkast."""
    typ = TYPER["uppfoljning"]
    id_ = typ.skapa(conn, REDAKTOR)
    sedd = oppna(conn, typ, id_)
    typ.flode.granska(conn, id_, sedd, UTGIVARE)
    conn.commit()
    samtidigt(database_url, conn, lambda c: typ.flode.publicera(c, id_, sedd, UTGIVARE),
              lambda c: _uppfoljning(c, REDAKTOR, -1.5))
    assert status(conn, typ, id_) == "publicerad"
    assert [(u["id"] == id_, u["status"]) for u in uppfoljning.lista(conn)] == [(False, "utkast"), (True, "publicerad")]


def test_processens_steg_och_overgangar_ingar_men_inte_stegens_id(conn):
    typ = TYPER["process"]
    pid = typ.skapa(conn, REDAKTOR)
    _las_in_steg(conn, REDAKTOR, "Ett.", "Två.")
    sedd = oppna(conn, typ, pid)
    forsta, andra = [r["id"] for r in conn.execute("SELECT id FROM process_steg ORDER BY ordning")]
    conn.execute("INSERT INTO process_overgang (fran_steg, till_steg) VALUES (%s, %s)", (forsta, andra))
    assert oppna(conn, typ, pid) != sedd
    _las_in_steg(conn, REDAKTOR, "Tre.")
    _las_in_steg(conn, REDAKTOR, "Ett.", "Två.")  # nya id:n, samma innehåll
    assert oppna(conn, typ, pid) == sedd


# Två redaktörer


def _planuppgifter(u: dict, procent: float) -> dict:
    return {"uppgifter": {"skattesats": {"procent": procent, "kalla": ""}, "tabeller": {
        t: [{k: x[k] for k in ("post", "mnkr", "kalla")} for x in poster] for t, poster in u["tabeller"].items()}}}


@pytest.mark.parametrize("tabell, andring", [
    ("budgetforslag", lambda u, n: {"anmarkning": f"Redaktör {n}."}),
    ("planforutsattningar", lambda u, n: _planuppgifter(u, 23.5 + n)),
])
def test_tva_redaktorer_pa_samma_utkast(api, conn, tabell, andring):
    typ = TYPER[tabell]
    id_ = typ.skapa(conn, "en-annan@kommunkollen.test")
    conn.commit()
    logga_in(api, "redaktor")
    adress = f"/api/{typ.vag}/{id_}"
    oppnad = api.get(adress).json()
    markor = {"versionsmarkor": oppnad["versionsmarkor"]}
    sparad = api.patch(adress, json=andring(oppnad, 1) | markor)
    assert sparad.status_code == 200, sparad.text

    svar = api.patch(adress, json=andring(oppnad, 2) | markor)
    assert (svar.status_code, svar.json()) == (409, {"detail": ANDRAD, "kod": "andrad"})
    assert api.get(adress).json() == sparad.json()  # den förstas ändring står kvar
    svar = api.patch(adress, json=andring(oppnad, 2))
    assert svar.status_code == 422 and "Ladda om sidan" in svar.json()["detail"]
    # Efter att ha sett den nya versionen kan den andra redaktören spara.
    svar = api.patch(adress, json=andring(oppnad, 2) | {"versionsmarkor": sparad.json()["versionsmarkor"]})
    assert svar.status_code == 200, svar.text


# Grupper av partitillhörigheter


@pytest.fixture
def batch(conn) -> dict:
    """Tre perioder i en batch: {id, ider, versioner}."""
    rader = partitillhorighet.skapa_batch(conn, {"motivering": "Enligt protokollen.", "perioder": [
        {"ledamot_id": _person(conn, n), "parti": "S", "fran": "2026-01-01", "till": None}
        for n in ("Cecilia Dahl", "Anna Berg", "Bo Ek")]}, REDAKTOR)
    conn.commit()
    return {"id": rader[0]["batch"], "ider": [r["id"] for r in rader],
            "versioner": {str(r["id"]): r["versionsmarkor"] for r in rader}}


def _statusar(conn, batch: dict) -> list[str]:
    conn.rollback()
    return [r["status"] for r in conn.execute(
        "SELECT status FROM partitillhorighet WHERE id = ANY(%s) ORDER BY id", (batch["ider"],))]


def test_en_grupp_med_en_andrad_period_nekas_helt_och_anger_personerna(api, conn, batch):
    adress = f"/api/partitillhorighet/batcher/{batch['id']}"
    cecilia, _, bo = batch["ider"]
    for i in (bo, cecilia):
        partitillhorighet.andra(conn, i, {"till": "2026-06-30"}, REDAKTOR)
    conn.commit()
    logga_in(api, "utgivare")
    svar = api.post(f"{adress}/granskning", json={"versioner": batch["versioner"]})
    assert (svar.status_code, svar.json()) == (
        409, {"detail": f"{ANDRAD} Det gäller Bo Ek och Cecilia Dahl.", "kod": "andrad"})
    assert _statusar(conn, batch) == ["utkast"] * 3

    # Efter en ny läsning gäller godkännandet den nya versionen. Publiceringen kontrolleras på samma sätt.
    nya = {str(p["id"]): p["versionsmarkor"] for p in api.get("/api/partitillhorighet").json()}
    assert api.post(f"{adress}/granskning", json={"versioner": nya}).status_code == 200
    svar = api.post(f"{adress}/publicering", json={"versioner": batch["versioner"]})
    assert (svar.status_code, svar.json()["kod"]) == (409, "andrad")
    assert _statusar(conn, batch) == ["granskad"] * 3
    assert api.post(f"{adress}/publicering", json={"versioner": nya}).status_code == 200
    assert _statusar(conn, batch) == ["publicerad"] * 3


def test_en_grupp_utan_markorer_nekas_och_en_period_som_utgivaren_inte_sag_anges(api, conn, batch):
    adress = f"/api/partitillhorighet/batcher/{batch['id']}/granskning"
    logga_in(api, "utgivare")
    for data in (None, {}, {"versioner": {}}, {"versioner": "x"}):
        svar = api.post(adress, json=data)
        assert svar.status_code == 422 and "Ladda om sidan" in svar.json()["detail"], svar.text
    utan_anna = {i: m for i, m in batch["versioner"].items() if i != str(batch["ider"][1])}
    svar = api.post(adress, json={"versioner": utan_anna})
    assert (svar.status_code, svar.json()["detail"]) == (409, f"{ANDRAD} Det gäller Anna Berg.")
    assert _statusar(conn, batch) == ["utkast"] * 3


def test_en_grupp_dar_en_period_redan_ar_hanterad(api, conn, batch):
    """En period som är granskad för sig, eller borttagen av redaktören, hindrar inte resten."""
    cecilia, anna, bo = batch["ider"]
    partitillhorighet.granska(conn, anna, partitillhorighet.las(conn, anna), UTGIVARE)
    partitillhorighet.ta_bort(conn, bo, REDAKTOR)
    conn.commit()
    logga_in(api, "utgivare")
    adress = f"/api/partitillhorighet/batcher/{batch['id']}"
    svar = api.post(f"{adress}/granskning", json={"versioner": batch["versioner"]})
    assert [p["id"] for p in svar.json()] == [cecilia]
    svar = api.post(f"{adress}/granskning", json={"versioner": batch["versioner"]})
    assert (svar.status_code, svar.json()["detail"]) == (409, "Batchen har inga perioder som är utkast")
    assert api.post("/api/partitillhorighet/batcher/4711/granskning", json={"versioner": {"1": "x"}}).status_code == 404


def test_tva_grupper_med_samma_personer_i_olika_ordning_ger_inget_dodlage(database_url, conn):
    """Grupperna låser personernas alla perioder i id-ordning. Den andra väntar och ser att perioderna överlappar."""
    namn = ["Anna Berg", "Bo Ek"]
    grupper = []
    for b, ordning in enumerate((namn, namn[::-1]), 1):
        ider = [conn.execute(
            "INSERT INTO partitillhorighet (ledamot_id, parti, fran, motivering, status, redaktor, batch) "
            "VALUES (%s, 'S', '2026-01-01', 'm', 'granskad', %s, %s) RETURNING id",
            (_person(conn, n), REDAKTOR, b)).fetchone()["id"] for n in ordning]
        grupper.append({"versioner": {i: partitillhorighet.las(conn, i)["versionsmarkor"] for i in ider}})
    conn.commit()
    forst, sedan = samtidigt(database_url, conn, lambda c: partitillhorighet.publicera_batch(c, 1, grupper[0], UTGIVARE),
                             lambda c: partitillhorighet.publicera_batch(c, 2, grupper[1], UTGIVARE))
    assert [p["status"] for p in forst] == ["publicerad"] * 2
    assert isinstance(sedan, publicering.Konflikt) and "överlappar en publicerad period" in str(sedan)


# Typernas egna regler


def test_tva_versioner_av_samma_uppgift_publiceras_efter_varandra(database_url, conn):
    """Två granskade rättelser av samma uppgift: den som publiceras sist ersätter den första, utan fel i databasen."""
    forsta = _rattelse(conn, REDAKTOR)
    r = rattelser.las(conn, forsta)
    rattelser.granska(conn, forsta, r, UTGIVARE)
    ny = rattelser.ny_version(conn, forsta, {"nytt": "Planprogram Hamnen", "motivering": "m"}, REDAKTOR, {"redaktor"})
    # Utan länken till den första är det bara att de gäller samma uppgift som avgör.
    conn.execute("UPDATE rattelse SET ersatter_id = NULL WHERE id = %s", (ny["id"],))
    ny = rattelser.las(conn, ny["id"])
    rattelser.granska(conn, ny["id"], ny, UTGIVARE)
    conn.commit()
    _, sedan = samtidigt(database_url, conn, lambda c: rattelser.publicera(c, forsta, r, UTGIVARE),
                         lambda c: rattelser.publicera(c, ny["id"], ny, UTGIVARE))
    assert not isinstance(sedan, Exception), sedan
    assert sedan["status"] == "publicerad"
    assert status(conn, TYPER["rattelse"], forsta) == "ersatt"


def test_publiceringen_av_ett_budgetforslag_svarar_fore_sokindexet(api, conn, monkeypatch):
    """Sökindexet uppdateras när svaret har skickats. Förslaget är då redan publicerat och sparat."""
    typ = TYPER["budgetforslag"]
    id_ = typ.skapa(conn, REDAKTOR)
    sedd = oppna(conn, typ, id_)
    logga_in(api, "utgivare")
    assert steg(api, typ, id_, "granskning", sedd).status_code == 200
    handelser: list[str] = []
    monkeypatch.setattr(budgetforslag, "_uppdatera_sokindex",
                        lambda c: handelser.append(f"index, {status(conn, typ, id_)}"))
    app = api.app

    async def med_logg(scope, receive, send):
        async def skicka(m):
            if m["type"] == "http.response.body" and not m.get("more_body"):
                handelser.append("svar")
            await send(m)
        await app(scope, receive, skicka)

    klient = TestClient(med_logg, cookies=api.cookies)
    assert steg(klient, typ, id_, "publicering", sedd).status_code == 200
    assert handelser == ["svar", "index, publicerad"]


# Skydd framåt


def test_alla_tabeller_med_publiceringsflode_ar_anslutna(conn):
    """Faller när en ny tabell har granskad_av eller publicerad_av utan att gå genom den gemensamma modulen."""
    tabeller = {r["table_name"] for r in conn.execute(
        "SELECT table_name FROM information_schema.columns WHERE table_schema = 'public' "
        "AND column_name IN ('granskad_av', 'publicerad_av')")}
    # Granskade protokoll (#176) har en egen regel: en person räcker och inget publiceras.
    assert tabeller - {"protokollgranskning"} == set(publicering.FLODEN) == set(TYPER)


def test_stegen_finns_for_alla_typer(api):
    adresser = set(api.app.openapi()["paths"])
    for t in TYPER.values():
        finns = {m[1] for a in adresser if (m := re.fullmatch(rf"/api/{t.vag}/\{{\w+\}}/(\w+)", a))}
        assert finns >= {"granskning", "publicering", "aterkallelse", sista(t)}, t.vag


def test_varje_kolumn_ar_innehall_eller_hor_till_flodet(conn, typ):
    """En ny kolumn ska sorteras in: ingår den i det som utgivaren godkänner (innehall) eller inte (ovrigt)?"""
    kolumner = {r["column_name"] for r in conn.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = %s",
        (typ.flode.tabell,))}
    kanda = [*typ.flode.innehall, *typ.flode.ovrigt, *publicering.FLODESKOLUMNER]
    assert len(kanda) == len(set(kanda))
    assert kolumner - set(kanda) == set()
    assert set(typ.flode.innehall) | set(typ.flode.ovrigt) <= kolumner


def test_markoren_beror_inte_pa_anslutningens_installningar(conn, typ):
    id_ = typ.skapa(conn, REDAKTOR)
    sedd = oppna(conn, typ, id_)
    conn.execute("SET TIME ZONE 9")
    conn.execute("SET datestyle TO 'SQL, DMY'")
    markor = conn.execute(f"SELECT {typ.flode.markor()} AS m FROM {typ.flode.tabell} WHERE id = %s", (id_,)).fetchone()["m"]
    assert markor == sedd["versionsmarkor"]
