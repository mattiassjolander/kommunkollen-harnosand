"""Revision (#337, steg 1): insamling, uppgifterna ur rapporterna, kopplingsförslagen, besluten och det läsaren ser.

Söm 1: sidan Revisionen på harnosand.se är inspelad 2026-12-13 (`tests/fixtures/revision`), med sex av rapporterna och
det publicerade svaret. Varje PDF är förkortad till de två första sidorna, där följebrevet och omslaget står.
Kommunstyrelsens protokoll 2025-01-21 (§ 8 delegationsordning) och 2026-02-24 (§ 30 investeringsprocessen) och
samhällsnämndens 2025-01-30 (§ 8 delegationsordning) är inspelade. Reglerna för förslagen prövas också på rubriker och
beslut som de står i protokollen.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from urllib.parse import quote

import httpx
import pytest
from conftest import INSPELNINGAR, skapa_app
from fastapi.testclient import TestClient

from app import kalender
from app.recorded import InspeladTransport
from app.revisionsforslag import Granskning, forslag
from app.revisionstolkning import organ_i, tolka, typ
from app.sources.harnosand import Protokollkalla
from app.sources.revision import Revisionen, lankar_pa_sidan, urval_fran_miljo

FIXTURER = Path(__file__).parent / "fixtures" / "revision"
SIDA = (FIXTURER / "revisionen.html").read_text(encoding="utf-8")
SIDNYCKEL = "harnosand.se/kommun--styrning/politik-och-demokrati/revisionen.html"
IT, KONSULT, INVEST = ("Uppföljande granskning av IT-säkerhet", "Granskning av konsultinköp",
                       "Granskning av investeringsprocessen")
DELEGATION, OFN = "Granskning av delegationsordningar", "Granskning av styrning och ledning av överförmyndarnämnden"


def utan_fil(sida: str, filnamn: str) -> str:
    """Sidan utan länken till filen."""
    ny, n = re.subn(rf'<a\b[^>]*href="/download/[^"]+/{re.escape(quote(filnamn))}"[^>]*>.*?</a>', "", sida, flags=re.DOTALL)
    assert n == 1, filnamn
    return ny


class Sidor(httpx.BaseTransport):
    """Inspelningarna, med en egen version av sidan och egna filer (per slutet av adressen)."""

    def __init__(self, sida: str = SIDA, filer: dict[str, bytes | int] | None = None) -> None:
        self.inspelad = InspeladTransport(INSPELNINGAR)
        self.sida = sida
        self.filer = filer or {}
        self.hamtade: list[str] = []

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if f"{request.url.host}{request.url.path}" == SIDNYCKEL:
            return httpx.Response(200, text=self.sida, request=request)
        self.hamtade.append(request.url.path)
        for slut, innehall in self.filer.items():
            if request.url.path.endswith(slut):
                if isinstance(innehall, int):
                    return httpx.Response(innehall, request=request)
                return httpx.Response(200, content=innehall, request=request)
        return self.inspelad.handle_request(request)


def app_med(database_url: str, google, transport: httpx.BaseTransport | None = None, protokoll: tuple[str, ...] = ()) -> TestClient:
    kallor = [*(Protokollkalla(o, anrop_per_sekund=None, urval=2) for o in protokoll),
              Revisionen(urval=urval_fran_miljo(), anrop_per_sekund=None)]
    a = TestClient(skapa_app(database_url, google, kallor=kallor, transport=transport, anonym_lasning=True))
    assert a.post("/api/auth/test/redaktor").status_code == 200
    return a


def kor(api: TestClient) -> dict:
    svar = api.post("/api/insamlingar")
    assert svar.status_code == 200, svar.text
    return next(k for k in svar.json()["kallor"] if k["datakalla_id"] == "harnosand-revision")


def granskningar(api: TestClient) -> dict[str, dict]:
    return {g["titel"]: g for g in api.get("/api/revision").json()["granskningar"]}


def rapportsida(api: TestClient, titel: str) -> dict:
    return api.get(f"/api/revision/{granskningar(api)[titel]['id']}").json()


def kopplingar(api: TestClient, status: str = "forslag") -> dict[tuple, dict]:
    return {(k["granskning"]["titel"], k["behandling"]["sammantrade"]["organ"]["id"],
             k["behandling"]["sammantrade"]["datum"], k["behandling"]["paragraf"]): k
            for k in api.get("/api/revision/kopplingar", params={"status": status}).json()}


def besluta(api: TestClient, k: dict, status: str, motivering: str | None = None, vantat: int = 200) -> dict:
    svar = api.post(f"/api/revision/kopplingar/{k['id']}/beslut", json={"status": status, "motivering": motivering})
    assert svar.status_code == vantat, svar.text
    return svar.json()


# Sidan

def test_sidan_har_47_rapporter_och_ett_svar():
    lankar = lankar_pa_sidan(SIDA)
    per_ar = {ar: sum(1 for k in lankar if k.slag == "rapport" and k.ar == ar) for ar in (2026, 2025, 2024, 2023)}
    assert per_ar == {2026: 7, 2025: 13, 2024: 14, 2023: 13} and sum(per_ar.values()) == 47
    [svar] = [k for k in lankar if k.slag == "svar"]
    assert (svar.titel, svar.ar) == ("Kommunstyrelsens svar på granskning av investeringsprocessen", 2025)
    # Reglementet, arbetsordningen, granskningsgrupperna och Härnösandsmodellen står på sidan men är inga rapporter.
    for dokument in ("reglemente", "arbetsordning", "granskningsgrupp", "rnösandsmodell"):
        assert not any(dokument in k.filnamn.lower() for k in lankar), dokument
    assert sum(1 for _ in re.finditer(r'href="/download/[^"]+\.pdf"', SIDA)) == 52
    assert all(k.publicerad for k in lankar)
    # Understreck och kommunens namn står inte i titeln.
    assert KONSULT in {k.titel for k in lankar}


# Uppgifterna ur rapporterna

@pytest.mark.parametrize(("titel", "vantad"), [
    ("Granskning av konsultinköp", "fordjupad"),
    ("Uppföljande granskning av IT-säkerhet", "uppfoljande"),
    ("Uppföljning av tidigare granskning av hemtjänst", "uppfoljande"),
    ("Uppföljning granskning av systematiskt arbetsmiljöarbete", "uppfoljande"),
    ("Grundläggande granskning 2025 socialnämnden", "grundlaggande"),
    ("Översiktlig granskning, delårsrapport 2024-08-31", "delarsrapport"),
    ("Granskning av bokslut och årsredovisning per 2025-12-31", "bokslut"),
    ("Revisionsberättelse 2025", "revisionsberattelse"),
    ("Förstudie - Invest Härnösand AB förvärv av bolag", "forstudie"),
])
def test_typen_lases_ur_titeln(titel, vantad):
    assert typ(titel) == (vantad, None)


def test_oklar_typ_ger_en_avvikelse():
    for titel in ("Kommunens ekonomi", "Uppföljande granskning av bokslut"):
        t, avvikelse = typ(titel)
        assert t is None and avvikelse, titel


def test_organ_i_en_annan_kommun_raknas_inte():
    assert organ_i("kommunstyrelsen, socialnämnden i Härnösand och\nsamhällsnämnden") == ["KS", "SOC", "SAM"]
    assert organ_i("överförmyndarnämnden Kramfors") == []


BREV = """Härnösands kommun
Revisorer Till För kännedom
Skolnämnden Kommunfullmäktige
Datum 2023-10-05
Revisionen önskar att {organ} lämnar synpunkter på rapporten senast den 5 januari 2024."""


def test_ett_motsagelsefullt_foljebrev_ger_en_avvikelse():
    u = tolka("Granskning av budget och uppföljning inom skolnämnden", [BREV.format(organ="skolnämnden")])
    assert (u.organ, u.sista_svarsdag, u.avvikelser) == (["SKOL"], date(2024, 1, 5), [])
    # Som i den riktiga rapporten från 2023: brevet är ställt till skolnämnden men önskar svar från socialnämnden.
    u = tolka("Granskning av budget och uppföljning inom skolnämnden", [BREV.format(organ="socialnämnden")])
    assert u.organ == ["SKOL"]
    assert u.avvikelser == ["Följebrevet önskar svar från socialnämnden, men är ställt till skolnämnden."]


def test_utan_foljebrev_lases_organen_ur_rekommendationerna():
    u = tolka("Granskning av lönehanteringsprocessen",
              ["Azets\nGranskning av lönehanteringsprocessen\n2026-11-05", "", "Vi rekommenderar vi kommunstyrelsen att:"])
    assert (u.har_foljebrev, u.organ, u.rapportdatum, u.sista_svarsdag) == (False, ["KS"], date(2026, 11, 5), None)


# Insamlingen

def test_rapporterna_och_svaret_samlas_in(database_url, google):
    a = app_med(database_url, google)
    k = kor(a)
    assert (k["status"], k["antal_nya"], k["fel"]) == ("lyckad", 7, None)
    assert k["senaste_publicering"] == "2026-09-17"
    d = a.get("/api/revision").json()
    assert [(g["titel"], g["ar"]) for g in d["granskningar"]] == [
        (KONSULT, 2026), (IT, 2026), ("Revisionsberättelse 2025 Härnösand", 2025), (INVEST, 2025), (OFN, 2025),
        (DELEGATION, 2024)]
    assert d["kalla"]["url"].endswith("/revisionen.html") and d["kalla"]["kontrollerad"]

    it = rapportsida(a, IT)
    assert (it["typ"], it["typnamn"], it["rapportdatum"], it["sista_svarsdag"], it["publicerad"]) == (
        "uppfoljande", "Uppföljande granskning", "2026-04-09", "2026-08-14", "2026-04-22")
    assert (it["utford_av"], it["har_foljebrev"], it["avvikelser"]) == ("Azets Revision & Rådgivning", True, [])
    assert it["organ"] == [{"id": "KS", "namn": "Kommunstyrelsen", "protokoll": True, "granskas": False}]
    # Organ vars protokoll plattformen inte läser visas också, och är märkta.
    assert [(o["id"], o["protokoll"]) for o in rapportsida(a, OFN)["organ"]] == [("OFN", False), ("KS", True)]

    # Det publicerade svaret hör till sin rapport.
    [svar] = rapportsida(a, INVEST)["publicerade_svar"]
    assert (svar["organ"]["id"], svar["publicerad"]) == ("KS", "2026-03-31")
    assert svar["kommunens_url"].startswith("https://harnosand.se/download/18.61299ec")
    pdf = a.get(svar["versioner"][0]["kopia"])
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content == (FIXTURER / "svar-investeringsprocessen-urval.pdf").read_bytes()
    assert a.get("/api/revision/99999").status_code == 404


def test_en_ny_korning_utan_andringar_ger_inga_nya_versioner(database_url, google):
    t = Sidor()
    a = app_med(database_url, google, t)
    kor(a)
    fore = [rapportsida(a, titel) for titel in (IT, KONSULT, INVEST)]
    assert len(t.hamtade) == 7
    t.hamtade.clear()
    k = kor(a)
    assert (k["status"], k["antal_nya"], k["antal_andrade"], k["antal_oforandrade"]) == ("inga_nya", 0, 0, 7)
    assert t.hamtade == []  # filerna hämtas inte igen
    efter = [rapportsida(a, titel) for titel in (IT, KONSULT, INVEST)]
    for f, e in zip(fore, efter):
        assert f["kalla"].pop("kontrollerad") < e["kalla"].pop("kontrollerad")
        assert f == e


def test_en_utbytt_fil_blir_en_ny_version_av_samma_rapport(database_url, google):
    t = Sidor()
    a = app_med(database_url, google, t)
    kor(a)
    gid = granskningar(a)[IT]["id"]
    # En analys som citerar rapporten (steg 2) märks när filen byts ut.
    svar = a.post("/api/revision/analyser/inlasning", json={"analyser": [{
        "rapport": re.search(r"/(18\.[0-9a-f]+)/", rapportsida(a, IT)["rapport"]["kommunens_url"])[1],
        "syfte": {"sida": 1, "text": "genomfört en uppföljning av tidigare granskning av IT-säkerhet"},
        "bedomning": {"sida": 1, "text": "Revisionen ser allvarligt på att tillräckliga åtgärder inte har vidtagits"},
        "rekommendationer": [{"sida": 1, "text": "lämnar synpunkter på de slutsatser som finns redovisade i rapporten",
                              "riktad_till": "kommunstyrelsen", "organ": ["KS"]}]}]})
    assert svar.json() == {"nya": 1, "oforandrade": 0}, svar.text

    def andrad() -> str | None:
        return a.get("/api/revision/analyser").json()["analyser"][0]["dokument_andrat"]

    kor(a)
    assert andrad() is None
    # Samma filnamn med ett nytt id och en annan PDF.
    t.sida = re.sub(r'(?<=/download/)18\.[0-9a-f]+/\d+(?=/Uppf%C3%B6ljande%20granskning%20av%20IT)', "18.abc1/1790000000000", SIDA)
    t.filer = {"IT-säkerhet.pdf": (FIXTURER / "konsultinkop-urval.pdf").read_bytes()}
    k = kor(a)
    assert (k["antal_nya"], k["antal_andrade"]) == (0, 1)
    assert andrad() is not None
    it = rapportsida(a, IT)
    assert it["id"] == gid
    assert [(v["version"], bool(v["ersatt"])) for v in it["rapport"]["versioner"]] == [(2, False), (1, True)]
    assert a.get(it["rapport"]["versioner"][1]["kopia"]).content == (FIXTURER / "it-sakerhet-urval.pdf").read_bytes()


def test_en_borttagen_rapport_finns_kvar(database_url, google, monkeypatch):
    t = Sidor()
    a = app_med(database_url, google, t)
    kor(a)
    monkeypatch.setattr(kalender, "idag", lambda: date(2026, 12, 20))
    t.sida = utan_fil(SIDA, "Uppföljande granskning av IT-säkerhet.pdf")
    assert kor(a)["antal_andrade"] == 1
    assert rapportsida(a, IT)["rapport"]["borttagen"] == "2026-12-20"
    # Kommer den tillbaka är det samma rapport.
    t.sida = SIDA
    assert kor(a)["antal_andrade"] == 1
    assert rapportsida(a, IT)["rapport"]["borttagen"] is None


def test_en_andrad_sida_markerar_inget_som_borttaget(database_url, google):
    t = Sidor()
    a = app_med(database_url, google, t)
    kor(a)
    t.sida = "<html><h1>Sidan har flyttat</h1></html>"
    k = kor(a)
    assert k["status"] == "misslyckad" and "inga rapporter" in k["fel"]
    assert rapportsida(a, IT)["rapport"]["borttagen"] is None


def test_en_fil_som_inte_gar_att_hamta_forsoks_igen(database_url, google):
    t = Sidor(filer={"IT-säkerhet.pdf": 404})
    a = app_med(database_url, google, t)
    k = kor(a)
    assert k["status"] == "delvis_fel" and "IT-säkerhet.pdf" in k["fel"] and k["antal_nya"] == 6
    assert IT not in granskningar(a)
    t.filer = {}
    assert kor(a)["antal_nya"] == 1
    assert IT in granskningar(a)


def test_ett_svar_utan_rapport_pa_sidan_syns_pa_datakallor(database_url, google):
    a = app_med(database_url, google, Sidor(utan_fil(SIDA, "Granskning av investeringsprocessen.pdf")))
    k = kor(a)
    assert k["status"] == "delvis_fel"
    assert k["fel"] == ("Svaret ”Kommunstyrelsens svar på granskning av investeringsprocessen” (2025) kunde inte kopplas "
                        "till någon rapport")


# Reglerna för kopplingsförslagen

def b(organ: str, datum: str, paragraf: int, rubrik: str, beslut: str = "", dnr: tuple[str, ...] = ()) -> dict:
    return {"sammantrade_id": paragraf * 1000 + int(datum[2:4]), "organ": organ, "datum": date.fromisoformat(datum),
            "paragraf": paragraf, "rubrik": rubrik, "beslut": beslut, "diarienummer": list(dnr)}


YTTRANDE = "{} beslutar\natt anta yttrandet som sitt eget, samt\natt översända yttrandet till revisionen."


def g(id_: int, titel: str, organ: tuple[str, ...], fran: str) -> Granskning:
    return Granskning(id_, titel, typ(titel)[0], organ, date.fromisoformat(fran))


def traffar(rapporter: list[Granskning], *behandlingar: dict) -> set[tuple[int, str, int]]:
    ut, _ = forslag(rapporter, [], list(behandlingar))
    organ = {x["sammantrade_id"]: x["organ"] for x in behandlingar}
    return {(gid, organ[sid], paragraf) for gid, sid, paragraf in ut}


def test_flera_organ_svarar_pa_samma_granskning():
    """De riktiga rubrikerna och besluten: KS 2026-12-01 § 189 och SOC 2026-11-26 § 123."""
    konsult = g(1, KONSULT, ("KS", "SAM", "SKOL", "SOC"), "2026-09-03")
    it = g(2, IT, ("KS",), "2026-04-09")
    assert traffar(
        [konsult, it],
        b("KS", "2026-12-01", 189, "Yttrande – Granskning av konsultinköp",
          "Kommunstyrelsen beslutar\natt anta kommunstyrelseförvaltningens yttrande angående revisionsrapporten Granskning "
          "av konsultinköp samt\natt översända yttrandet i sin helhet till revisionen."),
        b("SOC", "2026-11-26", 123, "Revisionsrapport - Granskning av konsultinköp",
          "Socialnämnden beslutar\natt anta socialförvaltningens yttrande angående revisionsrapporten Granskning av "
          "konsultinköp, samt\natt översända yttrandet i sin helhet till revisionen."),
        b("KS", "2026-05-26", 110, "Uppföljande av granskning av IT-säkerhet",
          "Kommunstyrelsen beslutar\natt anta kommunstyrelsens yttrande över revisionens rekommendationer ”Uppföljande "
          "granskning av IT-säkerhet” som sitt eget, samt\natt översända yttrandet till revisionen."),
    ) == {(1, "KS", 189), (1, "SOC", 123), (2, "KS", 110)}


def test_ett_organ_kan_svara_flera_ganger():
    statsbidrag = g(1, "Granskning av hantering av statsbidrag", ("KS",), "2025-01-09")
    assert traffar([statsbidrag],
                   b("KS", "2025-04-02", 60, "Granskning av hantering av statsbidrag", YTTRANDE.format("KS")),
                   b("KS", "2025-09-02", 138, "Granskning av hantering av statsbidrag", YTTRANDE.format("KS")),
                   ) == {(1, "KS", 60), (1, "KS", 138)}


def test_forkortad_titel():
    delegation = g(1, DELEGATION, ("KS", "SAM"), "2024-11-07")
    rekrytering = g(2, "Granskning av rekryteringsprocessen", ("KS",), "2025-10-14")
    assert traffar([delegation, rekrytering],
                   b("KS", "2025-01-21", 8, "Granskning av delegationsordning", YTTRANDE.format("KS")),
                   b("KS", "2026-01-20", 9, "Granskning - rekryteringsprocessen", YTTRANDE.format("KS")),
                   ) == {(1, "KS", 8), (2, "KS", 9)}


def test_samma_titel_fran_olika_ar():
    """Den senaste rapporten före svaret gäller, och ett svar före rapporten eller långt efter den kopplas inte."""
    grund = [g(ar, "Grundläggande granskning av kommunstyrelsen", ("KS",), f"{ar}-04-05") for ar in (2024, 2025)]
    assert traffar(grund,
                   b("KS", "2024-05-28", 91, "Grundläggande granskning - Kommunstyrelsen", YTTRANDE.format("KS")),
                   b("KS", "2025-05-27", 107, "Grundläggande granskning - Kommunstyrelsen", YTTRANDE.format("KS")),
                   ) == {(2024, "KS", 91), (2025, "KS", 107)}
    it = g(1, IT, ("KS",), "2026-04-09")
    assert traffar([it], b("KS", "2023-02-07", 32, "Granskning - IT-säkerhet", YTTRANDE.format("KS"))) == set()


def test_grundlaggande_granskning_svaras_av_det_granskade_organet():
    grund = [g(i, f"Grundläggande granskning 2025 {namn}", (o,), "2026-04-09")
             for i, (namn, o) in enumerate((("samhällsnämnden", "SAM"), ("kommunstyrelsen", "KS")), 1)]
    assert traffar(grund, b("SAM", "2026-06-17", 88, "Grundläggande granskning", YTTRANDE.format("SAM"))) == {(1, "SAM", 88)}


@pytest.mark.parametrize("behandling", [
    # SKOL 2025-11-06 § 107: en annan myndighets granskning.
    b("SKOL", "2025-11-06", 107, "Skolinspektionens granskning av grundskolans måluppfyllelse",
      "Skolnämnden beslutar\natt anta yttrandet och översända det till Skolinspektionen."),
    b("KS", "2026-02-24", 40, "Val av lekmannarevisorer", "Kommunstyrelsen beslutar\natt föreslå revisorer."),
    b("KF", "2026-02-23", 12, "Val av lekmannarevisor i Härnösandshus AB", "Kommunfullmäktige väljer revisor."),
    b("KF", "2026-04-27", 50, "Granskning av bokslut och årsredovisning", "att lägga svaret från revisionen till handlingarna"),
    b("KS", "2026-05-05", 66, "Ansvarsfrihet 2025 - begäran om yttrande över revisionsberättelsen", YTTRANDE.format("KS")),
    b("SAM", "2026-05-12", 95, "Detaljplan för Motorn 1, beslut om granskning", "att sända ut planförslaget för synpunkter"),
    b("SAM", "2026-05-12", 96, "Anmälan av ärenden för kännedom", "att lägga svar på revisionens granskning till handlingarna"),
])
def test_det_som_inte_ar_svar_till_revisionen(behandling):
    rapporter = [g(1, "Granskning av grundskolans måluppfyllelse", ("SKOL",), "2025-03-05"),
                 g(2, "Granskning av bokslut och årsredovisning per 2025-12-31", ("KS",), "2026-04-09")]
    assert forslag(rapporter, [], [behandling]) == ({}, [])


def test_svar_utan_rapport_blir_en_granskning_utan_rapport():
    """KS 2026-05-26 § 111-112. Svar på samma granskning samlas, och ärenden från före 2022 tas inte med."""
    ut, nya = forslag([g(1, IT, ("KS",), "2026-04-09")], [], [
        b("KS", "2026-05-26", 111, "Uppföljning granskning av systematiskt arbetsmiljöarbete", YTTRANDE.format("KS")),
        b("KS", "2026-05-26", 112, "Uppföljande granskning av bisysslor, kommunstyrelsen", YTTRANDE.format("KS")),
        b("SOC", "2026-06-25", 60, "Uppföljande granskning av bisysslor", YTTRANDE.format("SOC")),
        b("KS", "2022-02-08", 25, "Granskning av utbetalningsrutiner", YTTRANDE.format("KS"), ("2021-000466",)),
    ])
    assert ut == {}
    assert [(u.titel, u.typ, u.ar, len(u.behandlingar)) for u in nya] == [
        ("Uppföljning granskning av systematiskt arbetsmiljöarbete", "uppfoljande", 2026, 1),
        ("Uppföljande granskning av bisysslor", "uppfoljande", 2026, 2)]


# Förslagen, besluten och det läsaren ser

def test_forslag_beslut_och_lasarens_sida(database_url, google):
    a = app_med(database_url, google, protokoll=("KS", "SAM"))
    kor(a)
    f = kopplingar(a)
    deleg_ks, deleg_sam = f[(DELEGATION, "KS", "2025-01-21", 8)], f[(DELEGATION, "SAM", "2025-01-30", 8)]
    invest = f[(INVEST, "KS", "2026-02-24", 30)]
    assert (invest["grund"], invest["underlag"], invest["granskning"]["har_rapport"]) == (
        "rubrik", "investeringsprocessen", True)

    # Ett obekräftat förslag syns bara för redaktören: inte i listan, på granskningens sida eller på paragrafens.
    sid = invest["behandling"]["sammantrade"]["id"]
    paragraf = f"/api/sammantraden/{sid}/behandlingar/30"
    assert all(x["svar"] == [] for x in granskningar(a).values())
    assert rapportsida(a, INVEST)["svar"] == [] and a.get(paragraf).json()["revision"] == []
    assert all(x["har_rapport"] for x in granskningar(a).values())
    # Sidan säger att ett möjligt svar granskas, i stället för att inget svar har hittats.
    assert [(o["id"], o["granskas"]) for o in rapportsida(a, INVEST)["organ"]] == [("KS", True), ("SAM", False)]
    anonym = TestClient(a.app)
    assert anonym.get("/api/revision").status_code == 200
    assert anonym.get("/api/revision/kopplingar").status_code in (401, 403)
    assert anonym.post(f"/api/revision/kopplingar/{invest['id']}/beslut", json={"status": "bekraftad"}).status_code in (401, 403)

    # Bekräftat: svaret syns på alla tre ställena. Flera organ kan ha svarat på samma granskning.
    for k in (invest, deleg_ks, deleg_sam):
        besluta(a, k, "bekraftad")
    [svar] = rapportsida(a, INVEST)["svar"]
    assert (svar["sammantrade"]["id"], svar["paragraf"], svar["rubrik"]) == (
        sid, 30, "Yttrande - Granskning investeringsprocessen")
    assert svar["inledning"] == "Kommunstyrelsen beslutar" and svar["att_satser"][1] == "att översända yttrandet till revisionen."
    assert not any(o["granskas"] for o in rapportsida(a, INVEST)["organ"])
    assert [(s["sammantrade"]["organ"]["id"], s["paragraf"]) for s in granskningar(a)[DELEGATION]["svar"]] == [("KS", 8), ("SAM", 8)]
    assert a.get(paragraf).json()["revision"] == [
        {"id": granskningar(a)[INVEST]["id"], "titel": INVEST, "typ": "fordjupad", "ar": 2025,
         "typnamn": "Fördjupad granskning"}]

    # En ny körning rör inte besluten. Att ändra ett beslut kräver en motivering, som sparas i historiken.
    kor(a)
    assert len(kopplingar(a, "bekraftad")) == 3
    besluta(a, invest, "avvisad", vantat=422)
    k = besluta(a, invest, "avvisad", "Fel granskning")
    assert [(h["status"], h["motivering"]) for h in k["historik"]] == [("bekraftad", None), ("avvisad", "Fel granskning")]
    assert a.get(paragraf).json()["revision"] == []
    assert (INVEST, "KS", "2026-02-24", 30) not in kopplingar(a)
    assert a.post("/api/revision/kopplingar/99999/beslut", json={"status": "bekraftad"}).status_code == 404


def test_granskning_utan_rapport_visas_nar_den_ar_bekraftad(database_url, google):
    """Protokollen har svar på granskningen av investeringsprocessen, men rapporten saknas på sidan."""
    t = Sidor(utan_fil(SIDA, "Granskning av investeringsprocessen.pdf"))
    a = app_med(database_url, google, t, protokoll=("KS",))
    kor(a)
    [k] = [k for (_, _, datum, p), k in kopplingar(a).items() if (datum, p) == ("2026-02-24", 30)]
    assert (k["granskning"]["titel"], k["granskning"]["har_rapport"]) == ("Granskning investeringsprocessen", False)
    assert "Granskning investeringsprocessen" not in granskningar(a)
    assert a.get(f"/api/revision/{k['granskning']['id']}").status_code == 404

    besluta(a, k, "bekraftad")
    utan = rapportsida(a, "Granskning investeringsprocessen")
    assert (utan["har_rapport"], utan["rapport"], utan["ar"], len(utan["svar"])) == (False, None, 2026, 1)
    assert [o["id"] for o in utan["organ"]] == ["KS"]
    kor(a)
    assert granskningar(a)["Granskning investeringsprocessen"]["id"] == utan["id"]

    # Kommer rapporten föreslås kopplingen till den. När den bekräftas står svaret bara på ett ställe.
    t.sida = SIDA
    kor(a)
    ny = kopplingar(a)[(INVEST, "KS", "2026-02-24", 30)]
    besluta(a, ny, "bekraftad")
    assert len(granskningar(a)[INVEST]["svar"]) == 1
    assert "Granskning investeringsprocessen" not in granskningar(a)


def test_rapporterna_hittas_i_soket(database_url, google):
    a = app_med(database_url, google)
    kor(a)
    traff = a.get("/api/sok", params={"q": "konsultinköp", "typ": "revision"}).json()["traffar"][0]
    assert traff["typ"] == "revision" and traff["lank"] == f"/politik/revision/{granskningar(a)[KONSULT]['id']}"
    assert traff["dokument"].startswith("/api/revision/dokument/")
