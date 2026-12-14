"""Sammanslagning av sammanträden (#327): redaktionens beslut följer med, med historik.

De första testerna går genom omtolkningen med kommunens egna protokoll (som test_flera_dokument). Krockreglerna
prövas direkt mot modulen, med sammanträden som skapas i databasen.
"""

from __future__ import annotations

import itertools
from datetime import date, datetime, timezone
from importlib import resources

import httpx
import psycopg
import pytest
from conftest import Klient, skapa_app
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb
from test_flera_dokument import PP_155, PROTOKOLL_2026, Kalla, publicera, sammantrade, skilj_ut

from app import db, lagvarningar, sammanslagning, sammantradesplan
from app import tolka_om as tolka_om_kommando
from app.protokoll import lagra_dokument, tolka_om
from app.sources.base import Dokument
from app.sources.sammantradesplaner import Planrad, Sammantradesplan

JAN, FEB, MAR = (datetime(2026, m, 1, 12, tzinfo=timezone.utc) for m in (1, 2, 3))
_LOPNR = itertools.count(1)


@pytest.fixture
def kalla() -> Kalla:
    return Kalla()


@pytest.fixture
def api(database_url, google, kalla) -> TestClient:
    return Klient(skapa_app(database_url, google, kallor=[kalla], anonym_lasning=True))


# Hjälpfunktioner: beslut direkt i databasen, som redaktionens vyer sparar dem.

def ny(conn: psycopg.Connection, tabell: str, **v) -> int:
    v = {k: Jsonb(x) if isinstance(x, dict) else x for k, x in v.items()}
    return conn.execute(f"INSERT INTO {tabell} ({', '.join(v)}) VALUES ({', '.join('%s' for _ in v)}) RETURNING id",
                        list(v.values())).fetchone()["id"]


def alla(conn: psycopg.Connection, tabell: str) -> list[dict]:
    return conn.execute(f"SELECT * FROM {tabell} ORDER BY id").fetchall()


def rattelse(conn, sid, paragraf=155, nytt="Rättad rubrik", status="publicerad", tid=JAN, falt="rubrik") -> int:
    return ny(conn, "rattelse", sammantrade_id=sid, objekt="behandling", paragraf=paragraf, falt=falt,
              ursprungligt=Jsonb("Rubrik"), nytt=Jsonb(nytt), motivering="Sidan 1", felet_i="protokollet",
              status=status, redaktor="r", publicerad=tid if status == "publicerad" else None)


def koppling(conn, fran, till, status="bekraftad", tid=JAN, historik=True, grund="hanvisning") -> int:
    beslutad = status in ("bekraftad", "avvisad")
    kid = ny(conn, "koppling", fran_sammantrade_id=fran[0], fran_paragraf=fran[1], till_sammantrade_id=till[0],
             till_paragraf=till[1], grund=grund, underlag="Protokollsutdrag", status=status,
             redaktor="r" if beslutad else None, beslutad=tid if beslutad else None)
    if historik and status != "automatisk":
        ny(conn, "kopplingsbeslut", koppling_id=kid, status=status, redaktor="r", tid=tid)
    return kid


def plankoppling(conn, plan, sid, paragraf=155, status="bekraftad", tid=JAN, historik=True) -> int:
    beslutad = status in ("bekraftad", "avvisad")
    kid = ny(conn, "detaljplan_koppling", plan_id=plan, sammantrade_id=sid, paragraf=paragraf, grund="namn",
             underlag="Hamnparken", status=status, redaktor="r" if beslutad else None,
             beslutad=tid if beslutad else None)
    if historik:
        ny(conn, "detaljplan_kopplingsbeslut", koppling_id=kid, status=status, redaktor="r", tid=tid)
    return kid


def revisionskoppling(conn, gid, sid, paragraf=155, status="bekraftad", tid=JAN, historik=True) -> int:
    beslutad = status in ("bekraftad", "avvisad")
    kid = ny(conn, "revision_koppling", granskning_id=gid, sammantrade_id=sid, paragraf=paragraf, grund="rubrik",
             underlag="konsultinköp", status=status, redaktor="r" if beslutad else None,
             beslutad=tid if beslutad else None)
    if historik:
        ny(conn, "revision_kopplingsbeslut", koppling_id=kid, status=status, redaktor="r", tid=tid)
    return kid


def detaljplan(conn) -> int:
    n = next(_LOPNR)
    return ny(conn, "detaljplan", sokvag=f"plan-{n}", url=f"https://example.test/{n}", namn=f"Plan {n}",
              forst_sedd=JAN, senast_sedd=JAN)


def granskning(conn, sid, tid=JAN, status="gallande", fingeravtryck="x") -> int:
    return ny(conn, "protokollgranskning", sammantrade_id=sid, granskad_av="r", granskad=tid, status=status,
              fingeravtryck=fingeravtryck, andrad=tid if status == "andrad" else None)


def protokollavvikelse(conn, sid, nyckel="parti_saknas|155|Anna", status="anmald", tid=JAN, paragraf=155) -> int:
    dok = conn.execute("SELECT coalesce(dokument_id, (SELECT min(id) FROM dokument)) AS d FROM sammantrade "
                       "WHERE id = %s", (sid,)).fetchone()["d"]
    satt = {} if status == "ny" else dict(statusdatum=tid.date(), anteckning=f"Anteckning {tid:%m}",
                                          status_satt_av="r", status_satt=tid)
    aid = ny(conn, "protokollavvikelse", sammantrade_id=sid, typ="parti_saknas", nyckel=nyckel, paragraf=paragraf,
             text="Parti saknas", dokument_id=dok, hittad=tid, status=status, **satt)
    if status != "ny":
        ny(conn, "protokollavvikelse_status", protokollavvikelse_id=aid, status=status, statusdatum=tid.date(),
           anteckning=f"Anteckning {tid:%m}", satt_av="r", satt=tid)
    return aid


