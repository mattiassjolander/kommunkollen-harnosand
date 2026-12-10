"""Tabeller i beslut och förslag till beslut (#321): en regel på layouttexten, tabbseparerade rader i samma textfält,
och en reservruta med en sidlänk när regeln är osäker."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from conftest import skapa_app
from fastapi.testclient import TestClient

from app import db, kallelseunderlag, tabeller, tabellomtolkning
from app.protokolltolkning import beslutets_delar, tolka
from app.sources import foredragningslista as fl

FIXTURER = Path(__file__).parent / "fixtures"
# KS 2026-12-01, sidorna 1, 2 och 30 (§ 186), och KF 2026-12-14, sidorna 1, 2 och 8 (§ 210).
KS = FIXTURER / "protokoll" / "ks-2026-12-01-tabell.pdf"
KF = FIXTURER / "kallelser" / "kf-2026-12-14-tabell.pdf"

RUBRIKRAD = "Parti\t1:a\t2:a\t3:e\t4:e\t5:e\t6:e\t7:e\t8:e\t9:e"
TJANSTGORINGSORDNING = [
    RUBRIKRAD,
    "S\tS\tM\tL\tV\tC\tMP\tKD\tNP\tSD",
    "M\tM\tL\tS\tKD\tSD\tNorrP\tC\tV\tMP",
    "MP\tMP\tC\tV\tS\tKD\tL\tM\tNorrP\t-",
    "SD\t\t\t\t\t\t\t\t\t",
    "C\tC\tMP\tV\t-\t-\t-\t-\t-\t-",
    "V\tV\tMP\tC\t-\t-\t-\t-\t-\t-",
    "NorrP\tNorrP\tKD\tSD\tC\tM\tS\tMP\tV\t-",
    "KD\tKD\tNorrP\tSD\t-\t-\t-\t-\t-\t-",
    "L\tL\tM\tS\t-\t-\t-\t-\t-\t-",
]

# Layouttexten för en tabell, som pypdf ger den.
TABELL = """\
               tabell:
                 Parti     1:a       2:a       3:e
                 S         S         M         L
                 M         M         L         S
                 SD
                 C         C         MP        -

               Sammanfattning"""


def test_regeln_laser_tabellen_med_tomma_celler():
    [t] = tabeller.hitta(TABELL)
    assert t.celler == (("Parti", "1:a", "2:a", "3:e"), ("S", "S", "M", "L"), ("M", "M", "L", "S"),
                        ("SD", "", "", ""), ("C", "C", "MP", "-"))
    assert t.textrader()[3] == "SD\t\t\t"


def test_en_cell_som_radbryts_ger_reserv():
    # Cellen "Miljö-/partiet" står på två rader: raden efter börjar inte i den första kolumnen.
    radbruten = """\
   Parti       Ordförande       Vice
   S           Anna Andersson   Miljö-
                                partiet
   M           Bo Berg          C"""
    [t] = tabeller.hitta(radbruten)
    assert not t.saker and t.celler is None
    # I den första kolumnen: raden efter ett avstavat ord.
    forsta = """\
   Parti       Ordförande       Vice
   Sverige-    Anna Andersson   C
   demokraterna
   M           Bo Berg          C"""
    [t] = tabeller.hitta(forsta)
    assert not t.saker


def test_ord_som_inte_star_under_en_kolumn_ger_reserv():
    # "Anna Andersson Berg" går över till nästa kolumn (en sammanslagen cell).
    sammanslagen = """\
   Parti   Ordförande   Vice
   S       Anna         C
   M       Bo Berg      V
   L       Anna Andersson Berg"""
    [t] = tabeller.hitta(sammanslagen)
    assert not t.saker
    # Ett fält mellan två kolumner.
    mellan = """\
   Parti       Ordförande       Vice
   S           Anna             C
   M                 Bo         V
   L           Cecilia          KD"""
    [t] = tabeller.hitta(mellan)
    assert not t.saker


def test_vanlig_text_med_flera_mellanslag_ger_ingen_tabell():
    # KF 2026-12-14 § 210, Sammanfattning: utfyllda rader med flera mellanslag mellan orden.
    text = """\
