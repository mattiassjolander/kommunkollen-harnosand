"""Ärendets väg som en kort tidslinje på paragrafsidan (#294)."""

from __future__ import annotations

import pytest
from conftest import skapa_app
from fastapi.testclient import TestClient

from app import db
from app.arenden import avkorta, besluta, koppla, utfall

FORESLAR = "Kommunstyrelsen föreslår kommunfullmäktige besluta att anta planen."
BESLUTAR = "Kommunfullmäktige beslutar att anta planen."


@pytest.mark.parametrize("beslut, vantat", [
    (FORESLAR, {"typ": "forslag", "organ": "kommunfullmäktige"}),
    ("Samhällsnämnden föreslår kommunstyrelsen att godkänna avtalet.", {"typ": "forslag", "organ": "kommunstyrelsen"}),
    ("Kommunfullmäktige beslutar att återremittera ärendet.", {"typ": "aterremiss"}),
    ("Ärendet bordläggs till nästa sammanträde.", {"typ": "bordlaggning"}),
    (BESLUTAR, {"typ": "beslut"}),
    ("Kommunstyrelsen beslutar att anta yttrandet som förvaltningen föreslår.", {"typ": "beslut"}),
    (None, {"typ": "beslut"}),
])
def test_utfallen(beslut, vantat):
    assert utfall(beslut) == vantat


@pytest.mark.parametrize("antal, aktuell, vantat", [
    (1, 0, [0]),
    (6, 0, [0, 1, 2, 3, 4, 5]),
    (6, 5, [0, 1, 2, 3, 4, 5]),
    # Fler än sex: den första, två före och två efter den aktuella, och den sista.
    (7, 3, [0, 1, 2, 3, 4, 5, 6]),
    (7, 0, [0, 1, 2, (3, 6), 6]),
    (18, 0, [0, 1, 2, (3, 17), 17]),
    (18, 9, [0, (1, 7), 7, 8, 9, 10, 11, (12, 17), 17]),
    (18, 17, [0, (1, 15), 15, 16, 17]),
    (18, 2, [0, 1, 2, 3, 4, (5, 17), 17]),
    (18, 3, [0, 1, 2, 3, 4, 5, (6, 17), 17]),
])
def test_avkortningen(antal, aktuell, vantat):
    assert avkorta(antal, aktuell) == vantat


def _sammantrade(conn, organ: str, datum: str, paragraf: int, rubrik: str, dnr: list[str], beslut: str | None,
                 hanvisning: tuple[str, str, int] | None = None) -> int:
    conn.execute("INSERT INTO datakalla (id, titel, url) VALUES ('protokoll', 'Protokoll', 'https://x') "
                 "ON CONFLICT DO NOTHING")
    korning = conn.execute("INSERT INTO insamlingskorning (utlosare) VALUES ('manuell') RETURNING id").fetchone()["id"]
    dok = conn.execute(
        """INSERT INTO dokument (datakalla_id, url, version, filnamn, typ, organ, sha256, storlek, innehall, hamtad,
                                 korning_id)
           VALUES ('protokoll', %s, 1, 'p.pdf', 'protokoll', %s, 'x', 1, '\\x00', now(), %s) RETURNING id""",
        (f"https://harnosand.se/{organ}-{datum}.pdf", organ, korning)).fetchone()["id"]
    sid = conn.execute("INSERT INTO sammantrade (organ, nyckel, datum, dokument_id, tolkning, tolkad)"
                       " VALUES (%s, %s, %s, %s, 'tolkad', now()) RETURNING id",
                       (organ, f"{organ}-{datum}", datum, dok)).fetchone()["id"]
    bid = conn.execute("INSERT INTO behandling (sammantrade_id, ordning, paragraf, rubrik, diarienummer, beslut)"
                       " VALUES (%s, 0, %s, %s, %s, %s) RETURNING id", (sid, paragraf, rubrik, dnr, beslut)).fetchone()["id"]
    if hanvisning:
        o, d, p = hanvisning
        conn.execute("INSERT INTO hanvisning (behandling_id, ordning, organ, datum, paragraf, text)"
                     " VALUES (%s, 0, %s, %s, %s, %s)", (bid, o, d, p, f"{o} protokollsutdrag, {d}, § {p}"))
    return sid


# Ett ärende med åtta behandlingar via samma diarienummer, i tidsordning. Högst fem per organ, så att
# diarienumret inte räknas som stående.
ATTA = [
    ("SAM", "2025-01-15", 3, "Samhällsnämnden föreslår kommunstyrelsen att anta planen."),
    ("KS", "2025-02-04", 11, "Kommunstyrelsen beslutar att återremittera ärendet."),
    ("KS", "2025-03-04", 12, "Ärendet bordläggs."),
    ("KS", "2025-04-01", 13, FORESLAR),
    ("KF", "2025-04-28", 21, "Kommunfullmäktige beslutar att återremittera ärendet."),
    ("KS", "2025-05-27", 14, FORESLAR),
    ("KF", "2025-06-16", 22, "Kommunfullmäktige beslutar att bordlägga ärendet."),
    ("KF", "2025-09-29", 23, BESLUTAR),
]


@pytest.fixture
def api(database_url: str, google) -> TestClient:
    return TestClient(skapa_app(database_url, google, kallor=[], anonym_lasning=True))