def artikel(conn, sid, paragraf=155, status="publicerad", url="https://example.test/artikel") -> int:
    return ny(conn, "artikellank", sammantrade_id=sid, paragraf=paragraf, url=url, titel="Artikel", kalla="Tidningen",
              datum=JAN.date(), status=status, redaktor="r", skapad=JAN, publicerad=JAN)


def jav(conn, sid, paragraf) -> None:
    """Uppgifter som ger en lagvarning: en jävig ledamot som röstar. De försvinner när protokollet tolkas om."""
    b = ny(conn, "behandling", sammantrade_id=sid, ordning=90, paragraf=paragraf, rubrik="Ett ärende")
    v = ny(conn, "votering", behandling_id=b, ordning=0)
    ny(conn, "rost", votering_id=v, ordning=0, namn="Anna Andersson", rost="ja")
    ny(conn, "narvaro", sammantrade_id=sid, ordning=90, namn="Anna Andersson", kategori="beslutande", jav=[paragraf])


def test_redaktionens_beslut_foljer_med_nar_omtolkningen_slar_ihop(api, kalla, database_url):
    """Felet i #327: allt detta raderades av ON DELETE CASCADE när sammanträdet slogs ihop med ett annat."""
    publicera(api, kalla, PROTOKOLL_2026, PP_155)
    gammal = skilj_ut(database_url, PP_155[0], "2026-11-26")
    with db.connect(database_url) as conn:
        till = conn.execute("SELECT id FROM sammantrade WHERE nyckel LIKE '2026-11-26%%'").fetchone()["id"]
        annat = ny(conn, "sammantrade", organ="KF", nyckel="2026-12-14", datum="2026-12-14")
        tidigare = ny(conn, "sammantrade", organ="KF", nyckel="2026-10-26", datum="2026-10-26")
        r = rattelse(conn, gammal)
        k1 = koppling(conn, (gammal, 155), (annat, 7))
        k2 = koppling(conn, (tidigare, 8), (gammal, 155), status="avvisad")
        plan = plankoppling(conn, detaljplan(conn), gammal)
        g = granskning(conn, gammal)
        a = protokollavvikelse(conn, gammal)
        jav(conn, gammal, 155)
        conn.execute("UPDATE sammantrade SET tolkning = 'tolkad' WHERE id = %s", (gammal,))
        lagvarningar.uppdatera(conn)
        [v] = alla(conn, "lagvarning")
        lagvarningar.satt_status(conn, v["id"], {"status": "anmald", "anteckning": "Anmäld"}, "r")
        lank = artikel(conn, gammal)

    with db.connect(database_url) as conn:
        assert tolka_om(conn, datetime.now(timezone.utc))["sammanslagna"] == 1
        lagvarningar.uppdatera(conn)

    with db.connect(database_url) as conn:
        kvar = {t: {x["id"]: x for x in alla(conn, t)} for t in (
            "rattelse", "koppling", "detaljplan_koppling", "protokollgranskning", "protokollavvikelse", "lagvarning",
            "artikellank")}
        saknas = [t for t, i in (("rattelse", r), ("koppling", k1), ("koppling", k2), ("detaljplan_koppling", plan),
                                 ("protokollgranskning", g), ("protokollavvikelse", a), ("lagvarning", v["id"]),
                                 ("artikellank", lank)) if i not in kvar[t]]
        assert saknas == []
        assert (kvar["rattelse"][r]["sammantrade_id"], kvar["rattelse"][r]["status"]) == (till, "publicerad")
        assert (kvar["koppling"][k1]["fran_sammantrade_id"], kvar["koppling"][k1]["status"]) == (till, "bekraftad")
        assert (kvar["koppling"][k2]["till_sammantrade_id"], kvar["koppling"][k2]["status"]) == (till, "avvisad")
        assert (kvar["detaljplan_koppling"][plan]["sammantrade_id"],
                kvar["detaljplan_koppling"][plan]["status"]) == (till, "bekraftad")
        assert (kvar["protokollgranskning"][g]["sammantrade_id"],
                kvar["protokollgranskning"][g]["status"]) == (till, "andrad")
        for tabell, i in (("protokollavvikelse", a), ("lagvarning", v["id"])):
            assert (kvar[tabell][i]["sammantrade_id"], kvar[tabell][i]["status"]) == (till, "anmald")
            assert kvar[tabell][i]["anteckning"]
        assert kvar["artikellank"][lank]["sammantrade_id"] == till
        # Historiken följer med.
        assert [(h["koppling_id"], h["status"]) for h in alla(conn, "kopplingsbeslut")] == [
            (k1, "bekraftad"), (k2, "avvisad")]
        assert [h["koppling_id"] for h in alla(conn, "detaljplan_kopplingsbeslut")] == [plan]
        assert [h["protokollavvikelse_id"] for h in alla(conn, "protokollavvikelse_status")] == [a]
        assert [h["lagvarning_id"] for h in alla(conn, "lagvarning_status")] == [v["id"]]
    # Rättelsen gäller det sammanslagna sammanträdets § 155.
    [b] = [b for b in sammantrade(api, "2026-11-26")["behandlingar"] if b["paragraf"] == 155]
    assert b["rubrik"] == "Rättad rubrik"


