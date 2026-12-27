"""Notiserna kl. 08.00 till enheten (#377): nya kallelser, bevakade ärenden och rättelser, och valen på Mitt konto."""

from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import db, enhetsnotiser, inloggningslogg, notissorter, sammanslagning, sammantradesplan, schemalaggare
from app.enhetsnotiser import Svar
from app.klocka import TZ
from app.sources.sammantradesplaner import Planrad, Sammantradesplan
from conftest import skapa_app
from test_enhetsnotiser import (
    EVA, FCM, HEMLIGHET, Tjanst, enhet, eva, kor, miljo, prenumeration, sammantrade)  # noqa: F401
from test_inloggning import logga_in_med_google
from test_lasarval import koppla, med_diarienummer
from test_nytt import kor as sql
from test_nytt import protokoll

IDAG = date(2026, 12, 8)
FORE = IDAG - timedelta(days=1)


def kl(timme: int, minut: int = 0, dag: date = IDAG) -> datetime:
    return datetime(dag.year, dag.month, dag.day, timme, minut, tzinfo=TZ)


NATT = kl(3, 10)  # insamlingen


@pytest.fixture(autouse=True)
def grundat(database_url):
    grunda(database_url)


def grunda(database_url) -> None:
    with db.connect(database_url) as conn:
        notissorter.grunda(conn, kl(12, dag=IDAG - timedelta(days=5)))
        conn.commit()


def valj(database_url, *sorter: str, kod: str = "eva", nar: datetime = kl(12, dag=IDAG - timedelta(days=4))) -> None:
    with db.connect(database_url) as conn:
        notissorter.spara_val(conn, kod, list(sorter))
        conn.execute("UPDATE enhetsnotisval SET andrad = %s WHERE kod = %s", (nar, kod))
        conn.commit()


def ny_kallelse(database_url, organ: str = "SKOL", datum: date = date(2026, 12, 15), sedd: datetime = NATT,
                typ: str = "kallelse", url: str = "a", dnr: str | None = None) -> int:
    kid = sql(database_url,
              """INSERT INTO kallelse (organ, datum, typ, titel, url, forst_sedd, senast_sedd)
                 VALUES (%s, %s, %s, 'Kallelse', %s, %s, %s) RETURNING id""",
              (organ, datum, typ, f"https://harnosand.se/{organ}-{datum}-{typ}-{url}.pdf", sedd, sedd))["id"]
    if dnr:
        sql(database_url, """INSERT INTO kallelsepunkt (kallelse_id, ordning, rubrik, diarienummer)
                             VALUES (%s, 1, 'Hemlig rubrik', %s)""", (kid, [dnr]))
    return kid


def nytt_protokoll(database_url, organ: str, datum: str, paragraf: int, hamtad: datetime = NATT,
                   dnr: str = "2026-386") -> int:
    sid = protokoll(database_url, organ, datum, 0, paragraf)
    sql(database_url, "UPDATE dokument SET hamtad = %s WHERE id = (SELECT dokument_id FROM sammantrade WHERE id = %s)",
        (hamtad, sid))
    med_diarienummer(database_url, sid, dnr)
    koppla(database_url)
    return sid


def bevaka(database_url, dnr: str = "2026-386", serie: str = "KS", kod: str = "eva") -> None:
    sql(database_url, "INSERT INTO bevakning VALUES (%s, %s, %s)", (kod, serie, dnr))


def kor_dagar(database_url, tjanst, dagar: int = 4, fran: date = IDAG) -> None:
    for i in range(dagar):
        for timme in (8, 9):
            kor(database_url, tjanst, kl(timme, dag=fran + timedelta(days=i)))


# Nya kallelser


def test_nya_kallelser_i_foljda_organ_i_en_notis(database_url):
    skol = sammantrade(database_url, "SKOL", date(2026, 12, 15))
    ny_kallelse(database_url, "SKOL")
    ny_kallelse(database_url, "SOC", date(2026, 12, 16))
    ny_kallelse(database_url, "KF", date(2026, 12, 21), typ="kungorelse")
    enhet(database_url, "eva", "eva", ("SKOL", "SOC"))
    enhet(database_url, "bo", "bo", ("SKOL",))
    enhet(database_url, "utan-val", "utan-val", ("SKOL",))
    enhet(database_url, "avstangd", "avstangd", ("SKOL",))
    for kod in ("eva", "bo"):
        valj(database_url, "kallelser", kod=kod)
    valj(database_url, "paminnelse", "bevakade", kod="avstangd")
    tjanst = Tjanst()
    assert kor(database_url, tjanst, kl(7, 59)) is None
    assert kor(database_url, tjanst, kl(8)) == {"skickad": 2}
    innehall = {n: (i, g) for n, i, g in tjanst.skickat}
    assert innehall["eva"] == ({"titel": "Nya kallelser", "text": "Skolnämnden 15 december, Socialnämnden 16 december",
                                "till": "/politik/kalender?vy=lista", "tagg": "kallelser-2026-12-08"}, 4 * 3600)
    assert innehall["bo"][0] == {"titel": "Ny kallelse", "text": "Skolnämnden 15 december",
                                 "till": f"/kalender?sammantrade={skol}", "tagg": "kallelser-2026-12-08"}


