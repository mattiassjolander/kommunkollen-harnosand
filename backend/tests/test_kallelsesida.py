"""Sammanträdessidan före protokollet: kallelsens punkter med underlag och ärendekedja (#314)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from conftest import skapa_app
from fastapi.testclient import TestClient
from test_diarienummer_ur_kallelsen import SKOL_URL, Kalla, skol
from test_sammantradesplaner import kor

from app import db, kallelseunderlag
from app.arenden import koppla
from app.kallelsepunkter import lagra_punkter
from app.sources.foredragningslista import Foredragningslista, Forslag, Punkt

KF_URL = "https://harnosand.se/download/18.1/1/Handlingar%20kommunfullm%C3%A4ktige%202026-12-14.pdf"
NY_URL = "https://harnosand.se/download/18.2/2/Handlingar%20kommunfullm%C3%A4ktige%202026-12-14.pdf"
NL = "\n"
SEDD = datetime(2026, 12, 8, 6, 0, tzinfo=timezone.utc)

PUNKTER = (
    Punkt(1, "Val av justerare", (), None),
    Punkt(2, "Svar på motion om cykelvägar", ("KS/2026-100",), 142, forslag=Forslag(
        "Kommunstyrelsen föreslår kommunfullmäktige besluta", "att anse motionen besvarad.")),
    Punkt(3, "Mål och budget 2027", ("KS/2026-200",), None),
    Punkt(4, "Detaljplan för Västra Ön", ("KS/2026-300",), 160),
    Punkt(5, "Avsägelser och fyllnadsval", (), 170),
)


@pytest.fixture(autouse=True)
def idag(monkeypatch):
    monkeypatch.setenv("KOMMUNKOLLEN_IDAG", "2026-12-08")


def planerat(conn, organ: str, datum: date, tid: str | None = "13:00") -> int:
    return conn.execute(
        """
        INSERT INTO sammantrade (organ, nyckel, datum, plan_nyckel, plan_status, plan_version, plan_kalla, plan_starttid)
        VALUES (%s, %s, %s, %s, 'planerat', 1, 'webbsidan', %s) RETURNING id
        """,
        (organ, f"plan:{organ}-{datum}", datum, f"{organ}-{datum}", tid),
    ).fetchone()["id"]


def kallelse(conn, organ: str, datum: date, url: str, punkter=PUNKTER, status: str = "last", sidor: int | None = 300,
             typ: str = "handlingar", sedd: datetime = SEDD, titel: str = "Handlingar kommunfullmäktige 2026-12-14",
             fel: tuple[str, ...] = ()) -> int:
    k = conn.execute(
        """
        INSERT INTO kallelse (organ, datum, typ, titel, url, storlek, forst_sedd, senast_sedd)
        VALUES (%s, %s, %s, %s, %s, 54000000, %s, %s) RETURNING id
        """,
        (organ, datum, typ, titel, url, sedd, sedd),
    ).fetchone()["id"]
    lagra_punkter(conn, k, Foredragningslista(status, punkter, fel, sidor), sedd)
    return k


@pytest.fixture
def api(database_url, google) -> TestClient:
    return TestClient(skapa_app(database_url, google, anonym_lasning=True))


@pytest.fixture
def kf(api, database_url) -> int:
    with db.connect(database_url) as conn:
        s = planerat(conn, "KF", date(2026, 12, 14))
        kallelse(conn, "KF", date(2026, 12, 14), KF_URL)
        conn.commit()
    return s


def test_planerat_sammantrade_med_last_kallelse_har_en_sida(api, kf):
    s = api.get(f"/api/sammantraden/{kf}").json()
    assert s["kommande"] is True
    assert (s["organ"]["id"], s["datum"], s["starttid"], s["status"]) == ("KF", "2026-12-14", "13:00", "planerat")
    assert s["kallelse"] == {
        "titel": "Handlingar kommunfullmäktige 2026-12-14", "typ": "handlingar", "url": f"{KF_URL}#page=1",
        "storlek": 54_000_000, "sidor": 300, "status": "last", "finns_inte_langre": False,
        "senast_sedd": "2026-12-08"}
    # Punkterna i ordning, med kallelsens preliminära paragrafer.
    assert [(p["paragraf"], p["rubrik"], p["diarienummer"]) for p in s["punkter"]] == [
        (1, "Val av justerare", []), (2, "Svar på motion om cykelvägar", ["KS/2026-100"]),
        (3, "Mål och budget 2027", ["KS/2026-200"]), (4, "Detaljplan för Västra Ön", ["KS/2026-300"]),
        (5, "Avsägelser och fyllnadsval", [])]
    assert s["punkter"][1]["underlag"] == {"fran": 142, "till": 159, "storlek": 54_000_000,
                                           "url": f"{KF_URL}#page=142"}
    assert s["antal"] == {"punkter": 5, "med_underlag": 3, "arenden_med_tidigare_behandlingar": 0}
    assert s["avvikelser"] == []
    # Förslaget till beslut ur kallelsen (#319), och inget för en punkt där det inte kunde läsas.
    assert s["punkter"][1]["forslag"] == {"inledning": "Kommunstyrelsen föreslår kommunfullmäktige besluta",
                                          "att_satser": ["att anse motionen besvarad."], "olasta_tabeller": []}
    assert s["punkter"][0]["forslag"] is None


def test_sidintervallen():
    punkter = [{"sida": p.sida} for p in PUNKTER]
    # En punkt utan sida får inget underlag, och den sista punkten går till dokumentets slut.
    assert kallelseunderlag.sidintervall(punkter, 300) == [None, (142, 159), None, (160, 169), (170, 300)]
    # Utan känt sidantal har den sista punkten ingen slutsida.
    assert kallelseunderlag.sidintervall(punkter, None)[-1] == (170, None)
    # Två punkter på samma sida.
    assert kallelseunderlag.sidintervall([{"sida": 5}, {"sida": 5}], 9) == [(5, 5), (5, 9)]


def test_omlasningen_med_alla_tar_aven_kallelser_med_sidantal(api, database_url):
    from app.las_kallelser import att_lasa

    with db.connect(database_url) as conn:
        med = kallelse(conn, "KF", date(2026, 12, 14), KF_URL)
        utan = kallelse(conn, "KS", date(2026, 12, 15), "https://harnosand.se/download/ks.pdf", sidor=None)
        kallelse(conn, "SKOL", date(2026, 12, 16), "https://harnosand.se/download/skol.pdf", punkter=(),
                 status="ej_last")
        conn.commit()
        assert [k["id"] for k in att_lasa(conn, date(2026, 1, 1), sidantal=True)] == [utan]
        assert [k["id"] for k in att_lasa(conn, date(2026, 1, 1), alla=True)] == [med, utan]


def test_forslagets_att_satser():
    def forslag(inledning, text):
        return kallelseunderlag.forslaget({"punkter_status": "last"},
                                          {"forslag_inledning": inledning, "forslag": text})

    # En uppställning hör till att-satsen före den, med radbrytningarna kvar.
    assert forslag("Valberedningen föreslår kommunfullmäktige besluta", NL.join([
        "att välja följande:", "Ledamot (3 st) Ersättare (2 st)", "Jonas Bergström (S) Hans Rosengren (S)",
        "att som ordförande utse Jonas Bergström (S)."])) == {
        "inledning": "Valberedningen föreslår kommunfullmäktige besluta",
        "att_satser": [NL.join(["att välja följande:", "Ledamot (3 st) Ersättare (2 st)",
                                "Jonas Bergström (S) Hans Rosengren (S)"]),
                       "att som ordförande utse Jonas Bergström (S)."], "olasta_tabeller": []}
    # Text före den första att-satsen fortsätter inledningen, och utan att-satser är allt inledning.
    assert forslag(None, "Kommunfullmäktige beslutar att lägga ärendet till handlingarna.") == {
        "inledning": "Kommunfullmäktige beslutar att lägga ärendet till handlingarna.", "att_satser": [],
        "olasta_tabeller": []}


def test_utan_last_kallelse_ingen_sida(api, database_url):
    with db.connect(database_url) as conn:
        s = planerat(conn, "KS", date(2026, 12, 15))
        kallelse(conn, "KS", date(2026, 12, 15), "https://harnosand.se/download/ks.pdf", punkter=(), status="ej_last")
        conn.commit()
    assert api.get(f"/api/sammantraden/{s}").status_code == 404


def test_delvis_last_foredragningslista_ger_inga_sidlankar(api, database_url):
    with db.connect(database_url) as conn:
        s = planerat(conn, "KF", date(2026, 12, 14))
        kallelse(conn, "KF", date(2026, 12, 14), KF_URL, status="delvis_fel",
                 fel=("Sidan 9 i föredragningslistan hittades inte",))
        conn.commit()
    svar = api.get(f"/api/sammantraden/{s}").json()
    assert [p["underlag"] for p in svar["punkter"]] == [None] * 5
    assert [p["forslag"] for p in svar["punkter"]] == [None] * 5  # förslaget kan höra till fel punkt
    assert svar["antal"]["med_underlag"] == 0
    [a] = svar["avvikelser"]
    assert "kunde bara delvis läsas (Sidan 9 i föredragningslistan hittades inte)" in a["text"]
    assert a["lank"] == {"titel": "Handlingar kommunfullmäktige 2026-12-14", "url": KF_URL, "sida": None}


def test_ersatt_kallelse_ger_lankar_till_den_nya_versionen(api, database_url):
    with db.connect(database_url) as conn:
        s = planerat(conn, "KF", date(2026, 12, 14))
        gammal = kallelse(conn, "KF", date(2026, 12, 14), KF_URL, sedd=SEDD - timedelta(days=1))
        ny = kallelse(conn, "KF", date(2026, 12, 14), NY_URL)
        conn.execute("UPDATE kallelse SET ersatt_av = %s WHERE id = %s", (ny, gammal))
        conn.commit()
    svar = api.get(f"/api/sammantraden/{s}").json()
    assert svar["kallelse"]["url"] == f"{NY_URL}#page=1"
    assert svar["punkter"][3]["underlag"]["url"] == f"{NY_URL}#page=160"
    assert KF_URL not in str(svar)


def test_kallelse_som_inte_langre_finns_visas_utan_lankar(api, database_url):
    with db.connect(database_url) as conn:
        s = planerat(conn, "KF", date(2026, 12, 14))
        kallelse(conn, "KF", date(2026, 12, 14), KF_URL, sedd=SEDD - timedelta(days=2))
        # Den senaste insamlingen av fullmäktiges kallelser såg en annan kallelse, men inte den här.
        kallelse(conn, "KF", date(2026, 11, 30), "https://harnosand.se/download/kf-11-30.pdf", typ="kungorelse",
                 titel="Kungörelse kommunfullmäktige 2026-11-30")
        conn.commit()
    svar = api.get(f"/api/sammantraden/{s}").json()
    assert svar["kallelse"]["finns_inte_langre"] is True
    assert svar["kallelse"]["url"] is None
    assert svar["kallelse"]["senast_sedd"] == "2026-12-06"
    # Punkterna, diarienumren och sidorna finns kvar, utan länkar.
    assert len(svar["punkter"]) == 5
    assert svar["punkter"][1]["diarienummer"] == ["KS/2026-100"]
    assert svar["punkter"][1]["underlag"] == {"fran": 142, "till": 159, "storlek": 54_000_000, "url": None}
    assert "harnosand.se" not in str(svar["punkter"])


def test_handlingarna_gar_fore_kallelsen(api, database_url):
    with db.connect(database_url) as conn:
        s = planerat(conn, "KF", date(2026, 12, 14))
        kallelse(conn, "KF", date(2026, 12, 14), "https://harnosand.se/download/kungorelse.pdf", typ="kungorelse",
                 punkter=tuple(Punkt(p.paragraf, p.rubrik, p.diarienummer, None) for p in PUNKTER), sidor=3,
                 titel="Kungörelse kommunfullmäktige 2026-12-14")
        kallelse(conn, "KF", date(2026, 12, 14), KF_URL, sedd=SEDD - timedelta(hours=1))
        conn.commit()
    svar = api.get(f"/api/sammantraden/{s}").json()
    assert svar["kallelse"]["typ"] == "handlingar"
    assert svar["antal"]["med_underlag"] == 3


def test_kalendern_och_ics_floden_lankar_till_sammantradessidan(api, kf, database_url):
    with db.connect(database_url) as conn:
        utan = planerat(conn, "KF", date(2027, 1, 25))
        conn.commit()
    handelser = {h["id"]: h for h in api.get("/api/kalender?organ=KF").json()["handelser"]}
    assert handelser[kf]["kallelsens_punkter"] is True
    assert handelser[utan]["kallelsens_punkter"] is False
    flode = api.get("/kalender/kommunfullmaktige.ics").text.replace("\r\n ", "")
    assert f"/politik/sammantraden/{kf}" in flode
    assert f"/kalender?sammantrade={utan}" in flode
    assert f"/kalender?sammantrade={kf}" not in flode
    ett = api.get(f"/kalender/sammantraden/{kf}.ics").text.replace("\r\n ", "")
    assert f"URL:http://testserver/politik/sammantraden/{kf}" in ett


# Ärendekedjan och underlaget efter protokollet, med skolnämndens protokoll och kallelse 2026-10-01 (#109).

SKOL_DEC = "https://harnosand.se/download/18.3/3/Kallelse%20skoln%C3%A4mnden%202026-12-03.pdf"


@pytest.fixture
def skolapi(database_url, google) -> TestClient:
    a = TestClient(skapa_app(database_url, google, kallor=[Kalla()], anonym_lasning=True))
    kor(a)
    a.post("/api/auth/logga-ut")
    return a


def test_arendekedjan_for_en_punkt_utan_kopplingsforslag(skolapi, database_url):
    oktober = skol(skolapi)
    with db.connect(database_url) as conn:
        s = planerat(conn, "SKOL", date(2026, 12, 3))
        kallelse(conn, "SKOL", date(2026, 12, 3), SKOL_DEC, typ="kallelse", sidor=20,
                 titel="Kallelse skolnämnden 2026-12-03", punkter=(
                     Punkt(120, "Svar på motion om kontinuitet i allmän förskola", ("SKN/2026-717",), 5),
                     Punkt(121, "Nytt ärende", ("SKN/2026-900",), 9)))
        # Ett kopplingsförslag från § 105 till § 104 ska inte synas i kedjan.
        conn.execute(
            """
            INSERT INTO koppling (fran_sammantrade_id, fran_paragraf, till_sammantrade_id, till_paragraf, grund,
                                  underlag, status)
            VALUES (%s, 104, %s, 105, 'hanvisning', 'test', 'forslag')
            """,
            (oktober, oktober),
        )
        koppla(conn)
        conn.commit()
    svar = skolapi.get(f"/api/sammantraden/{s}").json()
    forsta, andra = svar["punkter"]
    [arende] = forsta["arenden"]
    assert [(b["sammantrade"]["id"], b["paragraf"]) for b in arende["behandlingar"]] == [(oktober, 105)]
    b = arende["behandlingar"][0]
    assert b["sammantrade"]["organ"] == {"id": "SKOL", "namn": "Skolnämnden"}
    assert b["sammantrade"]["datum"] == "2026-10-01"
    assert b["rubrik"] == "Svar på motion om kontinuitet i allmän förskola"
    assert b["utfall"]["typ"] in ("beslut", "forslag")
    assert skolapi.get(f"/api/arenden/{arende['id']}").status_code == 200
    # Märkningarna (#319) är desamma som på sammanträdets sida.
    protokollet = skolapi.get(f"/api/sammantraden/{oktober}").json()
    assert b["markningar"] == next(r["markningar"] for r in protokollet["behandlingar"] if r["paragraf"] == 105)
    assert andra["arenden"] == []
    assert svar["antal"]["arenden_med_tidigare_behandlingar"] == 1


def test_behandlingen_far_lanken_underlag_ur_kallelsen(skolapi, database_url):
    s = skol(skolapi)
    with db.connect(database_url) as conn:
        punkter = conn.execute(
            """
            SELECT p.paragraf, p.sida, k.sidor FROM kallelsepunkt p JOIN kallelse k ON k.id = p.kallelse_id
            WHERE k.url = %s ORDER BY p.ordning
            """,
            (SKOL_URL,),
        ).fetchall()
    assert punkter[0]["sidor"] == 15  # sidantalet sparas när föredragningslistan läses
    sammantrade = skolapi.get(f"/api/sammantraden/{s}").json()
    assert "kommande" not in sammantrade
    per_nr = {b["paragraf"]: b for b in sammantrade["behandlingar"]}
    assert per_nr[105]["underlag"] == {"fran": 13, "till": 13, "storlek": 17_400_000, "url": f"{SKOL_URL}#page=13",
                                       "titel": "Kallelse skolnämnden 2026-10-01, med bilagor", "typ": "kallelse"}
    b = skolapi.get(f"/api/sammantraden/{s}/behandlingar/105").json()
    assert b["underlag"]["url"] == f"{SKOL_URL}#page=13"
    # Paragrafsidan och sammanträdessidan ger samma underlag.
    assert b["underlag"] == per_nr[105]["underlag"]


def test_kalendern_anger_storlek_och_om_handlingarna_ar_lasta(api, database_url):
    """Översiktens länkar (#331): storleken finns på kallelsen som på handlingarna, och `handlingar_lasta` skiljer
    en sida med handlingarna från en sida med bara kungörelsens ärenden."""
    def kungorelse(conn, d: date) -> None:
        kallelse(conn, "KF", d, f"https://harnosand.se/download/kung-{d}.pdf", typ="kungorelse", titel="Kungörelse")

    with db.connect(database_url) as conn:
        for organ, dag in [("SKOL", 17), ("KF", 14), ("KF", 15), ("KF", 16), ("SAM", 17), ("SOC", 17)]:
            planerat(conn, organ, date(2026, 12, dag))
        kallelse(conn, "SKOL", date(2026, 12, 17), SKOL_URL, typ="kallelse", titel="Kallelse skolnämnden")
        kungorelse(conn, date(2026, 12, 14))
        # Handlingarna har kommit, men deras föredragningslista är inte läst: sidan har bara kungörelsens ärenden.
        kungorelse(conn, date(2026, 12, 15))
        kallelse(conn, "KF", date(2026, 12, 15), KF_URL, punkter=(), status="fel")
        kungorelse(conn, date(2026, 12, 16))
        kallelse(conn, "KF", date(2026, 12, 16), NY_URL)
        kallelse(conn, "SAM", date(2026, 12, 17), "https://harnosand.se/download/sam.pdf", typ="kallelse",
                 punkter=(), status="ej_last")
        conn.commit()

    h = {(x["organ"]["id"], x["datum"][-2:]): x for x in api.get("/api/kalender").json()["handelser"]}
    assert h["SKOL", "17"]["kallelse"] == {"titel": "Kallelse skolnämnden", "url": SKOL_URL, "typ": "kallelse",
                                           "storlek": 54_000_000}
    assert h["KF", "14"]["kallelse"]["storlek"] == 54_000_000
    assert {k: (x["kallelsens_punkter"], x["handlingar_lasta"]) for k, x in h.items()} == {
        ("SKOL", "17"): (True, True),
        ("KF", "14"): (True, False),
        ("KF", "15"): (True, False),
        ("KF", "16"): (True, True),
        ("SAM", "17"): (False, False),
        ("SOC", "17"): (False, False),
    }
