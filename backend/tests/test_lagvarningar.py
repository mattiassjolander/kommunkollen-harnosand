"""Lagvarningar (#243): uppgifterna tyder på att något kan avvika från kommunallagen. Bara för redaktionen.

Varje kontroll testas både med fall som ska ge en varning och fall som inte ska det, också när uppgiften saknas
eller är osäker.
"""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import db, lagvarningar, motioner
from test_nytt import kor, logga_in

IDAG = date(2026, 11, 20)


def sammantrade(database_url: str, organ: str, datum: str, *, avvikelser: str = "[]", ocr: bool = False) -> int:
    kor(database_url, "INSERT INTO datakalla (id, titel, url) VALUES ('protokoll', 'Protokoll', 'https://x') "
                      "ON CONFLICT DO NOTHING")
    korning = kor(database_url, "INSERT INTO insamlingskorning (utlosare) VALUES ('manuell') RETURNING id")["id"]
    dok = kor(database_url,
              """INSERT INTO dokument (datakalla_id, url, version, filnamn, typ, organ, sha256, storlek, innehall,
                                       hamtad, korning_id)
                 VALUES ('protokoll', %s, 1, 'p.pdf', 'protokoll', %s, 'x', 1, '\\x00', now(), %s) RETURNING id""",
              (f"https://harnosand.se/{organ}-{datum}.pdf", organ, korning))["id"]
    # Protokollets text: närvarolistan på sidan 2, § 5 på sidan 4.
    kor(database_url, "INSERT INTO dokumenttext (dokument_id, sidor) VALUES (%s, %s)",
        (dok, ["Försättsblad", "Beslutande\nAnna Ek (S)\nBo Ås (M)", "§ 4 Val", "§ 5 Försäljning av fastighet"]))
    return kor(database_url,
               """INSERT INTO sammantrade (organ, nyckel, datum, dokument_id, tolkning, tolkad, avvikelser, ocr)
                  VALUES (%s, %s, %s, %s, 'tolkad', now(), %s::jsonb, %s) RETURNING id""",
               (organ, datum, datum, dok, avvikelser, ocr))["id"]


def narvaro(database_url: str, sid: int, namn: str, parti: str = "S", jav=(), paragrafer=None,
            kategori: str = "beslutande") -> None:
    kor(database_url,
        """INSERT INTO narvaro (sammantrade_id, ordning, namn, parti, kategori, paragrafer, jav)
           VALUES (%s, (SELECT count(*) FROM narvaro WHERE sammantrade_id = %s), %s, %s, %s, %s, %s)""",
        (sid, sid, namn, parti, kategori, paragrafer, list(jav)))


def behandling(database_url: str, sid: int, paragraf: int, rubrik: str = "Försäljning av fastighet") -> int:
    return kor(database_url,
               """INSERT INTO behandling (sammantrade_id, ordning, paragraf, rubrik, beslut)
                  VALUES (%s, %s, %s, %s, 'Beslutet') RETURNING id""",
               (sid, paragraf, paragraf, rubrik))["id"]


def votering(database_url: str, bid: int, roster: list[tuple[str, str]]) -> None:
    vid = kor(database_url, "INSERT INTO votering (behandling_id, ordning) VALUES (%s, 0) RETURNING id", (bid,))["id"]
    for i, (namn, rost) in enumerate(roster):
        kor(database_url, "INSERT INTO rost (votering_id, ordning, namn, rost) VALUES (%s, %s, %s, %s)",
            (vid, i, namn, rost))


def mandat(database_url: str, valar: int, antal: int) -> None:
    """Valmyndighetens uppgifter (#65): `antal` mandat i kommunfullmäktige efter valet `valar`."""
    kor(database_url, "INSERT INTO valfil (valar, fil, url, hamtad) VALUES (%s, 'ledamoter_med_historik', 'x', now())",
        (valar,))
    for i in range(antal):
        kor(database_url,
            """INSERT INTO valledamot (valar, kandidatnummer, parti, mandat, namn, hamtad)
               VALUES (%s, %s, 'S', %s, %s, now())""", (valar, i, i + 1, f"Ledamot {i}"))


