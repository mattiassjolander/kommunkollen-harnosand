"""Detaljplaner och planprogram (#237): insamling, skede och datum, historik, avslutade planer, avvikelser,
planhandlingar och kopplingsförslag.

Söm 1: listan Detaljplaner under framtagande och två plansidor är inspelade 2026-12-02 (`tests/fixtures/detaljplaner`).
Listans meny är förkortad till planprogrammet Skeppsbron och detaljplanen Förskola Fastlandet 2:64, och de två sidor i
menyn som inte är planer. Testerna som behöver andra sidor serverar dem själva (`Sidor`), byggda av de inspelade.
Kommunfullmäktiges protokoll 2026-06-15 (inspelat) har § 109 Planprogram Skeppsbron och § 110 Detaljplan för del av
Fastlandet 2:64.
"""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest
from conftest import INSPELNINGAR, skapa_app
from fastapi.testclient import TestClient

from app import detaljplaner, kalender
from app.recorded import InspeladTransport
from app.sources.detaljplaner import STIG, Detaljplaner, forsta_datum, las_plansida, planer_i_listan
from app.sources.harnosand import Protokollkalla

FIXTURER = Path(__file__).parent / "fixtures" / "detaljplaner"
LISTA = (FIXTURER / "detaljplaner-under-framtagande.html").read_text(encoding="utf-8")
SKEPPSBRON = (FIXTURER / "planprogramskeppsbron.html").read_text(encoding="utf-8")
FASTLANDET = (FIXTURER / "forskola-fastlandet-264.html").read_text(encoding="utf-8")
LISTNYCKEL = f"harnosand.se{STIG}.html"


def utan_avsnitt(sida: str, rubrik: str) -> str:
    """Sidan utan rubriken `rubrik` och texten under den (fram till nästa h2)."""
    ny, n = re.subn(rf'<h2 class="subheading"[^>]*>{rubrik}</h2>.*?(?=<h2)', "", sida, count=1, flags=re.DOTALL)
    assert n == 1, rubrik
    return ny


def utan_plan(lista: str, sokvag: str) -> str:
    ny, n = re.subn(rf'<li class="[^"]*"><a href="{re.escape(STIG)}/{sokvag}\.html">[^<]*</a></li>', "", lista)
    assert n == 1, sokvag
    return ny


class Sidor(httpx.BaseTransport):
    """Inspelningarna, med egna versioner av listan och plansidorna, och en liten PDF för varje planhandling."""

    def __init__(self, lista: str = LISTA, sidor: dict[str, str] | None = None) -> None:
        self.inspelad = InspeladTransport(INSPELNINGAR)
        self.lista = lista
        self.sidor = sidor or {}
        self.hamtade: list[str] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        nyckel = f"{request.url.host}{request.url.path}"
        self.hamtade.append(request.url.path)
        if nyckel == LISTNYCKEL:
            return httpx.Response(200, text=self.lista, request=request)
        sokvag = request.url.path.rsplit("/", 1)[-1].removesuffix(".html")
        if request.url.path.startswith(f"{STIG}/") and sokvag in self.sidor:
            return httpx.Response(200, text=self.sidor[sokvag], request=request)
        if request.url.path.startswith("/download/"):
            return httpx.Response(200, content=b"%PDF-1.4 " + request.url.path.encode(), request=request)
        return self.inspelad.handle_request(request)


def app_med(database_url: str, google, transport: httpx.BaseTransport | None = None, hamta_dokument: bool = False,
            protokoll: bool = False) -> TestClient:
    kallor = [Detaljplaner(hamta_dokument=hamta_dokument, anrop_per_sekund=None)]
    if protokoll:
        kallor.insert(0, Protokollkalla("KF", arkiv_fran=None, anrop_per_sekund=None))
    a = TestClient(skapa_app(database_url, google, kallor=kallor, transport=transport, anonym_lasning=True))
    assert a.post("/api/auth/test/redaktor").status_code == 200
    return a


def kor(api: TestClient) -> dict:
    svar = api.post("/api/insamlingar")
    assert svar.status_code == 200, svar.text
    return next(k for k in svar.json()["kallor"] if k["datakalla_id"] == "harnosand-detaljplaner")


def planer(api: TestClient) -> dict[str, dict]:
    return {p["namn"]: p for p in api.get("/api/detaljplaner").json()["planer"]}


