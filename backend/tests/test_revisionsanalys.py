"""Analysen av revisionens granskningar (#337, steg 2): inläsningens kontroller, uppföljningsstatusen,
uppföljande granskningar och det läsaren ser.

Underlaget är *Granskning av konsultinköp*: rapportens sidor 4 och 5, kommunstyrelsens och socialnämndens yttranden ur
handlingarna och skillens fil (`fixtures/revision/konsultinkop-analys.json`).
"""

from __future__ import annotations

import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import pytest
from conftest import skapa_app
from fastapi.testclient import TestClient
from test_behandlingar import sammantrade

from app import db, revisionsanalys, sammanslagning

UNDERLAG = json.loads((Path(__file__).parent / "fixtures" / "revision" / "konsultinkop-analys.json").read_text("utf-8"))
NU = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
DATUM = {"KS": date(2026, 12, 1), "SOC": date(2026, 11, 26)}


def _url(organ: str) -> str:
    return next(u["kalla"]["url"] for r in UNDERLAG["fil"]["analyser"][0]["rekommendationer"] for a in r["atgarder"]
                if a["organ"] == organ for u in a["uppgifter"])


def las_sidor(url: str, sida: int) -> list[str]:
    sidor = UNDERLAG["KS" if url == _url("KS") else "SOC"]
    return [sidor[str(s)] for s in (sida, sida + 1) if str(s) in sidor]


def granskning(conn) -> int:
    """Granskningen med rapport, bekräftade svar från KS och SOC, och handlingarna på kommunens sida."""
    gid = conn.execute(
        "INSERT INTO revisionsgranskning (titel, ar, kalla, typ, rapportdatum, organ, skapad) VALUES "
        "('Granskning av konsultinköp', 2026, 'rapport', 'fordjupad', '2026-09-03', %s, %s) RETURNING id",
        (["KS", "SAM", "SKOL", "SOC"], NU)).fetchone()["id"]
    did = conn.execute(
        "INSERT INTO revisionsdokument (granskning_id, slag, sitevision_id, url, filnamn, titel, ar, forst_sedd, senast_sedd) "
        "VALUES (%s, 'rapport', %s, 'https://harnosand.se/r.pdf', 'r.pdf', 'Granskning av konsultinköp', 2026, %s, %s) "
        "RETURNING id", (gid, UNDERLAG["fil"]["analyser"][0]["rapport"], NU, NU)).fetchone()["id"]
    conn.execute(
        "INSERT INTO revisionsdokument_version (dokument_id, version, url, sha256, storlek, innehall, hamtad, sidor) "
        "VALUES (%s, 1, 'https://harnosand.se/r.pdf', 'x', 1, 'x', %s, %s)",
        (did, NU, ["", "", "", UNDERLAG["rapport"]["4"], UNDERLAG["rapport"]["5"]]))
    for organ, dag in DATUM.items():
        sid = sammantrade(conn, organ, dag)
        conn.execute("INSERT INTO revision_koppling (granskning_id, sammantrade_id, paragraf, grund, underlag, status) "
                     "VALUES (%s, %s, 1, 'rubrik', 'konsultinköp', 'bekraftad')", (gid, sid))
        conn.execute("INSERT INTO kallelse (organ, datum, typ, titel, url, forst_sedd, senast_sedd) "
                     "VALUES (%s, %s, 'handlingar', 'Handlingar', %s, %s, %s)", (organ, dag, _url(organ), NU, NU))
    return gid


def las_in(conn, fil: dict | None = None, redaktor: str = "test-redaktor@kommunkollen.test") -> dict:
    return revisionsanalys.las_in(conn, fil or UNDERLAG["fil"], redaktor, NU, las_sidor)


@pytest.fixture
def conn(database_url: str):
    db.migrate(database_url)
    with db.connect(database_url) as c:
        yield c


@pytest.mark.parametrize(("atgarder", "status"), [
    ([], "ingen_uppgift"),
    (["beslutad"], "beslutad"),
    (["ej_genomford"], "ej_genomford"),
    (["genomford", "genomford"], "genomford"),
    (["genomford", "beslutad"], "paborjad"),
    (["paborjad", "ej_genomford"], "paborjad"),
    (["beslutad", "ej_genomford"], "beslutad"),
])
def test_uppfoljningsstatusen(atgarder, status):
    assert revisionsanalys.uppfoljningsstatus(atgarder) == status


