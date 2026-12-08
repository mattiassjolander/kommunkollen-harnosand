"""Beslutets att-satser (#296): API:t delar beslutet i inledningen och att-satserna när det läses, med samma regel
som för yrkandena (#284). Ingen migrering och ingen omtolkning: beslutet lagras som förut, en att-sats per rad.
Ett beslut som redaktionen har rättat delas på samma sätt."""

from __future__ import annotations

from test_rattelser import api, behandling, logga_in, sammantrade_id, skapa  # noqa: F401  (fixturen api)

from app.protokolltolkning import beslutets_delar


def test_utan_att_satser_ar_inledningen_hela_beslutet():
    assert beslutets_delar("Kommunfullmäktige godkänner dagordningen.") == {
        "inledning": "Kommunfullmäktige godkänner dagordningen.", "att_satser": []}
    # Ett "att" mitt på en rad är löptext, och radbrytningarna fogas ihop.
    assert beslutets_delar("Informationen noteras och\nnämnden beslutar att lägga den till handlingarna.") == {
        "inledning": "Informationen noteras och nämnden beslutar att lägga den till handlingarna.", "att_satser": []}


def test_utan_beslut_finns_inget_att_dela():
    assert beslutets_delar(None) == {"inledning": None, "att_satser": []}
    assert beslutets_delar("") == {"inledning": None, "att_satser": []}


def test_en_att_sats():
    assert beslutets_delar("Kommunfullmäktige beslutar\natt bevilja avsägelsen.") == {
        "inledning": "Kommunfullmäktige beslutar", "att_satser": ["att bevilja avsägelsen."]}
    # En att-sats utan inledning.
    assert beslutets_delar("att bevilja avsägelsen.") == {"inledning": None, "att_satser": ["att bevilja avsägelsen."]}


def test_flera_att_satser_star_som_i_protokollet():
    d = beslutets_delar(
        "Kommunstyrelsen föreslår kommunfullmäktige:\n"
        "att anta 10-årig investeringsplan 2026-2035,\n"
        "• att projekt Västra Saltvik pausas, samt\n"
        "att uppdra till kommundirektören att följa upp planen."
    )
    assert d["inledning"] == "Kommunstyrelsen föreslår kommunfullmäktige:"
    # Punkten i början tas bort. Ett avslutande "samt" och skiljetecknen står kvar.
    assert d["att_satser"] == [
        "att anta 10-årig investeringsplan 2026-2035,",
        "att projekt Västra Saltvik pausas, samt",
        "att uppdra till kommundirektören att följa upp planen.",
    ]


def test_en_radbrytning_inuti_en_sats_fogas_ihop():
    # Som KS 2026-12-01 § 172: "2027." står på en egen rad i det lagrade beslutet, eftersom en rad som börjar
    # med en siffra blir en ny rad när beslutet tolkas.
    d = beslutets_delar(
        "Kommunstyrelsen föreslår kommunfullmäktige besluta\n"
        "att fastställa mål och budget 2027,\n"
        "att den kommunala skattesatsen för 2027 ska vara oförändrad, samt\n"
        "att ersättningen förfaller till betalning under\n"
        "2027."
    )
    assert d["att_satser"][-1] == "att ersättningen förfaller till betalning under 2027."
    assert len(d["att_satser"]) == 3


def test_api_delar_beslutet_pa_paragrafen_och_sammantradet(api):
    s = sammantrade_id(api, "2026-06-15")
    b = behandling(api, "2026-06-15", 109)
    assert {k: b[k] for k in ("inledning", "att_satser")} == beslutets_delar(b["beslut"])
    [i_listan] = [x for x in api.get(f"/api/sammantraden/{s}").json()["behandlingar"] if x["paragraf"] == 109]
    assert {k: i_listan[k] for k in ("inledning", "att_satser")} == beslutets_delar(b["beslut"])


def test_ett_rattat_beslut_delas_pa_paragrafen_sammantradet_och_arendet(api):
    s = sammantrade_id(api, "2026-06-15")
    rattat = ("Kommunfullmäktige beslutar\n"
              "att anta planprogrammet,\n"
              "att uppdra åt samhällsnämnden att fortsätta\n"
              "arbetet med detaljplanen.")
    logga_in(api, "redaktor")
    r = skapa(api, sammantrade_id=s, objekt="behandling", paragraf=109, falt="beslut", nytt=rattat,
              motivering="Beslutet står på sidan 12.")
    logga_in(api, "utgivare")
    assert api.post(f"/api/rattelser/{r['id']}/granskning").status_code == 200
    assert api.post(f"/api/rattelser/{r['id']}/publicering").status_code == 200
    logga_in(api, None)

    vantat = {"inledning": "Kommunfullmäktige beslutar",
              "att_satser": ["att anta planprogrammet,",
                             "att uppdra åt samhällsnämnden att fortsätta arbetet med detaljplanen."]}
    b = behandling(api, "2026-06-15", 109)
    assert b["beslut"] == rattat
    assert {k: b[k] for k in ("inledning", "att_satser")} == vantat
    [i_listan] = [x for x in api.get(f"/api/sammantraden/{s}").json()["behandlingar"] if x["paragraf"] == 109]
    assert {k: i_listan[k] for k in ("inledning", "att_satser")} == vantat
    # Ärendets slutliga beslut är det rättade beslutet, delat på samma sätt.
    assert b["arende"] is not None
    slutligt = api.get(f"/api/arenden/{b['arende']['id']}").json()["slutligt_beslut"]
    assert (slutligt["sammantrade_id"], slutligt["paragraf"]) == (s, 109)
    assert {k: slutligt[k] for k in ("beslut", "inledning", "att_satser")} == {"beslut": rattat} | vantat
