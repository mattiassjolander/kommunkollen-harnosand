"""Yrkanden, voteringar och reservationer ur protokollen (#31).

Insamlingen körs mot kommunfullmäktiges protokoll för 2026 (inspelade). De förväntade värdena
är kontrollerade för hand mot voteringslistorna i protokollen.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
from conftest import skapa_app
from fastapi.testclient import TestClient
from test_protokoll import kf, kor

from app import ocr
from app.protokolltolkning import (
    _NAMN_KRYSS,
    Behandling,
    Rost,
    Tolkning,
    Votering,
    _rost_ur_namnkolumn,
    _utfall,
    _voteringar,
    tolka,
)


@pytest.fixture
def api(database_url: str, google) -> TestClient:
    a = TestClient(skapa_app(database_url, google, kallor=kf(), anonym_lasning=True))
    kor(a)
    a.post("/api/auth/logga-ut")
    return a


def sammantrade(api: TestClient, datum: str) -> dict:
    [s] = [s for s in api.get("/api/sammantraden?organ=KF").json() if s["datum"] == datum]
    return api.get(f"/api/sammantraden/{s['id']}").json()


def behandling(api: TestClient, datum: str, paragraf: int) -> dict:
    s = sammantrade(api, datum)
    return api.get(f"/api/sammantraden/{s['id']}/behandlingar/{paragraf}").json()


def rost(votering: dict, namn: str) -> dict:
    [r] = [r for r in votering["roster"] if r["namn"] == namn]
    return r


def test_ateremissvotering_och_huvudvotering_med_yrkanden_och_reservation(api):
    # KF 2026-06-15 § 109 Planprogram Skeppsbron: först om ärendet ska avgöras idag, sedan huvudvoteringen.
    b = behandling(api, "2026-06-15", 109)

    assert [[p["namn"] for p in y["personer"]] for y in b["yrkanden"]] == [
        ["Glenn Sehlin"], ["Eva-Clara Viklund"], ["Helena Elfvendal"], ["Hans Rosengren"],
    ]
    assert b["yrkanden"][0]["text"] == "Glenn Sehlin (SD) yrkar i första hand återremiss, i andra hand att ärendet avslås."
    assert b["yrkanden"][0]["personer"][0]["ledamot_id"] is not None

    forsta, andra = b["voteringar"]
    assert (forsta["nummer"], forsta["ja_forslag"], forsta["nej_forslag"]) == (
        1, "ärendet ska avgöras idag", "ärendet ska remitteras åter")
    assert (andra["ja_forslag"], andra["nej_forslag"]) == (
        "Helena Elfvendals (MP), med fleras, förslag", "Glenn Sehlins (SD), med fleras, förslag")
    for v in (forsta, andra):
        assert v["angivet"] == {"ja": 27, "nej": 13, "avstar": None, "franvarande": None}
        assert v["lista"] == {"ja": 27, "nej": 13, "avstar": 0, "franvarande": 0}
        assert v["vinnare"] == "ja"
        assert len(v["roster"]) == 40
    assert andra["resultat"] == "fullmäktige beslutat enligt Helena Elfvendals (MP), med fleras, förslag"

    # Voteringslistan: "Nina Skyttberg (S) ersatt av Mats Höglund (S)". Den som röstade är ersättaren.
    hoglund = rost(andra, "Mats Höglund")
    assert (hoglund["parti"], hoglund["rost"]) == ("S", "ja")
    assert (hoglund["ersatt"]["namn"], hoglund["ersatt"]["parti"]) == ("Nina Skyttberg", "S")
    assert hoglund["ledamot_id"] is not None and hoglund["ersatt"]["ledamot_id"] is not None
    assert rost(andra, "Monika Israelsson")["rost"] == "nej"
    assert rost(andra, "Kristoffer Bodin")["rost"] == "nej"
    assert rost(andra, "Carl Fredrik Edgren")["parti"] == "-"

    per_parti = {p["parti"]: p for p in andra["per_parti"]}
    assert [p["parti"] for p in andra["per_parti"]] == ["C", "KD", "L", "M", "MP", "S", "SD", "V", "-"]
    assert per_parti["M"] == {"parti": "M", "ja": 0, "nej": 7, "avstar": 0, "franvarande": 0}
    assert per_parti["SD"]["nej"] == 5
    assert per_parti["S"]["ja"] == 16

    [res] = b["reservationer"]
    assert [p["namn"] for p in res["personer"]] == [
        "Glenn Sehlin", "Ulrika Jonsson", "Charlotte Höglund Bystedt", "Kenneth Lunneborg", "Monika Israelsson",
    ]
    assert res["text"].endswith("reserverar sig mot beslutet.")


def test_voteringslista_med_kryss_i_kolumner_och_reservation_for_ett_parti(api):
    # KF 2026-02-23 § 5: kryss under Ja eller Nej, ersättaren i en egen kolumn.
    b = behandling(api, "2026-02-23", 5)
    [v] = b["voteringar"]
    assert (v["ja_forslag"], v["nej_forslag"]) == ("kommunstyrelsens förslag", "Göran Sjögrens (SD) förslag")
    assert v["angivet"]["ja"] == v["lista"]["ja"] == 37
    assert v["angivet"]["nej"] == v["lista"]["nej"] == 6
    assert v["vinnare"] == "ja"
    assert rost(v, "Lennart Molin")["ersatt"]["namn"] == "Nina Skyttberg"
    assert rost(v, "Anne-Cathrine Genberg")["rost"] == "ja"  # namnet bryts över två rader
    assert rost(v, "Göran Virén Sjögren")["rost"] == "nej"
    assert {p["parti"]: p["nej"] for p in v["per_parti"]}["SD"] == 6

    assert [(r["partier"], [p["namn"] for p in r["personer"]]) for r in b["reservationer"]] == [
        (["SD"], []), (["SD"], ["Göran Sjögren"]),
    ]
    [beh] = [x for x in sammantrade(api, "2026-02-23")["behandlingar"] if x["paragraf"] == 5]
    assert (beh["antal_voteringar"], beh["antal_reservationer"]) == (1, 2)


def test_avstar_och_tomma_stolar_enligt_listan(api):
    # KF 2026-03-23 § 39: kolumnen Avstår. KF 2026-04-27 § 61: "--- tom stol ---", "2 frånvarande".
    [v] = behandling(api, "2026-03-23", 39)["voteringar"]
    assert v["angivet"] == {"ja": 28, "nej": 6, "avstar": 8, "franvarande": None}
    assert (v["lista"]["ja"], v["lista"]["nej"], v["lista"]["avstar"]) == (28, 6, 8)
    assert rost(v, "Eva-Clara Viklund")["rost"] == "avstar"

    [v] = behandling(api, "2026-04-27", 61)["voteringar"]
    assert v["angivet"] == {"ja": 34, "nej": 7, "avstar": None, "franvarande": 2}
    assert v["lista"] == {"ja": 34, "nej": 7, "avstar": 0, "franvarande": 2}
    assert rost(v, "Kristoffer Bodin")["rost"] == "franvarande"
    assert rost(v, "May Andersson")["ersatt"] is None  # tjänstgjorde på en vakant plats


def test_listan_som_inte_stammer_med_texten_visas_som_den_ar(api):
    # KF 2026-06-15 § 112: texten säger 21 ja, listan har 20. Ärendet remitterades åter trots fler
    # ja-röster (minoritetsåterremiss): vinnaren läses ur ordförandens konstaterande, inte ur siffrorna (#359).
    s = sammantrade(api, "2026-06-15")
    assert "§ 112, votering 1: voteringslistan har 20 ja, 18 nej, protokollets text 21 ja, 18 nej" in [a["text"] for a in s["avvikelser"]]
    [v] = behandling(api, "2026-06-15", 112)["voteringar"]
    assert (v["angivet"]["ja"], v["lista"]["ja"]) == (21, 20)
    assert v["vinnare"] == "nej"
    assert v["resultat"].endswith("att ärendet remitteras åter")


def test_ledamotens_roster_med_lank_till_behandlingen(api):
    [molin] = [p for p in api.get("/api/ledamoter?q=Lennart Molin").json() if p["namn"] == "Lennart Molin"]
    roster = api.get(f"/api/ledamoter/{molin['id']}").json()["roster"]
    feb = [r for r in roster if r["sammantrade"]["datum"] == "2026-02-23"]
    assert [(r["paragraf"], r["rost"], r["ersatt"]["namn"]) for r in feb] == [(5, "ja", "Nina Skyttberg")]
    assert feb[0]["rubrik"].startswith("Överlämning av myndighetsutövning")
    assert feb[0]["sammantrade"]["id"] == sammantrade(api, "2026-02-23")["id"]
    datum = [r["sammantrade"]["datum"] for r in roster]
    assert datum == sorted(datum, reverse=True)


# Voteringslistor i arkivet 2022–2026. PDF:erna i tests/fixtures/protokoll är ett urval av sidorna
# i kommunens protokoll: början, med närvaro- och voteringslistan, och paragraferna med voteringar.
# De förväntade värdena är kontrollerade för hand mot listorna.

FIXTURER = Path(__file__).parent / "fixtures" / "protokoll"


def voteringar(namn: str) -> tuple[dict[int, list[Votering]], list[str]]:
    t = tolka((FIXTURER / namn).read_bytes())
    ut: dict[int, list[Votering]] = {}
    for b in t.behandlingar:
        ut.setdefault(b.paragraf, []).extend(b.voteringar)
    return ut, [a for a in t.avvikelser if "votering" in a]


def antal(v: Votering) -> tuple[int, int, int, int]:
    c = Counter(r.rost for r in v.roster)
    return c["ja"], c["nej"], c["avstar"], c["franvarande"]


def roster_for(v: Votering, namn: str) -> Rost:
    [r] = [r for r in v.roster if r.namn == namn]
    return r


def test_flera_voteringar_bredvid_varandra_i_narvarolistan():
    # KF 2024-05-27: "Vot § 61", "Vot § 63", "Vot § 64" i närvaro- och voteringslistan. Rubrikerna
    # står inte ovanför kryssen, så kolumnerna läses ur kryssen själva.
    v, avvikelser = voteringar("kf-2024-05-27-urval.pdf")
    assert antal(v[61][0]) == (34, 8, 1, 0)
    assert antal(v[64][0]) == (30, 7, 1, 5)
    # Flera ersättare vid olika paragrafer i samma ruta: "Brendan Mc Carthy §§ 57-61, 64-65, 67-76",
    # "Anne-Cathrine Genberg § 63", "Hans Rosengren § 66".
    assert roster_for(v[61][0], "Brendan Mc Carthy").ersatt == "Monika Lindberg"
    assert roster_for(v[63][0], "Anne-Cathrine Genberg").ersatt == "Monika Lindberg"
    # Paragrafer som bryts över kolumner och rader: "§§ 57-         61, 65-68, 70-          76".
    assert roster_for(v[61][0], "Monika Israelsson").ersatt == "Björn Höglund"
    assert roster_for(v[64][0], "Björn Höglund").rost == "franvarande"  # "tom stol §§ 63- 64, 69"
    # § 63: listan har en frånvarande mer än texten. Den visas som den står.
    assert avvikelser == [
        "§ 63, votering 1: voteringslistan har 21 ja, 16 nej, 1 avstår, 5 frånvarande, "
        "protokollets text 22 ja, 16 nej, 1 avstår, 4 frånvarande"
    ]

    # KF 2023-06-19: tom stol vid §§ 91-96 och en ersättare vid §§ 97-115 på samma plats.
    v, avvikelser = voteringar("kf-2023-06-19-urval.pdf")
    assert avvikelser == []
    assert antal(v[96][0]) == (22, 18, 2, 1)
    assert antal(v[98][0]) == (31, 12, 0, 0)
    assert roster_for(v[96][0], "Elisabeth Strömquist").rost == "franvarande"
    assert roster_for(v[98][0], "Martin Brendan McCarthy").ersatt == "Elisabeth Strömquist"
    assert roster_for(v[96][0], "Martin Brendan McCarthy").ersatt == "Andreas Sjölander"


def test_rubriker_over_flera_rader_och_tva_voteringar_i_samma_paragraf():
    # KF 2024-10-21: "Vot § 123, p.4" och "Vot § 123" (p.5) med Ja/Nej på olika rader, och
    # "propositi onsordning" delat i textlagret.
    v, avvikelser = voteringar("kf-2024-10-21-urval.pdf")
    assert avvikelser == []
    assert antal(v[118][0]) == (23, 17, 2, 1)
    assert [antal(x) for x in v[123]] == [(25, 17, 0, 1), (27, 14, 1, 1)]
    assert roster_for(v[123][1], "Ulrika Sundgren").rost == "ja"
    assert roster_for(v[123][0], "Ulrika Sundgren").rost == "nej"

    # KF 2024-12-16: "Vot §" med numret på raden under, och "§§ 150-154, 156.169".
    v, avvikelser = voteringar("kf-2024-12-16-urval.pdf")
    assert avvikelser == []
    assert antal(v[153][0]) == (23, 18, 1, 1)
    assert antal(v[158][0]) == (23, 19, 0, 1)


def test_avstavade_rubriker_och_ny_indragning_pa_nasta_sida():
    # KF 2025-06-16: "Part"/"i" och "När"/"var"/"o". Sista raderna står på en ny sida med annan
    # indragning. Ett kryss på en tom stol räknas inte, som i protokollets text.
    v, avvikelser = voteringar("kf-2025-06-16-urval.pdf")
    assert avvikelser == []
    assert [antal(x) for x in v[93]] == [(4, 6, 32, 1), (25, 8, 9, 1)]
    assert antal(v[96][0]) == (25, 17, 0, 1)
    assert roster_for(v[96][0], "Kristoffer Bodin").rost == "nej"
    assert roster_for(v[93][1], "Björn Höglund").rost == "franvarande"


def test_rostord_i_listan():
    # KF 2025-05-26: "avstår" med liten bokstav. KF 2022-09-26: "Avstår" och "Ej röstat".
    v, avvikelser = voteringar("kf-2025-05-26-urval.pdf")
    assert avvikelser == []
    assert antal(v[73][0]) == (23, 18, 2, 0)
    assert roster_for(v[73][0], "Natalia Sjöberg").rost == "avstar"

    v, avvikelser = voteringar("kf-2022-09-26-urval.pdf")
    assert avvikelser == []
    assert antal(v[81][0]) == (13, 21, 3, 6)
    kranz = roster_for(v[81][0], "Lillian Kranz")
    assert (kranz.rost, kranz.ersatt) == ("franvarande", "Anders Nordström")


def test_numrerad_lista_utan_rubrik_over_rosterna():
    # KF 2026-11-23 § 195: "#  Namn och parti" utan "Röst", och listan fortsätter på nästa sida.
    v, avvikelser = voteringar("kf-2026-11-23-urval.pdf")
    assert avvikelser == []
    assert antal(v[195][0]) == (35, 8, 0, 0)
    # "beslutat att avslå motionen": ja = "kommunstyrelsens förslag att avslå motionen", nej = "att bifalla motionen".
    assert v[195][0].vinnare == "ja"
    assert roster_for(v[195][0], "Glenn Sehlin").rost == "nej"
    assert roster_for(v[195][0], "Olle Löfgren").rost == "ja"
    lina = roster_for(v[195][0], "Lina Norberg Juuso")
    assert (lina.rost, lina.ersatt) == ("ja", "Malin Lövkvist")


def test_namndernas_listor():
    # Samhällsnämnden 2024-09-26: "Med 6 stycken ja-röster mot 4 stycken nej-röster", och "§ 121 Ja Nej"
    # i tabellhuvudet som inte är ett antal. Texten nämner inte den som avstod.
    v, avvikelser = voteringar("sam-2024-09-26-urval.pdf")
    assert avvikelser == []
    [x] = v[121]
    assert (x.ja, x.nej, x.avstar) == (6, 4, None)
    assert antal(x) == (6, 4, 1, 0)

    # Samhällsnämnden 2022-10-13: Ja och Nej står långt till höger om kryssen. En ersättare från ett
    # annat parti står med sitt parti: "Keith Bryant (V)" på en plats för S.
    v, avvikelser = voteringar("sam-2022-10-13-urval.pdf")
    assert avvikelser == []
    assert antal(v[166][0]) == (7, 4, 0, 0)
    bryant = roster_for(v[166][0], "Keith Bryant")
    assert (bryant.parti, bryant.ersatt, bryant.ersatt_parti) == ("V", "Anne-Cathrine Genberg", "S")

    # Skolnämnden 2025-06-04 (#223): bara "Ja  Nej  Avstår" över kolumnerna, och namnen står utan parti
    # ("Nina Skyttberg    X"). Partiet hämtas ur närvarolistan.
    v, avvikelser = voteringar("skol-2025-06-04-urval.pdf")
    assert avvikelser == []
    [x] = v[62]
    assert (x.ja, x.nej) == (8, 3)
    assert antal(x) == (8, 3, 0, 0)
    assert x.vinnare == "ja"
    assert roster_for(x, "Karin Andersson").rost == "nej"
    assert roster_for(x, "Nina Skyttberg").rost == "ja"
    appelblad = roster_for(x, "Johan Appelblad")
    assert (appelblad.parti, appelblad.ersatt, appelblad.ersatt_parti) == ("MP", "Mattias Sjölander", "MP")
    # Listan skriver "Ann-Christin Andersson", närvarolistan "Ann-Christin Jonsson": inget parti gissas.
    assert roster_for(x, "Ann-Christin Andersson").parti is None
    assert sum(1 for r in x.roster if r.parti) == 10

    # Skolnämnden 2026-04-01: "Namn" och "Röst" med JA och NEJ, och "tjänstgörande ersättare för".
    v, avvikelser = voteringar("skol-2026-04-01-urval.pdf")
    assert avvikelser == []
    assert antal(v[33][0]) == (7, 4, 0, 0)
    abdi = roster_for(v[33][0], "Naima Jamal Abdi")
    assert (abdi.parti, abdi.rost, abdi.ersatt, abdi.ersatt_parti) == ("MP", "ja", "Mattias Sjölander", "MP")


def test_namn_roll_och_parti_i_rostlistan():
    # #297: Kommunstyrelsen 2026-12-01 § 173 skriver "Namn, roll PARTI" ("Jonas Bergström, ordförande S").
    # Rollen tas bort ur namnet, och NorrP blir NP.
    v, avvikelser = voteringar("ks-2026-12-01-par-173-urval.pdf")
    assert avvikelser == []
    [x] = v[173]
    assert [(r.namn, r.parti, r.rost) for r in x.roster] == [
        ("Jonas Bergström", "S", "ja"),
        ("Eva-Clara Viklund", "M", "ja"),
        ("Knapp Britta Thyr", "MP", "nej"),
        ("Huda Demetgül", "S", "ja"),
        ("Osman Salih Saidabdala", "S", "ja"),
        ("Lina Norberg Juuso", "S", "ja"),
        ("Lars Halén", "S", "ja"),
        ("Ingemar Ljunggren", "M", "ja"),
        ("Maria Hartelius", "M", "ja"),
        ("Måns Palmstierna Burenius", "MP", "nej"),
        ("Glenn Sehlin", "SD", "ja"),
        ("Johan Wester", "C", "nej"),
        ("Emil Karlsson", "V", "nej"),
        ("Isedora Timander Skogström", "NP", "ja"),
        ("Simon Henning", "KD", "ja"),
    ]
    assert (x.ja, x.nej) == (11, 4)


@pytest.mark.parametrize(("rad", "vantat"), [
    ("Jonas Bergström, ordförande S", ("Jonas Bergström", "S")),
    ("Eva-Clara Viklund, 1:e vice ordförande M", ("Eva-Clara Viklund", "M")),
    ("Knapp Britta Thyr, 2:e vice ordförande MP", ("Knapp Britta Thyr", "MP")),
    ("Huda Demetgül, tjänstgörande ersättare S", ("Huda Demetgül", "S")),
    ("Anna Söderberg, ersättare NorrP", ("Anna Söderberg", "NorrP")),
    # En okänd roll eller inget parti: som förut, och inget gissas.
    ("Jonas Bergström, sekreterare S", ("Jonas Bergström, sekreterare S", None)),
    ("Jonas Bergström, ordförande", ("Jonas Bergström, ordförande", None)),
    ("Jonas Bergström, ordförande Socialdemokraterna", ("Jonas Bergström, ordförande Socialdemokraterna", None)),
    ("Nina Skyttberg", ("Nina Skyttberg", None)),
    ("Keith Bryant (V)", ("Keith Bryant", "V")),
])
def test_rad_i_namnkolumnen(rad, vantat):
    m = _NAMN_KRYSS.fullmatch(f"    {rad}      X")
    r = _rost_ur_namnkolumn(m, "ja")
    assert (r.namn, r.parti) == vantat


def test_roster_utan_parti_dar_namnet_slutar_med_en_partikod_blir_en_avvikelse():
    # #297: ett nytt format på röstlistan ska synas under Avvikelser i stället för att passera tyst.
    # Här är rollen förkortad ("ordf."), så regeln för "Namn, roll PARTI" passar inte och inget parti gissas.
    sida = "\n".join([
        "§ 5",
        "Ordföranden ställer följande propositionsordning. Med 2 ja-röster mot 1 nej-röst finner",
        "ordföranden att kommunstyrelsen bifaller förslaget.",
        "Ledamot/tjänstgörande ersättare                  Ja     Nej   Avstår",
        "Jonas Bergström, ordf. S                          X",
        "Eva-Clara Viklund, 1:a vice M                     X",
        "Nina Skyttberg                                           X",
    ])
    t = Tolkning(behandlingar=[Behandling(paragraf=5, rubrik="Ett ärende", diarienummer=[], beslut=None)])
    _voteringar(t, [sida])
    [v] = t.behandlingar[0].voteringar
    assert [(r.namn, r.parti) for r in v.roster] == [
        ("Jonas Bergström, ordf. S", None), ("Eva-Clara Viklund, 1:a vice M", None), ("Nina Skyttberg", None),
    ]
    assert t.avvikelser == [
        '§ 5, votering 1: 2 röster saknar parti fast namnet slutar med en partikod, till exempel '
        '"Jonas Bergström, ordf. S". Röstlistan kan ha ett nytt format.'
    ]


def test_provkorningen_visar_roster_som_far_parti_och_sparar_ingenting(api, database_url, monkeypatch, capsys):
    from app import db, tolka_om

    # Som en äldre tolkning av "Namn, roll PARTI" (#297): rollen och partiet står i namnet.
    with db.connect(database_url) as conn:
        v = conn.execute(
            """SELECT v.id, s.nyckel, count(*) AS antal FROM votering v JOIN rost r ON r.votering_id = v.id
               JOIN behandling b ON b.id = v.behandling_id JOIN sammantrade s ON s.id = b.sammantrade_id
               WHERE r.parti IS NOT NULL GROUP BY v.id, s.nyckel ORDER BY s.nyckel, v.id LIMIT 1""").fetchone()
        conn.execute("UPDATE rost SET namn = namn || ', ledamot ' || parti, parti = NULL "
                     "WHERE votering_id = %s AND parti IS NOT NULL", (v["id"],))
        conn.commit()
    monkeypatch.setenv("DATABASE_URL", database_url)
    tolka_om.main(["--prov"])
    ut = capsys.readouterr().out
    assert "Inget sparades" in ut
    assert f"Röster: {v['antal']} röster får parti och 0 röster ändras på annat sätt (#297)." in ut
    assert f"  KF {v['nyckel']}: {v['antal']} röster får parti, 0 ändras på annat sätt" in ut
    with db.connect(database_url) as conn:
        assert conn.execute("SELECT count(*) AS n FROM rost WHERE votering_id = %s AND parti IS NULL",
                            (v["id"],)).fetchone()["n"] == v["antal"]


def test_antal_skrivna_med_ord():
    # #228: Skolnämnden 2025-05-09 § 45, "Med tre ja-röster mot sju nej-röster". Texten nämner inte den som
    # avstod, men listan gör det.
    v, avvikelser = voteringar("skol-2025-05-09-urval.pdf")
    assert avvikelser == []
    [x] = v[45]
    assert (x.ja, x.nej, x.avstar) == (3, 7, None)
    assert antal(x) == (3, 7, 1, 0)


@pytest.mark.parametrize(("text", "vantat"), [
    # KF 2024-06-17, KS 2025-05-06, SAM 2025-03-27 och KF 2024-03-25.
    ("Med 27 ja-röster mot 12 nej-röster samt två avstår och två tomma stolar finner ordföranden att …", (27, 12, 2)),
    ("Med 9 ja-röster mot 5 nej-röster och en avstår finner ordföranden att …", (9, 5, 1)),
    ("Med 6 stycken ja-röster mot 4 stycken nej-röster och ett avstående finner ordförande att …", (6, 4, 1)),
    ("… mot 6 röster för Vänsterpartiets förslag, 10 blanka, 1 ogiltig röst, en som avstår och …", (None, None, 1)),
    ("Med tjugoett ja-röster mot arton nej-röster finner ordföranden att …", (21, 18, None)),
    ("Fjorton röstar ja och sju röstar nej.", (14, 7, None)),
    # Siffrorna går före orden.
    ("Med 21 ja-röster mot 18 nej-röster, alltså tre fler ja-röster, finner …", (21, 18, None)),
    # Inget räkneord före en röst: ingen siffra gissas.
    ("… yrkar att frågan ska kunna besvaras med ett ja eller nej. Ett avstånd på 50 meter och en avstyckning.",
     (None, None, None)),
])
def test_rakneord_i_utfallet(text, vantat):
    v = _utfall(text)
    assert (v.ja, v.nej, v.avstar) == vantat


def test_votering_utan_lasbar_lista_blir_en_avvikelse():
    # #223: siffrorna står i texten, men listan går inte att läsa. Ingen lista gissas fram.
    # Kommunstyrelsen 2025-04-17 § 70: protokollet har ingen röstlista alls.
    v, avvikelser = voteringar("ks-2025-04-17-urval.pdf")
    assert [(x.ja, x.nej, x.roster) for x in v[70]] == [(10, 5, []), (11, 4, [])]
    assert avvikelser == [
        "§ 70, votering 1: protokollets text anger 10 ja och 5 nej, men protokollet har ingen röstlista",
        "§ 70, votering 2: protokollets text anger 11 ja och 4 nej, men protokollet har ingen röstlista",
    ]
    # Samhällsnämnden 2026-06-17 § 84: "framgår av tabellen nedan", men tabellen är en bild.
    v, avvikelser = voteringar("sam-2026-06-17-par-84-urval.pdf")
    [x] = v[84]
    assert (x.ja, x.nej, x.roster) == (7, 4, [])
    assert avvikelser == [
        "§ 84, votering 1: protokollets text anger 7 ja och 4 nej, men röstlistan som texten hänvisar till "
        "finns inte i protokollets text (troligen en bild)"
    ]


@pytest.mark.skipif(not ocr.tillganglig(), reason="Tesseract med svensk språkdata saknas")
def test_rostlista_ur_ocr_som_inte_gar_att_tolka():
    # Samhällsnämnden 2026-04-30 § 50 är inskannad, och OCR-texten för tabellen är brusig
    # ("Helena Elfvendal  of  fMp  of oxo"). Listan utelämnas.
    v, avvikelser = voteringar("sam-2026-04-30-par-50-urval.pdf")
    [x] = v[50]
    assert (x.ja, x.nej, x.roster) == (10, 1, [])
    assert avvikelser == [
        "§ 50, votering 1: protokollets text anger 10 ja och 1 nej, men röstlistan är läst med OCR och kan inte tolkas säkert"
    ]


# Vinnaren ur ordförandens konstaterande när det inte upprepar förslagets ord (#359). Namnen är påhittade.


@pytest.mark.parametrize(("ja", "nej", "resultat", "vinnare"), [
    # Återremiss och avgörande i dag, med ord som PDF:en delat eller slagit ihop.
    ("att ärendet avgör s idag", "återremiss", "kommunfullmäktige beslutat attåterremittera ärendet", "nej"),
    ("att ärendet avgörs idag", "återremiss", "ärendet återremitteras", "nej"),
    ("ärendet ska avgöras idag", "ärendet ska remitteras åter", "fullmäktige beslutat att ärendet remitteras åter", "nej"),
    ("liggande förslag", "återremiss", "kommunstyrelsen beslutat ärendet ska avgöras idag", "ja"),
    # Bifall med andra ord.
    ("bifall till Eva Eks (S) yrkande", "avslag till detta", "nämnden beslutat att bifalla Eva Eks (S) yrkande", "ja"),
    ("att bifalla Eva Eks (S) ändringsyrkande", "att avslå detsamma", "nämnden beslutat i enlighet med Eva Eks (S) förslag", "ja"),
    ("förvaltningens förslag till beslut", "Bo Als (M) yrkande", "nämnden beslutat enligt förvaltningens förslag", "ja"),
    ("nämnden beslutar enligt liggande kommunstyrelsens förslag", "Bo Als (M) förslag",
     "nämnden beslutat enligt kommunstyrelsens förslag", "ja"),
    ("bifallsyrkandet till attsats sex", "avslagsyrkandet av attsats sex", "nämnden beslutat enligt bifallsyrkandet av attsats sex", "ja"),
    ("liggande förslag med en ytterligare att-sats", "Bo Als (M) avslagsyrkande",
     "nämnden beslutat enligt liggande förslag med den ytterligare att-satsen", "ja"),
    # Avslag: det andra förslaget vann.
    ("bifall till kommunstyrelsens förslag", "bifall till motionen", "kommunfullmäktige beslutat att avslå motionen", "ja"),
    ("bifall till Eva Eks (S) avslagsyrkande", "att bifalla Bo Als förslag att bifalla motionen", "nämnden beslutat att avslå motionen", "ja"),
    ("bifalla yrkandet", "avslå det", "nämnden med röstsiffrorna 7-4 har beslutat att avslå yrkandet", "nej"),
    ("kommunfullmäktige ska bifalla Eva Ek (C) yrkande", "kommunfullmäktige ska avslå densamma",
     "kommunfullmäktige beslutat avslå Eva Ek (C) yrkande", "nej"),
    ("avslag på densamma", "Eva Eks (M) tilläggsattsats", "kommunstyrelsen beslutat enligt avslagsyrkandet", "ja"),
    # Det som inte går att läsa säkert lämnas tomt.
    ("förvaltningens förslag", "Bo Als (M) avslagsyrkande", "nämnden beslutat enligt liggande förslag", None),
    ("kommunstyrelseförvaltningens förslag", "Bo Als (M) yrkande", "kommunstyrelsen beslutat enligt kommunstyrelsens förslag", None),
    ("Eva Eks (S) tilläggsyrkande", "Eva Eks (S) ändringsyrkande", "nämnden beslutat enligt Eva Eks (S) förslag", None),
    ("liggande förslag", "liggande förslag", "nämnden beslutat enligt liggande förslag", None),
    ("liggande förslag", "återremiss", "kommunstyrelsen beslutat att avslå återremissyrkandet", None),
    ("återremiss till nämnden", "återremiss till förvaltningen", "nämnden beslutat att återremittera ärendet", None),
])
def test_vinnaren_ur_konstaterandets_innebord(ja, nej, resultat, vinnare):
    # Ja-sidan har flest röster i alla fall: siffrorna avgör aldrig.
    assert Votering(ja, nej, 23, 17, None, resultat).vinnare == vinnare


@pytest.mark.parametrize(("text", "ja", "nej", "vinnare"), [
    ("ja för förvaltningens förslag ochnej för Eva Eks (M) förslag . Med 8 ja -röster mot 7 nej -röster finner "
     "ordföranden att nämnden beslutat enligt förvaltningens förslag.", "förvaltningens förslag", "Eva Eks (M) förslag", "ja"),
    ("j a för nämndens förslag och nej för E va Eks (M) förslag Med 25ja -röster mot 17nej -röster finner ordföranden "
     "att fullmäktige beslutat enligt nämndens förslag.", "nämndens förslag", "Eva Eks (M) förslag", "ja"),
    ("Nej för Eva Eks (M) tilläggsattsats och Ja för avslag på densamma. Med 12 ja-röster mot 3 nej-röster finner "
     "ordföranden att nämnden beslutat enligt avslagsyrkandet.", "avslag på densamma", "Eva Eks (M) tilläggsattsats", "ja"),
    ("den som vill att nämnden ska besluta enligt Eva Eks (S) förslag svarar ja och den som vill att nämnden ska "
     "besluta enligt Bo Als (M) förslag svarar nej. Med 7 ja-röster och 4 nej-röster beslutar nämnden bifall till Eva Eks "
     "(S) yrkande.", "nämnden ska besluta enligt Eva Eks (S) förslag", "nämnden ska besluta enligt Bo Als (M) förslag", "ja"),
    ("den som tillstyrker Eva Eks (S) tilläggsyrkande röstar ja och den som ej vill röstar nej. Med 18 ja-röster mot 23 "
     "nej-röster finner ordföranden att fullmäktige beslutat att avslå tilläggsyrkandet.",
     "tillstyrka Eva Eks (S) tilläggsyrkande", "inte tillstyrka Eva Eks (S) tilläggsyrkande", "nej"),
    ("Den som vill att nämnden ska besluta enligt tilläggsyrkandet röstar ja och den som inte vill att nämnden ska "
     "besluta enligt tilläggsyrkande röstar nej.", "nämnden ska besluta enligt tilläggsyrkandet",
     "nämnden ska inte besluta enligt tilläggsyrkandet", None),
])
def test_forslagen_ur_fler_former_av_propositionsordningen(text, ja, nej, vinnare):
    v = _utfall("Ordföranden ställer följande propositionsordning: " + text)
    assert (v.ja_forslag, v.nej_forslag, v.vinnare) == (ja, nej, vinnare)
