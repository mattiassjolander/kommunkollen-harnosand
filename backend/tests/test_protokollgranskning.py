"""Granskade protokoll (#176).

En redaktör eller utgivare markerar ett helt protokoll som granskat, och läsaren ser datumet. Granskningen
upphör om en omtolkning ändrar någon uppgift, och kan tas tillbaka med en motivering. Rättelser som inte är
publicerade spärrar granskningen. Insamlingen körs mot kommunfullmäktiges protokoll för 2026 (inspelade).
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from test_rattelser import api, logga_in, sammantrade_id, skapa  # noqa: F401 (fixturen api)

from app import aterstall_granskningar, db, kalender, protokollgranskning
from app import tolka_om as kommandot
from app.protokoll import tolka_om

DATUM = "2026-06-15"


def granskad_for_lasaren(api, s: int):
    logga_in(api, None)
    lista = next(x for x in api.get("/api/sammantraden?organ=KF").json() if x["id"] == s)
    sidan = api.get(f"/api/sammantraden/{s}").json()
    paragraf = sidan["behandlingar"][0]["paragraf"]
    behandling = api.get(f"/api/sammantraden/{s}/behandlingar/{paragraf}").json()
    assert lista["granskad"] == sidan["granskad"] == behandling["sammantrade"]["granskad"]
    return sidan["granskad"]


def test_redaktionen_granskar_och_lasaren_ser_datumet(api):
    s = sammantrade_id(api, DATUM)
    assert granskad_for_lasaren(api, s) is None

    # Bara redaktörer och utgivare granskar.
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 401
    assert api.get(f"/api/sammantraden/{s}/granskning").status_code == 401
    logga_in(api, "lasare")
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 403
    assert api.get(f"/api/sammantraden/{s}/granskning").status_code == 403
    assert api.post(f"/api/sammantraden/{s}/granskning/aterkallelse", json={"motivering": "x"}).status_code == 403

    # En person räcker, också en utgivare.
    logga_in(api, "utgivare")
    fore = api.get(f"/api/sammantraden/{s}/granskning").json()
    assert (fore["gallande"], fore["kan_granskas"], fore["logg"]) == (None, True, [])
    svar = api.post(f"/api/sammantraden/{s}/granskning")
    assert svar.status_code == 200, svar.text
    g = svar.json()
    assert (g["gallande"]["status"], g["gallande"]["granskad_av"]) == ("gallande", "test-utgivare@kommunkollen.test")
    assert g["kan_granskas"] is False
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 409

    # Läsaren ser datumet men inte vem som granskade.
    datum = granskad_for_lasaren(api, s)
    assert datum == datetime.fromisoformat(g["gallande"]["granskad"]).astimezone(kalender.TZ).date().isoformat()
    assert "granskad_av" not in str(api.get(f"/api/sammantraden/{s}").json())


def test_oppna_rattelser_sparrar_och_avvikelser_varnar(api):
    s = sammantrade_id(api, DATUM)
    logga_in(api, "redaktor")
    r = skapa(api, sammantrade_id=s, objekt="behandling", paragraf=109, falt="beslut", nytt="Antas.",
              motivering="Sidan 12.")
    g = api.get(f"/api/sammantraden/{s}/granskning").json()
    assert g["kan_granskas"] is False
    assert [x["id"] for x in g["oppna_rattelser"]] == [r["id"]]
    svar = api.post(f"/api/sammantraden/{s}/granskning")
    assert svar.status_code == 409
    assert "rättelser som inte är publicerade" in svar.json()["detail"]

    # En granskad rättelse väntar på publicering och spärrar också.
    logga_in(api, "utgivare")
    assert api.post(f"/api/rattelser/{r['id']}/granskning").status_code == 200
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 409
    assert api.post(f"/api/rattelser/{r['id']}/publicering").status_code == 200

    # Avvikelserna stoppar inte granskningen.
    logga_in(api, "redaktor")
    g = api.get(f"/api/sammantraden/{s}/granskning").json()
    assert isinstance(g["avvikelser"], list)
    assert g["kan_granskas"] is True
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 200


def test_en_omtolkning_utan_andringar_behaller_granskningen(api, database_url):
    s = sammantrade_id(api, DATUM)
    logga_in(api, "redaktor")
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 200
    with db.connect(database_url) as conn:
        fore = protokollgranskning.fingeravtryck(conn, s, skal=True)
        tolka_om(conn, datetime.now(timezone.utc))
        assert protokollgranskning.fingeravtryck(conn, s, skal=True) == fore
    g = api.get(f"/api/sammantraden/{s}/granskning").json()
    assert g["gallande"] is not None
    assert g["andrad_efter_granskning"] is False
    assert granskad_for_lasaren(api, s) is not None


def test_en_omtolkning_som_andrar_en_uppgift_tar_bort_granskningen(api, database_url):
    s = sammantrade_id(api, DATUM)
    # Tolkningen vid granskningen hade en annan rubrik för § 109 än den nuvarande tolkningen ger.
    with db.connect(database_url) as conn:
        conn.execute("UPDATE behandling SET rubrik = 'En äldre tolkning' WHERE sammantrade_id = %s AND paragraf = 109",
                     (s,))
    logga_in(api, "redaktor")
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 200
    with db.connect(database_url) as conn:
        tolka_om(conn, datetime.now(timezone.utc))

    g = api.get(f"/api/sammantraden/{s}/granskning").json()
    assert g["gallande"] is None
    assert g["andrad_efter_granskning"] is True
    assert [x["status"] for x in g["logg"]] == ["andrad"]
    assert g["logg"][0]["andrad"] is not None
    assert granskad_for_lasaren(api, s) is None

    # Protokollet kan granskas igen, och då gäller den nya tolkningen.
    logga_in(api, "redaktor")
    g = api.post(f"/api/sammantraden/{s}/granskning").json()
    assert g["andrad_efter_granskning"] is False
    assert [x["status"] for x in g["logg"]] == ["gallande", "andrad"]


def test_granskningen_tas_tillbaka_med_motivering_och_loggas(api):
    s = sammantrade_id(api, DATUM)
    logga_in(api, "redaktor")
    assert api.post(f"/api/sammantraden/{s}/granskning/aterkallelse", json={"motivering": "x"}).status_code == 409
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 200

    # En annan person kan ta tillbaka granskningen, men bara med en motivering.
    logga_in(api, "utgivare")
    utan = api.post(f"/api/sammantraden/{s}/granskning/aterkallelse", json={"motivering": "  "})
    assert utan.status_code == 422
    g = api.post(f"/api/sammantraden/{s}/granskning/aterkallelse",
                 json={"motivering": "Närvarolistan stämmer inte med sidan 2."}).json()
    assert g["gallande"] is None
    assert g["andrad_efter_granskning"] is False
    [rad] = g["logg"]
    assert (rad["status"], rad["granskad_av"], rad["aterkallad_av"], rad["aterkallelse"]) == (
        "aterkallad", "test-redaktor@kommunkollen.test", "test-utgivare@kommunkollen.test",
        "Närvarolistan stämmer inte med sidan 2.")
    assert rad["granskad"] is not None and rad["aterkallad"] is not None
    assert granskad_for_lasaren(api, s) is None
    logga_in(api, "utgivare")
    assert api.get(f"/api/sammantraden/{s}/granskning").json()["kan_granskas"] is True


def test_okant_sammantrade(api):
    logga_in(api, "redaktor")
    assert api.get("/api/sammantraden/999999/granskning").status_code == 404
    assert api.post("/api/sammantraden/999999/granskning").status_code == 404


# Kolumnerna som fingeravtrycket täcker, utom id:n. En kolumn som läggs till i någon av tabellerna ändrar annars
# fingeravtrycket för alla protokoll, och då upphör alla granskningar vid nästa omtolkning, som med olasta_tabeller
# (#321). Faller testet: undanta den nya kolumnen i protokollgranskning._DELAR. Ska den ingå måste de gällande
# granskningarnas fingeravtryck räknas om i samma ändring.
TACKTA = {
    "sittning": {"ordning", "plats", "starttid", "sluttid", "paragrafer", "delegation"},
    "narvaro": {"ordning", "namn", "parti", "roll", "kategori", "tjanstgor_for", "tjanstgor_for_parti", "paragrafer",
                "jav", "tom_plats"},
    "behandling": {"ordning", "paragraf", "rubrik", "diarienummer", "beslut", "propositionsordning", "motionarer",
                   "rubrik_ur_arendelistan", "paragraftext", "dokument_id"},
    "yrkande": {"ordning", "text", "personer"},
    "reservation": {"ordning", "text", "personer", "partier"},
    "hanvisning": {"ordning", "organ", "datum", "paragraf", "text"},
    "votering": {"ordning", "ja_forslag", "nej_forslag", "ja", "nej", "avstar", "franvarande", "resultat", "vinnare"},
    "rost": {"ordning", "namn", "parti", "rost", "ersatt", "ersatt_parti"},
}


def test_en_ny_kolumn_andrar_inte_fingeravtrycket(api, database_url):
    with db.connect(database_url) as conn:
        for tabell, sql in protokollgranskning._DELAR.items():
            if "to_jsonb(x)" not in sql:
                continue  # räknar upp sina uppgifter
            kolumner = {r["column_name"] for r in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = %s", (tabell,))}
            assert kolumner - set(re.findall(r"- '(\w+)'", sql)) == TACKTA[tabell], tabell


def _aldre_fingeravtryck(database_url, s: int, *, med_olasta: bool) -> str:
    """Fingeravtrycket som det räknades före #321, eller mellan #321 och rättelsen (med kolumnen)."""
    med = protokollgranskning._DELAR["behandling"].replace(" - 'olasta_tabeller'", "")
    utan = med.replace("- 'sammantrade_id'", "- 'sammantrade_id' - 'olasta_tabeller'")
    with db.connect(database_url) as conn:
        return protokollgranskning._rakna(
            conn, s, {**protokollgranskning._DELAR, "behandling": med if med_olasta else utan})