def test_konsultinkop_blir_ett_utkast_med_rekommendationerna_pa_ratt_organ(conn):
    gid = granskning(conn)
    assert las_in(conn) == {"nya": 1, "oforandrade": 0}
    assert las_in(conn) == {"nya": 0, "oforandrade": 1}
    assert revisionsanalys.publicerad(conn, gid) is None and revisionsanalys.uppfoljning(conn) == {}
    [a] = revisionsanalys.redaktionen(conn)["analyser"]
    organ = [[o["organ"]["id"] for o in r["organ"]] for r in a["rekommendationer"]]
    assert organ == [["KS"]] * 7 + [["KS", "SAM", "SKOL", "SOC"]] * 2 + [["SKOL", "SOC"]]
    status = {o["organ"]["id"]: o["status"] for o in a["rekommendationer"][8]["organ"]}
    assert status == {"KS": "beslutad", "SAM": "ingen_uppgift", "SKOL": "ingen_uppgift", "SOC": "beslutad"}


def _andra(vag: str) -> dict:
    fil = copy.deepcopy(UNDERLAG["fil"])
    a = fil["analyser"][0]
    r = a["rekommendationer"][0]
    if vag == "citat":
        r["text"] = "Avskaffa alla konsulter."
    elif vag == "utan organ":
        r["organ"] = []
    elif vag == "fel organ":
        r["organ"] = ["KS", "SOC"]
    elif vag == "utan källa":
        del r["atgarder"][0]["uppgifter"][0]["kalla"]
    elif vag == "åtgärdens citat":
        r["atgarder"][0]["uppgifter"][0]["kalla"]["text"] = "Allt är klart."
    elif vag == "värderande":
        a["sammanfattning"] = "Kommunen har stora brister."
    return fil


@pytest.mark.parametrize(("vag", "fel"), [
    ("citat", "citatet står inte ordagrant på sidan 5"),
    ("utan organ", "organet som rekommendationen är riktad till saknas"),
    ("fel organ", "inte riktad till socialnämnden"),
    ("utan källa", "källan saknas"),
    ("åtgärdens citat", "står inte ordagrant på sidan 509 i handlingarna"),
    ("värderande", "värderande ordet"),
])
def test_inlasningen_avvisar(conn, vag, fel):
    granskning(conn)
    with pytest.raises(revisionsanalys.Ogiltig, match=fel):
        las_in(conn, _andra(vag))
    assert revisionsanalys.redaktionen(conn)["analyser"] == []


def test_ett_yttrande_kraver_en_bekraftad_koppling(conn):
    granskning(conn)
    conn.execute("UPDATE revision_koppling SET status = 'forslag'")
    with pytest.raises(revisionsanalys.Ogiltig, match="ingen redaktör har bekräftat"):
        las_in(conn)


def test_en_ny_version_av_rapporten_marker_analysen(conn):
    granskning(conn)
    las_in(conn)
    did = conn.execute("SELECT id FROM revisionsdokument").fetchone()["id"]
    revisionsanalys.markera_andrat(conn, did, date(2026, 12, 14))
    [a] = revisionsanalys.redaktionen(conn)["analyser"]
    assert a["dokument_andrat"] == date(2026, 12, 14)


# Källan i handlingarna

def test_handlingarna_hamtas_en_gang_och_lases_per_sida():
    pdf = (Path(__file__).parent / "fixtures" / "revision" / "it-sakerhet-urval.pdf").read_bytes()
    anrop = []

    def svara(request: httpx.Request) -> httpx.Response:
        anrop.append(request.url.path)
        return httpx.Response(200, content=pdf) if request.url.path == "/h.pdf" else httpx.Response(404)

    with revisionsanalys.Handlingar(httpx.MockTransport(svara)) as h:
        forsta, andra = h.sidor("https://harnosand.se/h.pdf", 1)
        assert "Uppdraget ingick i revisionsplanen" in forsta and "Antal sidor: 13" in andra
        assert len(h.sidor("https://harnosand.se/h.pdf", 2)) == 1 and h.sidor("https://harnosand.se/h.pdf", 9) == []
        assert anrop == ["/h.pdf"]
        with pytest.raises(revisionsanalys.Ogiltig, match="gick inte att hämta"):
            h.sidor("https://harnosand.se/borta.pdf", 1)


@pytest.mark.parametrize(("andring", "fel"), [
    ({"url": "https://example.test/h.pdf"}, "känner inte till handlingarna"),
    ({"url": _url("SOC")}, "handlingarna är inte kommunstyrelsens"),
    ({"typ": "nyhet"}, "okänd typ 'nyhet'"),
])
def test_kallan_ska_vara_kand_och_organets_egen(conn, andring, fel):
    granskning(conn)
    fil = copy.deepcopy(UNDERLAG["fil"])
    fil["analyser"][0]["rekommendationer"][0]["atgarder"][0]["uppgifter"][0]["kalla"] |= andring
    with pytest.raises(revisionsanalys.Ogiltig, match=fel):
        las_in(conn, fil)


