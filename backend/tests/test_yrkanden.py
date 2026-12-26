"""Yrkandena delas där en rad börjar med personer och ett yrkandeverb, och att-satserna sparas som en lista (#284).

`ks-2026-12-01-par-173-urval.pdf` är första sidan och sidorna 8–11 ur kommunstyrelsens protokoll 2026-12-01, med § 173.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.protokolltolkning import (_NAMN_PARTI, _YRKANDESTART, _att_satser, _reservationer, _skal_i, _yrkanden, motionarer,
                                   tolka)

FIXTURER = Path(__file__).parent / "fixtures" / "protokoll"
INSPELNINGAR = Path(__file__).parent / "recordings" / "harnosand"


def test_ks_paragraf_173_ger_fem_yrkanden_med_att_satser():
    t = tolka((FIXTURER / "ks-2026-12-01-par-173-urval.pdf").read_bytes())
    [b] = [b for b in t.behandlingar if b.paragraf == 173]
    assert [y.personer for y in b.yrkanden] == [
        [("Jonas Bergström", "S")],
        [("Knapp Britta Thyr", "MP")],
        [("Jonas Bergström", "S")],
        [("Emil Karlsson", "V"), ("Johan Wester", "C")],
        [("Glenn Sehlin", "SD")],
    ]
    jonas, knapp = b.yrkanden[0], b.yrkanden[1]
    assert jonas.inledning == "Jonas Bergström (S) yrkar"
    assert jonas.att_satser == [
        "att omtag görs gällande investeringsprojekt Nybrogatan. 2 mnkr avsätts 2027 för vidare projektering av projektet.",
        "att ytterligare förstärka investeringar i välfärdsteknologi inom äldreomsorg med 6 mnkr för 2028 samt 2 mnkr "
        "för 2029.",
        "att projekt Västra Saltvik pausas avseende 2028 års investering för vidare utredning,",
        # Slutar med "samt" och en sidbrytning, som i protokollet.
        "att uppdra till kommundirektören att inför kommande investeringsplan säkerställa att samtliga investeringar är "
        "väl förankrade i berörda nämnder och därmed överensstämmer med kommunens strategiska planering, samt",
    ]
    # Hela texten sparas också, med punkterna.
    assert jonas.text.startswith("Jonas Bergström (S) yrkar • att omtag")
    assert jonas.text.endswith("strategiska planering, samt")
    # "att" mitt på en rad är löptext.
    assert knapp.att_satser == []
    assert knapp.inledning == knapp.text
    assert knapp.text.startswith("Knapp Britta Thyr (MP) yrkar bifall till kommunstyrelseförvaltningens förslag")
    assert knapp.text.endswith("lägga till att-satsen att under 2027 tvärpolitiskt utarbeta en ny investeringsplan för "
                               "långsiktighet och stabilitet i kommunens investeringar.")


def test_ny_rad_med_person_och_verb_borjar_ett_nytt_yrkande_utan_punkt():
    y = _yrkanden([
        "Anna Andersson (S) yrkar",
        "att förslaget bifalls, samt",
        "Bo Berg (M), Cecilia Ceder (L) och",
        "David Dal (KD) ställer sig bakom Anna Anderssons (S)",
        "förslag",
        "Eva Ek (C) instämmer i",
        "Bo Bergs (M) yrkande",
    ])
    assert [p for x in y for p in [x.personer]] == [
        [("Anna Andersson", "S")],
        [("Bo Berg", "M"), ("Cecilia Ceder", "L"), ("David Dal", "KD")],
        [("Eva Ek", "C")],
    ]
    assert y[0].att_satser == ["att förslaget bifalls, samt"]
    # Ett namn i genitiv i början av en rad börjar inget yrkande.
    assert y[1].text == "Bo Berg (M), Cecilia Ceder (L) och David Dal (KD) ställer sig bakom Anna Anderssons (S) förslag"
    assert y[2].text == "Eva Ek (C) instämmer i Bo Bergs (M) yrkande"


def test_rad_som_fortsatter_ett_avstavat_namn_borjar_inget_yrkande():
    [y] = _yrkanden([
        "Krister McCarthy (S), Baran Hosseini (-) och Ann-",
        "Kristine Elfvendal (S) yrkar bifall till kommunstyrelsens förslag.",
    ])
    assert y.personer == [("Krister McCarthy", "S"), ("Baran Hosseini", "-"), ("Ann-Kristine Elfvendal", "S")]


def test_namn_som_radbryts_utan_bindestreck_borjar_inget_yrkande():
    # KS 2026-09-29 § 136: förnamnet står sist på raden och resten av namnet på nästa.
    [jonas, ovriga] = _yrkanden([
        "Jonas Bergström (S) föreslår tillägg till liggande förslag.",
        "Monica Fällström (S), Ann Kristine Elfvendal (S), Lotta Visén (S), Knapp",
        "Britta Thyr (MP) och Emil Karlsson (V) ställer sig bakom Jonas förslag.",
    ])
    assert jonas.text == "Jonas Bergström (S) föreslår tillägg till liggande förslag."
    assert ovriga.personer == [("Monica Fällström", "S"), ("Ann Kristine Elfvendal", "S"), ("Lotta Visén", "S"),
                               ("Knapp Britta Thyr", "MP"), ("Emil Karlsson", "V")]
    # SAM 2023-08-24 § 119.
    [y] = _yrkanden([
        "Christian Wasell (M), Ronja Von Post (M), Per-Eric Norberg (C), Charlotte",
        "Höglund Bystedt (SD), Glenn Sehlin (SD) och Anders Bergqvist (V) yrkar",
        "på att parkeringsutredningen ska redovisas för nämnden i sin helhet.",
    ])
    assert y.personer == [("Christian Wasell", "M"), ("Ronja Von Post", "M"), ("Per-Eric Norberg", "C"),
                          ("Charlotte Höglund Bystedt", "SD"), ("Glenn Sehlin", "SD"), ("Anders Bergqvist", "V")]
    # SAM 2024-03-27 § 39, med "och" före den sista personen.
    [y] = _yrkanden([
        "Per-Eric Norberg (C), Christian Wasell (M), Ronja von Post (M), Charlotte",
        "Höglund Bystedt (SD) och Anders Bergqvist (V) yrkar på att lägga till: som ska gälla.",
    ])
    assert y.personer == [("Per-Eric Norberg", "C"), ("Christian Wasell", "M"), ("Ronja von Post", "M"),
                          ("Charlotte Höglund Bystedt", "SD"), ("Anders Bergqvist", "V")]


@pytest.mark.parametrize("namn", ["Ronja von Post", "Erik af Berg", "Eva van der Berg", "Anna de la Cour",
                                  "Anna-Karin Ek von Berg"])
def test_namn_med_sma_ord_ar_en_person(namn):
    y = _yrkanden(["Bo Berg (S) yrkar avslag", f"{namn} (M) yrkar bifall", f"Cecilia Ceder (L) och {namn} (M)",
                   "instämmer i förslaget."])
    assert [x.personer for x in y] == [[("Bo Berg", "S")], [(namn, "M")], [("Cecilia Ceder", "L"), (namn, "M")]]
    [r] = _reservationer(f"Bo Berg (S) och {namn} (M) reserverar sig mot beslutet.")
    assert r.personer == [("Bo Berg", "S"), (namn, "M")]
    [skal] = _skal_i([f"{namn} (M) lämnar följande motivering till återremissen:", "Underlaget saknar kostnader."],
                     "votering")
    assert (skal.text, skal.personer) == ("Underlaget saknar kostnader.", [(namn, "M")])
    assert motionarer(f"{namn} (M) har lämnat in en motion om belysning.") == [(namn, "M")]


@pytest.mark.parametrize("rader", [
    ["Bo Berg (S), Ronja", "von Post (M) och Eva Ek (C) yrkar bifall."],
    ["Bo Berg (S), Ronja von", "Post (M) och Eva Ek (C) yrkar bifall."],
    ["Bo Berg (S), Ronja von", "Post Ceder (M) och Eva Ek (C) yrkar bifall."],
])
def test_namn_med_litet_ord_far_radbrytas(rader):
    [y] = _yrkanden(rader)
    assert [p for _, p in y.personer] == ["S", "M", "C"]
    assert y.personer[1][0].startswith("Ronja von Post")


@pytest.mark.parametrize("text", [
    "Förslaget från Bo Berg (S)",
    "Yrkandet av Bo Berg (S)",
    "Ordföranden och Bo Berg (S)",
    "Nämnden den Bo Berg (S)",
])
def test_andra_sma_ord_hor_inte_till_namnet(text):
    assert [m["namn"] for m in _NAMN_PARTI.finditer(text)] == ["Bo Berg"]


def test_sidhuvudet_forts_blir_inget_yrkande():
    # SOC 2023-05-30 § 60: sidhuvudet "§ 60. Fort" står mellan två yrkanden.
    y = _yrkanden([
        "Krister Mc Carthy (S) yrkar på tillägg av en att-sats.",
        "§ 60. Fort",
        "Krister Mc Carthy (S) yrkar på att den föreslagna att-satsen ändras.",
    ])
    assert [x.text for x in y] == ["Krister Mc Carthy (S) yrkar på tillägg av en att-sats.",
                                   "Krister Mc Carthy (S) yrkar på att den föreslagna att-satsen ändras."]


def test_att_satser_vid_punkter_och_rader_som_borjar_med_att():
    [y] = _yrkanden([
        "Anna Andersson (S) yrkar att kommunstyrelsen",
        "beslutar",
        "– att anta planen,",
        "* att uppdra åt förvaltningen att åter-",
        "komma, och",
        "att ärendet i övrigt bifalls.",
    ])
    assert y.inledning == "Anna Andersson (S) yrkar att kommunstyrelsen beslutar"
    assert y.att_satser == ["att anta planen,", "att uppdra åt förvaltningen att återkomma, och",
                            "att ärendet i övrigt bifalls."]


@pytest.mark.parametrize(("rader", "inledning", "satser"), [
    # SAM 2024-09-26 § 121 och SAM 2023-06-21 § 109: verbet och prepositionen inleder listan.
    (["Anna Berg (S) yrkar på", "att avslå förslaget till yttrande, och", "att nämnden ser fördelar med förslaget."],
     "Anna Berg (S) yrkar på", ["att avslå förslaget till yttrande, och", "att nämnden ser fördelar med förslaget."]),
    (["Anna Berg (S) yrkar på att nämnden ska besluta om", "att ge förvaltningen i uppdrag att utreda frågan,",
      "att återkomma i maj, samt", "att informera nämnden."],
     "Anna Berg (S) yrkar på att nämnden ska besluta om",
     ["att ge förvaltningen i uppdrag att utreda frågan,", "att återkomma i maj, samt", "att informera nämnden."]),
    (["Anna Berg (S) yrkar", "på", "att avslå förslaget."], "Anna Berg (S) yrkar på", ["att avslå förslaget."]),
    (["Nämnden beslutar om", "att anta planen."], "Nämnden beslutar om", ["att anta planen."]),
    # Andra ord före prepositionen: meningen fortsätter på nästa rad.
    (["Nämnden beslutar", "att lägga informationen till handlingarna med", "att förklara uppdraget slutfört."],
     "Nämnden beslutar", ["att lägga informationen till handlingarna med att förklara uppdraget slutfört."]),
    (["Nämnden beslutar", "att avsätta 4,2 mnkr för", "att öka tryggheten."],
     "Nämnden beslutar", ["att avsätta 4,2 mnkr för att öka tryggheten."]),
    (["Kommunstyrelsen beslutar", "att kalla skolnämndens presidium för", "att inleda dialog."],
     "Kommunstyrelsen beslutar", ["att kalla skolnämndens presidium för att inleda dialog."]),
    (["Nämnden beslutar", "att spara genom", "att verksamheterna samordnas."],
     "Nämnden beslutar", ["att spara genom att verksamheterna samordnas."]),
])
def test_rad_som_slutar_med_preposition(rader, inledning, satser):
    assert _att_satser(rader) == (inledning, satser)


def test_yrkande_utan_att_satser_och_mening_efter_punkt():
    y = _yrkanden(["Ordföranden yrkar bifall. Anna Andersson (S) yrkar avslag."])
    assert [(x.text, x.inledning, x.att_satser) for x in y] == [
        ("Ordföranden yrkar bifall.", "Ordföranden yrkar bifall.", []),
        ("Anna Andersson (S) yrkar avslag.", "Anna Andersson (S) yrkar avslag.", []),
    ]


def _protokoll() -> list[Path]:
    # Protokollen i fixturerna och de inspelade protokollen. Sidbilderna som läses med OCR tar för lång tid.
    return [p for p in sorted(FIXTURER.glob("*.pdf")) if "bilder" not in p.name] + [
        p for p in sorted(INSPELNINGAR.glob("*.pdf")) if "protokoll" in p.name.lower()]


@pytest.mark.parametrize("pdf", _protokoll(), ids=lambda p: p.name)
def test_inget_yrkande_har_ett_nytt_yrkande_efter_borjan(pdf: Path):
    """Inget tolkat yrkande har ett nytt "Namn (Parti) yrkar" efter inledningens personer."""
    t = tolka(pdf.read_bytes())
    for b in t.behandlingar:
        for y in b.yrkanden:
            assert not _YRKANDESTART.search(y.text, _efter_personerna(y.text)), (b.paragraf, y.text)


def _efter_personerna(text: str) -> int:
    """Var personerna i yrkandets början slutar. Ett protokoll kan sakna kommatecken mellan dem
    ("Andreas Sjölander (S) Krister McCarthy (S) instämmer")."""
    slut = 0
    for m in _NAMN_PARTI.finditer(text):
        if text[slut : m.start()].strip() not in ("", ",", "och", ", och", ", tillsammans med"):
            break
        slut = m.end()
    return slut


# Söm 1: lagringen, API:t och provkörningen av omtolkningen.


@pytest.fixture
def api(database_url: str, google):
    from conftest import skapa_app
    from fastapi.testclient import TestClient
    from test_protokoll import kf, kor

    a = TestClient(skapa_app(database_url, google, kallor=kf(), anonym_lasning=True))
    kor(a)
    a.post("/api/auth/logga-ut")
    return a


def _behandling(api, datum: str, paragraf: int) -> dict:
    [s] = [s for s in api.get("/api/sammantraden?organ=KF").json() if s["datum"] == datum]
    return api.get(f"/api/sammantraden/{s['id']}/behandlingar/{paragraf}").json()


def test_api_visar_inledning_och_att_satser(api, database_url):
    from app import db

    [y] = [y for y in _behandling(api, "2026-09-28", 128)["yrkanden"] if y["personer"][0]["namn"] == "Glenn Sehlin"]
    assert y["inledning"] == "Glenn Sehlin (SD) yrkar bifall till kommunstyrelsens förslag med tillägget"
    assert len(y["att_satser"]) == 1 and y["att_satser"][0].startswith("att under 7 Krisledningsnämnden § 2")
    assert y["text"] == f"{y['inledning']} {y['att_satser'][0]}"
    # Ett yrkande som tolkades före #284 saknar inledning och visas som hela texten.
    with db.connect(database_url) as conn:
        conn.execute("UPDATE yrkande SET inledning = NULL, att_satser = '{}'")
        conn.commit()
    [y] = [y for y in _behandling(api, "2026-09-28", 128)["yrkanden"] if y["personer"][0]["namn"] == "Glenn Sehlin"]
    assert (y["inledning"], y["att_satser"]) == (y["text"], [])


def test_provkorningen_visar_andrade_yrkanden_och_sparar_ingenting(api, database_url, monkeypatch, capsys):
    from app import db, tolka_om

    # Som en äldre tolkning, där två yrkanden blev ett.
    with db.connect(database_url) as conn:
        b = conn.execute(
            """SELECT b.id, b.paragraf, s.nyckel FROM behandling b JOIN sammantrade s ON s.id = b.sammantrade_id
               WHERE (SELECT count(*) FROM yrkande y WHERE y.behandling_id = b.id) >= 2 ORDER BY s.nyckel, b.paragraf
               LIMIT 1""").fetchone()
        conn.execute("DELETE FROM yrkande WHERE behandling_id = %s AND ordning > 0", (b["id"],))
        conn.execute("UPDATE yrkande SET text = 'Ett hopslaget yrkande.' WHERE behandling_id = %s", (b["id"],))
        conn.commit()
    monkeypatch.setenv("DATABASE_URL", database_url)
    tolka_om.main(["--prov", "--exempel", "1"])
    ut = capsys.readouterr().out
    assert "Inget sparades" in ut
    assert "Yrkanden: 1 paragrafer får ändrade yrkanden, 0 får yrkanden och 0 förlorar sina yrkanden (#284)." in ut
    assert f"  KF {b['nyckel']} § {b['paragraf']}: 1 yrkanden före," in ut
    assert any(r.startswith("    före: [") and r.endswith("] Ett hopslaget yrkande.") for r in ut.splitlines())
    with db.connect(database_url) as conn:
        assert [r["text"] for r in conn.execute("SELECT text FROM yrkande WHERE behandling_id = %s", (b["id"],))] == [
            "Ett hopslaget yrkande."]
