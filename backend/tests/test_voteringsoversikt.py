"""Voteringar: hur partierna röstade, sida vid sida (#295).

Insamlingen körs mot kommunfullmäktiges protokoll för 2026 (inspelade), som i test_rattelser. Där finns sex
voteringar med röstlista, alla i KF: 2026-02-23 § 5, 2026-03-23 § 39, 2026-04-27 § 61 och 2026-06-15 § 109 (två
voteringar) och § 112. Ingen av dem har ett parti som röstade delat. En partilös ledamot står i fem av
röstlistorna.
Rösterna ändras i databasen där ett test behöver ett annat utfall.
"""

from __future__ import annotations

from test_partitillhorighet import ledamot, period, publicera
from test_rattelser import api, logga_in, publicerad, sammantrade_id  # noqa: F401

from app import db
from app.voteringsoversikt import partiets_rost, roster_lika

PARTIER = ["C", "KD", "L", "M", "MP", "S", "SD", "V"]


def oversikt(api, **q) -> dict:
    svar = api.get("/api/voteringar", params={"ar": "2026"} | q)
    assert svar.status_code == 200, svar.text
    return svar.json()


def rad(o: dict, datum: str, paragraf: int, votering: int = 1) -> dict:
    [r] = [r for r in o["voteringar"] if (r["sammantrade"]["datum"], r["paragraf"], r["votering"])
           == (datum, paragraf, votering)]
    return r


def lika(o: dict, a: str, b: str) -> dict:
    [r] = [r for r in o["roster_lika"] if r["parti"] == a]
    [m] = [m for m in r["mot"] if m["parti"] == b]
    return m


def _roster(conn, datum: str, paragraf: int, votering: int, parti: str) -> list[int]:
    return [r["id"] for r in conn.execute(
        """
        SELECT r.id FROM rost r JOIN votering v ON v.id = r.votering_id JOIN behandling b ON b.id = v.behandling_id
        JOIN sammantrade s ON s.id = b.sammantrade_id
        WHERE s.datum = %s AND b.paragraf = %s AND v.ordning = %s AND r.parti = %s ORDER BY r.ordning
        """, (datum, paragraf, votering - 1, parti))]


def antal_roster(database_url: str, datum: str, paragraf: int, votering: int, parti: str) -> int:
    with db.connect(database_url) as conn:
        return len(_roster(conn, datum, paragraf, votering, parti))


def satt_roster(database_url: str, datum: str, paragraf: int, votering: int, parti: str, roster: list[str]) -> None:
    """Sätter rösterna för partiets ledamöter i voteringen, i röstlistans ordning."""
    with db.connect(database_url) as conn:
        ids = _roster(conn, datum, paragraf, votering, parti)
        assert len(ids) == len(roster), ids
        for i, rost in zip(ids, roster):
            conn.execute("UPDATE rost SET rost = %s WHERE id = %s", (rost, i))
        conn.commit()


# Partiets röst

def test_partiets_rost_enig_delad_franvarande_och_ingen_narvarande():
    assert partiets_rost(["ja", "ja", "ja"]) == {"rost": "ja", "ja": 3, "nej": 0, "avstar": 0, "text": "Ja"}
    assert partiets_rost(["avstar"])["text"] == "Avstår"
    assert partiets_rost(["ja", "nej", "ja", "ja"]) == {"rost": "delat", "ja": 3, "nej": 1, "avstar": 0,
                                                        "text": "Delat 3–1–0"}
    assert partiets_rost(["nej", "avstar"])["text"] == "Delat 0–1–1"
    # Frånvarande räknas inte: de närvarande röstade lika.
    assert partiets_rost(["nej", "franvarande", "nej"])["text"] == "Nej"
    # Ingen närvarande, och inga ledamöter alls.
    assert partiets_rost(["franvarande", "franvarande"]) == {"rost": None, "ja": 0, "nej": 0, "avstar": 0,
                                                             "text": "–"}
    assert partiets_rost([])["text"] == "–"


