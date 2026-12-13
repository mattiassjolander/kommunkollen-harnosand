"""Analysen av revisionens granskningar (#337, steg 2): inläsningens kontroller och uppföljningsstatusen.

Underlaget är *Granskning av konsultinköp*: rapportens sidor 4 och 5, kommunstyrelsens och socialnämndens yttranden ur
handlingarna och skillens fil (`fixtures/revision/konsultinkop-analys.json`).
"""

from __future__ import annotations

import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from test_behandlingar import sammantrade

from app import db, revisionsanalys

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
