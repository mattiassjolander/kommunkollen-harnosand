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