def _granska(api, database_url, *, med_olasta: bool) -> int:
    """Ett protokoll som granskades med ett äldre fingeravtryck."""
    s = sammantrade_id(api, DATUM)
    logga_in(api, "redaktor")
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 200
    avtryck = _aldre_fingeravtryck(database_url, s, med_olasta=med_olasta)
    with db.connect(database_url) as conn:
        conn.execute("UPDATE protokollgranskning SET fingeravtryck = %s, skal_ingar = false WHERE sammantrade_id = %s",
                     (avtryck, s))
    return s


def _avsluta(database_url, s: int) -> None:
    with db.connect(database_url) as conn:
        conn.execute("UPDATE protokollgranskning SET status = 'andrad', andrad = now() WHERE sammantrade_id = %s", (s,))


def _kor(monkeypatch, capsys, database_url, modul, *arg: str) -> str:
    monkeypatch.setenv("DATABASE_URL", database_url)
    capsys.readouterr()
    modul.main(list(arg))
    return capsys.readouterr().out


def test_en_granskning_fran_fore_olasta_tabeller_ligger_kvar(api, database_url):
    s = _granska(api, database_url, med_olasta=False)
    with db.connect(database_url) as conn:
        tolka_om(conn, datetime.now(timezone.utc))
    assert api.get(f"/api/sammantraden/{s}/granskning").json()["gallande"] is not None


