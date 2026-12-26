"""Uppgifter som utelämnas ur kommunens dokument (#355, #360). Alla namn och nummer här är påhittade."""

from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, timezone

import psycopg
import pytest
from test_behandlingar import sammantrade
from test_ofn_val import api, inspelad  # noqa: F401  (fixturen api)

from app import (db, protokoll, protokolltolkning, revision, revisionsanalys, sokindex, styrande_dokument,
                 utelamnanden)
from app.arenden import rubriknyckel
from app.protokolltolkning import EjLasbar, _narvaro_med_roller, Tolkning, las_protokolltexter, tolka
from app.publicering import Ogiltig
from app.sources.base import Dokument
from app.sources.nyheter import text as nyhetstext
from app.utelamnanden import (AKTNUMMER, NAMN, NUMMER, OSAKER_RAD, kallelsetext, protokolltext, utan_aktnummer,
                              utan_personnummer)

HUVUD = "Överförmyndarnämnden Härnösand-Kramfors\nSAMMANTRÄDESPROTOKOLL\nSida\n1(2)\nSammanträdesdatum\n2031-01-17\n"


def forsta_sidan(ovriga: str) -> str:
    return f"{HUVUD}Beslutande Ledamöter\nAnna Exempel (S), ordförande\nÖvriga närvarande {ovriga}\nJusterare Bo Prov (M)\n"


@pytest.mark.parametrize("text, vantat", [
    ("Uttag (Akt 99001) ..... 8", f"Uttag ({AKTNUMMER}) ..... 8"),
    ("Byte (Akt: 99001)", f"Byte ({AKTNUMMER})"),
    ("Uttag akt.99001", f"Uttag {AKTNUMMER}"),
    ("Uttag, aktnr 7", f"Uttag, {AKTNUMMER}"),
    ("Uttag aktnummer: 99001-2", f"Uttag {AKTNUMMER}"),
    ("Uttag akt nr 99001 och 99002", f"Uttag {AKTNUMMER}"),
    ("konto Akt: \n99001. ... 11", f"konto {AKTNUMMER}\n. ... 11"),
    # Inga aktnummer.
    ("granskades 17 akter som valts ut", None),
    ("Akt\nDiarienummer", None),
    ("Akt\n2031-01-17", None),
    ("kontakt 12", None),
    ("Dnr 2031-000012", None),
])
def test_aktnummer(text, vantat):
    assert utan_aktnummer(text) == (vantat or text)


def test_aktnummer_utelamnas_bara_i_namndernas_dokument():
    assert kallelsetext("Uttag akt 99001", "OFN") == f"Uttag {AKTNUMMER}"
    assert kallelsetext("Detaljplan akt 99001", "SAM") == "Detaljplan akt 99001"
    andra = ["Samhällsnämnden\nDetaljplan akt 99001"]
    assert protokolltext(andra, andra) == (andra, andra)


def test_aktnummer_som_layouttexten_har_delat():
    lop, layout = protokolltext([HUVUD, "Uttag (Akt 99001)"], [HUVUD, "Uttag   (A kt 99 001)"])
    assert lop[1] == f"Uttag ({AKTNUMMER})" and layout[1] == f"Uttag   ({AKTNUMMER})"


def test_rubriker_utan_aktnummer_kopplar_inte_ihop_arenden():
    assert rubriknyckel(f"Ansökan om uttag {AKTNUMMER}") == ""
    assert rubriknyckel("Ansökan om uttag") == "ansökan om uttag"