def berakna(database_url: str, kontroll: str) -> list[lagvarningar.Varning]:
    with db.connect(database_url) as conn:
        return [v for v in lagvarningar.berakna(conn, IDAG) if v.kontroll == kontroll]


def uppdatera(database_url: str) -> dict:
    with db.connect(database_url) as conn:
        ut = lagvarningar.uppdatera(conn, idag=IDAG)
        conn.commit()
    return ut


# a. Jäv (KL 5 kap. 47 §, 6 kap. 30 §)

def jav_fall(database_url: str, organ: str = "KF", rost: str = "ja", **kw) -> int:
    sid = sammantrade(database_url, organ, "2025-04-28")
    narvaro(database_url, sid, "Anna Ek", jav=[5], **kw)
    narvaro(database_url, sid, "Bo Ås", parti="M")
    behandling(database_url, sid, 4, "Val")
    votering(database_url, behandling(database_url, sid, 5), [("Anna Ek", rost), ("Bo Ås", "nej")])
    return sid


def test_javig_ledamot_som_rostar_ger_en_varning(api, database_url):
    sid = jav_fall(database_url)
    [v] = berakna(database_url, "jav")
    assert (v.lagrum, v.organ, v.sammantrade_id, v.paragraf, v.sida) == ("5:47", "KF", sid, 5, 4)
    assert v.text == ("Anna Ek (S) står som jävig vid § 5 i närvarolistan och har en röst i voteringslistan för "
                      "samma paragraf (votering 1: ja).")
    # Underlaget: närvarolistan på sidan 2 och voteringen i § 5 på sidan 4.
    assert [(u["paragraf"], u["sida"]) for u in v.underlag] == [(None, 2), (5, 4)]
    assert v.underlag[1]["dokument"].endswith("#page=4")


def test_jav_i_en_namnd_har_ett_annat_lagrum(api, database_url):
    jav_fall(database_url, organ="SN")
    assert [v.lagrum for v in berakna(database_url, "jav")] == ["6:30"]


@pytest.mark.parametrize("fall", ["franvarande", "annan_paragraf", "samma_namn_tva_ganger", "rattad"])
def test_ingen_javsvarning_nar_uppgiften_saknas_eller_ar_osaker(api, database_url, fall):
    if fall == "franvarande":
        # Den jäviga står som frånvarande i voteringslistan: hon röstade inte.
        jav_fall(database_url, rost="franvarande")
    elif fall == "annan_paragraf":
        sid = sammantrade(database_url, "KF", "2025-04-28")
        narvaro(database_url, sid, "Anna Ek", jav=[4])
        votering(database_url, behandling(database_url, sid, 5), [("Anna Ek", "ja")])
    elif fall == "samma_namn_tva_ganger":
        # Två personer med samma namn: det går inte att veta vem som röstade.
        sid = jav_fall(database_url)
        narvaro(database_url, sid, "Anna Ek", parti="C")
    else:
        sid = jav_fall(database_url)
        kor(database_url,
            """INSERT INTO rattelse (sammantrade_id, objekt, paragraf, votering, namn, falt, nytt, motivering, status,
                                     redaktor)
               VALUES (%s, 'rost', 5, 1, 'Anna Ek', 'rost', '"franvarande"', 'Fel i tolkningen', 'publicerad', 'x')""",
            (sid,))
    assert berakna(database_url, "jav") == []


# b. Beslutförhet (KL 5 kap. 45 §)

def beslutforhet_fall(database_url: str, beslutande: int, datum: str = "2025-04-28", **kw) -> int:
    sid = sammantrade(database_url, "KF", datum, **kw)
    for i in range(beslutande):
        narvaro(database_url, sid, f"Person {i}")
    narvaro(database_url, sid, "Ersättare Ej", kategori="ej_tjanstgorande")
    behandling(database_url, sid, 4)
    behandling(database_url, sid, 5)
    return sid