def test_en_rad_per_votering_nyast_forst_med_en_kolumn_per_parti(api):
    o = oversikt(api)
    assert o["partier"] == PARTIER  # i bokstavsordning, partilös är ingen kolumn
    assert [(r["sammantrade"]["datum"], r["paragraf"], r["votering"]) for r in o["voteringar"]] == [
        ("2026-06-15", 112, 1), ("2026-06-15", 109, 2), ("2026-06-15", 109, 1), ("2026-04-27", 61, 1),
        ("2026-03-23", 39, 1), ("2026-02-23", 5, 1)]
    r = rad(o, "2026-02-23", 5)
    assert r["resultat"] == "kommunfullmäktige beslutat enligt kommunstyrelsens förslag"
    assert (r["ja_forslag"], r["nej_forslag"], r["vinnare"]) == (
        "kommunstyrelsens förslag", "Göran Sjögrens (SD) förslag", "ja")
    assert r["sammantrade"]["organ"] == {"id": "KF", "namn": "Kommunfullmäktige"}
    assert r["partier"]["SD"] == {"rost": "nej", "ja": 0, "nej": 6, "avstar": 0, "text": "Nej"}
    assert list(r["partier"]) == PARTIER
    assert rad(o, "2026-03-23", 39)["partier"]["M"]["text"] == "Avstår"


def test_delat_franvarande_och_ingen_narvarande_i_en_votering(api, database_url):
    satt_roster(database_url, "2026-02-23", 5, 1, "SD", ["nej", "ja", "nej", "franvarande", "avstar", "nej"])
    satt_roster(database_url, "2026-02-23", 5, 1, "L", ["franvarande"])
    satt_roster(database_url, "2026-03-23", 39, 1, "SD", ["nej", "nej", "franvarande", "nej", "nej", "nej"])
    o = oversikt(api)
    r = rad(o, "2026-02-23", 5)
    assert r["partier"]["SD"]["text"] == "Delat 1–3–1"
    assert r["partier"]["L"] == {"rost": None, "ja": 0, "nej": 0, "avstar": 0, "text": "–"}
    assert rad(o, "2026-03-23", 39)["partier"]["SD"]["text"] == "Nej"
    # Underlaget redovisar partierna som röstade delat, med antalet voteringar.
    assert o["underlag"]["delat"] == [{"parti": "SD", "voteringar": 1}]


def test_rattelse_av_en_rost_raknas(api):
    # Glenn Sehlin (SD) röstade nej i § 109, votering 2, med fyra andra närvarande från SD. Rättelsen gör SD delat.
    s = sammantrade_id(api, "2026-06-15")
    publicerad(api, sammantrade_id=s, objekt="rost", paragraf=109, votering=2, namn="Glenn Sehlin", falt="rost",
               nytt="ja", motivering="Voteringslistan på sidan 14.")
    assert rad(oversikt(api), "2026-06-15", 109, 2)["partier"]["SD"]["text"] == "Delat 1–4–0"


def test_partiet_ar_det_som_galler_vid_sammantradet(api, database_url):
    # En fastställd partitillhörighet går före protokollet, som i Topplistor (Gallande).
    # Carl-Fredrik Edgren är partilös i protokollen. Perioden gör honom till NP i mars–maj 2026.
    assert oversikt(api)["underlag"]["roster_partilosa"] == 5
    edgren = ledamot(api, "Carl-Fredrik Edgren")
    publicera(api, period(api, ledamot_id=edgren["id"], parti="NP", fran="2026-03-01", till="2026-05-31")["id"])
    o = oversikt(api)
    assert o["partier"] == ["C", "KD", "L", "M", "MP", "NP", "S", "SD", "V"]
    assert rad(o, "2026-02-23", 5)["partier"]["NP"]["text"] == "–"  # före perioden
    assert rad(o, "2026-03-23", 39)["partier"]["NP"]["text"] == "Nej"
    assert rad(o, "2026-04-27", 61)["partier"]["NP"]["text"] == "–"  # frånvarande
    # I juni gäller perioden inte längre, och rösterna är partilösa.
    assert rad(o, "2026-06-15", 112)["partier"]["NP"]["text"] == "–"
    assert o["underlag"]["roster_partilosa"] == 3


# Röstade lika