@pytest.mark.parametrize("ovriga, kvar", [
    ("Cia Chef, enhetschef, Pim Påhitt, praktikant, Siv Sekreterare, kommunsekreterare", "praktikant, Siv Sekreterare,"),
    ("Cia Chef, enhetschef, Pim\nPåhitt, praktikant", "praktikant"),
    ("Cia Chef, utredare och Pim Påhitt, jurist Yrkeshögskolan Provstad", "jurist Yrkeshögskolan Provstad"),
    ("Cia Chef, enhetschef, Pim Påhitt, sommarjobbare", "sommarjobbare"),
    ("Cia Chef, enhetschef, Pim Påhitt (studerande)", "studerande"),
    ("Cia Chef, enhetschef, praktikanten Pim Påhitt", "praktikanten"),
])
def test_namnet_utelamnas_och_rollen_star_kvar(ovriga, kvar):
    sida, nasta = forsta_sidan(ovriga), "Pim Påhitt berättar om sitt arbete."
    lop, layout = protokolltext([sida, nasta], [sida, nasta])
    for text in (*lop, *layout):
        assert "Påhitt" not in text and "Pim" not in text
    assert "Cia Chef" in lop[0] and kvar in lop[0] and OSAKER_RAD not in lop[0]
    assert "Anna Exempel (S), ordförande" in lop[0]
    assert lop[1] == f"{NAMN} berättar om sitt arbete."


@pytest.mark.parametrize("ovriga", ["Cia Chef, enhetschef,\npim påhitt praktikant", "praktikant:\npim påhitt"])
def test_en_roll_utan_urskiljbart_namn_utelamnar_raden(ovriga):
    sida = forsta_sidan(ovriga)
    lop, _ = protokolltext([sida], [sida])
    assert "Anna Exempel (S), ordförande" in lop[0] and "Justerare Bo Prov (M)" in lop[0]
    assert "påhitt" not in lop[0] and OSAKER_RAD in lop[0]


def test_narvarolistan_med_kolumner_visar_bara_rollen():
    sida = (f"{HUVUD}\nBeslutande          Anna Exempel          Ordförande\n"
            "                    Pim Påhitt            Praktikant\n"
            "                    Cia Chef              Föredragande\n"
            "Justerare           Bo Prov\n")
    _, layout = protokolltext([sida], [sida])
    t = Tolkning()
    assert _narvaro_med_roller(t, layout[0])
    assert [(n.namn, n.roll, n.kategori) for n in t.narvaro] == [
        ("Anna Exempel", "Ordförande", "beslutande"), ("Praktikant", None, "ovrig"), ("Cia Chef", "Föredragande", "ovrig")]
    assert t.avvikelser == []


# Paragrafer utan text


@pytest.fixture
def paragraf_57(monkeypatch):
    """Ett inspelat protokoll utan känsliga uppgifter får en paragraf som utelämnas."""
    monkeypatch.setattr(utelamnanden, "PARAGRAFER", {("OFN", date(2025, 9, 26)): {57: "Val av justerare"}})
    protokolltolkning._tolka.cache_clear()
    yield
    protokolltolkning._tolka.cache_clear()


def pdf() -> bytes:
    return inspelad("Protokoll_verf_rmyndarn_mnden_H_rn_sand_Kramfors_2025_09_26")


def test_paragrafen_star_kvar_utan_text(paragraf_57):
    t = tolka(pdf())
    per = {b.paragraf: b for b in t.behandlingar}
    assert (per[57].rubrik, per[57].beslut, per[57].paragraftext, per[57].yrkanden) == ("Val av justerare", None, None, [])
    assert per[56].beslut and per[58].beslut and t.avvikelser == []


def test_utan_kand_plats_anvands_inte_protokollets_text(monkeypatch, paragraf_57):
    las = protokolltolkning.las_sidtexter
    monkeypatch.setattr(protokolltolkning, "las_sidtexter", lambda p, layout=True: (
        lambda lop, lay, ocr: ([lop[0], "§ 57 ........ 5\n§ 58 ........ 6"], [], ocr))(*las(p, layout)))
    with pytest.raises(EjLasbar):
        las_protokolltexter(pdf())


# En nämnd som inte känns igen