def test_ett_citat_far_fortsatta_pa_nasta_sida():
    sidor = ["Nämnden ska senast i mars", "2027 ha tagit fram en rutin."]
    assert revisionsanalys.star_pa_sidan("ska senast i mars 2027 ha tagit fram en rutin", sidor)
    assert not revisionsanalys.star_pa_sidan("ska senast i april 2027 ha tagit fram en rutin", sidor)
    # Texten som bara står på nästa sida har fel sida.
    assert not revisionsanalys.star_pa_sidan("ha tagit fram en rutin", sidor)


# Det publicerade

UTGIVARE = "test-utgivare@kommunkollen.test"


def publicera(conn) -> int:
    a = revisionsanalys.redaktionen(conn)["analyser"][0]
    sedd = {"versionsmarkor": a["versionsmarkor"]}
    revisionsanalys.FLODE.granska(conn, a["id"], sedd, UTGIVARE)
    revisionsanalys.FLODE.publicera(conn, a["id"], sedd, UTGIVARE)
    conn.commit()
    return a["id"]


def test_lasaren_ser_bara_den_publicerade_analysen(conn, database_url, google):
    gid = granskning(conn)
    las_in(conn)
    conn.commit()
    lasare = TestClient(skapa_app(database_url, google, kallor=[], anonym_lasning=True))
    sida = lasare.get(f"/api/revision/{gid}").json()
    [rad] = lasare.get("/api/revision").json()["granskningar"]
    assert (sida["analys"], sida["foljs_upp_av"], rad["uppfoljning"]) == (None, [], None)
    assert lasare.get("/api/revision/analyser").status_code in (401, 403)
    assert lasare.post("/api/revision/analyser/inlasning", json={"analyser": []}).status_code in (401, 403)

    publicera(conn)
    analys = lasare.get(f"/api/revision/{gid}").json()["analys"]
    assert len(analys["rekommendationer"]) == 10
    # Läsaren får inga uppgifter om redaktionen.
    assert not {"redaktorer", "granskad_av", "publicerad_av", "versionsmarkor"} & set(analys)
    [rad] = lasare.get("/api/revision").json()["granskningar"]
    assert rad["uppfoljning"]["rekommendationer"] == 10
    assert [s["id"] for s in rad["uppfoljning"]["statusar"]] == ["beslutad", "paborjad", "genomford", "ingen_uppgift"]


def test_en_ny_analys_ersatter_den_publicerade_forst_nar_den_publiceras(conn):
    gid = granskning(conn)
    las_in(conn)
    forsta = publicera(conn)
    ny = copy.deepcopy(UNDERLAG["fil"])
    ny["analyser"][0]["sammanfattning"] = None
    assert las_in(conn, ny) == {"nya": 1, "oforandrade": 0}
    assert revisionsanalys.publicerad(conn, gid)["id"] == forsta
    andra = publicera(conn)
    assert andra != forsta and revisionsanalys.publicerad(conn, gid)["id"] == andra
    assert revisionsanalys.las(conn, forsta)["granskning"] == "ersatt"


def _ny_rapportversion(conn, sida5: str) -> None:
    d = conn.execute("SELECT id FROM revisionsdokument").fetchone()["id"]
    conn.execute(
        "INSERT INTO revisionsdokument_version (dokument_id, version, url, sha256, storlek, innehall, hamtad, sidor) "
        "VALUES (%s, 2, 'https://harnosand.se/r2.pdf', 'y', 1, 'y', %s, %s)",
        (d, NU, ["", "", "", UNDERLAG["rapport"]["4"], sida5]))
    revisionsanalys.markera_andrat(conn, d, date(2026, 12, 14))


def test_haller_fortfarande_kraver_att_citaten_star_kvar(conn):
    gid = granskning(conn)
    las_in(conn)
    aid = publicera(conn)
    with pytest.raises(revisionsanalys.Konflikt, match="har inte ändrats"):
        revisionsanalys.ta_stallning(conn, aid, "r@test")
    _ny_rapportversion(conn, UNDERLAG["rapport"]["5"].replace("välfärdsbrottslighet ska", "brottslighet ska"))
    conn.commit()
    assert revisionsanalys.publicerad(conn, gid)["dokument_andrat"] == date(2026, 12, 14)
    assert [a["id"] for a in revisionsanalys.redaktionen(conn)["andrade"]] == [aid]
    with pytest.raises(revisionsanalys.Konflikt, match="står inte längre på sidan 5"):
        revisionsanalys.ta_stallning(conn, aid, "r@test")
    conn.rollback()
    conn.execute("UPDATE revisionsdokument_version SET sidor[5] = %s WHERE version = 2", (UNDERLAG["rapport"]["5"],))
    a = revisionsanalys.ta_stallning(conn, aid, "r@test")
    assert a["dokument_andrat"] is None and a["bedomning"]["lank"].endswith("/versioner/2#page=4")