def test_hogst_halften_narvarande_i_fullmaktige_ger_en_varning(api, database_url):
    mandat(database_url, 2022, 41)
    sid = beslutforhet_fall(database_url, 20)
    [v] = berakna(database_url, "beslutforhet")
    assert (v.lagrum, v.sammantrade_id, v.paragraf, v.paragrafer) == ("5:45", sid, None, [4, 5])
    assert v.text == ("Närvarolistan anger 20 beslutande under sammanträdet. Kommunfullmäktige har 41 ledamöter under "
                      "mandatperioden 2022–2026, och mer än hälften är minst 21.")


def test_beslutforhet_per_paragraf(api, database_url):
    # Tio ledamöter var bara med vid § 4, så vid § 5 var de 15 av 41.
    mandat(database_url, 2022, 41)
    sid = beslutforhet_fall(database_url, 15)
    for i in range(10):
        narvaro(database_url, sid, f"Deltid {i}", paragrafer=[4])
    [v] = berakna(database_url, "beslutforhet")
    assert (v.paragraf, v.paragrafer) == (5, [5])
    assert v.text.startswith("Närvarolistan anger 15 beslutande vid § 5.")


@pytest.mark.parametrize("fall", ["mer_an_halften", "utan_mandat", "flaggad_narvarolista", "ocr", "ingen_beslutande",
                                  "fore_mandatperioden"])
def test_ingen_beslutforhetsvarning_nar_uppgiften_saknas_eller_ar_osaker(api, database_url, fall):
    if fall != "utan_mandat":
        mandat(database_url, 2022, 41)
    if fall == "mer_an_halften":
        beslutforhet_fall(database_url, 21)
    elif fall == "flaggad_narvarolista":
        beslutforhet_fall(database_url, 20, avvikelser='["Närvarolistan kunde inte läsas helt"]')
    elif fall == "ocr":
        beslutforhet_fall(database_url, 20, ocr=True)
    elif fall == "ingen_beslutande":
        beslutforhet_fall(database_url, 0)
    elif fall == "fore_mandatperioden":
        # Mandatperioden efter valet 2022 börjar den 15 oktober 2022 (KL 5 kap. 9 §).
        beslutforhet_fall(database_url, 20, datum="2022-10-14")
    else:
        beslutforhet_fall(database_url, 20)
    assert berakna(database_url, "beslutforhet") == []


def test_mandatperioden():
    assert lagvarningar.mandatperiod(date(2022, 10, 15), [2022, 2026]) == 2022
    assert lagvarningar.mandatperiod(date(2026, 10, 14), [2022, 2026]) == 2022
    assert lagvarningar.mandatperiod(date(2026, 10, 15), [2022, 2026]) == 2026
    assert lagvarningar.mandatperiod(date(2026, 10, 15), [2022]) is None


# c. Motioner (KL 5 kap. 35 §)

def motionsfall(database_url: str, monkeypatch, behandlingar: list[tuple]) -> dict[str, int]:
    """Sammanträden och behandlingar för en motion: (datum, paragraf, rubrik, beslut, arende_id)."""
    sids = {}
    rader = []
    for datum, paragraf, rubrik, beslut, arende in behandlingar:
        if datum not in sids:
            sids[datum] = sammantrade(database_url, "KF", datum)
        behandling(database_url, sids[datum], paragraf, rubrik)
        rader.append({"arende_id": arende, "organ": "KF", "datum": date.fromisoformat(datum),
                      "sammantrade_id": sids[datum], "paragraf": paragraf, "rubrik": rubrik, "beslut": beslut,
                      "diarienummer": [], "typ": "motion", "motionarer": []})
    monkeypatch.setattr(motioner, "daterade", lambda conn: rader)
    return sids


VACKT = "Kommunfullmäktige beslutar\natt överlämna motionen till kommunstyrelsen för beredning."