def test_besluten_foljer_med_vid_vanlig_inlasning(api, kalla, database_url):
    """Kommunen publicerar paragrafprotokollet på nytt, och det hängs då på protokollets sammanträde."""
    publicera(api, kalla, PROTOKOLL_2026, PP_155)
    gammal = skilj_ut(database_url, PP_155[0], "2026-11-26")
    with db.connect(database_url) as conn:
        r = rattelse(conn, gammal)
        pdf = conn.execute("SELECT * FROM dokument WHERE filnamn = %s", (PP_155[0],)).fetchone()
        nytt = Dokument(pdf["url"], pdf["filnamn"], pdf["typ"], "SAM", bytes(pdf["innehall"]) + b"\n")
        assert lagra_dokument(conn, pdf["datakalla_id"], nytt, pdf["korning_id"], TID) == ("andrad", None)
        [x] = sammanslagning.gjorda(conn, TID)
        assert (x["fran_id"], x["sammanfattning"]["flyttade"]["rattelser"], x["sammanfattning"]["varningar"]) == (
            gammal, [r], [])
        assert alla(conn, "rattelse")[0]["sammantrade_id"] == x["till_id"]


# Krockreglerna, direkt mot modulen

TID = datetime(2026, 12, 12, 3, tzinfo=timezone.utc)


def sammantrade_med_protokoll(conn, datum="2026-06-17", organ="SAM", paragrafer=(5, 6, 7)) -> int:
    n = next(_LOPNR)
    conn.execute("INSERT INTO datakalla (id, titel, url) VALUES ('t', 'T', 'https://example.test') ON CONFLICT DO NOTHING")
    k = ny(conn, "insamlingskorning", utlosare="manuell", status="lyckad")
    d = ny(conn, "dokument", datakalla_id="t", url=f"https://example.test/{n}.pdf", version=1, filnamn=f"{n}.pdf",
           typ="protokoll", organ=organ, sha256=str(n), storlek=0, innehall=b"", hamtad=JAN, korning_id=k)
    sid = ny(conn, "sammantrade", organ=organ, nyckel=f"{datum} {n:05}", datum=datum, dokument_id=d, tolkning="tolkad",
             tolkad=JAN)
    conn.execute("INSERT INTO sammantradesdokument (dokument_id, sammantrade_id, roll) VALUES (%s, %s, 'protokoll')",
                 (d, sid))
    for i, p in enumerate(paragrafer):
        ny(conn, "behandling", sammantrade_id=sid, ordning=i, paragraf=p, rubrik=f"Rubrik {p}")
    return sid


@pytest.fixture
def conn(database_url):
    with db.connect(database_url) as c:
        yield c


@pytest.fixture
def par(conn) -> tuple[int, int]:
    """(fran, till): två poster för samma sammanträde."""
    return sammantrade_med_protokoll(conn), sammantrade_med_protokoll(conn)


def sla_ihop(conn, fran, till) -> dict:
    return sammanslagning.sla_ihop(conn, fran, till, TID)["sammanfattning"]


# Det senaste beslutet på sammanträdet som försvinner (fran) eller på det kvarvarande (till).
I_BADA_ORDNINGARNA = pytest.mark.parametrize("senast", ["fran", "till"])


def tider(senast: str) -> tuple[datetime, datetime]:
    return (FEB, JAN) if senast == "fran" else (JAN, FEB)


@I_BADA_ORDNINGARNA
def test_den_senast_publicerade_rattelsen_galler(conn, par, senast):
    fran, till = par
    tf, tt = tider(senast)
    f, t = rattelse(conn, fran, 5, "Från", tid=tf), rattelse(conn, till, 5, "Till", tid=tt)
    annan = rattelse(conn, fran, 6, "En annan uppgift")
    s = sla_ihop(conn, fran, till)
    galler, ersatt = (f, t) if senast == "fran" else (t, f)
    r = {x["id"]: x for x in alla(conn, "rattelse")}
    assert {x["sammantrade_id"] for x in r.values()} == {till}
    assert (r[galler]["status"], r[ersatt]["status"], r[annan]["status"]) == ("publicerad", "ersatt", "publicerad")
    assert s["ersatta"] == [{"sort": "rattelser", "id": ersatt, "av": galler}]
    assert s["flyttade"]["rattelser"] == [f, annan]
    # Den ersatta syns i historiken.
    from app.rattelser import Publicerade
    b = Publicerade(conn, [till]).behandling(till, {"paragraf": 5, "rubrik": "Rubrik 5", "beslut": None})
    assert b["rubrik"] == ("Från" if senast == "fran" else "Till")
    assert [x["nytt"] for x in b["rattelser"]["rubrik"]["tidigare"]] == ["Till" if senast == "fran" else "Från"]


def test_vantande_rattelser_behalls_bada(conn, par):
    fran, till = par
    ids = [rattelse(conn, fran, 5, "A", status="utkast"), rattelse(conn, till, 5, "B", status="granskad")]
    s = sla_ihop(conn, fran, till)
    assert [(r["id"], r["status"], r["sammantrade_id"]) for r in alla(conn, "rattelse")] == [
        (ids[0], "utkast", till), (ids[1], "granskad", till)]
    assert s["ersatta"] == []


@I_BADA_ORDNINGARNA
def test_granskningen_av_det_kvarvarande_galler(conn, par, senast):
    from app import protokollgranskning

    fran, till = par
    tf, tt = tider(senast)
    f = granskning(conn, fran, tf)
    t = granskning(conn, till, tt, fingeravtryck=protokollgranskning.fingeravtryck(conn, till, skal=False))
    s = sla_ihop(conn, fran, till)
    protokollgranskning.efter_tolkning(conn, till, TID)
    g = {x["id"]: x for x in alla(conn, "protokollgranskning")}
    assert (g[f]["sammantrade_id"], g[f]["status"], g[f]["andrad"]) == (till, "andrad", TID)
    assert (g[t]["sammantrade_id"], g[t]["status"]) == (till, "gallande")
    assert s["flyttade"]["granskningar"] == [f]
    # Historiken säger inte att tolkningen har ändrats efter den gällande granskningen.
    las = protokollgranskning.las(conn, till)
    assert (las["gallande"]["id"], las["andrad_efter_granskning"], len(las["logg"])) == (t, False, 2)