@pytest.fixture
def okant_huvud(monkeypatch):
    """Sidorna som `las_sidtexter` ger: ett protokoll vars första sida inte går att känna igen som nämndens."""
    sidor = [forsta_sidan("Pim Påhitt, praktikant").replace("Överförmyndarnämnden Härnösand-Kramfors", "Ofvermyndamamnden"),
             "§ 1\nUttag (Akt 99001)\n"]
    monkeypatch.setattr(protokolltolkning, "las_sidtexter",
                        lambda p, layout=True: (list(sidor), list(sidor) if layout else [], False))
    protokolltolkning._tolka.cache_clear()
    yield
    protokolltolkning._tolka.cache_clear()


@pytest.mark.parametrize("organ", ["OFN", "VAL"])
def test_tolkningen_anvander_inte_texten_nar_namnden_inte_kanns_igen(okant_huvud, organ):
    tolka(b"x")  # utan organ, för att cachen inte får blanda ihop dem
    t = tolka(b"x", organ)
    assert not t.tolkad and t.behandlingar == [] and t.narvaro == []
    [avvikelse] = t.avvikelser
    assert "känns inte igen" in avvikelse and "Påhitt" not in avvikelse


def test_andra_organ_paverkas_inte_av_organet(okant_huvud):
    assert las_protokolltexter(b"x", organ="SAM") == protokolltolkning.las_sidtexter(b"x")


def test_sokindexet_anvander_inte_texten_nar_namnden_inte_kanns_igen(api, database_url, okant_huvud):  # noqa: F811
    with psycopg.connect(database_url, row_factory=psycopg.rows.dict_row) as conn:
        [s, *_] = api.get("/api/sammantraden", params={"organ": "OFN"}).json()
        dokument_id = s["protokoll"]["dokument_id"]
        conn.execute("DELETE FROM dokumenttext WHERE dokument_id = %s", (dokument_id,))
        sokindex.bygg(conn)
        rad = conn.execute("SELECT sidor, fel FROM dokumenttext WHERE dokument_id = %s", (dokument_id,)).fetchone()
        assert rad["sidor"] == [] and "känns inte igen" in rad["fel"]
        assert conn.execute("SELECT count(*) AS n FROM sokenhet WHERE typ = 'protokollsida' AND sammantrade_id = %s",
                            (s["id"],)).fetchone()["n"] == 0


# Citat i revisionsanalysen


def test_revisionsanalysen_laser_protokollet_utan_uppgifterna(api, database_url, monkeypatch):  # noqa: F811
    sidor = [forsta_sidan("Pim Påhitt, praktikant"), "§ 1\nUttag (Akt 99001)\n"]
    monkeypatch.setattr(protokolltolkning, "las_sidtexter", lambda p, layout=True: (list(sidor), [], False))
    with db.connect(database_url) as conn:
        conn.execute("DELETE FROM dokumenttext")  # sidtexten är inte indexerad
        kalla = {"organ": "OFN", "datum": "2025-09-26"}
        text = "\n".join(revisionsanalys._protokollet(conn, kalla, "källan")["sidor"])
        assert AKTNUMMER in text and "99001" not in text and "Påhitt" not in text
        sidor[0] = "Ofvermyndamamnden"
        with pytest.raises(Ogiltig, match="känns inte igen"):
            revisionsanalys._protokollet(conn, kalla, "källan")