def plan(api: TestClient, namn: str) -> dict:
    return api.get(f"/api/detaljplaner/{planer(api)[namn]['id']}").json()


# Tolkningen av sidorna

def test_listan_har_planerna_men_inte_formularen():
    lankar = planer_i_listan(LISTA)
    assert [(p.sokvag, p.namn) for p in lankar] == [
        ("forskola-fastlandet-264", "Förskola Fastlandet 2:64"), ("planprogramskeppsbron", "Planprogram Skeppsbron")]


def test_datum_som_de_star_pa_sidorna():
    assert forsta_datum("Detaljplanen vann laga kraft 2026-11-04.") == __import__("datetime").date(2026, 11, 4)
    assert str(forsta_datum("Planförslaget var utsänt för samråd mellan 2025- 12-12 till 2026-01-18.")) == "2025-12-12"
    assert str(forsta_datum("Kommunfullmäktige antog planprogram Skeppsbron den 15 juni 2026.")) == "2026-06-15"
    # Ett datum utan år får årtalet från slutet av intervallet.
    assert str(forsta_datum("Granskning pågick mellan 1 september till 22 september 2026.")) == "2026-09-01"
    # Utan år och utan intervall finns inget fullständigt datum.
    assert forsta_datum("Ett samråd pågick 27 mars till och med 17 april där ett första förslag ställdes ut.") is None
    assert forsta_datum("Planförslaget var ute på samråd under december 2017/januari 2018.") is None


def test_skede_och_datum_lases_ur_plansidorna():
    f = las_plansida(FASTLANDET, "Förskola Fastlandet 2:64")
    assert (f.typ, f.skede, f.avvikelser) == ("detaljplan", "laga_kraft", [])
    assert [(s.skede, str(s.datum)) for s in f.skeden] == [
        ("samrad", "2025-12-12"), ("granskning", "2026-03-25"), ("antagande", "2026-06-15"), ("laga_kraft", "2026-11-04")]
    # Rubrikerna Samråd, Granskning och Antagande under Planhandlingar är grupper av dokument, inte skeden.
    assert ("Antagande", "Kommunfullmäktiges protokoll") in [(d.grupp, d.titel) for d in f.dokument]
    assert len(f.dokument) == 26 and str(f.uppdaterad) == "2026-11-09"

    s = las_plansida(SKEPPSBRON, "Planprogram Skeppsbron")
    assert (s.typ, s.skede, s.avvikelser) == ("planprogram", "antagande", [])
    assert [(x.skede, x.datum and str(x.datum)) for x in s.skeden] == [("samrad", None), ("antagande", "2026-06-15")]


def test_avvikelse_nar_skedet_inte_gar_att_lasa():
    # Utan rubriker för skeden: inget skede, och en avvikelse.
    sida = FASTLANDET
    for r in ("Samråd", "Granskning", "Antagande", "Laga kraft"):
        sida = utan_avsnitt(sida, r)
    p = las_plansida(sida, "Förskola Fastlandet 2:64")
    assert p.skede is None and p.skeden == []
    assert p.avvikelser == ["Sidan har ingen rubrik för ett skede (samråd, granskning, antagande, överklagad eller "
                            "laga kraft), så skedet kunde inte läsas."]

    # En rubrik som nämner ett skede utan att vara namnet på ett: skedet gissas inte.
    p = las_plansida(FASTLANDET.replace(">Laga kraft</h2>", ">Laga kraft väntas</h2>"), "Förskola Fastlandet 2:64")
    assert p.skede is None
    assert p.avvikelser == ["Skedet kunde inte läsas säkert: rubriken ”Laga kraft väntas” nämner ett skede men är inte "
                            "namnet på ett."]
    # "Inför samråd" betyder att samrådet inte har börjat och är ingen avvikelse i sig.
    p = las_plansida(FASTLANDET.replace(">Laga kraft</h2>", ">Inför samråd</h2>"), "Förskola Fastlandet 2:64")
    assert (p.skede, p.avvikelser) == ("antagande", [])


# Insamlingen