Enligt 6 kap. 16 § kommunallagen ska fullmäktige, om ersättarna inte väljs
proportionellt, bestämma i vilken ordning ersättarna ska tjänstgöra.
Tjänstgöringsordningen  aktualiseras  när  en  ledamot  är  frånvarande  och
ersättare ska inkallas för tjänstgöring. Om ersättare från samma parti som den
Efter  kommunstyrelsens  beredning  av  ärendet  har  Sverigedemokraterna
inkommit  med  följande  förslag  till  tjänstgöringsordning  för  partiets
ersättare  inom  kommunstyrelsen  och  nämnderna  under  mandatperioden."""
    assert tabeller.hitta(text) == []


def _layoutsida(namn: str) -> str:
    return (FIXTURER / "tabeller" / f"{namn}.txt").read_text(encoding="utf-8")


def test_att_satser_med_utfylld_text_ar_ingen_tabell():
    # SKOL 2025-11-06 § 105 och 2025-12-18 § 118: lika att-satser om grundbelopp, utfyllda med två mellanslag, där
    # orden råkar stå i samma lägen. En rubrikrad som börjar med liten bokstav är löptext.
    for namn in ("skol-2025-11-06-s10", "skol-2025-12-18-s7", "skol-2025-12-18-s8"):
        assert tabeller.hitta(_layoutsida(namn)) == [], namn


def test_en_punktlista_ar_ingen_tabell():
    # SAM 2023-06-21 § 110: "•  SAM2023-  1582 – Trafikanordningsplan Fågelstavägen" är en punktlista där
    # diarienumret delas av mellanrum, inte en tabell.
    assert tabeller.hitta(_layoutsida("sam-2023-06-21-s32")) == []


def test_protokollets_beslut_har_tabellen():
    t = tolka(KS.read_bytes())
    [b] = [b for b in t.behandlingar if b.paragraf == 186]
    rader = b.beslut.split("\n")
    # Texten före tabellen är som förut, och tabellen har 10 kolumner och 9 rader efter rubrikraden.
    assert rader[:2] == [
        "Kommunstyrelsen beslutar att föreslå kommunfullmäktige besluta",
        ("att fastställa ersättarnas tjänstgöringsordning för ersättare i kommunstyrelsen, nämnderna och utskott för "
         "mandatperioden 2027-2030 enligt nedanstående tabell:"),
    ]
    assert rader[2:] == TJANSTGORINGSORDNING
    assert all(len(r.split("\t")) == 10 for r in rader[2:])
    assert b.olasta_tabeller == []
    # Sammanfattningen efter tabellen hör inte till beslutet.
    assert "Sammanfattning" not in b.beslut and "Inför mandatperioden" not in b.beslut
    # Att-satsen behåller tabellen på egna rader.
    assert beslutets_delar(b.beslut) == {
        "inledning": "Kommunstyrelsen beslutar att föreslå kommunfullmäktige besluta",
        "att_satser": ["\n".join([rader[1], *TJANSTGORINGSORDNING])],
    }


def test_kallelsens_forslag_har_tabellen():
    f = fl.las(KF, "KF")
    assert f.status == "last", f.fel
    [p] = [p for p in f.punkter if p.paragraf == 210]
    assert p.forslag.inledning == "Kommunstyrelsen föreslår kommunfullmäktige besluta"
    rader = p.forslag.text.split("\n")
    assert rader[0] == ("att fastställa ersättarnas tjänstgöringsordning för mandatperioden 2027-2030 enligt "
                        "nedanstående tabell:")
    assert rader[1:] == TJANSTGORINGSORDNING
    assert p.forslag.olasta_tabeller == ()
    # Förslaget med tabellen blir en att-sats med tabellen på egna rader.
    assert kallelseunderlag.forslaget({"punkter_status": "last", "borta": None, "url": "https://x/k.pdf"}, {
        "forslag_inledning": p.forslag.inledning, "forslag": p.forslag.text, "forslag_olasta_tabeller": []}) == {
        "inledning": p.forslag.inledning, "att_satser": [p.forslag.text], "olasta_tabeller": []}


def test_en_osaker_tabell_sparas_som_i_dag_och_far_en_sida():
    rader = ["Kommunstyrelsen beslutar", "att välja enligt tabellen:", "Parti Ordförande Vice",
             "S Anna Andersson Miljö-", "partiet", "M Bo Berg C", "Sammanfattning"]
    layout = """\
   Kommunstyrelsen beslutar
   att välja enligt tabellen:
   Parti       Ordförande       Vice
   S           Anna Andersson   Miljö-
                                partiet
   M           Bo Berg          C

   Sammanfattning"""
    u = tabeller.satt_in(rader, [7] * len(rader), {7: layout})
    assert u.rader == rader
    assert tabeller.olasta(" ".join(rader[:6]), u.osakra) == [7]
    # Står tabellen inte i texten får texten ingen reservruta.
    assert tabeller.olasta("Kommunstyrelsen beslutar att lägga informationen till handlingarna.", u.osakra) == []


def test_kallelsens_reservruta_lankar_till_sidan():
    k = {"punkter_status": "last", "borta": None, "url": "https://harnosand.se/download/kf.pdf"}
    p = {"forslag_inledning": "Kommunstyrelsen föreslår kommunfullmäktige besluta",
         "forslag": "att välja enligt tabellen:\nParti Ordförande Vice", "forslag_olasta_tabeller": [8]}
    assert kallelseunderlag.forslaget(k, p)["olasta_tabeller"] == [
        {"sida": 8, "url": "https://harnosand.se/download/kf.pdf#page=8"}]
    # Kallelsen finns inte längre hos kommunen: ingen länk.
    assert kallelseunderlag.forslaget(k | {"borta": True}, p)["olasta_tabeller"] == [{"sida": 8, "url": None}]


def _ks_186(conn, beslut: str, olasta: list[int] | None = None) -> tuple[int, int]:
    conn.execute("INSERT INTO datakalla (id, titel, url) VALUES ('protokoll', 'Protokoll', 'https://x') "
                 "ON CONFLICT DO NOTHING")
    korning = conn.execute("INSERT INTO insamlingskorning (utlosare) VALUES ('manuell') RETURNING id").fetchone()["id"]
    innehall = KS.read_bytes()
    dok = conn.execute(
        """INSERT INTO dokument (datakalla_id, url, version, filnamn, typ, organ, sha256, storlek, innehall, hamtad,
                                 korning_id)
           VALUES ('protokoll', 'https://harnosand.se/ks.pdf', 1, 'ks.pdf', 'protokoll', 'KS', 'x', %s, %s, now(), %s)
           RETURNING id""", (len(innehall), innehall, korning)).fetchone()["id"]
    sid = conn.execute("INSERT INTO sammantrade (organ, nyckel, datum, dokument_id, tolkning, tolkad)"
                       " VALUES ('KS', '2026-12-01', '2026-12-01', %s, 'tolkad', now()) RETURNING id",
                       (dok,)).fetchone()["id"]
    bid = conn.execute("INSERT INTO behandling (sammantrade_id, ordning, paragraf, rubrik, diarienummer, beslut,"
                       " olasta_tabeller) VALUES (%s, 0, 186, 'Ersättarnas tjänstgöringsordning', '{}', %s, %s)"
                       " RETURNING id", (sid, beslut, olasta or [])).fetchone()["id"]
    return sid, bid


def _som_forut(beslut: str) -> str:
    """Beslutet som det tolkades före #321: tabellens rader på samma rad som att-satsen."""
    rader = beslut.split("\n")
    return "\n".join([rader[0], " ".join([rader[1], *(" ".join(r.split()) for r in rader[2:])])])