def test_revisionsanalysen_laser_handlingarna_utan_aktnummer(database_url):
    db.migrate(database_url)
    url, nu = "https://harnosand.se/h.pdf", datetime.now(timezone.utc)
    with db.connect(database_url) as conn:
        gid = conn.execute(
            "INSERT INTO revisionsgranskning (titel, ar, kalla, typ, organ, skapad) VALUES "
            "('Prov', 2031, 'rapport', 'fordjupad', '{OFN}', %s) RETURNING id", (nu,)).fetchone()["id"]
        sid = sammantrade(conn, "OFN", date(2031, 1, 17))
        conn.execute("INSERT INTO revision_koppling (granskning_id, sammantrade_id, paragraf, grund, underlag, status) "
                     "VALUES (%s, %s, 1, 'rubrik', 'prov', 'bekraftad')", (gid, sid))
        conn.execute("INSERT INTO kallelse (organ, datum, typ, titel, url, forst_sedd, senast_sedd) VALUES "
                     "('OFN', '2031-01-17', 'handlingar', 'Handlingar', %s, %s, %s)", (url, nu, nu))

        def kalla(text: str) -> dict:
            v = {"typ": "handlingar", "url": url, "sida": 1, "text": text}
            return revisionsanalys._kalla(conn, v, "svaret", "OFN", gid, {}, lambda u, s: ["Uttag för akt 99001 är klart."])

        assert kalla(f"Uttag för {AKTNUMMER} är klart.")["citat"] == f"Uttag för {AKTNUMMER} är klart."
        with pytest.raises(Ogiltig, match="ordagrant"):
            kalla("Uttag för akt 99001 är klart.")


def test_paragrafen_i_api_sokning_och_kopia(paragraf_57, api, database_url):  # noqa: F811
    [s] = [x for x in api.get("/api/sammantraden", params={"organ": "OFN"}).json() if x["datum"] == "2025-09-26"]
    ett = api.get(f"/api/sammantraden/{s['id']}").json()
    per = {b["paragraf"]: b for b in ett["behandlingar"]}
    assert per[57]["text_utelamnad"] is True and per[57]["beslut"] is None and "text_utelamnad" not in per[58]
    b = api.get(f"/api/sammantraden/{s['id']}/behandlingar/57").json()
    assert b["text_utelamnad"] is True and b["sammantrade"]["protokoll"]["kopia"] is None
    assert ett["protokoll"]["kopia"] is None and {d["kopia"] for d in ett["dokument"]} == {None}

    # Kopians egen adress leder till kommunens fil. Andra protokoll lämnas ut som förut.
    adress = f"/api/dokument/{ett['protokoll']['dokument_id']}"
    svar = api.get(adress, follow_redirects=False)
    assert (svar.status_code, svar.headers["location"]) == (302, ett["protokoll"]["url"]) and not svar.content
    annat = next(x for x in api.get("/api/sammantraden", params={"organ": "OFN"}).json() if x["id"] != s["id"])
    assert api.get(annat["protokoll"]["kopia"]).content.startswith(b"%PDF")

    def text_57(conn) -> tuple:
        sidor = conn.execute("SELECT sidor FROM dokumenttext WHERE dokument_id = %s",
                             (ett["protokoll"]["dokument_id"],)).fetchone()["sidor"]
        [sida] = [x for x in sidor if "\n§ 57" in x and "....." not in x]
        enhet = conn.execute("SELECT text_a, text_b, text_c FROM sokenhet WHERE typ = 'behandling' "
                             "AND sammantrade_id = %s AND lank LIKE %s", (s["id"], "%/57")).fetchone()
        return sida.split("§ 57")[1], enhet["text_b"]

    with psycopg.connect(database_url, row_factory=psycopg.rows.dict_row) as conn:
        sokindex.bygg(conn)
        fore = text_57(conn)
        assert "justera" not in fore[0].replace("Val av justerare", "") and fore[1] == ""
        # En omtolkning, ett ombyggt sökindex och en ny version av filen ger samma resultat.
        nu = datetime.now(timezone.utc)
        protokoll.tolka_om(conn, nu)
        sokindex.bygg(conn, bygg_om=True)
        assert text_57(conn) == fore
        korning = conn.execute("SELECT max(id) AS id FROM insamlingskorning").fetchone()["id"]
        d = Dokument(url=ett["protokoll"]["url"], filnamn="nytt namn.pdf", typ="protokoll", organ="OFN",
                     innehall=pdf() + b"\n")
        assert protokoll.lagra_dokument(conn, ett["protokoll"]["datakalla"]["id"], d, korning, nu)[0] == "andrad"
        conn.commit()
    ny = api.get(f"/api/sammantraden/{s['id']}").json()
    assert {b["paragraf"]: b["beslut"] for b in ny["behandlingar"]}[57] is None and ny["protokoll"]["kopia"] is None
    for id_ in (ny["protokoll"]["dokument_id"], ett["protokoll"]["dokument_id"]):
        assert api.get(f"/api/dokument/{id_}", follow_redirects=False).status_code == 302