def test_samma_kallelse_ger_aldrig_tva_notiser(database_url):
    enhet(database_url)
    valj(database_url, "kallelser")
    gammal = ny_kallelse(database_url)
    tjanst = Tjanst()
    kor(database_url, tjanst, kl(8))
    # Kallelsen byter adress, och senare kommer en kungörelse och handlingar till samma sammanträde.
    i_morgon = NATT + timedelta(days=1)
    ny = ny_kallelse(database_url, url="ny-adress", sedd=i_morgon)
    sql(database_url, "UPDATE kallelse SET ersatt_av = %s WHERE id = %s", (ny, gammal))
    ny_kallelse(database_url, typ="kungorelse", sedd=i_morgon)
    ny_kallelse(database_url, typ="handlingar", sedd=i_morgon)
    kor_dagar(database_url, tjanst)
    assert len(tjanst.skickat) == 1


def test_handlingar_och_installda_eller_hallna_sammantraden_ger_ingen_notis_om_kallelse(database_url):
    enhet(database_url)
    valj(database_url, "kallelser")
    ny_kallelse(database_url, typ="handlingar")
    sammantrade(database_url, "SKOL", date(2026, 12, 17), status="installt")
    ny_kallelse(database_url, datum=date(2026, 12, 17))
    ny_kallelse(database_url, datum=FORE)
    tjanst = Tjanst()
    kor_dagar(database_url, tjanst)
    assert tjanst.skickat == []


def test_den_som_slar_pa_en_sort_far_bara_det_som_ar_nytt_darefter(database_url):
    enhet(database_url)
    enhet(database_url, "bo", "ny-enhet", skapad=NATT + timedelta(hours=2))
    ny_kallelse(database_url)
    valj(database_url, "kallelser", nar=NATT + timedelta(hours=1))
    valj(database_url, "kallelser", kod="bo")
    tjanst = Tjanst()
    kor(database_url, tjanst, kl(8))
    assert tjanst.skickat == []
    ny_kallelse(database_url, datum=date(2026, 12, 22), sedd=NATT + timedelta(days=1))
    kor(database_url, tjanst, kl(8, dag=IDAG + timedelta(days=1)))
    assert tjanst.namn == ["a", "ny-enhet"]
    assert {i["text"] for _, i, _ in tjanst.skickat} == {"Skolnämnden 22 december"}


def test_det_som_fanns_nar_funktionen_infordes_skickas_inte(database_url):
    sql(database_url, "DELETE FROM notishandelse")
    enhet(database_url)
    valj(database_url, "kallelser")
    ny_kallelse(database_url)
    tjanst = Tjanst()
    kor_dagar(database_url, tjanst)
    assert tjanst.skickat == []


def test_var_tjansten_nere_hela_formiddagen_kommer_notisen_nasta_dag(database_url):
    enhet(database_url)
    valj(database_url, "kallelser")
    ny_kallelse(database_url)
    ny_kallelse(database_url, "SKOL", date(2026, 12, 16), sedd=kl(3, dag=IDAG - timedelta(days=4)))  # för gammal
    tjanst = Tjanst()
    assert kor(database_url, tjanst, kl(12)) is None
    kor(database_url, tjanst, kl(8, dag=IDAG + timedelta(days=1)))
    assert [i["text"] for _, i, _ in tjanst.skickat] == ["Skolnämnden 15 december"]


def test_en_omstart_eller_ett_nytt_forsok_ger_inga_dubbletter(database_url):
    enhet(database_url)
    enhet(database_url, "bo", "b")
    for kod in ("eva", "bo"):
        valj(database_url, "kallelser", kod=kod)
    ny_kallelse(database_url)
    tjanst = Tjanst(a=[Svar("senare", "503"), Svar("skickad")])
    kor(database_url, tjanst, kl(8))
    sql(database_url, "DELETE FROM utskickstillfalle WHERE sort = 'kallelser'")
    for minut in (1, 2, 30):
        kor(database_url, tjanst, kl(8, minut))
    assert tjanst.namn == ["a", "a", "b"]
    assert tjanst.skickat[0][1] == tjanst.skickat[-1][1]