def test_rostade_lika_med_delat_avstar_och_franvaro():
    def v(**partier):
        return {"partier": {p: partiets_rost(r) for p, r in partier.items()}}

    voteringar = [
        v(A=["ja", "ja"], B=["ja"], C=["nej"]),
        v(A=["avstar"], B=["avstar"], C=["avstar"]),  # avstår är en egen röst, lika med avstår
        v(A=["ja"], B=["avstar"], C=["ja"]),  # avstår är inte lika med ja
        v(A=["ja", "nej"], B=["ja"], C=["ja"]),  # A delat: räknas inte för A:s par
        v(A=["nej"], B=["franvarande"], C=["nej"]),  # B inte närvarande: räknas inte för B:s par
    ]
    m = {r["parti"]: {x["parti"]: x for x in r["mot"]} for r in roster_lika(voteringar, ["A", "B", "C"])}
    assert {k: m["A"]["B"][k] for k in ("lika", "jamforbara", "andel")} == {"lika": 2, "jamforbara": 3, "andel": 67}
    assert {k: m["A"]["C"][k] for k in ("lika", "jamforbara", "andel")} == {"lika": 3, "jamforbara": 4, "andel": 75}
    assert {k: m["B"]["C"][k] for k in ("lika", "jamforbara", "andel")} == {"lika": 2, "jamforbara": 4, "andel": 50}
    assert m["C"]["A"] | {"parti": "C"} == m["A"]["C"]  # matrisen är symmetrisk
    assert m["A"]["A"] == {"parti": "A", "lika": None, "jamforbara": None, "andel": None}
    # Inga jämförbara voteringar ger ingen andel.
    [r, _] = roster_lika([v(A=["ja", "nej"], B=["ja"])], ["A", "B"])
    assert r["mot"][1] == {"parti": "B", "lika": 0, "jamforbara": 0, "andel": None}


def test_rostade_lika_ur_protokollen(api, database_url):
    o = oversikt(api)
    assert {k: lika(o, "S", "V")[k] for k in ("lika", "jamforbara", "andel")} == {
        "lika": 6, "jamforbara": 6, "andel": 100}
    # L och M: lika i alla utom 2026-04-27 § 61, och 2026-03-23 § 39 avstod båda.
    assert {k: lika(o, "L", "M")[k] for k in ("lika", "jamforbara", "andel")} == {
        "lika": 5, "jamforbara": 6, "andel": 83}
    # En delad röst och en frånvaro tar bort voteringarna från paret.
    satt_roster(database_url, "2026-02-23", 5, 1, "L", ["franvarande"])
    m = antal_roster(database_url, "2026-03-23", 39, 1, "M")
    satt_roster(database_url, "2026-03-23", 39, 1, "M", ["avstar"] * (m - 1) + ["ja"])
    o = oversikt(api)
    assert {k: lika(o, "L", "M")[k] for k in ("lika", "jamforbara", "andel")} == {
        "lika": 3, "jamforbara": 4, "andel": 75}


# Urvalet