def test_torrkorningen_listar_och_sparar_bara_tabellerna(database_url):
    ny = next(b for b in tolka(KS.read_bytes()).behandlingar if b.paragraf == 186).beslut
    with db.connect(database_url) as conn:
        _, bid = _ks_186(conn, _som_forut(ny))
        conn.commit()
        [a] = tabellomtolkning.protokollen(conn, date(2026, 1, 1))
        assert (a.typ, a.id, a.beskrivning, a.vad) == ("behandling", bid, "KS 2026-12-01 § 186", "tabell")
        # Torrkörningen sparar inget.
        assert conn.execute("SELECT beslut FROM behandling WHERE id = %s", (bid,)).fetchone()["beslut"] == _som_forut(ny)
        assert tabellomtolkning.spara(conn, [a]) == 1
        conn.commit()
        assert conn.execute("SELECT beslut FROM behandling WHERE id = %s", (bid,)).fetchone()["beslut"] == ny
        # Efter omtolkningen finns inget kvar att ändra.
        assert tabellomtolkning.protokollen(conn, date(2026, 1, 1)) == []


def test_en_annan_andring_av_texten_sparas_inte(database_url):
    with db.connect(database_url) as conn:
        _ks_186(conn, "Kommunstyrelsen beslutar att anta något helt annat.")
        conn.commit()
        [a] = tabellomtolkning.protokollen(conn, date(2026, 1, 1))
        assert a.vad == "annan ändring (tabell)" and not a.samma_text
        assert tabellomtolkning.spara(conn, [a]) == 0


