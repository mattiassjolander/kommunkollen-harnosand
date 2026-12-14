"""Återremisser (#347): "remitteras åter", skälen för återremiss och förslag under Överläggning.

Facit är läst för hand i protokollen. Fixturerna är försättsblad, ärendelista och paragrafernas sidor ur kommunens PDF:er:
- ks-2026-05-26-urval.pdf: kommunstyrelsen §§ 91–94, 99, 100 och 103–105.
- ks-2026-09-29-par-141-urval.pdf, skol-2026-09-03-par-95-urval.pdf och kf-2025-12-15-par-161-urval.pdf.
Kommunfullmäktige 2026-06-15 och socialnämnden 2022-03-31 är inspelade hela.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

import httpx
import pytest
from conftest import Klient, skapa_app
from fastapi.testclient import TestClient
from test_protokollgranskning import TACKTA
from test_sammantradesplaner import kor

from app import db, protokollgranskning
from app.arenden import utfall
from app.aterkommande import handelse
from app.aterremiss import ar_aterremiss
from app.markningar import yrkanden_gar_isar
from app.motioner import utfall as motionsutfall
from app.protokoll import tolka_om
from app.protokolltolkning import Behandling, _skalets_text, tolka
from app.sources.base import Dokument, Hamtning

FIXTURER = Path(__file__).parent / "fixtures" / "protokoll"
INSPELNINGAR = Path(__file__).parent / "recordings" / "harnosand"

KS_MAJ = FIXTURER / "ks-2026-05-26-urval.pdf"
KS_SEPTEMBER = FIXTURER / "ks-2026-09-29-par-141-urval.pdf"
SKOL = FIXTURER / "skol-2026-09-03-par-95-urval.pdf"
SKOL_OKTOBER = FIXTURER / "skol-2026-10-01.pdf"
KF_2025 = FIXTURER / "kf-2025-12-15-par-161-urval.pdf"


def inspelad(namn: str) -> Path:
    [fil] = INSPELNINGAR.glob(f"*_{namn}.pdf")
    return fil


KF_JUNI = inspelad("Protokoll_kommunfullm_ktige_2026_06_15")
SOC = inspelad("Protokoll_Socialn_mnden_2022_03_31")
KS_JANUARI = inspelad("Protokoll_kommunstyrelsen_2026_01_20")


@pytest.fixture(scope="module")
def paragraf():
    tolkade: dict[Path, dict[int, Behandling]] = {}

    def hamta(fil: Path, nummer: int) -> Behandling:
        if fil not in tolkade:
            tolkade[fil] = {b.paragraf: b for b in tolka(fil.read_bytes()).behandlingar}
        return tolkade[fil][nummer]

    return hamta


# --- Återremissen ---


@pytest.mark.parametrize("text", [
    "Kommunstyrelsen beslutar att ärendet remitteras åter.",
    "Skolnämnden föreslår kommunstyrelsen besluta att ärendet remitteras åter till förvaltningen.",
    "Kommunstyrelsen remitterar ärendet åter.",
    "att remittera ärendet åter till förvaltningen",
    "att remittera\närendet åter",
    "att återremittera ärendet",
    "att ärendet återremitteras till kommunstyrelsen",
])
def test_aterremiss(text):
    assert ar_aterremiss(text)
    assert handelse(text) == "aterremiss"
    assert utfall(text) == {"typ": "aterremiss"}
    assert motionsutfall(text) == "aterremiss"


@pytest.mark.parametrize("text", [
    # KS 2022-01-18 § 4 och KF 2022-02-28 § 4, SKOL 2024-12-19 § 132.
    "att återremissens frågeställningar i och med detta ses som besvarade",
    "Skolnämnden beslutar att anta återremissvar som sitt eget.",
    "att remittera ärendet till nämnderna och åter ta upp det i maj",
    "att remittera förslaget till samhällsnämnden",
    "att ärendet som remitterades åter i maj avslutas",
    "",
    None,
])
def test_inte_aterremiss(text):
    assert not ar_aterremiss(text)
    assert handelse(text) is None


@pytest.mark.parametrize(("fil", "nummer"), [(KS_MAJ, 104), (KF_JUNI, 106), (KF_JUNI, 112), (SKOL, 95), (KF_2025, 161)])
def test_protokollens_aterremisser(paragraf, fil, nummer):
    beslut = paragraf(fil, nummer).beslut
    assert handelse(beslut) == "aterremiss"
    assert utfall(beslut) == {"typ": "aterremiss"}


@pytest.mark.parametrize("fil", ["Protokoll_kommunstyrelsen_2022_01_18", "Protokoll_kommunfullm_ktige_2022_02_28"])
def test_besvarad_aterremiss_ar_ingen_ny(paragraf, fil):
    b = paragraf(inspelad(fil), 4)
    assert "återremissens frågeställningar" in " ".join(b.beslut.split())
    assert handelse(b.beslut) is None
    assert b.skal == []


# --- Skälen ---


@pytest.mark.parametrize(("fil", "nummer", "personer", "borjar", "slutar"), [
    (KS_MAJ, 104, [("Knapp Britta Thyr", "MP")], "Vi önskar att ärendet kompletteras", "som uppstår då."),
    (SKOL, 95, [("Mattias Sjölander", "MP"), ("Karin Andersson", "M"), ("Ulla Bylund", "KD"), ("Gil Roitto", "MP"),
                ("Catharina Rosén", "C"), ("Sven-Erik Näslund", "SD"), ("Bengt Jansson", "L")],
     "Vi är positiv att lösa lokalfrågan", "aktörer och intressenter."),
    # "Återremissen ska resultera i:" utan namn på någon som lämnat skälet.
    (SOC, 18, [], "Återremissen ska resultera i:\n• En fullständig rapport", "relevant information."),
    (KF_JUNI, 106, [("Christina Lindberg", "C")], "Att återremittera ärendet för tillsätta", "en bred samsyn."),
    (KF_JUNI, 112, [("Per-Eric Norberg", "C")], "Att återremittera ärendet för att tydliggöra", "biotopskydd."),
])
def test_skalet_och_vem_som_lamnade_det(paragraf, fil, nummer, personer, borjar, slutar):
    b = paragraf(fil, nummer)
    [s] = b.skal
    assert s.personer == personer
    assert s.text.startswith(borjar) and s.text.endswith(slutar), s.text
    # Skälet är inte en del av beslutet.
    assert borjar not in b.beslut and "Skäl för återremiss" not in b.beslut


def test_numrerade_skal_star_pa_egna_rader(paragraf):
    [s] = paragraf(KS_MAJ, 104).skal
    rader = s.text.split("\n")
    assert [r[:2] for r in rader[1:]] == ["1.", "2.", "3."]
    # "att-sats 5" och årtalet i texten är inga nya punkter.
    assert "att-sats 5" in rader[1] and "1978-01-01" in rader[2]


def test_tva_personer_lamnar_var_sitt_skal(paragraf):
    skal = paragraf(KF_2025, 161).skal
    assert [s.personer for s in skal] == [[("Glenn Sehlin", "SD")], [("Carl-Fredrik Edgren", "V")]]
    assert all(s.text.startswith("Att under p.") for s in skal)
    assert len(skal[0].text.split("\n")) == 2


def test_inget_skal_utan_beslut_om_aterremiss(paragraf):
    # KS § 99: yrkandet om återremiss föll. KF 2026-06-15 har också en motivering till en återremiss som föll.
    assert paragraf(KS_MAJ, 99).skal == []
    med_skal = {b.paragraf for b in tolka(KF_JUNI.read_bytes()).behandlingar if b.skal}
    assert med_skal == {106, 112}


def test_skalets_text_slutar_fore_nasta_avsnitt():
    assert _skalets_text("Underlaget räcker inte.\n\n• En ny kalkyl.\n• En tidplan\nför bygget.") == (
        "Underlaget räcker inte.\n• En ny kalkyl.\n• En tidplan för bygget.")


# --- Överläggning ---


@pytest.mark.parametrize(("fil", "nummer", "personer", "prop", "isar"), [
    (KS_MAJ, 91, [1, 2], "Ordförande ställer förslagen", True),
    (KS_MAJ, 92, [2, 1, 1], "Ordförande konstaterar att det finns tre förslag", True),
    (KS_MAJ, 93, [1, 3], "Ordförande konstaterar att det finns två förslag", True),
    (KS_MAJ, 94, [1, 2], "Ordförande ställer förslagen", True),
    (KS_MAJ, 99, [1, 1, 2], "Ordförande ställer förslagen", True),
    (KS_MAJ, 100, [3], "Ordförande konstaterar att det finns ett förslag", False),
    (KS_MAJ, 103, [1, 2], "Ordförande konstaterar att det finns ett förslag", False),
    (KS_MAJ, 104, [1, 4], "Ordförande konstaterar att det finns ett förslag", False),
    (KS_MAJ, 105, [1], "Ordförande konstaterar att det finns ett förslag", False),
    (KF_JUNI, 110, [1, 4], "Ordförande konstaterar att det finns ett förslag", False),
    (KS_SEPTEMBER, 141, [1, 2], None, False),
])
def test_forslag_under_overlaggning_ar_yrkanden(paragraf, fil, nummer, personer, prop, isar):
    b = paragraf(fil, nummer)
    assert [len(y.personer) for y in b.yrkanden] == personer
    if prop:
        assert b.propositionsordning.startswith(prop)
    else:
        assert b.propositionsordning is None
    assert yrkanden_gar_isar([y.text for y in b.yrkanden]) is isar
    # Protokollsfoten och ordförandens rader hör inte till något yrkande.
    for y in b.yrkanden:
        assert "Ordförande ställer" not in y.text and "Ordförande konstaterar" not in y.text
        assert "SAMMANTRÄDESPROTOKOLL" not in y.text.upper() and "HÄRNÖSANDS KOMMUN\n" not in y.text.upper()


def test_yrkandet_om_aterremiss_i_overlaggningen(paragraf):
    y = paragraf(KS_MAJ, 104).yrkanden
    assert y[0].personer == [("Jonas Bergström", "S")]
    assert y[0].text == "Jonas Bergström (S) föreslår att kommunstyrelsen remitterar ärendet åter till förvaltningen."
    assert [p for _, p in y[1].personer] == ["C", "M", "SD", "V"]


@pytest.mark.parametrize(("fil", "nummer"), [
    ("Protokoll_kommunfullm_ktige_2026_05_25", 100),
    *(("Kommunfullm_ktige_2026_10_26_Protokoll_1100", p) for p in (139, 140, 142, 143, 144)),
])
def test_overlaggning_utan_forslag_ger_inga_yrkanden(paragraf, fil, nummer):
    b = paragraf(inspelad(fil), nummer)
    assert b.yrkanden == []
    assert b.propositionsordning is None


# --- Hela vägen genom API:t ---


class Kalla:
    """Protokollen i `dokument`, som (organ, fil)."""

    id = "test-aterremiss"
    titel = "Protokoll (test)"
    url = "https://harnosand.se"
    anrop_per_sekund = None

    def __init__(self, *dokument: tuple[str, str, Path]) -> None:
        self.dokument = dokument

    def hamta(self, client: httpx.Client, sedan: datetime | None) -> Hamtning:
        return Hamtning(dokument=[
            Dokument(f"https://harnosand.se/download/x/{namn}", namn, "protokoll", organ, fil.read_bytes())
            for organ, namn, fil in self.dokument])


PROTOKOLL = [
    ("KS", "Protokoll kommunstyrelsen 2026-01-20.pdf", KS_JANUARI),
    ("KS", "Protokoll kommunstyrelsen 2026-05-26.pdf", KS_MAJ),
    ("SKOL", "Protokoll skolnämnden 2026-09-03.pdf", SKOL),
    ("SKOL", "Protokoll skolnämnden 2026-10-01.pdf", SKOL_OKTOBER),
]


@pytest.fixture
def api(database_url: str, google) -> TestClient:
    a = Klient(skapa_app(database_url, google, kallor=[Kalla(*PROTOKOLL)], anonym_lasning=True))
    kor(a)
    a.post("/api/auth/logga-ut")
    return a


def sid(api, organ: str, datum: str) -> int:
    [s] = [s for s in api.get("/api/sammantraden", params={"organ": organ}).json() if s["datum"] == datum]
    return s["id"]


def behandling(api, organ: str, datum: str, nummer: int) -> dict:
    svar = api.get(f"/api/sammantraden/{sid(api, organ, datum)}/behandlingar/{nummer}")
    assert svar.status_code == 200, svar.text
    return svar.json()


def test_skalet_i_api_markningen_tidslinjen_och_sokningen(api):
    b = behandling(api, "KS", "2026-05-26", 104)
    [s] = b["aterremisskal"]
    assert s["text"].startswith("Vi önskar att ärendet kompletteras")
    [p] = s["personer"]
    assert (p["namn"], p["parti"]) == ("Knapp Britta Thyr", "MP")
    assert p["ledamot_id"] is not None
    assert "kompletteras" not in b["beslut"]
    assert "aterremitterad" in [m["id"] for m in b["markningar"]]
    # En paragraf utan skäl har en tom lista.
    assert behandling(api, "KS", "2026-05-26", 99)["aterremisskal"] == []
    # Sammanställningen och I korthet.
    sammantradet = api.get(f"/api/sammantraden/{sid(api, 'KS', '2026-05-26')}").json()
    rader = {r["paragraf"]: r for r in sammantradet["sammanstallning"]["i_korthet"]["rader"]}
    assert rader[104]["aterremitterad"]

    # Ordet finns bara i skälet, och sökningen hittar paragrafen.
    svar = api.get("/api/sok", params={"q": "stiftelsebildaren"}).json()
    assert f"/politik/sammantraden/{b['sammantrade']['id']}/paragraf/104" in str(svar)


def test_omtolkningen_behaller_skalen_och_granskningen(api, database_url):
    s = sid(api, "KS", "2026-05-26")
    fore = behandling(api, "KS", "2026-05-26", 104)["aterremisskal"]
    api.post("/api/auth/test/redaktor")
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 200
    with db.connect(database_url) as conn:
        tolka_om(conn, datetime.now(timezone.utc))
    assert behandling(api, "KS", "2026-05-26", 104)["aterremisskal"] == fore
    assert api.get(f"/api/sammantraden/{s}/granskning").json()["gallande"] is not None


@pytest.mark.parametrize("skal_ingar", [False, True])
def test_ett_nytt_skal_avslutar_inte_en_aldre_granskning(api, database_url, skal_ingar):
    """Skälen fanns inte när de äldre granskningarna gjordes. En granskning som omfattar dem upphör när de ändras."""
    s = sid(api, "KS", "2026-05-26")
    api.post("/api/auth/test/redaktor")
    with db.connect(database_url) as conn:
        conn.execute("DELETE FROM aterremisskal")
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 200
    with db.connect(database_url) as conn:
        conn.execute("UPDATE protokollgranskning SET skal_ingar = %s, fingeravtryck = %s WHERE sammantrade_id = %s",
                     (skal_ingar, protokollgranskning.fingeravtryck(conn, s, skal=skal_ingar), s))
        tolka_om(conn, datetime.now(timezone.utc))
    assert (api.get(f"/api/sammantraden/{s}/granskning").json()["gallande"] is None) is skal_ingar


def test_skalens_kolumner_tacks_av_fingeravtrycket(api, database_url):
    assert "aterremisskal" not in TACKTA  # räknas bara med för nya granskningar
    with db.connect(database_url) as conn:
        kolumner = {r["column_name"] for r in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = 'aterremisskal'")}
    assert kolumner - {"id", "behandling_id"} == {"ordning", "text", "personer"}


def test_datum_soker_utan_soktext(api):
    svar = api.get("/api/behandlingar", params={"datum": "2026-09-03"}).json()
    assert [(t["sammantrade"]["organ"]["id"], t["paragraf"]) for t in svar["traffar"]] == [("SKOL", 95)]
    svar = api.get("/api/behandlingar", params={"q": "museiverksamhet", "organ": "KS", "datum": "2026-01-20"}).json()
    assert [t["paragraf"] for t in svar["traffar"]] == [14]
    assert api.get("/api/behandlingar").status_code == 422
    assert api.get("/api/behandlingar", params={"datum": date(2020, 1, 1).isoformat()}).json()["antal"] == 0