# Bevakade ärenden


def test_nytt_i_ett_bevakat_arende_utan_rubrik_och_diarienummer(database_url):
    enhet(database_url, organ=())  # bevakningen gäller oavsett vilka organ läsaren följer
    enhet(database_url, "bo", "bo", organ=())
    for kod in ("eva", "bo"):
        valj(database_url, "bevakade", kod=kod)
    bevaka(database_url)
    bevaka(database_url, "2026-999", kod="bo")
    sid = nytt_protokoll(database_url, "KS", "2026-12-01", 12)
    [rad] = sql(database_url, "SELECT arende_id FROM arende_behandling WHERE sammantrade_id = %s", (sid,))
    tjanst = Tjanst()
    assert kor(database_url, tjanst, kl(8)) == {"skickad": 1}
    [(namn, innehall, _)] = tjanst.skickat
    assert namn == "a"
    assert innehall == {"titel": "Nytt i ett ärende du bevakar", "text": "Öppna notisen för att läsa mer.",
                        "till": f"/politik/arenden/{rad['arende_id']}", "tagg": "bevakade-2026-12-08"}
    assert "2026-386" not in str(innehall) and "cykel" not in str(innehall)


def test_flera_bevakade_arenden_raknas_och_en_punkt_i_en_kallelse_raknas(database_url):
    enhet(database_url)
    valj(database_url, "bevakade")
    bevaka(database_url)
    bevaka(database_url, "2026-400")
    nytt_protokoll(database_url, "KS", "2026-10-06", 5, hamtad=kl(3, dag=IDAG - timedelta(days=30)))
    grund = sql(database_url, "SELECT 1 FROM arende_behandling")
    assert grund
    ny_kallelse(database_url, "KF", date(2026, 12, 21), typ="kungorelse", dnr="2026-386")
    nytt_protokoll(database_url, "KS", "2026-12-01", 12, dnr="2026-400")
    # Samma nummer i samhällsnämndens serie är ett annat ärende.
    ny_kallelse(database_url, "SAM", date(2026, 12, 17), dnr="2026-386")
    tjanst = Tjanst()
    kor(database_url, tjanst, kl(8))
    [(_, innehall, _)] = tjanst.skickat
    assert (innehall["titel"], innehall["till"]) == ("Nytt i 2 ärenden du bevakar", "/nytt")


def test_samma_behandling_ger_aldrig_tva_notiser(database_url):
    enhet(database_url)
    valj(database_url, "bevakade")
    bevaka(database_url)
    sid = nytt_protokoll(database_url, "KS", "2026-12-01", 12)
    tjanst = Tjanst()
    kor(database_url, tjanst, kl(8))
    assert len(tjanst.skickat) == 1
    i_morgon = NATT + timedelta(days=1)

    # En omtolkning skriver behandlingarna på nytt, och en ny version av dokumentet hämtas.
    sql(database_url, """INSERT INTO dokument (datakalla_id, url, version, filnamn, typ, organ, sha256, storlek, innehall,
                                               hamtad, korning_id)
                         SELECT datakalla_id, url, 2, filnamn, typ, organ, 'y', 1, innehall, %s, korning_id
                         FROM dokument""", (i_morgon,))
    sql(database_url, "DELETE FROM behandling WHERE sammantrade_id = %s", (sid,))
    sql(database_url, """INSERT INTO behandling (sammantrade_id, ordning, paragraf, rubrik, diarienummer, beslut)
                         VALUES (%s, 1, 12, 'Ny rubrik', '{2026-386}', 'Bifall')""", (sid,))
    # Protokollet läggs också ut på en ny adress, först som ett eget sammanträde med fel dag, och de slås ihop.
    andra = nytt_protokoll(database_url, "KS", "2026-12-02", 12, hamtad=i_morgon)
    kor(database_url, tjanst, kl(8, dag=IDAG + timedelta(days=1)))
    with db.connect(database_url) as conn:
        sammanslagning.sla_ihop(conn, sid, andra, i_morgon)
        conn.commit()
    koppla(database_url)
    kor_dagar(database_url, tjanst)
    assert len(tjanst.skickat) == 1


def test_en_stor_inlasning_av_aldre_protokoll_ger_inga_notiser(database_url):
    enhet(database_url)
    valj(database_url, "bevakade", "kallelser")
    bevaka(database_url)
    for i, datum in enumerate(("2024-03-05", "2025-10-07", "2026-02-03", "2026-10-06")):
        nytt_protokoll(database_url, "KS", datum, i + 1)
        ny_kallelse(database_url, "SKOL", date.fromisoformat(datum), dnr="2026-386")
    tjanst = Tjanst()
    kor_dagar(database_url, tjanst)
    assert tjanst.skickat == []