def kopplingsfall(conn, sort, fran, till):
    """Samma koppling på båda sammanträdena: (skapa(sid, status, tid, historik), tabell, historiktabell)."""
    if sort == "plankopplingar":
        plan = detaljplan(conn)
        return (lambda sid, status, tid=JAN, **k: plankoppling(conn, plan, sid, 5, status, tid, **k),
                "detaljplan_koppling", "detaljplan_kopplingsbeslut")
    if sort == "revisionskopplingar":
        gid = ny(conn, "revisionsgranskning", titel="Granskning", ar=2026, kalla="rapport", skapad=JAN)
        return (lambda sid, status, tid=JAN, **k: revisionskoppling(conn, gid, sid, 5, status, tid, **k),
                "revision_koppling", "revision_kopplingsbeslut")
    annat = sammantrade_med_protokoll(conn, "2026-06-29", "KF")
    return (lambda sid, status, tid=JAN, **k: koppling(conn, (sid, 5), (annat, 5), status, tid, **k),
            "koppling", "kopplingsbeslut")


KOPPLINGAR = pytest.mark.parametrize("sort", ["kopplingar", "plankopplingar", "revisionskopplingar"])


@KOPPLINGAR
@I_BADA_ORDNINGARNA
def test_det_senaste_kopplingsbeslutet_galler(conn, par, sort, senast):
    skapa, tabell, historik = kopplingsfall(conn, sort, *par)
    fran, till = par
    tf, tt = tider(senast)
    f, t = skapa(fran, "avvisad", tf), skapa(till, "bekraftad", tt)
    s = sla_ihop(conn, fran, till)
    [k] = alla(conn, tabell)
    assert k["status"] == ("avvisad" if senast == "fran" else "bekraftad")
    assert k["beslutad"] == FEB
    assert k.get("sammantrade_id", k.get("fran_sammantrade_id")) == till
    # Båda besluten finns kvar i historiken.
    h = conn.execute(f"SELECT * FROM {historik} ORDER BY tid").fetchall()
    assert [(x["koppling_id"], x["status"]) for x in h] == [
        (k["id"], x) for x in (("bekraftad", "avvisad") if senast == "fran" else ("avvisad", "bekraftad"))]
    assert s["ersatta"] == [{"sort": sort, "id": t if senast == "fran" else f, "av": k["id"]}]
    assert s["flyttade"][sort] == [k["id"]]


@KOPPLINGAR
@pytest.mark.parametrize("beslut_pa", ["fran", "till"])
def test_en_redaktors_kopplingsbeslut_gar_fore_ett_utan_beslut(conn, par, sort, beslut_pa):
    skapa, tabell, historik = kopplingsfall(conn, sort, *par)
    fran, till = par
    for utan in (["automatisk", "forslag"] if sort == "kopplingar" else ["forslag"]):
        conn.execute(f"DELETE FROM {tabell}")
        med, annat = (fran, till) if beslut_pa == "fran" else (till, fran)
        b = skapa(med, "avvisad")
        skapa(annat, utan, historik=False)
        with conn.transaction(force_rollback=True):
            s = sla_ihop(conn, fran, till)
            [k] = alla(conn, tabell)
            assert (k["id"], k["status"]) == (b, "avvisad")
            assert len(alla(conn, historik)) == 1
            assert s["ersatta"] == []  # inget beslut ersattes


@KOPPLINGAR
def test_ett_aterlagt_forslag_ar_det_senaste_beslutet(conn, par, sort):
    """Att lägga tillbaka en koppling som förslag är också ett beslut (#77)."""
    skapa, tabell, historik = kopplingsfall(conn, sort, *par)
    fran, till = par
    skapa(till, "bekraftad", JAN)
    skapa(fran, "forslag", FEB)
    sla_ihop(conn, fran, till)
    [k] = alla(conn, tabell)
    assert (k["status"], k["redaktor"]) == ("forslag", None)
    assert len(alla(conn, historik)) == 2


def test_en_koppling_for_hand_foljer_med_och_raknas_inte_om(conn, par):
    """Kopplingar som en redaktör gjort för hand (#347) flyttas med grunden och historiken, fast ingen regel ger dem."""
    from app import arenden

    fran, till = par
    annat = sammantrade_med_protokoll(conn, "2026-06-29", "KF")
    k = koppling(conn, (fran, 5), (annat, 6), grund="manuell")
    s = sla_ihop(conn, fran, till)
    arenden.koppla(conn)
    [r] = [r for r in alla(conn, "koppling") if r["id"] == k]
    assert (r["grund"], r["status"], r["fran_sammantrade_id"], r["till_sammantrade_id"]) == (
        "manuell", "bekraftad", till, annat)
    assert [h["koppling_id"] for h in alla(conn, "kopplingsbeslut")] == [k]
    assert s["flyttade"]["kopplingar"] == [k]


def test_en_koppling_till_samma_paragraf_tas_bort(conn, par):
    fran, till = par
    samma = koppling(conn, (fran, 5), (till, 5))
    annan = koppling(conn, (fran, 5), (till, 6))
    s = sla_ihop(conn, fran, till)
    [k] = alla(conn, "koppling")
    assert (k["id"], k["fran_sammantrade_id"], k["fran_paragraf"], k["till_sammantrade_id"], k["till_paragraf"]) == (
        annan, till, 5, till, 6)
    assert s["borttagna"] == [{"sort": "kopplingar", "id": samma}]