def test_insamlingen_lagrar_planerna(database_url, google):
    api = app_med(database_url, google)
    k = kor(api)
    assert (k["status"], k["antal_nya"]) == ("lyckad", 2), k
    p = planer(api)
    assert set(p) == {"Förskola Fastlandet 2:64", "Planprogram Skeppsbron"}
    assert p["Förskola Fastlandet 2:64"]["typ"] == "detaljplan"
    assert p["Förskola Fastlandet 2:64"]["skede"] == {"skede": "laga_kraft", "namn": "Laga kraft", "datum": "2026-11-04"}
    assert p["Planprogram Skeppsbron"]["typ"] == "planprogram"
    assert p["Planprogram Skeppsbron"]["skede"] == {"skede": "antagande", "namn": "Antagande", "datum": "2026-06-15"}
    assert all(x["under_framtagande"] and not x["avvikelser"] for x in p.values())

    f = plan(api, "Förskola Fastlandet 2:64")
    assert [s["namn"] for s in f["skeden"]] == ["Samråd", "Granskning", "Antagande", "Laga kraft"]
    assert f["skeden"][3]["text"] == "Detaljplanen vann laga kraft 2026-11-04."
    assert [(h["skede"], h["datum"]) for h in f["historik"]] == [("laga_kraft", "2026-11-04")]
    # Dokumenten står med kommunens adress. Inspelningarna har inte filerna, så ingen kopia finns.
    assert len(f["dokument"]) == 26 and all(d["kopia"] is None for d in f["dokument"])
    assert f["dokument"][0]["kommunens_url"].startswith("https://harnosand.se/download/")
    assert f["kalla"]["url"].endswith(f"{STIG}.html") and f["kalla"]["kontrollerad"]

    # En andra kontroll utan ändringar ger inga nya uppgifter.
    k = kor(api)
    assert (k["status"], k["antal_oforandrade"]) == ("inga_nya", 2), k
    assert len(plan(api, "Förskola Fastlandet 2:64")["historik"]) == 1


def test_planhandlingarna_sparas_en_gang(database_url, google):
    sidor = Sidor()
    api = app_med(database_url, google, transport=sidor, hamta_dokument=True)
    assert kor(api)["status"] == "lyckad"
    f = plan(api, "Förskola Fastlandet 2:64")
    d = f["dokument"][0]
    assert d["titel"] == "Planbesked 2024-06-20" and d["grupp"] == "Planhandlingar" and d["kopia"]
    svar = api.get(d["kopia"])
    assert svar.status_code == 200 and svar.headers["content-type"] == "application/pdf"
    assert svar.content.startswith(b"%PDF-1.4 /download/")
    pdfer = [h for h in sidor.hamtade if h.startswith("/download/")]
    assert len(pdfer) == len(set(pdfer)) > 26

    # Nästa kontroll hämtar plansidorna men inte filerna igen.
    sidor.hamtade.clear()
    assert kor(api)["status"] == "inga_nya"
    assert not [h for h in sidor.hamtade if h.startswith("/download/")]
    assert len(sidor.hamtade) == 3

    # En länk som försvinner från sidan märks borttagen, och kopian finns kvar.
    url = d["kommunens_url"].removeprefix("https://harnosand.se")
    sidor.sidor["forskola-fastlandet-264"] = re.sub(rf'<a href="{re.escape(url)}">.*?</a>', "", FASTLANDET,
                                                     flags=re.DOTALL)
    assert kor(api)["status"] == "lyckad"
    f = plan(api, "Förskola Fastlandet 2:64")
    borta = next(x for x in f["dokument"] if x["id"] == d["id"])
    assert borta["borttagen"] == kalender.idag().isoformat() and borta["kopia"]
    assert f["dokument"][-1]["id"] == d["id"]


def test_en_plan_som_forsvinner_ur_listan_finns_kvar(database_url, google):
    sidor = Sidor()
    api = app_med(database_url, google, transport=sidor)
    kor(api)
    sidor.lista = utan_plan(LISTA, "planprogramskeppsbron")
    k = kor(api)
    assert (k["status"], k["antal_andrade"]) == ("lyckad", 1), k
    s = planer(api)["Planprogram Skeppsbron"]
    assert s["under_framtagande"] is False
    assert s["inte_under_framtagande"] == kalender.idag().isoformat()
    # Det senast kända skedet står kvar.
    assert s["skede"]["skede"] == "antagande"
    assert planer(api)["Förskola Fastlandet 2:64"]["under_framtagande"] is True

    # Står planen i listan igen är den under framtagande igen.
    sidor.lista = LISTA
    kor(api)
    assert planer(api)["Planprogram Skeppsbron"]["under_framtagande"] is True