def _arende(api: TestClient, sid: int, paragraf: int) -> dict:
    svar = api.get(f"/api/sammantraden/{sid}/behandlingar/{paragraf}")
    assert svar.status_code == 200, svar.text
    return svar.json()["arende"]


def _steg(arende: dict) -> list:
    """Vägen som (organ, paragraf, utfall, aktuell) och antalet i luckorna."""
    return [(s["sammantrade"]["organ"]["id"], s["paragraf"], s["utfall"]["typ"], s["aktuell"])
            if s["typ"] == "behandling" else s["antal"] for s in arende["vag"]]


def test_vagen_med_utfall_avkortning_och_slutligt_beslut(api, database_url):
    with db.connect(database_url) as conn:
        sid = [_sammantrade(conn, o, d, p, "Detaljplan för Kajen", ["KS/2025-7"], beslut) for o, d, p, beslut in ATTA]
        koppla(conn)
        conn.commit()

    # Den första behandlingen: den, två efter, en lucka och den sista.
    a = _arende(api, sid[0], 3)
    assert a["antal_behandlingar"] == 8
    assert _steg(a) == [("SAM", 3, "forslag", True), ("KS", 11, "aterremiss", False), ("KS", 12, "bordlaggning", False),
                        4, ("KF", 23, "beslut", False)]
    forsta = a["vag"][0]
    assert forsta["utfall"] == {"typ": "forslag", "organ": "kommunstyrelsen"}
    assert (forsta["sammantrade"]["id"], forsta["sammantrade"]["datum"], forsta["sammantrade"]["organ"]["namn"]) == (
        sid[0], "2025-01-15", "Samhällsnämnden")
    slutligt = a["slutligt_beslut"]
    assert (slutligt["sammantrade_id"], slutligt["paragraf"], slutligt["datum"], slutligt["organ"]["id"]) == (
        sid[7], 23, "2025-09-29", "KF")

    # I mitten: den första, två före och två efter, och den sista, utan lucka mot den sista.
    assert _steg(_arende(api, sid[4], 21)) == [
        ("SAM", 3, "forslag", False), 1, ("KS", 12, "bordlaggning", False), ("KS", 13, "forslag", False),
        ("KF", 21, "aterremiss", True), ("KS", 14, "forslag", False), ("KF", 22, "bordlaggning", False),
        ("KF", 23, "beslut", False)]

    # Den sista: den första, en lucka, de två före och den.
    assert _steg(_arende(api, sid[7], 23)) == [
        ("SAM", 3, "forslag", False), 4, ("KS", 14, "forslag", False), ("KF", 22, "bordlaggning", False),
        ("KF", 23, "beslut", True)]


def test_inget_slutligt_beslut_och_hogst_sex_visas_alla(api, database_url):
    with db.connect(database_url) as conn:
        sid = [_sammantrade(conn, o, d, p, "Detaljplan för Kajen", ["KS/2025-7"], beslut) for o, d, p, beslut in ATTA[:6]]
        koppla(conn)
        conn.commit()

    a = _arende(api, sid[2], 12)
    assert [s["typ"] for s in a["vag"]] == ["behandling"] * 6
    assert [s["aktuell"] for s in a["vag"]] == [False, False, True, False, False, False]
    # Det senaste beslutet är ett förslag till kommunfullmäktige.
    assert a["vag"][-1]["utfall"] == {"typ": "forslag", "organ": "kommunfullmäktige"}
    assert a["slutligt_beslut"] is None


def test_kopplingsforslag_raknas_inte_men_en_bekraftad_koppling_gor_det(api, database_url):
    # KS 2025-03-04 §40 hänvisar till KS 2025-02-04 §39. En hänvisning på samma nivå blir ett förslag.
    with db.connect(database_url) as conn:
        fore = _sammantrade(conn, "KS", "2025-02-04", 39, "Budget för kulturskolan", [], "Kommunstyrelsen beslutar att "
                            "återremittera ärendet.")
        efter = _sammantrade(conn, "KS", "2025-03-04", 40, "Budget för kulturskolan", [], BESLUTAR.replace(
            "Kommunfullmäktige", "Kommunstyrelsen"), hanvisning=("KS", "2025-02-04", 39))
        koppla(conn)
        conn.commit()
        [k] = conn.execute("SELECT id, status FROM koppling").fetchall()
    assert k["status"] == "forslag"

    # Ensam i sitt ärende, och ett ensamt steg utan slutligt beslut från förslaget.
    a = _arende(api, efter, 40)
    assert a["antal_behandlingar"] == 1
    assert _steg(a) == [("KS", 40, "beslut", True)]

    with db.connect(database_url) as conn:
        besluta(conn, k["id"], "bekraftad", "test-redaktor@kommunkollen.test")
        conn.commit()
    a = _arende(api, efter, 40)
    assert a["antal_behandlingar"] == 2
    assert _steg(a) == [("KS", 39, "aterremiss", False), ("KS", 40, "beslut", True)]
    assert (a["slutligt_beslut"]["paragraf"], a["slutligt_beslut"]["sammantrade_id"]) == (40, efter)
    assert _arende(api, fore, 39)["id"] == a["id"]
