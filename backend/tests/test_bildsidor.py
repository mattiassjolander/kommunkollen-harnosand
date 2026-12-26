"""Bildsidor i ett protokoll som i övrigt har text, och paragrafer som inte kan läsas (#358).

Sidorna är uppställda som i samhällsnämndens protokoll 2022–2025, med påhittade namn, rubriker och nummer.
"""

from __future__ import annotations

import io
from dataclasses import asdict
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from psycopg.types.json import Jsonb

from app import avvikelser, bildsidor, db, ocr, protokoll, protokolltolkning, protokollgranskning, statistik, topplistor
from app.protokolltolkning import OlastParagraf, tolka
from test_arendets_vag import _sammantrade
from test_behandlingar import behandling

BILDER = Path(__file__).parent / "fixtures" / "protokoll" / "sam-2026-04-30-bilder-urval.pdf"
kraver_ocr = pytest.mark.skipif(not ocr.tillganglig(), reason="Tesseract med svensk språkdata saknas")


def sida(nr: int, *rader: str, av: int = 9) -> str:
    return "\n".join(["Samhällsnämnden", "SAMMANTRÄDESPROTOKOLL", "Sida", f"{nr}({av})", "Sammanträdesdatum",
                      "2031-03-20", *rader])


FORSTA = "\n".join([
    "Samhällsnämnden", "SAMMANTRÄDESPROTOKOLL", "1(9)", "Sammanträdesdatum", "2031-03-20",
    "Plats och tid          Rådhuset, 2031-03-20 kl 08:15-10:00",
    "Beslutande             Ledamöter",
    "                       Pim Påhitt (S), ordförande",
    "Paragrafer             §§ 10-13",
])


def lista(*poster: tuple[int, str, int]) -> str:
    return sida(2, "Ärendelista", "Nummer Rubrik Sida", *(f"§ {p} {rubrik} {s}" for p, rubrik, s in poster))


LISTA = lista((10, "Val av justerare", 3), (11, "Tillsyn Hemliga 1:1", 4), (12, "Bygglov Hemliga 2:2", 5), (13, "Taxa", 7))


def paragraf(nr: int, rubrik: str, *mer: str) -> list[str]:
    return [f"§ {nr} Dnr 2031-0000{nr} 1.1.3.1", rubrik, "Samhällsnämndens beslut", "Samhällsnämnden beslutar",
            f"att godkänna ärende {nr}.", *mer]


P10 = sida(3, *paragraf(10, "Val av justerare"))
P13 = sida(7, *paragraf(13, "Taxa"))
# Slutet på en paragraf vars början inte kan läsas.
SVANS = ["Reservation", "Kim Exempel (M) reserverar sig mot beslutet.", "Omröstning", "Ja-röst Nej-röst"]


@pytest.fixture
def sidor(monkeypatch):
    """Ersätter protokollets text. En tom sida är en bild, som läses som `bilder[index]` eller inte alls."""
    def satt(lop: list[str], bilder: dict[int, str] | None = None) -> None:
        monkeypatch.setattr(protokolltolkning, "las_sidtexter",
                            lambda p, layout=True: (list(lop), list(lop) if layout else [], False))
        monkeypatch.setattr(ocr, "tillganglig", lambda: bilder is not None)
        monkeypatch.setattr(ocr, "sidbild", lambda p, i, dpi=0: i)
        monkeypatch.setattr(ocr, "tom_bild", lambda b: False)
        monkeypatch.setattr(ocr, "bildtext", lambda i: ((bilder or {}).get(i, ""),) * 2)
        protokolltolkning._tolka.cache_clear()
        bildsidor._lasta.clear()

    yield satt
    protokolltolkning._tolka.cache_clear()
    bildsidor._lasta.clear()