# Rättelsen


def pamind(database_url, tjanst, *enheter, **andra) -> int:
    """En påminnelse kl. 17 dagen före skolnämndens sammanträde kl. 13."""
    sid = sammantrade(database_url, "SKOL", IDAG)
    for namn in enheter or ("a",):
        enhet(database_url, namn, namn)
    kor(database_url, tjanst, kl(17, dag=FORE))
    return sid


def test_utan_andring_kommer_ingen_rattelse(database_url):
    tjanst = Tjanst()
    pamind(database_url, tjanst)
    kor(database_url, tjanst, kl(8))
    assert len(tjanst.skickat) == 1


@pytest.mark.parametrize("sql_andring, text", [
    ("plan_status = 'installt'", "Skolnämnden: sammanträdet i dag är inställt."),
    ("plan_status = 'borttaget'", "Skolnämnden: sammanträdet i dag är borttaget ur kommunens plan."),
    ("datum = '2026-12-10', plan_datum = '2026-12-10'", "Skolnämnden: sammanträdet är flyttat till 10 december kl. 13.00."),
    ("plan_starttid = '14:30'", "Skolnämnden: sammanträdet i dag börjar kl. 14.30."),
])
def test_rattelsen_kommer_klockan_8_en_gang_till_den_som_fick_paminnelsen(database_url, sql_andring, text):
    tjanst = Tjanst(misslyckad=Svar("misslyckad", "403"))
    sid = pamind(database_url, tjanst, "a", "misslyckad")
    enhet(database_url, "sen", "sen", skapad=kl(18, dag=FORE))  # följer organet men fick ingen påminnelse
    sql(database_url, f"UPDATE sammantrade SET {sql_andring} WHERE id = %s", (sid,))
    tjanst.skickat.clear()
    kor(database_url, tjanst, kl(18, dag=FORE))
    assert tjanst.skickat == []
    for minut in (0, 1, 59):
        kor(database_url, tjanst, kl(8, minut))
    [(namn, innehall, giltig)] = tjanst.skickat
    assert namn == "a" and giltig == 4 * 3600
    assert innehall == {"titel": "Ändrat sammanträde", "text": text, "till": f"/kalender?sammantrade={sid}",
                        "tagg": "rattelse-2026-12-08"}


def test_ett_flyttat_sammantrade_pa_kommunens_sida_ger_en_rattelse_med_det_nya(database_url):
    # På sidan är det gamla datumet borta och ett nytt finns. Planen lagras som i insamlingen.
    def plan(datum: date, hamtad: datetime) -> None:
        with db.connect(database_url) as conn:
            rad = Planrad("SKOL", 2026, 12, datum, "13:00", "planerat")
            sammantradesplan.lagra(conn, Sammantradesplan("SKOL", None, [2026], [rad]), None, hamtad)
            conn.commit()

    plan(IDAG, kl(3, dag=IDAG - timedelta(days=30)))
    enhet(database_url)
    tjanst = Tjanst()
    kor(database_url, tjanst, kl(17, dag=FORE))
    plan(date(2026, 12, 10), NATT)
    kor(database_url, tjanst, kl(8))
    assert tjanst.skickat[1][1]["text"] == ("Skolnämnden: sammanträdet i dag är borttaget ur kommunens plan. "
                                            "Ett nytt är planerat 10 december kl. 13.00.")


def test_rattelsen_foljer_med_nar_sammantradet_har_slagits_ihop(database_url):
    tjanst = Tjanst()
    sid = pamind(database_url, tjanst)
    ny = sql(database_url, """INSERT INTO sammantrade (organ, nyckel, datum, plan_starttid)
                              VALUES ('SKOL', 'ny', %s, '13:00') RETURNING id""", (IDAG,))["id"]
    with db.connect(database_url) as conn:
        sammanslagning.sla_ihop(conn, sid, ny, NATT)
        conn.commit()
    kor(database_url, tjanst, kl(8))
    assert len(tjanst.skickat) == 1  # samma sammanträde och tid
    sql(database_url, "DELETE FROM utskickstillfalle")
    sql(database_url, "UPDATE sammantrade SET plan_status = 'installt' WHERE id = %s", (ny,))
    kor(database_url, tjanst, kl(8, 1))
    assert tjanst.skickat[1][1]["text"] == "Skolnämnden: sammanträdet i dag är inställt."