def test_en_granskning_som_upphorde_i_onodan_aterstalls(api, database_url, monkeypatch, capsys):
    s = _granska(api, database_url, med_olasta=False)
    fore = api.get(f"/api/sammantraden/{s}/granskning").json()["gallande"]
    _avsluta(database_url, s)

    # Utan --utfor sparas inget.
    ut = _kor(monkeypatch, capsys, database_url, aterstall_granskningar)
    assert f"KF {DATUM}" in ut and "1 granskningar kan återställas" in ut and "@" not in ut
    assert granskad_for_lasaren(api, s) is None

    ut = _kor(monkeypatch, capsys, database_url, aterstall_granskningar, "--utfor")
    assert "1 granskningar återställdes" in ut
    logga_in(api, "redaktor")
    g = api.get(f"/api/sammantraden/{s}/granskning").json()
    assert g["gallande"] == fore
    assert g["andrad_efter_granskning"] is False
    assert granskad_for_lasaren(api, s) is not None

    # En gång till ändrar inget, och granskningen klarar nästa omtolkning.
    assert "0 granskningar återställdes" in _kor(monkeypatch, capsys, database_url, aterstall_granskningar, "--utfor")
    with db.connect(database_url) as conn:
        tolka_om(conn, datetime.now(timezone.utc))
    assert granskad_for_lasaren(api, s) is not None