def test_en_bildsida_som_inte_kan_lasas_ger_olasta_paragrafer(sidor):
    sidor([FORSTA, LISTA, P10, "", "", sida(6, *SVANS), P13])
    t = tolka(b"x")
    assert [b.paragraf for b in t.behandlingar] == [10, 13]
    assert t.olasta_paragrafer == [OlastParagraf(11, 4), OlastParagraf(12, 5)]
    # Slutet på § 12 hamnar inte på § 10.
    assert t.behandlingar[0].reservationer == [] and t.behandlingar[0].beslut.endswith("att godkänna ärende 10.")
    # Rubriken ur ärendelistan kan peka ut en fastighet och sparas inte någonstans.
    assert "Hemliga" not in str(asdict(t))
    [a] = [a for a in t.avvikelser if "saknar text" in a]
    assert a == "PDF:en saknar text på sida 4 och 5, som inte kunde läsas"
    assert avvikelser.kategori(a) == "ofullstandigt"


def test_text_som_foljer_pa_bilden_blir_inte_voteringar_pa_paragrafen_fore(sidor, monkeypatch):
    sidor([FORSTA, LISTA, P10, "", "", sida(6, *SVANS), P13])
    last = []
    monkeypatch.setattr(protokolltolkning, "_voteringar", lambda t, layout: last.extend(layout))
    tolka(b"x")
    assert "Omröstning" not in "\n".join(last) and "§ 13" in last[6] and "§ 10" in last[2]


def test_bildsidan_lases_med_ocr(sidor):
    huvud = "&\nHärnösands SAMMANTRÄDESPROTOKOLL 4)\nkommun 2031-03-20\nSamhällsnämnden\n"
    sidor([FORSTA, LISTA, P10, "", "", P13.replace("7(9)", "6(9)")], {
        3: huvud + "$11 Dnr 2031-000011 1.1.3.1\nTillsyn, [maskat]\nSamhällsnämndens beslut\nSamhällsnämnden beslutar\n"
                   "att ta ut en avgift.\n/\nJusterandes sign Utdragsbestyrkande\nklotter",
        4: huvud + "812 Dnr 2031-000012 1.1.3.1\nBygglov [maskat]\nSamhällsnämndens beslut\nSamhällsnämnden beslutar\n"
                   "att avslå ansökan.",
    })
    t = tolka(b"x")
    assert [(b.paragraf, b.rubrik, b.beslut) for b in t.behandlingar][1:3] == [
        (11, "Tillsyn, [maskat]", "Samhällsnämnden beslutar\natt ta ut en avgift."),
        (12, "Bygglov [maskat]", "Samhällsnämnden beslutar\natt avslå ansökan."),
    ]
    assert (t.ocr, t.ocr_paragrafer, t.olasta_paragrafer) == (False, [11, 12], [])
    assert "PDF:en saknar text på sida 4 och 5, som har lästs med OCR" in t.avvikelser
    # Ingen jämförelse med ärendelistan, som har rubriken utan maskering.
    assert "Hemliga" not in str(asdict(t))


def test_en_paragraf_som_fortsatter_pa_en_bildsida(sidor):
    """En figur mitt i en paragraf: ingen paragraf saknas, så texten efter hör till samma paragraf."""
    ett = lista((10, "Val av justerare", 3), (13, "Taxa", 6))
    sidor([FORSTA, ett, P10, "", sida(5, "Reservation", "Kim Exempel (M) reserverar sig mot beslutet."),
           P13.replace("7(9)", "6(9)")])
    t = tolka(b"x")
    assert [b.paragraf for b in t.behandlingar] == [10, 13] and t.olasta_paragrafer == []
    assert len(t.behandlingar[0].reservationer) == 1


def test_sidor_som_saknas_i_pdfen(sidor):
    """SAM 2022-04-13 och 2022-12-15: kommunens PDF hoppar över sidorna med paragrafen."""
    sidor([FORSTA, LISTA, P10, sida(6, *SVANS), P13])
    t = tolka(b"x")
    assert t.olasta_paragrafer == [OlastParagraf(11, None, 4), OlastParagraf(12, None, 5)]
    assert t.behandlingar[0].reservationer == []