def test_urvalet_organ_ar_och_mandatperiod(api, database_url, monkeypatch):
    # Standard: kommunfullmäktige och den pågående mandatperioden.
    monkeypatch.setenv("KOMMUNKOLLEN_IDAG", "2026-06-30")
    o = api.get("/api/voteringar").json()
    assert o["urval"] == {"ar": None, "period": 2022, "namn": "Mandatperioden 2022–2026", "fran": "2022-10-15",
                          "till": "2026-10-14", "organ": {"id": "KF", "namn": "Kommunfullmäktige"}}
    assert len(o["voteringar"]) == 6
    assert [x["id"] for x in o["val"]["organ"]] == ["alla", "KF", "KS", "SAM", "SOC", "SKOL", "VAL", "OFN"]
    monkeypatch.setenv("KOMMUNKOLLEN_IDAG", "2026-11-20")
    assert api.get("/api/voteringar").json()["urval"]["period"] == 2026

    with db.connect(database_url) as conn:
        # Ett sammanträde flyttas till kommunstyrelsen och ett till mandatperioden 2026–2030 (november 2026).
        conn.execute("UPDATE sammantrade SET organ = 'KS' WHERE datum = '2026-02-23' AND organ = 'KF'")
        conn.execute("UPDATE sammantrade SET datum = '2026-11-02' WHERE datum = '2026-03-23' AND organ = 'KF'")
        conn.commit()
    ks = oversikt(api, organ="KS")
    assert [(r["sammantrade"]["datum"], r["paragraf"]) for r in ks["voteringar"]] == [("2026-02-23", 5)]
    assert ks["urval"]["organ"] == {"id": "KS", "namn": "Kommunstyrelsen"}
    assert [r["paragraf"] for r in oversikt(api)["voteringar"]] == [39, 112, 109, 109, 61]
    assert [r["paragraf"] for r in api.get("/api/voteringar").json()["voteringar"]] == [39]
    assert [r["paragraf"] for r in oversikt(api, ar="mandatperiod", period=2022)["voteringar"]] == [
        112, 109, 109, 61]
    # Alla organ: kommunstyrelsen och kommunfullmäktige tillsammans, nyast först.
    alla = oversikt(api, organ="alla")
    assert alla["urval"]["organ"] == {"id": "alla", "namn": "Alla organ"}
    assert [(r["sammantrade"]["organ"]["id"], r["paragraf"]) for r in alla["voteringar"]] == [
        ("KF", 39), ("KF", 112), ("KF", 109), ("KF", 109), ("KF", 61), ("KS", 5)]
    assert alla["underlag"]["med_roster"] == 6
    assert oversikt(api, organ="SOC")["voteringar"] == []
    assert oversikt(api, organ="SOC")["partier"] == []

    for q in ({"organ": "XX"}, {"ar": "1999"}, {"ar": "mandatperiod", "period": 1999}, {"period": 2022}):
        assert api.get("/api/voteringar", params=q).status_code == 422, q


# Underlag

def test_voteringar_utan_roestlista_raknas_inte_och_redovisas(api, database_url):
    with db.connect(database_url) as conn:
        conn.execute(
            """
            DELETE FROM rost WHERE votering_id IN (
                SELECT v.id FROM votering v JOIN behandling b ON b.id = v.behandling_id
                JOIN sammantrade s ON s.id = b.sammantrade_id WHERE s.datum = '2026-04-27' AND b.paragraf = 61)
            """)
        conn.commit()
    o = oversikt(api)
    assert len(o["voteringar"]) == 5
    assert ("2026-04-27", 61) not in [(r["sammantrade"]["datum"], r["paragraf"]) for r in o["voteringar"]]
    u = o["underlag"]
    assert (u["voteringar"], u["med_roster"]) == (6, 5)
    assert [(x["sammantrade"]["datum"], x["paragraf"], x["votering"]) for x in u["utan_roster"]] == [
        ("2026-04-27", 61, 1)]
    # Voteringen räknas inte heller i Röstade lika.
    assert lika(o, "S", "V")["jamforbara"] == 5
    assert (u["roster_utan_parti"], u["roster_partilosa"], u["delat"]) == (0, 4, [])


def test_roster_utan_parti_redovisas_och_raknas_inte(api, database_url):
    with db.connect(database_url) as conn:
        conn.execute(
            """
            UPDATE rost SET parti = NULL WHERE id = (
                SELECT r.id FROM rost r JOIN votering v ON v.id = r.votering_id JOIN behandling b ON b.id = v.behandling_id
                JOIN sammantrade s ON s.id = b.sammantrade_id
                WHERE s.datum = '2026-02-23' AND b.paragraf = 5 AND r.parti = 'SD' ORDER BY r.ordning LIMIT 1)
            """)
        conn.commit()
    o = oversikt(api)
    assert o["underlag"]["roster_utan_parti"] == 1
    assert rad(o, "2026-02-23", 5)["partier"]["SD"]["nej"] == 5


def test_kraver_inloggning_utan_anonym_lasning(database_url, google):
    from conftest import skapa_app
    from fastapi.testclient import TestClient

    a = TestClient(skapa_app(database_url, google, kallor=[], testenv=True, anonym_lasning=False))
    assert a.get("/api/voteringar").status_code == 401
    logga_in(a, "lasare")
    assert a.get("/api/voteringar").status_code == 200