def test_utan_paminnelsen_kommer_varken_den_eller_rattelsen(database_url):
    valj(database_url, "kallelser", kod="av")
    tjanst = Tjanst()
    sid = pamind(database_url, tjanst, "av", "a")
    assert tjanst.namn == ["a"]
    valj(database_url, kod="a")  # stänger av påminnelsen på kvällen
    sql(database_url, "UPDATE sammantrade SET plan_status = 'installt' WHERE id = %s", (sid,))
    kor(database_url, tjanst, kl(8))
    assert tjanst.namn == ["a"]


def test_hogst_en_notis_per_sort_och_utskick(database_url):
    tjanst = Tjanst()
    sid = pamind(database_url, tjanst)
    valj(database_url, "paminnelse", "kallelser", "bevakade", kod="a")
    bevaka(database_url, kod="a")
    sql(database_url, "UPDATE sammantrade SET plan_status = 'installt' WHERE id = %s", (sid,))
    ny_kallelse(database_url)
    ny_kallelse(database_url, datum=date(2026, 12, 22))
    nytt_protokoll(database_url, "KS", "2026-12-01", 12)
    tjanst.skickat.clear()
    for minut in range(3):
        kor(database_url, tjanst, kl(8, minut))
    assert [i["tagg"].split("-")[0] for _, i, _ in tjanst.skickat] == ["rattelse", "kallelser", "bevakade"]


@pytest.mark.parametrize("dag", [date(2026, 3, 29), date(2026, 10, 25), date(2027, 1, 1)])
def test_klockan_8_ar_svensk_tid_ocksa_nar_klockan_stalls_om(database_url, dag):
    enhet(database_url)
    valj(database_url, "kallelser", nar=kl(12, dag=date(2026, 1, 1)))
    ny_kallelse(database_url, datum=dag + timedelta(days=7), sedd=kl(1, dag=dag))
    tjanst = Tjanst()
    assert kor(database_url, tjanst, kl(7, 59, dag)) is None
    kor(database_url, tjanst, kl(8, 0, dag))
    assert len(tjanst.skickat) == 1 and tjanst.skickat[0][2] == 4 * 3600


# Valen


def test_valen_sparas_med_pseudonym_kod_och_paminnelsen_ar_pa_fran_borjan(eva, database_url):  # noqa: F811
    assert eva.post("/api/konto/enheter/status", json={}).json()["val"] == ["paminnelse"]
    svar = eva.put("/api/konto/enheter/val", json={"paslagna": ["bevakade", "paminnelse"]})
    assert svar.json() == {"val": ["paminnelse", "bevakade"]}
    fore = sql(database_url, "SELECT * FROM enhetsnotisval")
    assert {r["kod"] for r in fore} == {inloggningslogg.kod(HEMLIGHET, EVA)}
    # Ett val som inte ändras behåller sin tid.
    eva.put("/api/konto/enheter/val", json={"paslagna": ["bevakade"]})
    [bevakade] = sql(database_url, "SELECT * FROM enhetsnotisval WHERE sort = 'bevakade'")
    assert bevakade in fore
    assert eva.post("/api/konto/enheter/status", json={}).json()["val"] == ["bevakade"]
    for fel in (["nyheter"], "bevakade", None, [1]):
        assert eva.put("/api/konto/enheter/val", json={"paslagna": fel}).status_code == 422


def test_valen_kraver_inloggning(database_url, google):
    api = TestClient(skapa_app(database_url, google, anonym_lasning=True))
    assert api.put("/api/konto/enheter/val", json={"paslagna": []}).status_code == 401


def test_valen_raderas_med_kontot_och_gallras(eva, database_url):  # noqa: F811
    eva.put("/api/konto/enheter/val", json={"paslagna": []})
    valj(database_url, "kallelser", kod="0123456789ab")
    with db.connect(database_url) as conn:
        schemalaggare.gallra(conn, HEMLIGHET)
    assert {r["kod"] for r in sql(database_url, "SELECT kod FROM enhetsnotisval")} == {inloggningslogg.kod(HEMLIGHET, EVA)}
    assert eva.delete("/api/konto").status_code == 200
    assert sql(database_url, "SELECT kod FROM enhetsnotisval") == []


def test_den_som_bara_bevakar_ett_arende_kan_sla_pa(eva, database_url):  # noqa: F811
    eva.put("/api/konto/organ", json={"organ": []})
    assert eva.post("/api/konto/enheter", json=prenumeration()).status_code == 409
    bevaka(database_url, kod=inloggningslogg.kod(HEMLIGHET, EVA))
    assert eva.post("/api/konto/enheter", json=prenumeration()).status_code == 200