def test_bilagor_efter_protokollet_lases_inte(sidor):
    sidor([FORSTA, LISTA, P10, P13, FORSTA, ""], {5: "En bilaga"})
    text = protokolltolkning.las_protokolltext(b"x", organ="SAM")
    assert (text.ocr_sidor, text.olasta_sidor, text.lop[5]) == (frozenset(), frozenset(), "")


def test_ett_felaktigt_paragrafintervall_doljer_inget(sidor):
    """SAM 2025-02-27: försättsbladet anger fel intervall."""
    sidor([FORSTA.replace("10-13", "1-9"), LISTA, P10, "", "", sida(6, *SVANS), P13])
    t = tolka(b"x")
    assert [p.paragraf for p in t.olasta_paragrafer] == [11, 12] and t.behandlingar[0].reservationer == []


def test_ett_helt_protokoll_ar_oforandrat(sidor):
    sidor([FORSTA, LISTA, P10, sida(4, *paragraf(11, "Tillsyn")), sida(5, *paragraf(12, "Bygglov"), *SVANS[:2]),
           sida(6, "Beslutsunderlag"), P13])
    t = tolka(b"x")
    assert [b.paragraf for b in t.behandlingar] == [10, 11, 12, 13]
    assert (t.olasta_paragrafer, t.ocr_paragrafer) == ([], []) and len(t.behandlingar[2].reservationer) == 1


def test_namnder_med_utelamnade_uppgifter_lases_inte_med_ocr(sidor, monkeypatch):
    sidor([FORSTA, LISTA, P10, "", "", P13], {3: "hemligt", 4: "hemligt"})
    monkeypatch.setattr(protokolltolkning.utelamnanden, "protokolltext", lambda lop, lay, organ: (lop, lay))
    text = protokolltolkning.las_protokolltext(b"x", organ="OFN")
    assert (text.ocr_sidor, text.olasta_sidor) == (frozenset(), {3, 4}) and text.lop[3] == ""


# Bilden

def bild(*rader: str, maskera: bool = True) -> Image.Image:
    b = Image.new("L", (3300, 1600), 255)
    rita = ImageDraw.Draw(b)
    typsnitt = ImageFont.load_default(size=70)
    for i, r in enumerate(rader):
        rita.text((300, 200 + i * 150), r, fill=0, font=typsnitt)
    if maskera:
        rita.rectangle([1500, 1200, 2100, 1290], fill=0)
    return b


def test_kommunens_svarta_rutor_blir_maskat():
    utan, ord_ = ocr.utan_maskeringar(bild("Tillsyn, olovlig åtgärd"))
    [o] = ord_
    assert o.text == "[maskat]" and abs(o.x - 1500) < 20 and abs(o.b - 600) < 30
    assert utan.crop((1480, 1180, 2120, 1310)).getextrema()[0] > 200
    assert ocr.utan_maskeringar(bild("Tillsyn, olovlig åtgärd", maskera=False))[1] == []


def test_en_blank_sida_ar_ingen_bildsida(monkeypatch):
    pdf = io.BytesIO()
    Image.new("L", (400, 600), 255).save(pdf, "PDF", save_all=True, append_images=[Image.new("L", (400, 600), 255)])
    _, _, lasta, olasta = bildsidor.las(pdf.getvalue(), [1], ["text", ""], ["text", ""], None)
    assert (lasta, olasta) == (set(), set())


@kraver_ocr
def test_en_riktig_bildsida():
    """Sidan med § 43 i samhällsnämndens protokoll 2026-04-30, som om resten av protokollet hade haft text."""
    bildsidor._lasta.clear()
    lop, _, lasta, olasta = bildsidor.las(
        BILDER.read_bytes(), [1], ["Paragrafer §§ 43-60\n1(9)", "", "3(9)"], ["", "", ""], "Samhällsnämnden")
    assert (lasta, olasta) == ({1}, set())
    rader = lop[1].splitlines()
    assert rader[:3] == ["Samhällsnämnden", "SAMMANTRÄDESPROTOKOLL", "2(9)"]
    assert any(r.startswith("§ 43") for r in rader) and "Val av justerare" in rader
    assert not any(r.startswith(("Justerandes sign", "Utdragsbestyrkande")) for r in rader)


