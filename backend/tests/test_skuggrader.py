"""Skuggrader (#357): "§ N"-rader ur innehållsförteckningen, närvarolistan och anslaget är inga behandlingar, och
finns en paragraf ändå flera gånger väljs raden med beslut.

Sidorna är uppställda som i protokollen (KF 2022-04-25, KF 2024-05-27, KF 2025-03-24, KS 2023-11-28 och
SOC 2023-12-20), med påhittade namn och rubriker.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app import arenden, behandlingar, nytt, protokoll, radval, rattelser
from app.protokolltolkning import Tolkning, _behandlingar
from test_arendets_vag import _sammantrade
from test_behandlingar import behandling, conn, ratta  # noqa: F401

PUNKTER = "." * 40


def sida(nr: int, *rader: str) -> str:
    return "\n".join(["Kommunfullmäktige", "SAMMANTRÄDESPROTOKOLL", f"{nr}(60)", *rader])


def paragraf(sidnr: int, nr: int, *rubrik: str, beslut: bool = True) -> str:
    return sida(sidnr, f"§ {nr} Dnr 2024-0000{nr} 1.1.1.1", *rubrik,
                *(["Kommunfullmäktiges beslut", f"att godkänna ärende {nr}."] if beslut else []))


FORSTA = sida(1, "Plats och tid Rådhuset", "Beslutande", "Se närvarolistan", "Paragrafer 1-3")


def tolka_sidor(*lop: str) -> Tolkning:
    t = Tolkning()
    _behandlingar(t, list(lop), list(lop))
    return t


def par(t: Tolkning) -> list[tuple[int, str, str | None]]:
    return [(b.paragraf, b.rubrik, b.beslut) for b in t.behandlingar]


def test_innehallsforteckningen_fortsatter_pa_nasta_sida():
    t = tolka_sidor(
        FORSTA,
        sida(2, "Ärendelista", "§ 1 Dnr 2024-00001 1.1.1.1", f"Val av justerare {PUNKTER} 4"),
        sida(3, "§ 2 Dnr 2024-00002 1.1.1.1", "Taxa för tillsyn enligt en lag med ett långt namn", f"och en till {PUNKTER} 5",
             # Rubriken fyller raden, så att punktlinjen saknas eller står på en egen rad.
             "§ 3 Dnr 2024-00003 1.1.1.1", "Uppräkning av timavgiften för kontroll av livsmedel 2024 6",
             "§ 4 Dnr 2024-00004 1.1.1.1", "Svar till revisionen om en granskning av bolagets förvärv", f"{PUNKTER} 7",
             # Sidnumret saknas.
             "§ 5 Dnr 2024-00005 1.1.1.1", "Översyn av organisationen kring områdets", f"anläggning {PUNKTER}"),
        paragraf(4, 1, "Val av justerare"),
        paragraf(5, 2, "Taxa för tillsyn enligt en lag med ett långt namn", "och en till"),
        paragraf(6, 3, "Uppräkning av timavgiften för kontroll av livsmedel 2024"),
        paragraf(7, 4, "Svar till revisionen om en granskning av bolagets förvärv"),
        paragraf(8, 5, "Översyn av organisationen kring områdets", "anläggning"),
    )
    assert [(b.paragraf, b.beslut) for b in t.behandlingar] == [(n, f"att godkänna ärende {n}.") for n in range(1, 6)]
    assert t.behandlingar[1].rubrik == "Taxa för tillsyn enligt en lag med ett långt namn och en till"


def test_innehallsforteckningen_fortsatter_mitt_i_en_post():
    t = tolka_sidor(
        FORSTA,
        sida(2, "Ärendelista", "§ 1 Dnr 2024-00001 1.1.1.1", "Remiss om den långa planen för"),
        sida(3, f"hela länet {PUNKTER} 4", "§ 2 Dnr 2024-00002 1.1.1.1", "Avtal om förebyggande och främjande", f"arbete {PUNKTER} 5"),
        paragraf(4, 1, "Remiss om den långa planen för", "hela länet"),
        paragraf(5, 2, "Avtal om förebyggande och främjande", "arbete"),
    )
    assert [(b.paragraf, b.beslut is not None) for b in t.behandlingar] == [(1, True), (2, True)]


def test_innehallsforteckningen_efter_anslaget_pa_samma_sida():
    t = tolka_sidor(
        FORSTA,
        sida(2, "ANSLAG/BEVIS", "Protokollet är justerat.", "Organ Kommunfullmäktige", "Sammanträdesdatum 2024-01-01",
             "Datum då anslaget sätts upp 2024-01-02", "Förvaringsplats för protokollet Rådhuset", "Underskrift", "Eva Ek",
             "Ärendelista", "§ 1 Dnr 2024-00001 1.1.1.1", "Preciserade behovsposter inom normen avseende", f"stöd {PUNKTER}",
             "§ 2 Dnr 2024-00002 1.1.1.1", "Remissvar om att utreda förutsättningarna för en by i", f"samband med planering {PUNKTER} 4"),
        paragraf(3, 1, "Preciserade behovsposter inom normen avseende", "stöd"),
        paragraf(4, 2, "Remissvar om att utreda förutsättningarna för en by i", "samband med planering"),
    )
    assert [(b.paragraf, b.beslut is not None) for b in t.behandlingar] == [(1, True), (2, True)]


def test_paragraferna_direkt_efter_forteckningen_behalls_ocksa_utan_beslut():
    forteckning = sida(2, "Ärendelista", "§ 1 Dnr 2024-00001 1.1.1.1", f"Informationsärenden {PUNKTER} 3",
                       "§ 2 Dnr 2024-00002 1.1.1.1", f"Medborgarnas frågestund 2024 {PUNKTER} 4")
    t = tolka_sidor(FORSTA, forteckning, paragraf(3, 1, "Informationsärenden", "Ordföranden informerar.", beslut=False),
                    # Slutar med ett tal, som en post i förteckningen, men har ingen punktlinje.
                    paragraf(4, 2, "Medborgarnas frågestund", "Inga frågor under 2024", beslut=False))
    assert [(b.paragraf, b.beslut) for b in t.behandlingar] == [(1, None), (2, None)]


NARVAROLISTA = sida(
    2, "Närvaro- och voteringslista KF", "Ledamöter", "Ledamot", "Ersättare Parti När", "varo", "Vot § 1", "Ja Nej Avst",
    "Ada Alm", "§§ 1, 3", "Bo Björk", "§ 2", "S X X X X",
    "Cia Ceder §§ 1-2", "Dan Dal", "§ 3", "S - X X X")


def test_paragrafer_i_narvarolistan():
    t = tolka_sidor(
        FORSTA, NARVAROLISTA,
        sida(3, "Ärendelista", *(r for n in (1, 2, 3) for r in (f"§ {n} Dnr 2024-0000{n} 1.1.1.1", f"Ansvarsfrihet {n} {PUNKTER} {n + 3}"))),
        *(paragraf(n + 3, n, f"Ansvarsfrihet {n}") for n in (1, 2, 3)))
    assert par(t) == [(n, f"Ansvarsfrihet {n}", f"att godkänna ärende {n}.") for n in (1, 2, 3)]
    assert t.avvikelser == []


def test_paragraf_som_bara_star_i_narvarolistan_och_forteckningen_blir_en_avvikelse():
    t = tolka_sidor(
        FORSTA, NARVAROLISTA,
        sida(3, "Ärendelista", *(r for n in (1, 2, 3) for r in (f"§ {n} Dnr 2024-0000{n} 1.1.1.1", f"Ansvarsfrihet {n} {PUNKTER} {n + 3}"))),
        paragraf(4, 1, "Ansvarsfrihet 1"), paragraf(5, 2, "Ansvarsfrihet 2"))
    assert [b.paragraf for b in t.behandlingar] == [1, 2]
    assert t.avvikelser == ["§ 3: paragrafen står i innehållsförteckningen (s. 6) men hittades inte"]


def test_paragraf_fore_forteckningen_som_inte_star_nagon_annanstans_behalls():
    t = tolka_sidor(FORSTA, paragraf(2, 1, "Val av justerare"),
                    sida(3, "Ärendelista", "§ 2 Dnr 2024-00002 1.1.1.1", f"Taxa {PUNKTER} 4"), paragraf(4, 2, "Taxa"))
    assert [(b.paragraf, b.rubrik) for b in t.behandlingar] == [(1, "Val av justerare"), (2, "Taxa")]


@pytest.mark.parametrize("med_forteckning", [True, False])
def test_paragrafen_i_underskrifterna_ovanfor_anslaget(med_forteckning):
    forsta = sida(1, "Plats och tid Rådhuset", "Paragrafer §§ 1-2", "Justerare", "Ada Alm Bo Björk § 1", "Cia Ceder", "§ 2",
                  "ANSLAG/BEVIS", "Protokollet är justerat. Justeringen har tillkännagivits genom anslag.")
    forteckning = [sida(2, "Ärendelista", "§ 1 Dnr 2024-00001 1.1.1.1", f"Taxa {PUNKTER} 3",
                        "§ 2 Dnr 2024-00002 1.1.1.1", f"Ansvarsfrihet {PUNKTER} 4")]
    t = tolka_sidor(forsta, *(forteckning if med_forteckning else []), paragraf(3, 1, "Taxa"), paragraf(4, 2, "Ansvarsfrihet"))
    assert [(b.paragraf, b.rubrik) for b in t.behandlingar] == [(1, "Taxa"), (2, "Ansvarsfrihet")]


# Valet av rad vid läsning

@pytest.fixture
def kf(conn) -> int:  # noqa: F811
    """§ 63 med en skuggrad först, § 64 bara utan beslut och § 65 två gånger med var sitt beslut."""
    sid = _sammantrade(conn, "KF", "2024-05-27", 63, "Bo Björk § 66", [], None)
    behandling(conn, sid, 63, "Ansvarsfrihet", "att bevilja ansvarsfrihet.", ["KS/2024-000001"], ordning=1)
    behandling(conn, sid, 64, "Informationsärenden", ordning=2)
    behandling(conn, sid, 65, "Taxa", "att anta taxan.", ordning=3)
    behandling(conn, sid, 65, "Avgift", "att anta avgiften.", ordning=4)
    return sid


def test_raden_med_beslut_valjs_i_listor_och_pa_paragrafsidan(conn, kf):  # noqa: F811
    assert [(b["paragraf"], b["rubrik"]) for b in behandlingar.las(conn)] == [
        (63, "Ansvarsfrihet"), (64, "Informationsärenden"), (65, "Taxa")]
    b = protokoll.las_behandling(conn, kf, 63)
    assert (b["rubrik"], b["beslut"]) == ("Ansvarsfrihet", "att bevilja ansvarsfrihet.")
    assert protokoll.las_behandling(conn, kf, 64)["rubrik"] == "Informationsärenden"
    assert protokoll.las_behandling(conn, kf, 65)["rubrik"] == "Taxa"


def test_skuggraden_syns_inte_pa_sammantradet_i_sokningen_eller_under_nytt(conn, kf):  # noqa: F811
    s = protokoll.las_sammantrade(conn, kf)
    # Två rader med var sitt beslut är inga skuggrader: båda visas.
    assert [(b["paragraf"], b["rubrik"]) for b in s["behandlingar"]] == [
        (63, "Ansvarsfrihet"), (64, "Informationsärenden"), (65, "Taxa"), (65, "Avgift")]
    assert s["antal_behandlingar"] == 4
    assert protokoll.sok_behandlingar(conn, "Björk")["antal"] == 0
    assert protokoll.sok_behandlingar(conn, "Ansvarsfrihet")["antal"] == 1
    nya = nytt._behandlingar(conn, datetime(2020, 1, 1, tzinfo=timezone.utc), "b.paragraf = 63")
    assert [p["text"] for p in nya] == ["§ 63 Ansvarsfrihet"]


def test_en_rattelse_utgar_fran_raden_med_beslut(conn, kf):  # noqa: F811
    ratta(conn, kf, 63, "rubrik", "Ansvarsfrihet 2023")
    [r] = rattelser.lista(conn)
    assert r["ursprungligt"] == "Ansvarsfrihet"


def test_redaktionens_beslut_star_kvar_nar_skuggraden_forsvinner(conn, kf):  # noqa: F811
    ks = _sammantrade(conn, "KS", "2024-05-07", 10, "Ansvarsfrihet", ["KS/2024-000001"], "att föreslå ansvarsfrihet.")
    sam = _sammantrade(conn, "SAM", "2024-04-10", 5, "Bokslut", [], "att godkänna bokslutet.")
    arenden.koppla(conn)
    arenden.koppla_for_hand(conn, (sam, 5), (kf, 63), "redaktor@test", "Samma ärende")
    ratta(conn, kf, 63, "rubrik", "Ansvarsfrihet 2023")

    def lage():
        return (conn.execute("SELECT * FROM arende_behandling ORDER BY 1, 2").fetchall(),
                conn.execute("SELECT * FROM koppling ORDER BY id").fetchall(),
                conn.execute("SELECT * FROM kopplingsbeslut ORDER BY id").fetchall(),
                protokoll.las_behandling(conn, kf, 63)["rubrik"])

    fore = lage()
    assert {(r["fran_sammantrade_id"], r["status"]) for r in fore[1]} == {(ks, "automatisk"), (sam, "bekraftad")}
    # Omtolkningen skapar om raderna, utan skuggraden.
    conn.execute("DELETE FROM behandling WHERE sammantrade_id = %s", (kf,))
    behandling(conn, kf, 63, "Ansvarsfrihet", "att bevilja ansvarsfrihet.", ["KS/2024-000001"], ordning=0)
    behandling(conn, kf, 64, "Informationsärenden", ordning=1)
    behandling(conn, kf, 65, "Taxa", "att anta taxan.", ordning=2)
    arenden.koppla(conn)
    assert lage() == fore
    assert fore[3] == "Ansvarsfrihet 2023"


def test_ingen_egen_regel_for_valet_av_rad():
    """All SQL som väljer en rad per paragraf ur `behandling` hämtar ordningen ur `radval`."""
    import re
    from pathlib import Path

    for fil in Path(radval.__file__).parent.rglob("*.py"):
        text = fil.read_text(encoding="utf-8")
        for m in re.finditer(r"FROM behandling\b(?:(?!FROM ).){0,400}?ORDER BY (?:paragraf, )?(?:\w\.)?ordning(?: LIMIT 1)", text, re.S):
            raise AssertionError(f"{fil.name}: {m[0]}")
