"""Gällande uppgifter (#328): samma parti, röst och rubrik överallt, med publicerade rättelser och perioder pålagda.

De första testerna läser API:t mot kommunfullmäktiges protokoll för 2026 (inspelade), som i test_rattelser. De andra
fyller databasen direkt, så att varje steg i ordningen kan prövas för sig.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from psycopg.types.json import Jsonb
from test_krockar import krockar_for
from test_partitillhorighet import ledamot, period, publicera
from test_rattelser import api, behandling, logga_in, publicerad, sammantrade_id  # noqa: F401
from test_voteringsoversikt import oversikt, rad

import app
from app import (arenden, artikellankar, behandlingar, db, detaljplaner, gallande_uppgifter, krockar, ledamoter,
                 motionarer, nytt, partitillhorighet, protokoll, rattelser, sammansattning, sammantradesplan)

GLENN = "Glenn Sehlin"


# Genom API:t

def test_en_partirattelse_syns_i_registrets_parti_och_filter(api):
    edgren = ledamot(api, "Carl-Fredrik Edgren")
    assert (edgren["parti"], edgren["partier"]) == ("-", ["-", "V"])
    s = sammantrade_id(api, "2026-09-28")  # personens senaste sammanträde
    publicerad(api, sammantrade_id=s, objekt="narvaro", namn=edgren["namn"], falt="parti", nytt="C",
               motivering="Enligt närvarolistan.")

    efter = ledamot(api, edgren["namn"])
    assert (efter["parti"], efter["partier"]) == ("C", ["-", "C", "V"])
    assert edgren["namn"] in [p["namn"] for p in api.get("/api/ledamoter", params={"parti": "C"}).json()]

    # Samma parti vid samma sammanträde i registret, på ledamotens sida och på sammanträdets sida.
    [pa_sidan] = [x for x in api.get(f"/api/ledamoter/{edgren['id']}").json()["sammantraden"]
                  if x["sammantrade"]["id"] == s]
    [i_listan] = [x for x in api.get(f"/api/sammantraden/{s}").json()["narvaro"] if x["namn"] == edgren["namn"]]
    assert pa_sidan["parti"] == i_listan["parti"] == efter["parti"]
    assert pa_sidan["rattelser"]["parti"]["id"] == i_listan["rattelser"]["parti"]["id"]


def test_registret_ledamotens_sida_och_sammantradet_ger_samma_parti(api):
    # En rättelse, en period som ändrar partiet och protokollens uppgifter, för alla personer i registret.
    publicera(api, period(api, ledamot_id=ledamot(api, GLENN)["id"], parti="SD", fran="2026-01-01", till=None)["id"])
    publicerad(api, sammantrade_id=sammantrade_id(api, "2026-09-28"), objekt="narvaro", namn="Carl-Fredrik Edgren",
               falt="parti", nytt="C", motivering="m")
    i_narvaron = {(s["id"], p["ledamot_id"]): p for s in api.get("/api/sammantraden?organ=KF").json()
                  for p in api.get(f"/api/sammantraden/{s['id']}").json()["narvaro"] if p["ledamot_id"]}
    for p in api.get("/api/ledamoter").json():
        sida = api.get(f"/api/ledamoter/{p['id']}").json()
        for x in sida["sammantraden"]:
            n = i_narvaron[x["sammantrade"]["id"], p["id"]]
            assert (x["parti"], x["parti_harlett"]) == (n["parti"], n.get("parti_harlett")), (p["namn"], x)
        # Registret visar inte härledda partier.
        senaste = sida["sammantraden"][0]
        assert p["parti"] == (None if senaste["parti_harlett"] else senaste["parti"]), p["namn"]
        assert p["partier"] == sorted({x["parti"] for x in sida["sammantraden"] if x["parti"] and not x["parti_harlett"]})


def test_en_rattad_rost_och_rubrik_syns_pa_ledamotens_sida(api):
    s = sammantrade_id(api, "2026-06-15")
    tolkad = behandling(api, "2026-06-15", 109)["rubrik"]
    publicerad(api, sammantrade_id=s, objekt="rost", paragraf=109, votering=2, namn=GLENN, falt="rost", nytt="ja",
               motivering="Voteringslistan på sidan 14.")
    publicerad(api, sammantrade_id=s, objekt="behandling", paragraf=109, falt="rubrik", nytt="Rättad rubrik",
               motivering="Rubriken på sidan 12.")
    roster = api.get(f"/api/ledamoter/{ledamot(api, GLENN)['id']}").json()["roster"]
    i_109 = {r["votering"]: r for r in roster if r["sammantrade"]["id"] == s and r["paragraf"] == 109}
    assert (i_109[1]["rost"], i_109[2]["rost"]) == ("nej", "ja")
    assert i_109[2]["rattelser"]["rost"]["ursprungligt"] == "nej" and i_109[1].get("rattelser") is None
    assert tolkad != "Rättad rubrik" and {r["rubrik"] for r in i_109.values()} == {"Rättad rubrik"}


def test_en_votering_visar_samma_roster_overallt(api, database_url):
    # En rättad röst i den andra voteringen i § 109. Texten anger inga siffror, så märkningen räknar listan.
    s = sammantrade_id(api, "2026-06-15")
    with db.connect(database_url) as conn:
        conn.execute("UPDATE votering v SET ja = NULL, nej = NULL FROM behandling b "
                     "WHERE b.id = v.behandling_id AND b.sammantrade_id = %s AND b.paragraf = 109", (s,))
        conn.commit()
    fore = behandling(api, "2026-06-15", 109)["voteringar"]
    publicerad(api, sammantrade_id=s, objekt="rost", paragraf=109, votering=2, namn=GLENN, falt="rost", nytt="ja",
               motivering="Voteringslistan på sidan 14.")
    b = behandling(api, "2026-06-15", 109)
    ett, tva = b["voteringar"]
    assert ett["lista"] == fore[0]["lista"] and tva["lista"]["ja"] == fore[1]["lista"]["ja"] + 1

    [markning] = [m["text"] for m in b["markningar"] if m["id"] == "votering"]
    assert markning == f"Votering {ett['lista']['ja']}–{ett['lista']['nej']}, {tva['lista']['ja']}–{tva['lista']['nej']}"
    o = oversikt(api)
    for v in b["voteringar"]:
        oversiktens = rad(o, "2026-06-15", 109, v["nummer"])["partier"]
        assert {p["parti"]: (p["ja"], p["nej"], p["avstar"]) for p in v["per_parti"] if p["parti"] in oversiktens} == {
            p: (x["ja"], x["nej"], x["avstar"]) for p, x in oversiktens.items() if x["rost"]}
        for r in v["roster"]:
            if r["ledamot_id"]:
                [pa_sidan] = [x for x in api.get(f"/api/ledamoter/{r['ledamot_id']}").json()["roster"]
                              if (x["sammantrade"]["id"], x["paragraf"], x["votering"]) == (s, 109, v["nummer"])]
                assert (pa_sidan["rost"], pa_sidan["parti"]) == (r["rost"], r["parti"])


def test_den_rattade_rubriken_visas_i_listorna_och_bada_rubrikerna_gar_att_soka(api, database_url):
    s = sammantrade_id(api, "2026-06-15")
    tolkad = behandling(api, "2026-06-15", 109)["rubrik"]
    with db.connect(database_url) as conn:
        conn.execute("INSERT INTO artikellank (sammantrade_id, paragraf, url, titel, kalla, datum, status, redaktor, "
                     "skapad, publicerad) VALUES (%s, 109, 'https://tidning.test/a', 'Artikel', 'Tidningen', '2026-06-16', "
                     "'publicerad', 'r', now(), now())", (s,))
        plan = conn.execute("INSERT INTO detaljplan (sokvag, url, namn, rubrik, typ, forst_sedd, senast_sedd) "
                            "VALUES ('planen', 'https://plan.test/1', 'Planen', 'Planen', 'detaljplan', now(), now()) "
                            "RETURNING id").fetchone()["id"]
        conn.execute("INSERT INTO detaljplan_koppling (plan_id, sammantrade_id, paragraf, grund, underlag, status) "
                     "VALUES (%s, %s, 109, 'namn', 'Planen', 'bekraftad')", (plan, s))
        fran, _ = [r["paragraf"] for r in conn.execute(
            "SELECT DISTINCT paragraf FROM behandling WHERE sammantrade_id = %s AND paragraf IN (108, 110)", (s,))]
        conn.execute("DELETE FROM koppling")
        conn.execute("INSERT INTO koppling (fran_sammantrade_id, fran_paragraf, till_sammantrade_id, till_paragraf, "
                     "grund, underlag, status) VALUES (%s, %s, %s, 109, 'hanvisning', 'x', 'bekraftad')", (s, fran, s))
        conn.commit()

    def rubrikerna() -> dict[str, str]:
        with db.connect(database_url) as conn:
            [koppling] = arenden.lista_kopplingar(conn, "bekraftad")
            [plankoppling] = detaljplaner.lista_kopplingar(conn, "bekraftad")
            [lank] = artikellankar.for_sammantrade(conn, s)
            return {
                "kopplingen": koppling["till"]["rubrik"],
                "planen": plankoppling["behandling"]["rubrik"],
                "artikeln": artikellankar.for_behandling(conn, s, 109)[0]["rubrik"],
                "artikeln i redaktionen": artikellankar.lista(conn)[0]["rubrik"],
                "sammanträdets artiklar": lank["behandlingar"][0]["rubrik"],
                "nytt": next(p["text"] for p in nytt._behandlingar(
                    conn, datetime(2000, 1, 1, tzinfo=timezone.utc), f"s.id = {int(s)}")
                    if p["till"].endswith("/109")).removeprefix("§ 109 "),
            }

    assert set(rubrikerna().values()) == {tolkad}
    rattelse = publicerad(api, sammantrade_id=s, objekt="behandling", paragraf=109, falt="rubrik",
                          nytt="Planprogram för Ön", motivering="Rubriken på sidan 12.", felet_i="protokollet")
    assert set(rubrikerna().values()) == {"Planprogram för Ön"}

    # Sökningen hittar behandlingen på båda rubrikerna och visar den rättade.
    for q in (tolkad, "planprogram för ön"):
        traffar = api.get("/api/behandlingar", params={"q": q}).json()["traffar"]
        assert [t["rubrik"] for t in traffar if (t["sammantrade"]["id"], t["paragraf"]) == (s, 109)] == [
            "Planprogram för Ön"], q
    with db.connect(database_url) as conn:
        for q in (re.escape(tolkad), "^planprogram för ön$"):
            assert (s, 109) in [(b["sammantrade_id"], b["paragraf"]) for b in behandlingar.las(conn, rubrik=q)], q
    # Rättelserna och felaktigheterna visar också den rättade rubriken, i redaktionen och för läsaren.
    logga_in(api, "utgivare")
    [r] = [r for r in api.get("/api/rattelser").json() if r["id"] == rattelse["id"]]
    assert (r["rubrik"], r["ursprungligt"]) == ("Planprogram för Ön", tolkad)

    assert api.post(f"/api/rattelser/{rattelse['id']}/aterkallelse", json={"motivering": "Fel."}).status_code == 200
    assert set(rubrikerna().values()) == {tolkad}


# Direkt mot databasen

@pytest.fixture
def conn(database_url: str):
    with db.connect(database_url) as c:
        yield c


ANNA, BO = "Anna Ek", "Bo Alm"


def sammantrade(conn, datum: date | None, organ: str = "KF") -> int:
    return conn.execute("INSERT INTO sammantrade (organ, nyckel, datum) VALUES (%s, %s, %s) RETURNING id",
                        (organ, str(datum), datum)).fetchone()["id"]


def narvarande(conn, s: int, namn: str, parti: str | None, for_: str | None = None, for_parti: str | None = None,
               kategori: str = "beslutande") -> None:
    ledamoter.registrera(conn, [n for n in (namn, for_) if n])
    conn.execute(
        "INSERT INTO narvaro (sammantrade_id, ordning, namn, parti, kategori, tjanstgor_for, tjanstgor_for_parti) "
        "VALUES (%s, (SELECT count(*) FROM narvaro WHERE sammantrade_id = %s), %s, %s, %s, %s, %s)",
        (s, s, namn, parti, kategori, for_, for_parti))


def votering(conn, s: int, paragraf: int, *listor: list[tuple]) -> int:
    """En behandling med en votering per lista av (namn, parti, röst, ersatt, ersatts parti)."""
    b = conn.execute("INSERT INTO behandling (sammantrade_id, ordning, paragraf, rubrik) VALUES (%s, %s, %s, 'Taxa') "
                     "RETURNING id", (s, paragraf, paragraf)).fetchone()["id"]
    for i, lista in enumerate(listor):
        v = conn.execute("INSERT INTO votering (behandling_id, ordning) VALUES (%s, %s) RETURNING id",
                         (b, i)).fetchone()["id"]
        for j, r in enumerate(lista):
            ledamoter.registrera(conn, [n for n in (r[0], r[3]) if n])
            conn.execute("INSERT INTO rost (votering_id, ordning, namn, parti, rost, ersatt, ersatt_parti) "
                         "VALUES (%s, %s, %s, %s, %s, %s, %s)", (v, j, *r))
    return b


def perioden(conn, namn: str, parti: str, fran: date = date(2026, 1, 1), till: date | None = None) -> int:
    p = partitillhorighet.skapa(conn, {"ledamot_id": ledamoter.personer_for(conn, [namn])[namn], "parti": parti,
                                       "fran": fran, "till": till, "motivering": "m"}, "redaktor@test")
    partitillhorighet.granska(conn, p["id"], p, "utgivare@test")
    partitillhorighet.publicera(conn, p["id"], p, "utgivare@test")
    return p["id"]


def rattad(conn, **data) -> int:
    r = rattelser.skapa(conn, {"motivering": "m", "felet_i": "protokollet"} | data, "redaktor@test")
    rattelser.granska(conn, r["id"], r, "utgivare@test")
    rattelser.publicera(conn, r["id"], r, "utgivare@test")
    return r["id"]


def partiet(conn, s: int, namn: str = ANNA) -> tuple:
    """(parti, var det kommer ifrån) i närvaron genom den gemensamma ingången."""
    [r] = [r for r in gallande_uppgifter.narvaro(conn, sammantrade=s, harled=True) if r["namn"] == namn]
    return r["parti"], ("rättelse" if r.get("rattelser") else "period" if r.get("partitillhorighet")
                        else r["parti_harlett"]["grund"] if r.get("parti_harlett") else "protokollet")


def test_ordningen_i_narvaron(conn):
    s, fore = sammantrade(conn, date(2026, 3, 1)), sammantrade(conn, date(2026, 2, 1))
    narvarande(conn, s, ANNA, None)
    assert partiet(conn, s) == (None, "protokollet")
    narvarande(conn, fore, ANNA, "C")
    assert partiet(conn, s) == ("C", "annat_protokoll")
    votering(conn, s, 5, [(ANNA, "L", "ja", None, None)])
    assert partiet(conn, s) == ("L", "samma_protokoll")
    conn.execute("UPDATE narvaro SET parti = 'M' WHERE sammantrade_id = %s", (s,))
    assert partiet(conn, s) == ("M", "protokollet")
    perioden(conn, ANNA, "S")
    assert partiet(conn, s) == ("S", "period")
    rattad(conn, sammantrade_id=s, objekt="narvaro", namn=ANNA, falt="parti", nytt="V")
    assert partiet(conn, s) == ("V", "rättelse")
    # Utan härledning och i registret gäller samma ordning.
    assert [r["parti"] for r in gallande_uppgifter.narvaro(conn)] == ["S", "V"]
    assert ledamoter.lista(conn)[0]["parti"] == "V"


def test_en_rattelse_att_protokollet_saknar_parti_harleds_inte(conn):
    s, fore = sammantrade(conn, date(2026, 3, 1)), sammantrade(conn, date(2026, 2, 1))
    narvarande(conn, s, ANNA, "M")
    narvarande(conn, fore, ANNA, "C")
    rattad(conn, sammantrade_id=s, objekt="narvaro", namn=ANNA, falt="parti", nytt=None)
    assert partiet(conn, s) == (None, "rättelse")


def test_ordningen_for_rosten_och_den_som_ersatts(conn):
    s = sammantrade(conn, date(2026, 3, 1))
    b = votering(conn, s, 5, [(ANNA, "M", "ja", BO, "C")], [(ANNA, "M", "ja", BO, "C")])

    def lasta() -> list[tuple]:
        return [(r["votering"], r["parti"], r["rost"], r["ersatt"]["parti"])
                for r in gallande_uppgifter.roster(conn, behandlingar=[b])]

    assert lasta() == [(1, "M", "ja", "C"), (2, "M", "ja", "C")]
    perioden(conn, ANNA, "S")
    perioden(conn, BO, "V")
    assert lasta() == [(1, "S", "ja", "V"), (2, "S", "ja", "V")]
    # En rättelse gäller bara sin förekomst: den andra voteringen, och inte närvaron eller den som ersätts.
    rattad(conn, sammantrade_id=s, objekt="rost", paragraf=5, votering=2, namn=ANNA, falt="parti", nytt="L")
    rattad(conn, sammantrade_id=s, objekt="rost", paragraf=5, votering=2, namn=ANNA, falt="rost", nytt="nej")
    assert lasta() == [(1, "S", "ja", "V"), (2, "L", "nej", "V")]
    assert [(r["votering"], r["rost"]) for r in gallande_uppgifter.roster(conn, namn=[ANNA])] == [(1, "ja"), (2, "nej")]
    # Ett parti som saknas i voteringslistan härleds inte.
    utan = votering(conn, s, 6, [("Cia Berg", None, "ja", None, None)])
    assert [r["parti"] for r in gallande_uppgifter.roster(conn, behandlingar=[utan])] == [None]


def test_ordningen_for_den_som_en_ersattare_tjanstgor_for(conn):
    s = sammantrade(conn, date(2026, 3, 1))
    narvarande(conn, s, ANNA, "M", BO, "C")
    narvarande(conn, s, BO, "C", kategori="franvarande")

    def ersatts() -> str:
        return gallande_uppgifter.narvaro(conn, sammantrade=s)[0]["tjanstgor_for"]["parti"]

    assert ersatts() == "C"
    # En rättelse av den frånvarandes egen rad gäller bara den raden.
    rattad(conn, sammantrade_id=s, objekt="narvaro", namn=BO, falt="parti", nytt="L")
    assert ersatts() == "C" and partiet(conn, s, BO) == ("L", "rättelse")
    perioden(conn, BO, "V")
    assert ersatts() == "V"
    sidan = ledamoter.las(conn, ledamoter.personer_for(conn, [ANNA])[ANNA])["sammantraden"][0]
    assert sidan["tjanstgor_for"] == {"namn": BO, "parti": "V"}


def test_ett_harlett_parti_bygger_pa_det_gallande_i_kallprotokollet(conn):
    s = sammantrade(conn, date(2026, 3, 1))
    nara, langt = sammantrade(conn, date(2026, 2, 1)), sammantrade(conn, date(2025, 6, 1))
    narvarande(conn, s, ANNA, None)
    narvarande(conn, nara, ANNA, "M")
    narvarande(conn, langt, ANNA, "C")
    assert partiet(conn, s) == ("M", "annat_protokoll")
    # Det närmaste protokollets uppgift är rättad, och det härledda partiet följer med.
    r = rattad(conn, sammantrade_id=nara, objekt="narvaro", namn=ANNA, falt="parti", nytt="S")
    assert partiet(conn, s) == ("S", "annat_protokoll")
    rattelser.aterkalla(conn, r, rattelser.las(conn, r) | {"motivering": "m"}, "utgivare@test")
    # En period i källprotokollet, som inte når fram till sammanträdet.
    perioden(conn, ANNA, "L", date(2026, 1, 1), date(2026, 2, 15))
    [rad_] = gallande_uppgifter.narvaro(conn, sammantrade=s, harled=True)
    assert rad_["parti"] == "L" and rad_["parti_harlett"]["sammantrade"]["id"] == nara
    # Rättas källan till att protokollet inte anger något parti tas nästa protokoll.
    rattad(conn, sammantrade_id=nara, objekt="narvaro", namn=ANNA, falt="parti", nytt=None)
    assert partiet(conn, s) == ("C", "annat_protokoll")
    # Samma protokoll: en rättad röst i voteringslistan.
    votering(conn, s, 5, [(ANNA, "M", "ja", None, None)])
    rattad(conn, sammantrade_id=s, objekt="rost", paragraf=5, votering=1, namn=ANNA, falt="parti", nytt="V")
    assert partiet(conn, s) == ("V", "samma_protokoll")


def test_forslaget_pa_motionarens_parti_foljer_ordningen(conn):
    s = sammantrade(conn, date(2026, 3, 1))
    narvarande(conn, s, ANNA, "M")
    anna = ledamoter.personer_for(conn, [ANNA])[ANNA]

    def forslag() -> tuple:
        f = motionarer.parti_for(conn, anna, s)
        return f["parti"], f["kalla"]["grund"]

    assert forslag() == ("M", "narvaro")
    perioden(conn, ANNA, "S")
    assert forslag() == ("S", "partitillhorighet")
    rattad(conn, sammantrade_id=s, objekt="narvaro", namn=ANNA, falt="parti", nytt="V")
    assert forslag() == ("V", "narvaro")


def test_sammansattningen_raknar_med_rattelser(conn):
    s = sammantrade(conn, date(2026, 3, 1), "KS")
    narvarande(conn, s, ANNA, "M")
    conn.execute("UPDATE narvaro SET roll = 'Ledamot'")

    def partierna() -> list[str]:
        t = sammansattning.statistik(conn, 2022, "KS")["tjanstgorande"]
        return [p["parti"] for p in t["per_parti"]]

    assert partierna() == ["M"]
    rattad(conn, sammantrade_id=s, objekt="narvaro", namn=ANNA, falt="parti", nytt="V")
    assert partierna() == ["V"]


def test_en_rattad_rubrik_om_sammantradestider_ger_planen(conn):
    s = sammantrade(conn, date(2026, 10, 1), "KS")
    conn.execute("INSERT INTO behandling (sammantrade_id, ordning, paragraf, rubrik, beslut) VALUES "
                 "(%s, 1, 1, 'Samanträdstder', 'Kommunstyrelsen sammanträder 2027: 12 januari, 9 februari.')", (s,))
    assert behandlingar.las(conn, rubrik=sammantradesplan._PLANRUBRIK) == []
    rattad(conn, sammantrade_id=s, objekt="behandling", paragraf=1, falt="rubrik", nytt="Sammanträdestider 2027")
    assert [b["rubrik"] for b in behandlingar.las(conn, rubrik=sammantradesplan._PLANRUBRIK)] == [
        "Sammanträdestider 2027"]


# Rättelse mot period (beslut 6)

def test_en_publicerad_rattelse_mot_en_publicerad_period_visas_i_krocklistan(conn):
    s = sammantrade(conn, date(2026, 3, 1))
    narvarande(conn, s, ANNA, "M")
    votering(conn, s, 5, [(ANNA, "M", "ja", None, None)])
    r = rattad(conn, sammantrade_id=s, objekt="narvaro", namn=ANNA, falt="parti", nytt="C")
    i_rosten = rattad(conn, sammantrade_id=s, objekt="rost", paragraf=5, votering=1, namn=ANNA, falt="parti", nytt="C")
    assert krockar.lista(conn) == []  # ingen period

    p = perioden(conn, ANNA, "S")
    [person] = krockar.lista(conn)
    assert person["ledamot"]["namn"] == ANNA and person["krockar"] == []
    i_narvaron, i_voteringen = person["rattelser"]
    assert i_narvaron == {
        "sammantrade": {"id": s, "datum": date(2026, 3, 1), "organ": {"id": "KF", "namn": "Kommunfullmäktige"}},
        "namn": ANNA, "paragraf": None, "votering": None, "rattelse": {"id": r, "parti": "C"},
        "period": {"id": p, "parti": "S", "fran": date(2026, 1, 1), "till": None, "status": "publicerad"}}
    assert (i_voteringen["paragraf"], i_voteringen["votering"], i_voteringen["rattelse"]["id"]) == (5, 1, i_rosten)
    assert krockar.personer(conn)[0]["krockar"] == 2
    assert partiet(conn, s) == ("C", "rättelse")  # rättelsen gäller tills dess

    # Den kan inte bekräftas, varken ensam eller i grupp.
    with pytest.raises(rattelser.Konflikt):
        krockar.bekrafta(conn, {"felet_i": "protokollet", "motivering": "m",
                                "krockar": [{"sammantrade_id": s, "namn": ANNA}]}, "redaktor@test")

    # En rättelse med periodens parti stämmer, och en återkallad gäller inte.
    ny = rattelser.ny_version(conn, i_rosten, {"nytt": "S", "motivering": "m"}, "redaktor@test", {"redaktor"})
    assert len(krockar.lista(conn)[0]["rattelser"]) == 2  # den nya versionen är bara ett utkast
    rattelser.granska(conn, ny["id"], ny, "utgivare@test")
    rattelser.publicera(conn, ny["id"], ny, "utgivare@test")
    assert [x["rattelse"]["id"] for x in krockar.lista(conn)[0]["rattelser"]] == [r]
    partitillhorighet.aterkalla(conn, p, partitillhorighet.las(conn, p) | {"motivering": "m"}, "utgivare@test")
    assert krockar.lista(conn) == []
    perioden(conn, ANNA, "S")
    rattelser.aterkalla(conn, r, rattelser.las(conn, r) | {"motivering": "m"}, "utgivare@test")
    # Utan rättelsen är det protokollet som säger emot perioden, som en vanlig krock.
    [person] = krockar.lista(conn)
    assert (person["rattelser"], [k["protokollet"] for k in person["krockar"]]) == ([], ["M"])


def test_rattelser_som_inte_galler_nagon_period_ar_ingen_krock(conn):
    s, efter = sammantrade(conn, date(2026, 3, 1)), sammantrade(conn, date(2026, 9, 1))
    for x in (s, efter):
        narvarande(conn, x, ANNA, "M")
    p = perioden(conn, ANNA, "S", date(2026, 1, 1), date(2026, 6, 30))
    # Rättelsen ligger efter perioden, och en rättelse av ett namn som inte finns i närvaron har ingen verkan.
    rattad(conn, sammantrade_id=efter, objekt="narvaro", namn=ANNA, falt="parti", nytt="C")
    conn.execute("INSERT INTO rattelse (sammantrade_id, objekt, namn, falt, ursprungligt, nytt, motivering, status, "
                 "redaktor, felet_i, publicerad) VALUES (%s, 'narvaro', %s, 'parti', %s, %s, 'm', 'publicerad', 'r', "
                 "'protokollet', now())", (s, BO, Jsonb("M"), Jsonb("C")))
    assert [(x["krockar"][0]["period"]["id"], x["rattelser"]) for x in krockar.lista(conn)] == [(p, [])]


def test_krocklistan_i_api_har_rattelserna(api):
    s = sammantrade_id(api, "2026-06-15")
    glenn = ledamot(api, GLENN)["id"]
    publicerad(api, sammantrade_id=s, objekt="narvaro", namn=GLENN, falt="parti", nytt="C", motivering="m")
    publicera(api, period(api, ledamot_id=glenn, parti="SD", fran="2026-06-01", till="2026-06-30")["id"])
    assert krockar_for(api, glenn) == []
    [person] = [k for k in api.get("/api/partitillhorighet/krockar").json() if k["ledamot"]["id"] == glenn]
    assert [(x["rattelse"]["parti"], x["period"]["parti"]) for x in person["rattelser"]] == [("C", "SD")]


# Undantagen (beslut 4)

# Modulerna som läser närvaron eller rösterna direkt, med antalet läsningar och skälet. Alla andra hämtar partiet
# och rösten ur gallande_uppgifter. En ny läsning i en modul som redan står här ska också få ett skäl.
UNDANTAG: dict[str, tuple[int, str]] = {
    "gallande_uppgifter.py": (1, "den gemensamma ingången"),
    # Läser tolkningen, eftersom det är den som granskas, rättas eller jämförs.
    "rattelser.py": (2, "rättelseformuläret visar vad tolkningen sa"),
    "protokollgranskning.py": (2, "granskningen gäller tolkningen och upphör när den ändras"),
    "krockar.py": (4, "jämför protokollets parti och rättelserna med perioderna"),
    "partiforslag.py": (1, "förslagen på perioder bygger på protokollens uppgift och rättelserna, utan perioder"),
    "namnvarianter.py": (5, "jämför namnen och partierna som protokollen skriver dem"),
    "lagvarningar.py": (4, "varnar för det som står i protokollet och hoppar över rättade röster"),
    "tolka_om.py": (1, "jämför tolkningen före och efter en omtolkning"),
    # Läser annat än parti och röst.
    "ledamoter.py": (1, "antal sammanträden per namnvariant"),
    "markningar.py": (1, "jäv"),
    "protokollsammanstallning.py": (1, "antal närvarande"),
    "sammansattning.py": (1, "vilka personer som finns i närvaron"),
    "sokindex.py": (1, "vilka personer som finns i närvaron"),
}
_LASNING = re.compile(r"(?<!DELETE )\b(?:FROM|JOIN)\s+(?:ONLY\s+)?(?:narvaro|dokumentnarvaro|rost)\b")


def lasningar(katalog: Path) -> dict[str, int]:
    return {f.relative_to(katalog).as_posix(): n for f in sorted(katalog.rglob("*.py"))
            if (n := len(_LASNING.findall(f.read_text(encoding="utf-8"))))}


def test_bara_undantagen_laser_narvaro_och_roster_direkt():
    assert lasningar(Path(app.__file__).parent) == {modul: antal for modul, (antal, _) in UNDANTAG.items()}, (
        "Hämta parti och röst ur gallande_uppgifter, eller lägg till läsningen i UNDANTAG med skälet")


def test_en_ny_modul_som_laser_direkt_upptacks(tmp_path):
    (tmp_path / "ny.py").write_text('"""SELECT"""\nconn.execute("SELECT parti FROM narvaro n\\n JOIN rost r ON true")',
                                    encoding="utf-8")
    (tmp_path / "skriver.py").write_text('conn.execute("DELETE FROM narvaro"), conn.execute("INSERT INTO rost (id)")',
                                         encoding="utf-8")
    assert lasningar(tmp_path) == {"ny.py": 2}


# Prestanda

def test_registret_gor_inte_en_fraga_per_person(conn, monkeypatch):
    s = sammantrade(conn, date(2026, 3, 1))
    for i in range(3):
        narvarande(conn, s, f"Person {i}", None)

    def antal_fragor(f) -> int:
        n = Counter()
        execute = type(conn).execute
        with monkeypatch.context() as m:
            m.setattr(type(conn), "execute", lambda self, *a, **k: (n.update(q=1), execute(self, *a, **k))[1])
            f()
        return n["q"]

    fa = antal_fragor(lambda: ledamoter.lista(conn)), antal_fragor(lambda: protokoll._las_narvaro(conn, s))
    for i in range(3, 40):
        narvarande(conn, s, f"Person {i}", None)
    assert (antal_fragor(lambda: ledamoter.lista(conn)), antal_fragor(lambda: protokoll._las_narvaro(conn, s))) == fa
    assert fa[0] <= 5