def test_en_uppfoljande_granskning_kopplas_till_den_tidigare_och_ger_atgarden_en_ny_status(conn):
    gid = granskning(conn)
    text = ("Syftet är att följa upp granskningen av konsultinköp. Vår bedömning är att åtgärderna delvis är vidtagna. "
            "Rutinerna för dokumentation har antagits. Vi rekommenderar kommunstyrelsen att följa upp riktlinjerna.")
    upp = conn.execute(
        "INSERT INTO revisionsgranskning (titel, ar, kalla, typ, rapportdatum, organ, skapad) VALUES "
        "('Uppföljning av konsultinköp', 2027, 'rapport', 'uppfoljande', '2027-10-01', '{KS}', %s) RETURNING id",
        (NU,)).fetchone()["id"]
    d = conn.execute(
        "INSERT INTO revisionsdokument (granskning_id, slag, sitevision_id, url, filnamn, titel, ar, forst_sedd, senast_sedd) "
        "VALUES (%s, 'rapport', '18.upp', 'https://harnosand.se/u.pdf', 'u.pdf', 'Uppföljning av konsultinköp', 2027, %s, %s) "
        "RETURNING id", (upp, NU, NU)).fetchone()["id"]
    conn.execute(
        "INSERT INTO revisionsdokument_version (dokument_id, version, url, sha256, storlek, innehall, hamtad, sidor) "
        "VALUES (%s, 1, 'https://harnosand.se/u.pdf', 'u', 1, 'u', %s, %s)", (d, NU, [text]))
    rapport = UNDERLAG["fil"]["analyser"][0]["rapport"]
    uppfoljande = {
        "rapport": "18.upp", "syfte": {"sida": 1, "text": "Syftet är att följa upp granskningen av konsultinköp."},
        "bedomning": {"sida": 1, "text": "Vår bedömning är att åtgärderna delvis är vidtagna."}, "tidigare": [rapport],
        "rekommendationer": [{"text": "följa upp riktlinjerna", "sida": 1, "riktad_till": "kommunstyrelsen",
                              "organ": ["KS"]}]}
    fil = copy.deepcopy(UNDERLAG["fil"])
    # Revisionens uppföljning är en senare uppgift om samma åtgärd.
    fil["analyser"][0]["rekommendationer"][0]["atgarder"][0]["uppgifter"].append({
        "status": "genomford", "kalla": {"typ": "rapport", "dokument": "18.upp", "sida": 1,
                                         "text": "Rutinerna för dokumentation har antagits."}})
    fil["analyser"].append(uppfoljande)
    assert las_in(conn, fil)["nya"] == 2
    for a in revisionsanalys.redaktionen(conn)["analyser"]:
        sedd = {"versionsmarkor": a["versionsmarkor"]}
        revisionsanalys.FLODE.granska(conn, a["id"], sedd, UTGIVARE)
        revisionsanalys.FLODE.publicera(conn, a["id"], sedd, UTGIVARE)

    ks = revisionsanalys.publicerad(conn, gid)["rekommendationer"][0]["organ"][0]
    assert ks["status"] == "genomford" and [u["status"] for u in ks["atgarder"][0]] == ["paborjad", "genomford"]
    assert ks["atgarder"][0][1]["kalla"]["titel"] == "Uppföljning av konsultinköp"
    assert [t["id"] for t in revisionsanalys.publicerad(conn, upp)["tidigare"]] == [gid]
    [f] = revisionsanalys.foljs_upp_av(conn, gid)
    assert (f["id"], f["bedomning"]["text"]) == (upp, "Vår bedömning är att åtgärderna delvis är vidtagna.")
    # En fördjupad granskning följer inte upp någon, och ingen följer upp en senare.
    fil["analyser"][0]["tidigare"] = ["18.upp"]
    with pytest.raises(revisionsanalys.Ogiltig, match="bara en uppföljande granskning"):
        las_in(conn, fil)


def test_kallorna_foljer_med_nar_sammantraden_slas_ihop(conn):
    granskning(conn)
    las_in(conn)
    fran = conn.execute("SELECT id FROM sammantrade WHERE organ = 'KS'").fetchone()["id"]
    till = sammantrade(conn, "KS", date(2026, 12, 1), "annan nyckel")
    markor = revisionsanalys.redaktionen(conn)["analyser"][0]["versionsmarkor"]
    sammanslagning.sla_ihop(conn, fran, till, NU)
    assert conn.execute("SELECT count(*) AS n FROM revisionsuppgift WHERE sammantrade_id = %s", (till,)).fetchone()["n"] > 0
    # Källan är densamma, så ett pågående godkännande gäller fortfarande.
    assert revisionsanalys.redaktionen(conn)["analyser"][0]["versionsmarkor"] == markor