def test_api_visar_den_olasta_tabellens_sida(database_url, google):
    with db.connect(database_url) as conn:
        sid, _ = _ks_186(conn, "Kommunstyrelsen beslutar\natt välja enligt tabellen: Parti Ordförande Vice", [30])
        conn.commit()
    api = TestClient(skapa_app(database_url, google, anonym_lasning=True))
    b = api.get(f"/api/sammantraden/{sid}/behandlingar/186").json()
    assert b["olasta_tabeller"] == [{"sida": 30, "url": "https://harnosand.se/ks.pdf#page=30"}]
    [s] = api.get(f"/api/sammantraden/{sid}").json()["behandlingar"]
    assert s["olasta_tabeller"] == [{"sida": 30, "url": "https://harnosand.se/ks.pdf#page=30"}]


def test_valens_tabeller_med_tva_kolumner():
    # KF 2026-12-14 § 212–215: valen har en tabell med två kolumner och få rader, med en tom rad före och efter.
    # Den sista raden i § 215 har bara den första cellen ifylld.
    vantat = {
        "kf-2026-12-14-s19": [("Ledamot (1 st)", "Ersättare (1 st)"),
                              ("Eva-Clara Viklund (M)", "Knapp Britta Thyr (MP)")],
        "kf-2026-12-14-s29": [("Ledamöter (2 st)", "Ersättare (2 st)"),
                              ("Monica Fahlén (S)", "Oscar Rosén (M)"),
                              ("Johan Wester (C)", "Anna Söderberg (NorrP)")],
        "kf-2026-12-14-s38": [("Gode män för tätort (3 st)", "Gode män för jord och skog (3 st)"),
                              ("Hans Rosengren (S)", "Hans Rosengren (S)"),
                              ("Desirée Albonius (M)", "Rasmus Thour (L)"),
                              ("Knapp Britta Thyr (MP)", "Per-Eric Norberg (C)")],
        "kf-2026-12-14-s42": [("Ledamot (3 st)", "Ersättare (2 st)"),
                              ("Jonas Bergström (S)", "Hans Rosengren (S)"),
                              ("Eva-Clara Viklund (M)", "Christina Lindberg (C)"),
                              ("Knapp Britta Thyr (MP)", "")],
    }
    for namn, celler in vantat.items():
        [t] = tabeller.hitta(_layoutsida(namn))
        assert t.celler == tuple(celler), namn


def test_en_liten_tabell_slutar_fore_nasta_att_sats():
    # KF 2026-12-14 s. 20: nästa att-sats följer direkt på tabellen, utan tom rad, och hör inte till den.
    text = """\
                 Ledamot (1 st)                                 Ersättare (1 st)
                 Eva-Clara Viklund (M)                          Knapp Britta Thyr (MP)
                att till vice ordförande i förbundsdirektionen nominera Eva-Clara Viklund
                (M)."""
    [t] = tabeller.hitta(text)
    assert t.celler == (("Ledamot (1 st)", "Ersättare (1 st)"), ("Eva-Clara Viklund (M)", "Knapp Britta Thyr (MP)"))