def test_kopplingen_behaller_ordningen_fran_tidigare_till_senare(conn):
    """Vid samma datum och nivå avgör id:t riktningen. Den omräknade kopplingen ska vara samma rad som beslutet."""
    from app import arenden

    till = sammantrade_med_protokoll(conn)
    annat = sammantrade_med_protokoll(conn, organ="SOC")
    fran = sammantrade_med_protokoll(conn)
    for sid in (annat, till):
        conn.execute("UPDATE behandling SET diarienummer = '{KS/2026-1}' WHERE sammantrade_id = %s AND paragraf = 5", (sid,))
    k = koppling(conn, (annat, 5), (fran, 5), status="avvisad")
    sla_ihop(conn, fran, till)
    arenden.koppla(conn)
    [r] = alla(conn, "koppling")
    assert (r["id"], r["status"], r["fran_sammantrade_id"], r["till_sammantrade_id"]) == (k, "avvisad", till, annat)


def varning(conn, sid, status="anmald", tid=JAN, paragraf=5) -> int:
    satt = {} if status == "ny" else dict(statusdatum=tid.date(), anteckning=f"Anteckning {tid:%m}",
                                          status_satt_av="r", status_satt=tid)
    vid = ny(conn, "lagvarning", kontroll="jav", nyckel=f"{paragraf}|Anna", lagrum="6:30", organ="SAM",
             sammantrade_id=sid, paragraf=paragraf, text="Text", hittad=tid, status=status, **satt)
    if status != "ny":
        ny(conn, "lagvarning_status", lagvarning_id=vid, status=status, statusdatum=tid.date(),
           anteckning=f"Anteckning {tid:%m}", satt_av="r", satt=tid)
    return vid


MED_STATUS = pytest.mark.parametrize("tabell", ["protokollavvikelse", "lagvarning"])


def med_status(conn, tabell, sid, status, tid=JAN):
    if tabell == "lagvarning":
        return varning(conn, sid, {"inte_fel": "inte_avvikelse"}.get(status, status), tid)
    return protokollavvikelse(conn, sid, "x", status, tid, paragraf=5)


@MED_STATUS
@I_BADA_ORDNINGARNA
def test_den_senast_satta_statusen_galler(conn, par, tabell, senast):
    fran, till = par
    tf, tt = tider(senast)
    med_status(conn, tabell, fran, "anmald", tf)
    t = med_status(conn, tabell, till, "inte_fel", tt)
    s = sla_ihop(conn, fran, till)
    [r] = alla(conn, tabell)
    assert (r["sammantrade_id"], r["status_satt"], r["anteckning"]) == (till, FEB, "Anteckning 02")
    assert (r["status"] == "anmald") is (senast == "fran")
    assert [h[f"{tabell}_id"] for h in alla(conn, f"{tabell}_status")] == [t, t]
    assert len(s["ersatta"]) == 1


@MED_STATUS
@pytest.mark.parametrize("satt_pa", ["fran", "till"])
def test_en_satt_status_gar_fore_ny(conn, par, tabell, satt_pa):
    for sid, namn in zip(par, ("fran", "till")):
        # Den nya är hittad senare än den satta.
        med_status(conn, tabell, sid, "anmald" if namn == satt_pa else "ny", JAN if namn == satt_pa else FEB)
    sla_ihop(conn, *par)
    [r] = alla(conn, tabell)
    assert (r["sammantrade_id"], r["status"], r["anteckning"]) == (par[1], "anmald", "Anteckning 01")
    assert len(alla(conn, f"{tabell}_status")) == 1


def test_en_protokollavvikelse_utan_status_raknas_om(conn, par):
    protokollavvikelse(conn, par[0], status="ny")
    s = sla_ihop(conn, *par)
    assert alla(conn, "protokollavvikelse") == []
    assert s["flyttade"]["protokollavvikelser"] == []


def test_lagvarningen_behaller_status_nar_sammantradet_far_en_ny_tid(conn):
    sid = sammantrade_med_protokoll(conn, organ="KF", paragrafer=())
    jav(conn, sid, 5)
    lagvarningar.uppdatera(conn)
    [v] = alla(conn, "lagvarning")
    lagvarningar.satt_status(conn, v["id"], {"status": "inte_avvikelse", "anteckning": "Felläst"}, "r")
    conn.execute("UPDATE sammantrade SET nyckel = '2026-06-17 18:00', starttid = '18:00' WHERE id = %s", (sid,))
    assert lagvarningar.uppdatera(conn) == {"hittade": 1, "nya": 0, "borttagna": 0, "inaktuella": 0}
    [efter] = alla(conn, "lagvarning")
    assert (efter["id"], efter["status"], efter["anteckning"], efter["hittas"]) == (
        v["id"], "inte_avvikelse", "Felläst", True)


def test_ett_beslut_vars_paragraf_saknas_flyttas_oforandrat_med_en_varning(conn, database_url, google):
    fran, till = sammantrade_med_protokoll(conn, paragrafer=(99,)), sammantrade_med_protokoll(conn)
    r, lank = rattelse(conn, fran, 99), artikel(conn, fran, 99)
    rattelse(conn, fran, 99, "Gammal", status="ersatt")  # gäller inte och ger ingen varning
    s = sla_ihop(conn, fran, till)
    assert s["varningar"] == [
        f"Rättelse {r} gäller § 99, som inte finns i det sammanslagna sammanträdet",
        f"Tidningsartikel {lank} gäller § 99, som inte finns i det sammanslagna sammanträdet"]
    flyttad = alla(conn, "rattelse")[0]
    assert (flyttad["sammantrade_id"], flyttad["paragraf"], flyttad["status"]) == (till, 99, "publicerad")
    assert f"    Varning: {s['varningar'][0]}." in sammanslagning.skriv(sammanslagning.gjorda(conn, TID))
    conn.commit()

    # Besluten har ingen verkan så länge paragrafen saknas.
    api = Klient(skapa_app(database_url, google, kallor=[], anonym_lasning=True))
    las = api.get(f"/api/sammantraden/{till}").json()
    assert (las["felaktigheter"], las["artikellankar"], las["tidningsartiklar"]) == (0, [], 0)
    assert [b["rubrik"] for b in las["behandlingar"]] == ["Rubrik 5", "Rubrik 6", "Rubrik 7"]
    lista = api.get("/api/avvikelser", params={"fran": 2026, "till": 2026})
    assert lista.status_code == 200 and lista.json()["sammantraden"] == []

    # Finns paragrafen efter den nya tolkningen gäller de, och varningen försvinner.
    ny(conn, "behandling", sammantrade_id=till, ordning=9, paragraf=99, rubrik="Rubrik 99")
    sammanslagning.varna(conn, TID)
    conn.commit()
    assert sammanslagning.gjorda(conn, TID)[0]["sammanfattning"]["varningar"] == []
    las = api.get(f"/api/sammantraden/{till}").json()
    assert (las["felaktigheter"], len(las["artikellankar"]), las["tidningsartiklar"]) == (1, 1, 1)


