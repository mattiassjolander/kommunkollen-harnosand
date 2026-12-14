"""Ärenden kopplas på rubriken, som förslag, och för hand av en redaktör (#347, ADR-0002 och ADR-0003)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from test_aterremiss import api, behandling, sid  # noqa: F401
from test_motionstitel import beh

from app import db
from app.arenden import _forslag_till_kopplingar, koppla, rubriknyckel
from app.protokoll import tolka_om

MUSEET = "Översyn museiverksamhet"


def regler(*b, beslutade=None):
    ut = _forslag_till_kopplingar({x.nyckel: x for x in b}, beslutade)
    return {par: (grund, status) for par, (grund, _, status) in ut.items()}


# --- Regeln rubrik ---


def test_samma_rubrik_ger_ett_forslag_och_aldrig_en_automatisk_koppling():
    jan = beh((1, 14), "KS", "2026-01-20", MUSEET, ["2026-000012"])
    maj = beh((2, 104), "KS", "2026-05-26", "översyn  museiverksamhet.", ["KS/2026-304"])
    assert regler(jan, maj) == {((1, 14), (2, 104)): ("rubrik", "forslag")}
    assert rubriknyckel(jan.rubrik) == rubriknyckel(maj.rubrik)
    assert rubriknyckel("Översyn av museiverksamhet") != rubriknyckel(MUSEET)


@pytest.mark.parametrize("rubrik", [
    "Översyn museiverksamhet", "Anpassning och utbyggnation av Brännaskolan", "Detaljplan för del av Fastlandet 2:64",
    "Revidering av kommunstyrelsens delegationsordning 2023–2026", "Kompletterande svar på frågor från revisionen",
    "Uppföljning av tidigare granskning av hemtjänst",
])
def test_rubrikerna_i_facit_raknas_inte_som_aterkommande(rubrik):
    assert len(regler(beh((1, 1), "KS", "2026-02-01", rubrik), beh((2, 1), "KS", "2026-06-01", rubrik))) == 1


def test_uppat_genom_organen_men_inte_nedat_eller_till_en_annan_namnd():
    def par(fran, till):
        return regler(beh((1, 1), fran, "2026-03-01", "Detaljplan för Fastlandet"),
                      beh((2, 1), till, "2026-05-01", "Detaljplan för Fastlandet"))

    for fran, till in (("SAM", "KS"), ("SAM", "KF"), ("KS", "KF"), ("SAM", "SAM")):
        assert par(fran, till) == {((1, 1), (2, 1)): ("rubrik", "forslag")}, (fran, till)
    for fran, till in (("KF", "KS"), ("KS", "SAM"), ("SKOL", "SAM")):
        assert par(fran, till) == {}, (fran, till)


@pytest.mark.parametrize(("datum", "antal"), [("2026-05-26", 1), ("2026-05-27", 0)])
def test_hogst_tolv_manader(datum, antal):
    assert len(regler(beh((1, 1), "KS", "2025-05-26", MUSEET), beh((2, 1), "KS", datum, MUSEET))) == antal


def test_tva_paragrafer_pa_samma_sammantrade_foreslas_inte():
    assert regler(beh((1, 1), "KS", "2026-05-26", MUSEET), beh((1, 2), "KS", "2026-05-26", MUSEET)) == {}


@pytest.mark.parametrize("rubrik", [
    "Meddelanden", "Delårsrapport 2026", "Val av justerare", "Budgetuppföljning", "Sammanträdestider 2027",
    "Ej verkställda gynnande beslut", "Verksamhetsberättelse", "Ansvarsfrihet", "Planeringsförutsättningar", "",
    # Rubriker som inte säger vilket ärende det är: SAM 2025-03-27 § 44 och KF 2026-09-28 § 136.
    "Ärendet publiceras inte.", "Inkomna motioner",
])
def test_rubriker_som_aterkommer_av_sig_sjalva(rubrik):
    assert regler(beh((1, 1), "KS", "2026-01-20", rubrik), beh((2, 1), "KS", "2026-03-20", rubrik)) == {}


def test_en_rubrik_vid_sex_sammantraden_i_ett_organ_ar_staende():
    def gar(antal):
        return regler(*(beh((i, 1), "SAM", f"2026-{i:02}-10", "Aktuellt från förvaltningen") for i in range(1, antal + 1)))

    assert len(gar(5)) >= 1
    assert gar(6) == {}


def test_ett_staende_diarienummer_ger_inget_forslag():
    staende = [beh((i, 1), "KS", f"2026-{i:02}-10", f"Rapport {i}", ["2026-000001"]) for i in range(1, 7)]
    staende[4].rubrik = staende[5].rubrik = "Läget i kommunen"
    assert regler(*staende) == {}


def test_redan_samma_arende_och_ett_forslag_per_par_av_arenden():
    # Januari och mars hör ihop genom diarienumret. Maj får ett enda förslag, från den senaste behandlingen.
    jan = beh((1, 1), "KS", "2026-01-20", MUSEET, ["KS/2026-12"])
    mars = beh((2, 1), "KS", "2026-03-20", MUSEET, ["KS/2026-12"])
    maj = beh((3, 1), "KS", "2026-05-26", MUSEET, ["KS/2026-304"])
    juni = beh((4, 1), "KF", "2026-06-15", MUSEET, ["KS/2026-304"])
    assert regler(jan, mars, maj, juni) == {
        ((1, 1), (2, 1)): ("diarienummer", "automatisk"),
        ((3, 1), (4, 1)): ("diarienummer", "automatisk"),
        ((2, 1), (3, 1)): ("rubrik", "forslag"),
    }
    # En avvisad koppling mellan ärendena ger inget nytt förslag, och en bekräftad gör dem till samma ärende.
    for status in ("avvisad", "bekraftad", "forslag"):
        assert ("rubrik", "forslag") not in regler(
            jan, mars, maj, juni, beslutade={((1, 1), (4, 1)): status}).values(), status


# --- Genom API:t, med de riktiga protokollen ---


def logga_in(api, roll: str | None):  # noqa: F811
    api.post("/api/auth/logga-ut")
    if roll:
        assert api.post(f"/api/auth/test/{roll}").status_code == 200


def ref(api, organ, datum, paragraf) -> dict:  # noqa: F811
    return {"sammantrade_id": sid(api, organ, datum), "paragraf": paragraf}


def for_hand(api, fran, till, motivering="Samma fråga enligt tjänsteskrivelsen."):  # noqa: F811
    return api.post("/api/kopplingar", json={"fran": fran, "till": till, "motivering": motivering})


def kopplingar(api, status: str) -> list[dict]:  # noqa: F811
    logga_in(api, "redaktor")
    return api.get("/api/kopplingar", params={"status": status}).json()


def test_museet_och_brannaskolan_foreslas_i_kon(api):  # noqa: F811
    ko = {(k["fran"]["sammantrade"]["datum"], k["fran"]["paragraf"], k["till"]["sammantrade"]["datum"],
           k["till"]["paragraf"]): k for k in kopplingar(api, "forslag") if k["grund"] == "rubrik"}
    assert set(ko) == {("2026-01-20", 14, "2026-05-26", 104), ("2026-09-03", 95, "2026-10-01", 103)}
    museet = ko["2026-01-20", 14, "2026-05-26", 104]
    assert museet["underlag"] == MUSEET
    # Ett förslag ändrar inte ärendet förrän redaktören bekräftar det.
    assert behandling(api, "KS", "2026-05-26", 104)["arende"]["antal_behandlingar"] == 1
    assert api.post(f"/api/kopplingar/{museet['id']}/bekraftelse").status_code == 200
    arende = behandling(api, "KS", "2026-05-26", 104)["arende"]
    assert [(s["sammantrade"]["datum"], s["utfall"]["typ"]) for s in arende["vag"]][1] == ("2026-05-26", "aterremiss")


def test_koppla_for_hand_bekraftas_direkt_med_motivering_och_historik(api, database_url):  # noqa: F811
    skol, ks = ref(api, "SKOL", "2026-09-03", 95), ref(api, "KS", "2026-05-26", 94)
    logga_in(api, "redaktor")
    svar = for_hand(api, skol, ks, "  Lokalerna är samma fråga.  ")
    assert svar.status_code == 200, svar.text
    k = svar.json()
    # Den tidigare behandlingen står först, oavsett ordningen i anropet.
    assert (k["fran"]["paragraf"], k["till"]["paragraf"]) == (94, 95)
    assert (k["grund"], k["status"], k["underlag"]) == ("manuell", "bekraftad", "")
    [h] = k["historik"]
    assert (h["status"], h["motivering"]) == ("bekraftad", "Lokalerna är samma fråga.")
    assert behandling(api, "SKOL", "2026-09-03", 95)["arende"]["antal_behandlingar"] == 2
    assert [x["id"] for x in kopplingar(api, "bekraftad")] == [k["id"]]

    # Den ligger kvar när kopplingarna räknas om och protokollen tolkas om.
    with db.connect(database_url) as conn:
        koppla(conn)
        tolka_om(conn, datetime.now(timezone.utc))
        assert koppla(conn)
    [kvar] = kopplingar(api, "bekraftad")
    assert (kvar["id"], kvar["grund"], len(kvar["historik"])) == (k["id"], "manuell", 1)

    # Beslutet kan ändras under Redaktion › Kopplingar, med motivering, och historiken växer.
    assert api.post(f"/api/kopplingar/{k['id']}/beslut", json={"status": "avvisad"}).status_code == 422
    svar = api.post(f"/api/kopplingar/{k['id']}/beslut", json={"status": "avvisad", "motivering": "Fel skola."})
    assert svar.status_code == 200, svar.text
    assert [h["status"] for h in svar.json()["historik"]] == ["bekraftad", "avvisad"]
    assert behandling(api, "SKOL", "2026-09-03", 95)["arende"]["antal_behandlingar"] == 1
    # Att koppla paret igen bekräftar samma koppling.
    svar = for_hand(api, ks, skol)
    assert (svar.json()["id"], len(svar.json()["historik"])) == (k["id"], 3)

    # Tillbaka som förslag ligger den kvar i kön, fast ingen regel ger den.
    api.post(f"/api/kopplingar/{k['id']}/beslut", json={"status": "forslag", "motivering": "Oklart."})
    with db.connect(database_url) as conn:
        koppla(conn)
    assert k["id"] in [x["id"] for x in kopplingar(api, "forslag")]


def test_ett_befintligt_forslag_bekraftas_i_stallet(api):  # noqa: F811
    [forslag] = [k for k in kopplingar(api, "forslag") if k["grund"] == "rubrik" and k["till"]["paragraf"] == 104]
    svar = for_hand(api, ref(api, "KS", "2026-05-26", 104), ref(api, "KS", "2026-01-20", 14))
    assert svar.status_code == 200, svar.text
    k = svar.json()
    assert (k["id"], k["grund"], k["status"]) == (forslag["id"], "rubrik", "bekraftad")
    assert k["historik"][0]["motivering"] == "Samma fråga enligt tjänsteskrivelsen."


def test_vad_som_inte_gar_att_koppla(api):  # noqa: F811
    ks, skol = ref(api, "KS", "2026-05-26", 94), ref(api, "SKOL", "2026-09-03", 95)
    assert for_hand(api, ks, skol).status_code == 401
    for roll in ("lasare", "utgivare"):
        logga_in(api, roll)
        assert for_hand(api, ks, skol).status_code == 403, roll
    logga_in(api, "redaktor")
    for motivering in ("", "   ", None):
        svar = for_hand(api, ks, skol, motivering)
        assert (svar.status_code, svar.json()["detail"]) == (422, "Ange varför behandlingarna hör till samma ärende")
    assert for_hand(api, ks, ks).status_code == 422
    assert for_hand(api, ks, {**skol, "paragraf": 9999}).status_code == 404
    assert for_hand(api, ks, {"paragraf": 95}).status_code == 422
    # En samlingspunkt kopplas aldrig.
    januari = sid(api, "KS", "2026-01-20")
    samling = next(b["paragraf"] for b in api.get(f"/api/sammantraden/{januari}").json()["behandlingar"]
                   if b["rubrik"].lower().startswith(("delegationsbeslut", "meddelanden", "ärenden för kännedom")))
    svar = for_hand(api, ks, {"sammantrade_id": januari, "paragraf": samling})
    assert svar.status_code == 422 and "samlingspunkt" in svar.json()["detail"]
    # Två behandlingar som redan hör till samma ärende.
    assert for_hand(api, ks, skol).status_code == 200
    svar = for_hand(api, skol, ks)
    assert (svar.status_code, svar.json()["detail"]) == (422, "Behandlingarna hör redan till samma ärende")