def test_utfylld_text_med_versal_ar_ingen_liten_tabell():
    # Utfyllda rader med två mellanslag där orden råkar stå i samma lägen: en liten tabell har minst fyra
    # mellanslag mellan rubrikradens fält.
    text = """\
Tjänstgöringsordningen  aktualiseras  när
Ersättare  ska  inkallas
"""
    assert tabeller.hitta(text) == []


def test_en_radbruten_cell_i_en_liten_tabell_ger_ingen_tabell():
    # KF 2026-12-14 s. 130: en rubrikrad vars celler fortsätter på nästa rad med liten bokstav.
    text = """\

Antal aktiviteter för att stärka ungdomsverksamheten i                              Andel av totalt föreningsbidrag
kommundelarna                                                                       handikappföreningar

"""
    assert tabeller.hitta(text) == []


def test_en_rubrik_med_mellanrum_inuti_ar_en_cell():
    # KF 2022-11-21 § 117: "Ledamöter       (11 st)" är en rubrikcell. En kolumn som ingen rad under rubriken
    # använder hör till cellen före.
    text = """\
                att till samhällsnämnden för mandatperioden 2023-2026 välja följande
                ledamöter och ersättare:
                Ledamöter       (11 st)                         Ersättare (7 st)
                Hans Rosengren (S)                              Kurt Rydqvist (S)
                Linda Saltin (S)                                Ro Blomkvist (S)
                Christian Wasell (M)
                att som samhällsnämndens ordförande för samma mandatperiod välja"""
    [t] = tabeller.hitta(text)
    assert t.celler == (("Ledamöter (11 st)", "Ersättare (7 st)"), ("Hans Rosengren (S)", "Kurt Rydqvist (S)"),
                        ("Linda Saltin (S)", "Ro Blomkvist (S)"), ("Christian Wasell (M)", ""))


def test_ett_delat_nummer_ar_ingen_tabell():
    # SAM 2022-03-17 § 61 och KS 2024-09-03 § 130: diarienummer och datum som delas av mellanrum.
    for text in ("""\
                 att följande delegationsbeslut ska granskas:
                 SAM 2022-        1251
                 SAM 2022-        1089
""", """\
                 Beslutsunderlag
                 Protokollsutdrag samhällsnämnden 2024           -05-30 § 84 - Uppdragsuppföljning
                 Protokollsutdrag samhällsnämnden 2024           -06-20 § 101 – Budgetuppföljning
"""):
        assert tabeller.hitta(text) == []


def test_en_rubrikrad_som_inte_borjar_med_en_bokstav_eller_siffra_ar_ingen_tabell():
    # SAM 2022-10-13 § 173: en punktlista med en listpunkt ur ett symboltypsnitt.
    text = """\
                 att följande delegationsbeslut kommer att granskas på nästa sammanträde:
                               SAM2022-1550
                               SAM2022-1700
                 Bakgrund"""
    assert tabeller.hitta(text) == []


def test_en_radbruten_forsta_cell_ger_reserv():
    # KF 2023-03-27 § 35: stiftelsernas namn radbryts, och raden med de andra cellerna börjar med liten bokstav.
    text = """\
                välja följande ordinarie och ersättare:
                Förbund/stiftelser              Ordinarie revisor                Ersättare
                Räddningsförbundet              Anders Gäfvert                   -
                Höga Kusten Ådalen
                Samordningsförbundet            Lars Norberg                     -
                Mellersta Norrlands
                pensionsstiftelse               Peter Hasselborg                 Samuel Möller
                Härnösands allmänna
                stiftelse                       Sven-Arne Staflund               Lars Göran Spång
"""
    [t] = tabeller.hitta(text)
    assert not t.saker