def test_samma_protokoll_pa_en_annan_adress_ger_inget_nytt_sammantrade(api, database_url):  # noqa: F811
    fore = api.get("/api/sammantraden", params={"organ": "OFN"}).json()
    with psycopg.connect(database_url, row_factory=psycopg.rows.dict_row) as conn:
        korning = conn.execute("SELECT max(id) AS id FROM insamlingskorning").fetchone()["id"]
        d = Dokument(url="https://harnosand.se/aldre-kopia.pdf", filnamn="kopia.pdf", typ="protokoll", organ="OFN",
                     innehall=pdf() + b"\n")
        protokoll.lagra_dokument(conn, fore[0]["protokoll"]["datakalla"]["id"], d, korning, datetime.now(timezone.utc))
        conn.commit()
    efter = api.get("/api/sammantraden", params={"organ": "OFN"}).json()
    assert [x["id"] for x in efter] == [x["id"] for x in fore]


# Personnummer (#360). Numren är påhittade: datumen är valda för testet och kontrollsiffran är uträknad.

def nummer(nio: str, fel: int = 0) -> str:
    """De nio siffrorna och kontrollsiffran, som "ÅÅMMDDNNNK". `fel` ger en kontrollsiffra som inte stämmer."""
    summa = sum(sum(divmod(int(c) * (2 - i % 2), 10)) for i, c in enumerate(nio))
    return f"{nio}{(-summa + fel) % 10}"


P = nummer("010203000")  # en enskild firma: ägarens personnummer
DAG, SLUT = P[:6], P[6:]
SAMORDNING = nummer("010263000")
JURIDISK = nummer("559999000")


@pytest.mark.parametrize("text, vantat", [
    (f"Exempelfirman, org.nr {DAG}-{SLUT}, beviljas", f"Exempelfirman, org.nr {NUMMER}, beviljas"),
    (f"({DAG}-{SLUT})", f"({NUMMER})"),
    (f"org.nr.{DAG}–{SLUT}.", f"org.nr.{NUMMER}."),
    (f"nr {DAG}+{SLUT}", f"nr {NUMMER}"),
    (f"nr {DAG} - {SLUT}", f"nr {NUMMER}"),
    (f"nr {DAG}-\n{SLUT} beviljas", f"nr {NUMMER}\n beviljas"),
    (f"nr 19{DAG}-{SLUT}", f"nr {NUMMER}"),
    (f"nr 20{DAG}{SLUT}", f"nr {NUMMER}"),
    (f"nr 2001-02-03-{SLUT}", f"nr {NUMMER}"),
    (f"orgnr{P}, beviljas", f"orgnr{NUMMER}, beviljas"),
    (f"nr {DAG} {SLUT} beviljas", f"nr {NUMMER} beviljas"),
    (f"moms SE{P}01", f"moms {NUMMER}"),
    (f"nr {SAMORDNING[:6]}-{SAMORDNING[6:]}", f"nr {NUMMER}"),
    (f"{DAG}-{SLUT} och {DAG}-{SLUT}", f"{NUMMER} och {NUMMER}"),
])
def test_personnummer_utelamnas(text, vantat):
    assert utan_personnummer(text) == vantat
    assert utan_personnummer(vantat) == vantat