def test_gamla_adresser_foljer_med_genom_flera_sammanslagningar(conn, par):
    a, b = par
    c = sammantrade_med_protokoll(conn)
    r = rattelse(conn, a, 5)
    sla_ihop(conn, a, b)
    sla_ihop(conn, b, c)
    assert [sammanslagning.omdirigering(conn, x) for x in (a, b, c)] == [c, c, None]
    assert [(x["id"], x["sammantrade_id"]) for x in alla(conn, "rattelse")] == [(r, c)]


def test_ett_sammantrade_slas_inte_ihop_med_sig_sjalvt_eller_ett_som_saknas(conn, par):
    for fran, till in ((par[0], par[0]), (par[0], 999999)):
        with pytest.raises(ValueError):
            sla_ihop(conn, fran, till)


# Planerade sammanträden

def plan(*dagar: int) -> Sammantradesplan:
    return Sammantradesplan("SAM", "https://example.test/sam", [2026],
                            [Planrad("SAM", 2026, 6, date(2026, 6, d), "08:15", "planerat") for d in dagar])


def test_bada_har_en_plan_och_det_ena_blir_kvar_som_planerat(conn):
    # Protokollet lästes först med fel datum (den 10:e) och kopplades till den dagens plan.
    fran = sammantrade_med_protokoll(conn, "2026-06-10")
    till = sammantrade_med_protokoll(conn, "2026-06-17")
    sammantradesplan.lagra(conn, plan(10, 17, 24), None, JAN)
    sammantradesplan.lagra(conn, plan(10, 17, 24), None, FEB)
    conn.execute("INSERT INTO planversion SELECT sammantrade_id, 2, datum, starttid, status, 'Ny', kalltext, %s "
                 "FROM planversion WHERE sammantrade_id = %s", (FEB, fran))
    conn.execute("UPDATE sammantrade SET plan_version = 2, plan_anmarkning = 'Ny' WHERE id = %s", (fran,))
    dok = conn.execute("SELECT dokument_id FROM sammantrade WHERE id = %s", (fran,)).fetchone()["dokument_id"]
    versioner = conn.execute("SELECT * FROM planversion ORDER BY sammantrade_id, version").fetchall()
    r, lank = rattelse(conn, fran, 5), artikel(conn, fran, 5)

    s = sla_ihop(conn, fran, till)
    assert s["plan"] == "kvar"
    assert conn.execute("SELECT * FROM planversion ORDER BY sammantrade_id, version").fetchall() == versioner
    assert sammanslagning.omdirigering(conn, fran) is None
    assert conn.execute("SELECT sammantrade_id FROM sammantradesdokument WHERE dokument_id = %s",
                        (dok,)).fetchone()["sammantrade_id"] == till
    assert {x["sammantrade_id"] for t in ("rattelse", "artikellank") for x in alla(conn, t)} == {till}
    assert (alla(conn, "rattelse")[0]["id"], alla(conn, "artikellank")[0]["id"]) == (r, lank)

    # Det som är kvar är som ett planerat sammanträde som aldrig har haft något protokoll (den 24:e).
    rader = {x["id"]: x for x in alla(conn, "sammantrade")}
    [orort] = [x for x in rader.values() if x["plan_nyckel"] == "2026-06-24"]
    plankolumner = {k for k in orort if k.startswith("plan_")} | {"id", "nyckel", "datum"}
    assert {k: v for k, v in rader[fran].items() if k not in plankolumner} == {
        k: v for k, v in orort.items() if k not in plankolumner}
    assert (rader[fran]["nyckel"], rader[fran]["datum"], rader[fran]["plan_datum"]) == (
        "plan:2026-06-10", date(2026, 6, 10), date(2026, 6, 10))
    for tabell in ("behandling", "narvaro", "sittning", "sammantradesdokument", "sokenhet"):
        assert conn.execute(f"SELECT 1 FROM {tabell} WHERE sammantrade_id = %s", (fran,)).fetchone() is None

    # Nästa planinläsning ändrar inget, och sammanträdena slås inte ihop igen.
    conn.execute("UPDATE planversion SET anmarkning = NULL")
    conn.execute("UPDATE sammantrade SET plan_anmarkning = NULL")
    assert sammantradesplan.lagra(conn, plan(10, 17, 24), None, MAR) == {"nya": 0, "andrade": 0, "oforandrade": 3}
    assert sammantradesplan.sla_ihop_dubbletter(conn) == []