def test_en_granskning_dar_tolkningen_har_andrats_aterstalls_inte(api, database_url, monkeypatch, capsys):
    s = _granska(api, database_url, med_olasta=False)
    _avsluta(database_url, s)
    with db.connect(database_url) as conn:
        conn.execute("UPDATE behandling SET beslut = 'Ett annat beslut' WHERE sammantrade_id = %s AND paragraf = 109",
                     (s,))
    ut = _kor(monkeypatch, capsys, database_url, aterstall_granskningar, "--utfor")
    assert "0 granskningar återställdes" in ut
    assert f"KF {DATUM}: tolkningen har ändrats" in ut
    assert granskad_for_lasaren(api, s) is None


def test_en_senare_granskning_ersatts_inte(api, database_url, monkeypatch, capsys):
    """Har redaktionen granskat protokollet igen, eller tagit tillbaka den granskningen, gäller det senaste."""
    s = _granska(api, database_url, med_olasta=False)
    _avsluta(database_url, s)
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 200
    assert "0 granskningar återställdes" in _kor(monkeypatch, capsys, database_url, aterstall_granskningar, "--utfor")
    assert api.post(f"/api/sammantraden/{s}/granskning/aterkallelse", json={"motivering": "Fel"}).status_code == 200
    assert "0 granskningar återställdes" in _kor(monkeypatch, capsys, database_url, aterstall_granskningar, "--utfor")
    assert granskad_for_lasaren(api, s) is None


def test_en_granskning_med_kolumnen_i_fingeravtrycket_far_det_nya(api, database_url, monkeypatch, capsys):
    """Granskad mellan #321 och rättelsen: den är gällande, men fingeravtrycket räknades med kolumnen."""
    s = _granska(api, database_url, med_olasta=True)
    ut = _kor(monkeypatch, capsys, database_url, aterstall_granskningar, "--utfor")
    assert "1 gällande granskningar fick ett nytt fingeravtryck" in ut
    with db.connect(database_url) as conn:
        tolka_om(conn, datetime.now(timezone.utc))
    assert granskad_for_lasaren(api, s) is not None


def test_omtolkningen_visar_vilka_granskningar_som_upphor(api, database_url, monkeypatch, capsys):
    s = sammantrade_id(api, DATUM)
    with db.connect(database_url) as conn:
        conn.execute("UPDATE behandling SET rubrik = 'En äldre tolkning' WHERE sammantrade_id = %s AND paragraf = 109",
                     (s,))
    logga_in(api, "redaktor")
    assert api.post(f"/api/sammantraden/{s}/granskning").status_code == 200
    rad = f"1 granskningar av protokoll upphör, eftersom tolkningen ändras (#176):\n  KF {DATUM}\n"
    assert rad in _kor(monkeypatch, capsys, database_url, kommandot, "--prov")
    assert granskad_for_lasaren(api, s) is not None
    assert rad in _kor(monkeypatch, capsys, database_url, kommandot)
    assert granskad_for_lasaren(api, s) is None