@pytest.mark.parametrize("text", [
    f"Exempelbolaget AB, org.nr {JURIDISK[:6]}-{JURIDISK[6:]}",
    f"Exempelbolaget AB, org.nr 16{JURIDISK}",
    f"avtal {DAG}-{nummer('010203000', fel=1)[6:]}",  # samma form men fel kontrollsiffra
    f"ärende {nummer('011303000')}",  # ingen trettonde månad
    f"ärende {nummer('010230000')}",  # ingen 30 februari
    f"Dnr 2031-{DAG} {SLUT}-000476",  # två diarienummer efter varandra
    f"20{DAG}-{SLUT}-12-31",  # ett datumintervall
    f"2001-02-03–{SLUT}-12-31",
    f"4 500 {DAG} {SLUT} 7 100",  # tal i en rad
    f"{DAG} -{SLUT}",  # ett negativt tal
    f"/download/18.{P}ab/1",
    f"sha256 9f{P}cc",
    f"konto 12{P}",
])
def test_andra_nummer_behalls(text):
    assert utan_personnummer(text) == text


@pytest.mark.parametrize("organ", ["KF", "KS", "SAM", "SOC", "SKOL", "OFN", "VAL"])
def test_personnummer_utelamnas_i_alla_organs_kallelser(organ):
    assert kallelsetext(f"Tillstånd, {DAG}-{SLUT}", organ) == f"Tillstånd, {NUMMER}"


def test_personnummer_som_textutvinningen_har_delat():
    hel, delad = f"Org.nr {DAG}-{SLUT}", f"Org.nr {DAG[:1]} {DAG[1:]}-{SLUT}"
    for lop, layout in (([hel, delad], [delad, hel]), ([delad], [hel])):
        for sida in (s for sidor in protokolltext(lop, layout, "SAM") for s in sidor):
            assert sida == f"Org.nr {NUMMER}"


def test_personnummer_i_en_tabell_flyttar_inte_kolumnerna():
    rad = f"Exempelfirman     {DAG}-{SLUT}                Beviljas"
    assert utan_personnummer(rad).index("Beviljas") == rad.index("Beviljas")


def test_rubriker_utan_personnummer_kopplar_inte_ihop_arenden():
    assert rubriknyckel(f"Serveringstillstånd {NUMMER}") == ""


def _pdf(rader: list[str]) -> bytes:
    text = " ".join(f"({r}) Tj T*" for r in rader)
    strom = f"BT /F1 10 Tf 12 TL 40 800 Td {text} ET".encode("latin-1")
    objekt = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
              b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
              b"/Resources << /Font << /F1 5 0 R >> >> >>",
              b"<< /Length %d >>\nstream\n%s\nendstream" % (len(strom), strom),
              b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    ut, lagen = b"%PDF-1.4\n", []
    for i, o in enumerate(objekt, start=1):
        lagen.append(len(ut))
        ut += b"%d 0 obj\n%s\nendobj\n" % (i, o)
    xref = len(ut)
    ut += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % x for x in lagen)
    return ut + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % xref


def test_personnummer_utelamnas_i_alla_sokbara_dokument():
    """Varje väg där plattformen läser text ur en fil eller ett flöde."""
    pdf = _pdf([f"Exempelfirman, org.nr {DAG}-{SLUT}", f"Exempelbolaget AB, org.nr {JURIDISK[:6]}-{JURIDISK[6:]}"])
    word = io.BytesIO()
    with zipfile.ZipFile(word, "w") as z:
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/'
                   f'main"><w:p><w:r><w:t>{DAG}-</w:t></w:r><w:r><w:t>{SLUT}</w:t></w:r></w:p></w:document>')
    lop, layout, _ = las_protokolltexter(pdf, organ="SAM")
    for sidor in (lop, layout, sokindex._las_pdf(pdf)[0], styrande_dokument._las_text(pdf)[0], revision._las_text(pdf)[0]):
        text = "\n".join(sidor)
        assert SLUT not in text and NUMMER in text and JURIDISK[6:] in text
    assert sokindex._word_stycken(word.getvalue()) == [(NUMMER, False)]
    assert nyhetstext(f"<p>Nummer {DAG}-{SLUT}</p>") == f"Nummer {NUMMER}"