@pytest.mark.parametrize(("rad", "vantat"), [
    ("856 Dnr 2024-000029 1.1.3.1", "§ 56 Dnr 2024-000029 1.1.3.1"),
    ("8 56 Dnr 2024-000029 1.1.3.1", "§ 56 Dnr 2024-000029 1.1.3.1"),
    ("$56 Dnr 2024-000029 1.1.3.1", "§ 56 Dnr 2024-000029 1.1.3.1"),
    ("2024 Dnr 2024-000029", "2024 Dnr 2024-000029"),
])
def test_paragrafrubrik_med_diarienummer(rad, vantat):
    assert ocr.ratta(rad, (50, 70)) == vantat


# Databasen och API:t

def test_sammantradet_visar_paragraferna_utan_att_rakna_dem(sidor, database_url):
    db.migrate(database_url)
    with db.connect(database_url) as conn:
        s = _sammantrade(conn, "SAM", "2031-03-20", 10, "Val av justerare", [], "att välja.")
        behandling(conn, s, 12, "Bygglov", "att avslå.", ordning=1)
        fore = protokollgranskning.fingeravtryck(conn, s, skal=True)
        siffror = statistik.behandlingar(conn, 2031, 2031)["summa"]
        # § 12 finns i ett paragrafprotokoll och räknas därför inte som oläst.
        conn.execute("UPDATE sammantrade SET ocr_paragrafer = '{10}', olasta_paragrafer = %s WHERE id = %s",
                     (Jsonb([{"paragraf": 11, "sida": 4, "saknad_sida": None},
                             {"paragraf": 12, "sida": 5, "saknad_sida": None},
                             {"paragraf": 13, "sida": None, "saknad_sida": 7}]), s))
        ett = protokoll.las_sammantrade(conn, s)
        url = ett["protokoll"]["url"]
        assert ett["olasta_paragrafer"] == [
            {"paragraf": 11, "sida": 4, "saknad_sida": None, "url": f"{url}#page=4"},
            {"paragraf": 13, "sida": None, "saknad_sida": 7, "url": url}]
        assert [(b["paragraf"], b.get("ocr", False)) for b in ett["behandlingar"]] == [(10, True), (12, False)]
        assert protokoll.las_behandling(conn, s, 10)["ocr"] is True
        assert protokoll.las_behandling(conn, s, 12)["ocr"] is False
        ut = statistik.behandlingar(conn, 2031, 2031)
        assert ut["summa"] == siffror and ut["underlag"]["olasta_paragrafer"] == 2
        assert topplistor._underlag(conn, date(2031, 1, 1), date(2031, 12, 31))["olasta_paragrafer"] == 2
        # En granskning upphör inte av att paragraferna märks.
        assert protokollgranskning.fingeravtryck(conn, s, skal=True) == fore


def test_tolkningen_sparar_paragraferna(sidor, database_url):
    db.migrate(database_url)
    sidor([FORSTA, LISTA, P10, "", "", P13])
    with db.connect(database_url) as conn:
        s = _sammantrade(conn, "SAM", "2031-03-20", 10, "Val av justerare", [], "att välja.")
        protokoll.tolka_om(conn, datetime.now(timezone.utc))
        rad = conn.execute("SELECT olasta_paragrafer FROM sammantrade WHERE id = %s", (s,)).fetchone()
        assert [p["paragraf"] for p in rad["olasta_paragrafer"]] == [11, 12]
        # Ett paragrafprotokoll har bara en del av paragraferna: där är de andra inte olästa.
        conn.execute("UPDATE dokument SET typ = 'paragrafprotokoll'")
        protokoll.tolka_om(conn, datetime.now(timezone.utc))
        [rad] = conn.execute("SELECT olasta_paragrafer FROM sammantrade WHERE dokument_id IS NOT NULL").fetchall()
        assert rad["olasta_paragrafer"] == []