def test_motion_som_inte_besvarats_inom_ett_ar_ger_en_varning(api, database_url, monkeypatch):
    sids = motionsfall(database_url, monkeypatch, [
        ("2025-04-28", 5, "Motion - Cykelvägar", VACKT, 1),
        ("2025-12-01", 4, "Motion - Fler bänkar", VACKT, 2),
    ])
    [v] = berakna(database_url, "motion")
    assert (v.lagrum, v.sammantrade_id, v.paragraf, v.sida) == ("5:35", sids["2025-04-28"], 5, 4)
    assert v.text == ("Motion - Cykelvägar. Motionen väcktes 2025-04-28 och har inte besvarats i kommunfullmäktige "
                      "(571 dagar).")


def test_motion_som_besvarades_efter_mer_an_ett_ar(api, database_url, monkeypatch):
    sids = motionsfall(database_url, monkeypatch, [
        ("2024-04-29", 5, "Motion - Cykelvägar", VACKT, 1),
        ("2025-05-26", 4, "Motion - Cykelvägar", "Kommunfullmäktige beslutar\natt avslå motionen.", 1),
        ("2024-09-30", 5, "Motion - Fler bänkar", VACKT, 2),
        ("2025-09-29", 4, "Motion - Fler bänkar", "Kommunfullmäktige beslutar\natt bifalla motionen.", 2),
    ])
    [v] = berakna(database_url, "motion")
    assert v.sammantrade_id == sids["2024-04-29"]
    assert v.text == "Motion - Cykelvägar. Motionen väcktes 2024-04-29 och besvarades 2025-05-26, 392 dagar senare."
    assert [u["sammantrade"]["id"] for u in v.underlag] == [sids["2024-04-29"], sids["2025-05-26"]]


def test_motion_utan_saker_uppgift_om_nar_den_vacktes_ger_ingen_varning(api, database_url, monkeypatch):
    # Den första behandlingen är inte fullmäktiges beslut att överlämna motionen, så när den väcktes är okänt.
    motionsfall(database_url, monkeypatch, [
        ("2023-04-24", 5, "Motion - Cykelvägar", "Kommunstyrelsen beslutar att föreslå avslag.", 1),
    ])
    assert berakna(database_url, "motion") == []


# Lagring, status och behörighet

def test_statusen_bevaras_vid_omtolkning(redaktor: TestClient, database_url):
    sid = jav_fall(database_url)
    assert uppdatera(database_url)["nya"] == 1
    [v] = redaktor.get("/api/lagvarningar").json()["varningar"]
    assert (v["status"], v["lagrum"]["namn"], v["kontrollnamn"]) == ("ny", "KL 5 kap. 47 §", "Jävig ledamot röstar")
    svar = redaktor.post(f"/api/lagvarningar/{v['id']}/status",
                         json={"status": "inte_avvikelse", "datum": "2026-11-20", "anteckning": "Ledamoten gick ut."})
    assert svar.status_code == 200, svar.text
    assert (svar.json()["status"], svar.json()["statusnamn"]) == ("inte_avvikelse", "Inte en avvikelse")

    # Omtolkningen ersätter närvaro och behandlingar med nya rader, med andra id.
    kor(database_url, "DELETE FROM narvaro WHERE sammantrade_id = %s", (sid,))
    kor(database_url, "DELETE FROM behandling WHERE sammantrade_id = %s", (sid,))
    narvaro(database_url, sid, "Anna Ek", jav=[5])
    votering(database_url, behandling(database_url, sid, 5), [("Anna Ek", "ja")])
    assert uppdatera(database_url)["nya"] == 0
    [efter] = redaktor.get("/api/lagvarningar").json()["varningar"]
    assert (efter["id"], efter["status"], efter["anteckning"], efter["hittas"]) == (
        v["id"], "inte_avvikelse", "Ledamoten gick ut.", True)

    # En ny tolkning där ledamoten inte röstar: varningen med status sparas som "hittas inte längre".
    kor(database_url, "UPDATE rost SET rost = 'franvarande'")
    assert uppdatera(database_url)["inaktuella"] == 1
    [inaktuell] = redaktor.get("/api/lagvarningar").json()["varningar"]
    assert (inaktuell["status"], inaktuell["hittas"]) == ("inte_avvikelse", False)