def test_en_lista_utan_planer_markerar_inget_som_avslutat(database_url, google):
    sidor = Sidor()
    api = app_med(database_url, google, transport=sidor)
    kor(api)
    sidor.lista = "<html><body><main><h1>Detaljplaner under framtagande</h1></main></body></html>"
    k = kor(api)
    assert k["status"] == "misslyckad" and "inga länkar" in k["fel"]
    assert all(p["under_framtagande"] for p in planer(api).values())


def test_historik_over_skedena(database_url, google):
    # Först står planen i antagandeskedet, sedan har den vunnit laga kraft.
    sidor = Sidor(sidor={"forskola-fastlandet-264": utan_avsnitt(FASTLANDET, "Laga kraft")})
    api = app_med(database_url, google, transport=sidor)
    kor(api)
    f = plan(api, "Förskola Fastlandet 2:64")
    assert f["skede"]["skede"] == "antagande"
    assert [h["skede"] for h in f["historik"]] == ["antagande"]

    sidor.sidor = {}
    assert kor(api)["antal_andrade"] == 1
    f = plan(api, "Förskola Fastlandet 2:64")
    assert [(h["skede"], h["datum"]) for h in f["historik"]] == [("antagande", "2026-06-15"), ("laga_kraft", "2026-11-04")]

    # Ett skede som inte går att läsa ger en avvikelse, och historiken ändras inte.
    sidor.sidor = {"forskola-fastlandet-264": FASTLANDET.replace(">Laga kraft</h2>", ">Laga kraft väntas</h2>")}
    kor(api)
    rad = planer(api)["Förskola Fastlandet 2:64"]
    assert rad["skede"] is None and rad["avvikelser"]
    assert rad["senast_kanda_skede"]["skede"] == "laga_kraft"
    assert len(plan(api, "Förskola Fastlandet 2:64")["historik"]) == 2


def test_en_plansida_som_inte_gar_att_hamta(database_url, google):
    class Trasig(Sidor):
        def handle_request(self, request):
            if request.url.path.endswith("/planprogramskeppsbron.html") and self.trasig:
                return httpx.Response(503, request=request)
            return super().handle_request(request)

    sidor = Trasig()
    sidor.trasig = False
    api = app_med(database_url, google, transport=sidor)
    kor(api)
    sidor.trasig = True
    k = kor(api)
    assert k["status"] == "delvis_fel" and "Planprogram Skeppsbron" in k["fel"]
    # Planen står kvar som förut.
    s = planer(api)["Planprogram Skeppsbron"]
    assert s["under_framtagande"] and s["skede"]["skede"] == "antagande"


# Kopplingsförslag

def test_kopplingsforslag_till_behandlingarna(database_url, google):
    api = app_med(database_url, google, protokoll=True)
    kor(api)
    forslag = api.get("/api/detaljplaner/kopplingar").json()
    par = {(k["plan"]["namn"], k["behandling"]["sammantrade"]["datum"], k["behandling"]["paragraf"]):
           (k["grund"], k["underlag"]) for k in forslag}
    assert par[("Planprogram Skeppsbron", "2026-06-15", 109)] == ("namn", "Planprogram Skeppsbron")
    assert par[("Förskola Fastlandet 2:64", "2026-06-15", 110)] == ("fastighetsbeteckning", "Fastlandet 2:64")
    assert all(k["status"] == "forslag" for k in forslag)

    # Förslagen visas inte på planens sida förrän en redaktör har bekräftat dem.
    f = plan(api, "Förskola Fastlandet 2:64")
    assert f["behandlingar"] == []
    k110 = next(k for k in forslag if k["behandling"]["paragraf"] == 110)
    k109 = next(k for k in forslag if k["behandling"]["paragraf"] == 109)
    assert api.post(f"/api/detaljplaner/kopplingar/{k110['id']}/beslut", json={"status": "bekraftad"}).status_code == 200
    svar = api.post(f"/api/detaljplaner/kopplingar/{k109['id']}/beslut", json={"status": "avvisad"})
    assert svar.json()["status"] == "avvisad" and svar.json()["historik"][0]["status"] == "avvisad"

    f = plan(api, "Förskola Fastlandet 2:64")
    assert [(b["paragraf"], b["sammantrade"]["organ"]["id"]) for b in f["behandlingar"]] == [(110, "KF")]
    s = k110["behandling"]["sammantrade"]["id"]
    b = api.get(f"/api/sammantraden/{s}/behandlingar/110").json()
    assert b["detaljplaner"] == [{"id": f["id"], "namn": "Förskola Fastlandet 2:64", "typ": "detaljplan"}]
    assert plan(api, "Planprogram Skeppsbron")["behandlingar"] == []

    # Besluten står kvar när förslagen räknas om, och att ändra ett beslut kräver motivering.
    kor(api)
    assert [k["id"] for k in api.get("/api/detaljplaner/kopplingar", params={"status": "bekraftad"}).json()] == [k110["id"]]
    svar = api.post(f"/api/detaljplaner/kopplingar/{k109['id']}/beslut", json={"status": "bekraftad"})
    assert svar.status_code == 422
    svar = api.post(f"/api/detaljplaner/kopplingar/{k109['id']}/beslut",
                    json={"status": "bekraftad", "motivering": "Planprogrammet antogs i § 109."})
    assert svar.status_code == 200 and len(svar.json()["historik"]) == 2