def test_omtolkningen_med_tva_planer_ar_stabil(api, kalla, database_url):
    """Paragrafprotokollet lästes med fel datum och fick den dagens plan. Omtolkningen flyttar det till rätt
    sammanträde, som har en egen plan. Nästa omtolkning och planinläsning ändrar inget."""
    publicera(api, kalla, PROTOKOLL_2026, PP_155)
    fel = skilj_ut(database_url, PP_155[0], "2026-11-12")
    planen = Sammantradesplan("SAM", "https://example.test/sam", [2026], [
        Planrad("SAM", 2026, 11, date(2026, 11, d), "08:15", "planerat") for d in (12, 26)])
    with db.connect(database_url) as conn:
        assert sammantradesplan.lagra(conn, planen, None, JAN)["nya"] == 2
        r = rattelse(conn, fel, 155)

    def lage(conn) -> list:
        return [conn.execute(f).fetchall() for f in (
            "SELECT id, nyckel, datum, dokument_id, tolkning, plan_nyckel, plan_version FROM sammantrade ORDER BY id",
            "SELECT * FROM planversion ORDER BY sammantrade_id, version", "SELECT * FROM rattelse",
            "SELECT * FROM sammantradesdokument ORDER BY dokument_id", "SELECT * FROM sammantradesomdirigering",
            "SELECT sammantrade_id, paragraf, rubrik FROM behandling ORDER BY sammantrade_id, ordning",
            "SELECT * FROM sammanslagning")]

    with db.connect(database_url) as conn:
        assert tolka_om(conn, datetime.now(timezone.utc))["sammanslagna"] == 1
        sammantradesplan.lagra(conn, planen, None, FEB)
        fore = lage(conn)
        [x] = alla(conn, "sammanslagning")
        assert (x["fran_id"], x["sammanfattning"]["plan"], x["sammanfattning"]["varningar"]) == (fel, "kvar", [])
        assert [(p["sammantrade_id"], p["version"]) for p in fore[1]] == sorted([(fel, 1), (x["till_id"], 1)])
        assert alla(conn, "rattelse")[0] | {"id": r, "sammantrade_id": x["till_id"]} == alla(conn, "rattelse")[0]
    with db.connect(database_url) as conn:
        assert tolka_om(conn, datetime.now(timezone.utc))["sammanslagna"] == 0
        assert sammantradesplan.lagra(conn, planen, None, MAR) == {"nya": 0, "andrade": 0, "oforandrade": 2}
        assert lage(conn) == fore


def test_planerade_sammantraden_slas_ihop_genom_samma_modul(conn, database_url, google):
    protokollet = sammantrade_med_protokoll(conn, "2026-06-17")
    planerat = ny(conn, "sammantrade", organ="SAM", nyckel="plan:2026-06-17", datum="2026-06-17")
    sammantradesplan.lagra(conn, plan(17), None, JAN)
    sammantradesplan.flytta_plan(conn, protokollet, planerat)  # som före #107
    lank = artikel(conn, planerat, None)
    r = rattelse(conn, planerat, 5)

    [p] = sammantradesplan.sla_ihop_dubbletter(conn, TID)
    conn.commit()
    assert (p["planerat_id"], p["protokoll_id"]) == (planerat, protokollet)
    s = p["sammanslagning"]["sammanfattning"]
    assert (s["plan"], s["flyttade"]["rattelser"], s["flyttade"]["artikellankar"]) == ("flyttad", [r], [lank])
    assert conn.execute("SELECT sammantrade_id FROM planversion").fetchone()["sammantrade_id"] == protokollet

    api = Klient(skapa_app(database_url, google, kallor=[], anonym_lasning=True))
    svar = api.get(f"/api/sammantraden/{planerat}", follow_redirects=False)
    assert (svar.status_code, svar.headers["location"]) == (308, f"/api/sammantraden/{protokollet}")


# Skydden

def test_varje_frammande_nyckel_till_sammantrade_har_en_regel(conn):
    def nycklar() -> set[tuple[str, str]]:
        return {(r["tabell"], r["kolumn"]) for r in conn.execute(
            """
            SELECT c.conrelid::regclass::text AS tabell, a.attname AS kolumn
            FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
            WHERE c.contype = 'f' AND c.confrelid = 'sammantrade'::regclass
            """)}

    # Saknas en regel: avgör i app/sammanslagning.py om raderna flyttas, räknas om eller behöver en krockregel.
    assert nycklar() == set(sammanslagning.REGLER)
    conn.execute("CREATE TABLE ny_tabell (id bigint, mote_id bigint REFERENCES sammantrade(id))")
    assert nycklar() - set(sammanslagning.REGLER) == {("ny_tabell", "mote_id")}


@pytest.mark.parametrize("skapa", [
    lambda c, s, annat: rattelse(c, s, 5),
    lambda c, s, annat: koppling(c, (s, 5), (annat, 5)),
    lambda c, s, annat: koppling(c, (annat, 5), (s, 5)),
    lambda c, s, annat: plankoppling(c, detaljplan(c), s, 5),
    lambda c, s, annat: granskning(c, s),
    lambda c, s, annat: protokollavvikelse(c, s, paragraf=5),
    lambda c, s, annat: varning(c, s),
    lambda c, s, annat: artikel(c, s, 5),
    lambda c, s, annat: sammantradesplan.lagra(c, plan(17), None, JAN),
], ids=["rattelse", "koppling_fran", "koppling_till", "plankoppling", "granskning", "protokollavvikelse", "lagvarning",
        "artikellank", "planversion"])
def test_databasen_nekar_radering_av_ett_sammantrade_med_beslut(conn, skapa):
    sid, annat = sammantrade_med_protokoll(conn), sammantrade_med_protokoll(conn, "2026-06-29", "KF")
    with conn.transaction(force_rollback=True):
        # Utan beslut går det att ta bort.
        conn.execute("DELETE FROM sammantrade WHERE id = %s", (sid,))
    skapa(conn, sid, annat)
    # RESTRICT har en egen felklass i Postgres 18 (RestrictViolation).
    with pytest.raises((psycopg.errors.ForeignKeyViolation, psycopg.errors.RestrictViolation)), conn.transaction():
        conn.execute("DELETE FROM sammantrade WHERE id = %s", (sid,))