def test_en_ny_varning_som_inte_langre_hittas_tas_bort(redaktor: TestClient, database_url):
    jav_fall(database_url)
    uppdatera(database_url)
    kor(database_url, "UPDATE rost SET rost = 'franvarande'")
    assert uppdatera(database_url)["borttagna"] == 1
    assert redaktor.get("/api/lagvarningar").json()["varningar"] == []


def test_filter_och_markeringen_for_sammantradet(redaktor: TestClient, database_url):
    mandat(database_url, 2022, 41)
    sid = jav_fall(database_url)
    for i in range(18):
        narvaro(database_url, sid, f"Person {i}")
    uppdatera(database_url)
    alla = redaktor.get("/api/lagvarningar").json()
    assert {x["id"]: x["antal"] for x in alla["lagrum"]} == {"5:35": 0, "5:45": 1, "5:47": 1, "6:30": 0}
    assert [x["antal"] for x in alla["statusar"]] == [2, 0, 0, 0]
    assert [v["kontroll"] for v in redaktor.get("/api/lagvarningar", params={"lagrum": "5:47"}).json()["varningar"]] == ["jav"]
    assert redaktor.get("/api/lagvarningar", params={"status": "anmald"}).json()["varningar"] == []
    assert redaktor.get("/api/lagvarningar", params={"lagrum": "1:1"}).status_code == 422
    # Sammanträdessidan visar båda, paragrafsidan för § 4 bara beslutförheten.
    assert len(redaktor.get("/api/lagvarningar", params={"sammantrade": sid}).json()["varningar"]) == 2
    assert [v["kontroll"] for v in redaktor.get("/api/lagvarningar", params={"sammantrade": sid, "paragraf": 4})
            .json()["varningar"]] == ["beslutforhet"]
    v = alla["varningar"][0]
    assert v["forklaring"] and v["underlag"] and v["lank"].startswith("/api/dokument/")


def test_lasare_nar_inte_lagvarningarna(api: TestClient, database_url):
    jav_fall(database_url)
    uppdatera(database_url)
    assert api.get("/api/lagvarningar").status_code == 401
    assert api.post("/api/auth/test/lasare").status_code == 200
    assert api.get("/api/lagvarningar").status_code == 403
    assert api.get("/api/lagvarningar", params={"sammantrade": 1}).status_code == 403
    assert api.post("/api/lagvarningar/1/status", json={"status": "anmald"}).status_code == 403
    # Utgivaren ser varningarna men sätter inte status.
    assert api.post("/api/auth/test/utgivare").status_code == 200
    [v] = api.get("/api/lagvarningar").json()["varningar"]
    assert api.post(f"/api/lagvarningar/{v['id']}/status", json={"status": "anmald"}).status_code == 403


def test_ogiltig_status(redaktor: TestClient, database_url):
    jav_fall(database_url)
    uppdatera(database_url)
    [v] = redaktor.get("/api/lagvarningar").json()["varningar"]
    assert redaktor.post(f"/api/lagvarningar/{v['id']}/status", json={"status": "lagbrott"}).status_code == 422
    assert redaktor.post("/api/lagvarningar/999999/status", json={"status": "anmald"}).status_code == 404


def test_nya_lagvarningar_i_nytt_sedan_senast_bara_for_redaktionen(api: TestClient, database_url):
    for roll in ("lasare", "redaktor"):
        logga_in(api, roll, database_url, for_dagar_sedan=5)
    jav_fall(database_url)
    uppdatera(database_url)
    logga_in(api, "lasare", database_url)
    assert "lagvarningar" not in [g["typ"] for g in api.get("/api/nytt").json()["grupper"]]
    logga_in(api, "redaktor", database_url)
    grupp = next(g for g in api.get("/api/nytt").json()["grupper"] if g["typ"] == "lagvarningar")
    assert grupp["antal"] == 1
    assert grupp["poster"][0]["text"] == "Jävig ledamot röstar (KL 5 kap. 47 §)"
    assert grupp["poster"][0]["till"] == "/redaktion/lagvarningar?organ=KF&status=ny"