def test_kopplingarna_ar_for_redaktorer(database_url, google):
    api = app_med(database_url, google)
    api.post("/api/auth/logga-ut")
    assert api.get("/api/detaljplaner/kopplingar").status_code in (401, 403)
    assert api.post("/api/detaljplaner/kopplingar/1/beslut", json={"status": "bekraftad"}).status_code in (401, 403)


def test_reglerna_for_kopplingsforslag():
    planer_ = [
        {"id": 1, "namn": "Hamnparken", "rubrik": "Hamnparken, del av ÖN 2:52", "diarienummer": []},
        {"id": 2, "namn": "Skeppsbron - Ön 2:52", "rubrik": "Skeppsbron - Ön 2:52", "diarienummer": []},
        {"id": 3, "namn": "Äland 25:1 m.fl.", "rubrik": "Äland 25:1 m.fl.", "diarienummer": ["SAM 2021/123"]},
        {"id": 4, "namn": "Kajan 10", "rubrik": "KAJAN 10", "diarienummer": []},
    ]

    def beh(paragraf, rubrik, dnr=(), organ="SAM"):
        return {"sammantrade_id": 9, "paragraf": paragraf, "rubrik": rubrik, "diarienummer": list(dnr), "organ": organ}

    ut = detaljplaner.forslag(planer_, [
        beh(1, "Detaljplan för Hamnparken, del av Ön 2:52 - antagande"),
        beh(2, "Detaljplan för del av Ön 2:52, beslut om granskning"),
        beh(3, "Planbesked för Äland 25:1"),
        beh(4, "Yttrande över strandskydd", ["SAM/2021-123"]),
        beh(5, "Försäljning av del av Ön 2:52"),
        beh(6, "Detaljplan för Kajan 100"),
        beh(7, "Medborgarförslag om Hamnparken"),
    ])
    assert ut == {
        # Namnet går före fastighetsbeteckningen: inget förslag om Skeppsbron.
        (1, 9, 1): ("namn", "Hamnparken"),
        # Bara fastighetsbeteckningen: båda planerna med den föreslås.
        (1, 9, 2): ("fastighetsbeteckning", "Ön 2:52"),
        (2, 9, 2): ("fastighetsbeteckning", "Ön 2:52"),
        # "m.fl." räknas inte.
        (3, 9, 3): ("namn", "Äland 25:1"),
        # Diarienumret gäller också när rubriken inte är om en plan.
        (3, 9, 4): ("diarienummer", "SAM 2021/123"),
    }


@pytest.mark.parametrize("sokvag", ["lamna-synpunkt-pa-detaljplaner", "prenumerera-pa-detaljplaner"])
def test_sidor_som_inte_ar_planer_hamtas_inte(database_url, google, sokvag):
    sidor = Sidor()
    api = app_med(database_url, google, transport=sidor)
    kor(api)
    assert not [h for h in sidor.hamtade if sokvag in h]