# Beskedet

def test_prov_visar_sammanfattningen_och_sparar_inget(api, kalla, database_url, monkeypatch, capsys):
    publicera(api, kalla, PROTOKOLL_2026, PP_155)
    gammal = skilj_ut(database_url, PP_155[0], "2026-11-26")
    with db.connect(database_url) as conn:
        till = conn.execute("SELECT id FROM sammantrade WHERE nyckel LIKE '2026-11-26%%'").fetchone()["id"]
        rattelse(conn, gammal, 155)
        saknas = rattelse(conn, gammal, 99)
        tabeller = ("sammantrade", "rattelse", "behandling", "sammantradesdokument", "sammanslagning",
                    "sammantradesomdirigering")

        def lage():
            return {t: conn.execute(f"SELECT * FROM {t} x ORDER BY x::text").fetchall() for t in tabeller}
        conn.commit()
        fore = lage()
        conn.commit()
        rader = [f"  Samhällsnämnden 2026-11-26: {gammal} → {till}. Flyttade beslut: 2 rättelser.",
                 f"    Varning: Rättelse {saknas} gäller § 99, som inte finns i det sammanslagna sammanträdet."]

        monkeypatch.setenv("DATABASE_URL", database_url)
        tolka_om_kommando.main(["--prov"])
        ut = capsys.readouterr().out
        assert "1 sammanträden skulle slås ihop med ett annat (#229)." in ut
        assert "\n".join(rader) in ut
        assert lage() == fore
        conn.commit()

        # Den riktiga omtolkningen skriver ut samma sak, och nästa slår inte ihop något.
        tolka_om_kommando.main([])
        assert "\n".join(rader) in capsys.readouterr().out
        [x] = alla(conn, "sammanslagning")
        assert (x["fran_id"], x["till_id"], len(x["sammanfattning"]["varningar"])) == (gammal, till, 1)
        conn.commit()
        tolka_om_kommando.main([])
        ut = capsys.readouterr().out
        assert "0 sammanträden slogs ihop med ett annat" in ut and "→" not in ut.split("Nya namn")[0]
        assert alla(conn, "sammanslagning") == [x]


# Migreringen

def test_migreringen_behaller_lagvarningarnas_status_och_historik(postgres_url):
    """En databas med uppgifter från före #327 får de nya nycklarna."""
    import uuid

    namn = f"fore_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(postgres_url, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{namn}"')
    url = f"{postgres_url.rpartition('/')[0]}/{namn}"
    try:
        with db.connect(url) as conn:
            conn.execute("CREATE TABLE schema_migrering (namn text PRIMARY KEY, kord timestamptz NOT NULL DEFAULT now())")
            for f in sorted(resources.files("app.migrations").iterdir(), key=lambda f: f.name):
                if f.name.endswith(".sql") and f.name < "0071":
                    conn.execute(f.read_text(encoding="utf-8"))
                    conn.execute("INSERT INTO schema_migrering (namn) VALUES (%s)", (f.name,))
            sid = sammantrade_med_protokoll(conn, "2026-06-17", "KF", paragrafer=())
            nyckel = conn.execute("SELECT nyckel FROM sammantrade WHERE id = %s", (sid,)).fetchone()["nyckel"]
            jav(conn, sid, 5)
            r = rattelse(conn, sid, 5)

            def gammal(nyckel, sid=sid, kontroll="jav", tid=JAN, status="anmald", hittas=True):
                vid = varning(conn, sid, status, tid)
                conn.execute("UPDATE lagvarning SET nyckel = %s, kontroll = %s, hittas = %s WHERE id = %s",
                             (nyckel, kontroll, hittas, vid))
                return vid

            # Samma varning två gånger: en med status från före en ny tid, och den som hittas nu.
            fore_ny_tid = gammal("KF|2026-06-17|5|Anna Andersson", hittas=False)
            nu = gammal(f"KF|{nyckel}|5|Anna Andersson", status="ny", tid=FEB)
            hela = gammal(f"KF|{nyckel}", kontroll="beslutforhet", status="inte_avvikelse")
            motion = gammal(f"KF|{nyckel}|5|Motion - En titel", kontroll="motion")
            forlorad = gammal("KF|2026-05-25|7|Bo", sid=None, hittas=False)
            conn.commit()

        db.migrate(url)

        with db.connect(url) as conn:
            v = {x["id"]: x for x in alla(conn, "lagvarning")}
            assert fore_ny_tid not in v
            assert {i: (x["nyckel"], x["status"]) for i, x in v.items()} == {
                nu: ("5|Anna Andersson", "anmald"), hela: ("", "inte_avvikelse"), motion: ("5|Motion - En titel", "anmald"),
                forlorad: ("KF|2026-05-25|7|Bo", "anmald")}
            assert (v[nu]["anteckning"], v[nu]["status_satt"], v[nu]["hittas"]) == ("Anteckning 01", JAN, True)
            assert [h["lagvarning_id"] for h in alla(conn, "lagvarning_status")] == [nu, hela, motion, forlorad]
            assert alla(conn, "rattelse")[0]["id"] == r
            # Nästa körning känner igen varningen.
            assert lagvarningar.uppdatera(conn, idag=date(2026, 6, 18))["nya"] == 0
            [x] = [x for x in alla(conn, "lagvarning") if x["id"] == nu]
            assert (x["status"], x["hittas"]) == ("anmald", True)
    finally:
        with psycopg.connect(postgres_url, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{namn}" WITH (FORCE)')