def test_en_rad_mitt_i_med_bara_forsta_cellen_ger_reserv_nar_forsta_kolumnen_har_flera_ord():
    # KF 2023-03-27 § 35: "Höga Kusten Ådalen" fortsätter "Räddningsförbundet". Sverigedemokraternas rad i KS
    # 2026-12-01 § 186 godtas, eftersom varje cell i den första kolumnen är ett ord.
    text = """\
                välja följande ordinarie och ersättare:
                Förbund/stiftelser              Ordinarie revisor                Ersättare
                Räddningsförbundet              Anders Gäfvert                   -
                Höga Kusten Ådalen
                Samordningsförbundet            Lars Norberg                     -
                Stiftelsen Länsmuseet
                Västernorrland                  Anders Gäfvert                   Sven-Arne Staflund
"""
    [t] = tabeller.hitta(text)
    assert not t.saker


def test_en_rubrikrad_med_namn_ar_ingen_tabell():
    # KF 2023-03-27 § 43: tabellen har ingen rubrikrad, och namnen ska inte bli rubriker.
    text = """\
                att till Technichus i Mittsverige AB för mandatperioden 2023-2026 välja
                följande:
                Fred Nilsson (S)                                 Borislav Toninski (KD)
                Andreas Rönnqvist (S)                            Annie Groth (V)
                Eva Goes (MP)
                att som ordförande för samma mandatperiod välja Fred Nilsson (S),"""
    assert tabeller.hitta(text) == []


def test_en_tabell_som_fortsatter_efter_en_tom_rad_ger_reserv():
    # KF 2023-03-27 § 35: en tom rad mitt i tabellen. Raden efter den står i samma kolumner.
    text = """\
                kommunala bolag välja följande ordinarie och ersättare:
                Förbund/stiftelser              Ordinarie revisor                Ersättare
                Räddningsförbundet              Anders Gäfvert                   -
                Höga Kusten Ådalen

                Samordningsförbundet            Lars Norberg                     -
                Stiftelsen Länsmuseet
"""
    assert not any(t.saker for t in tabeller.hitta(text))


def test_en_liten_tabell_fore_en_utfylld_att_sats():
    # KF 2022-12-19 § 146: att-satsen efter tabellen är utfylld med flera mellanslag.
    text = """\
                ledamöter och ersättare:
                Ledamöter       (4 st)                           Ersättare (4 st)
                Åke Molander (S)                                 Bo-Anders Öberg (S)
                Ted Sundin (M)                                   Eva Olstedt Lundgren (L)
                att som överförmyndarnämndens            ordförande för samma mandatperiod välja
                Ingemar Wiklander (KD), Härnösand och"""
    [t] = tabeller.hitta(text)
    assert t.celler == (("Ledamöter (4 st)", "Ersättare (4 st)"), ("Åke Molander (S)", "Bo-Anders Öberg (S)"),
                        ("Ted Sundin (M)", "Eva Olstedt Lundgren (L)"))


def test_tva_tabeller_efter_varandra():
    # KF 2022-12-19 § 151: två valtabeller med en tom rad emellan är två säkra tabeller.
    text = """\
                välja följande
                Ombud till förbundsmöte (4 st)                  Ersättare för ombud (4 st)
                Nina Skyttberg (S)                              Ingemar Wiklander (KD)
                Krister McCarthy (S)                            Michael Möller Christensen (V)

                Styrelseledamot (2 st)                          Ersättare för styrelseledamot (2st)
                Andreas Sjölander (S)                           Knapp Britta Thyr (MP)
"""
    assert [t.saker for t in tabeller.hitta(text)] == [True, True]


def test_utfylld_att_sats_med_delat_nummer_ar_ingen_tabell():
    # SAM 2023-11-23 § 168: ett organisationsnummer som delas av mellanrum, och en rad som börjar med ett komma.
    text = """\
                 attåterkalla Clock i Härnösand AB:s    ,med organisationsnummer
                 559111-            2098,stadigvarande serveringstillstånd på grund av överträdelse mot
                 8 Kap §15 1 st. Alkohollagen, med stöd av 9 Kap §18 3 p. Alkohollagen
                 (2010:1622)        , samt
                 attärendet omedelbart justeras."""
    assert tabeller.hitta(text) == []
