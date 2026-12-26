"""Vakten (#240): larm till Home Assistant via en fejkad webhook."""

from __future__ import annotations

import io
import json
import logging
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app import db, vakt
from app.vakt import Installningar, Sakerhetskopia, Vardens

NU = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
WEBHOOK = "http://ha.test:8123/api/webhook/hemligt-id-123"
FRISKA = Vardens(disk_procent=40, ssh_misslyckade=0,
                 sakerhetskopia=Sakerhetskopia(misslyckad=False, senaste_dump=NU - timedelta(hours=10)))


class FalskWebhook:
    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.anrop: list[dict] = []
        self.fel: Exception | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.fel:
            raise self.fel
        assert str(request.url) == WEBHOOK
        self.anrop.append(json.loads(request.content))
        return httpx.Response(self.status)


@pytest.fixture
def conn(database_url):
    with db.connect(database_url) as c:
        yield c


@pytest.fixture
def webhook():
    return FalskWebhook()


def kor(conn, webhook, vardens=FRISKA, nu=NU, **inst):
    return vakt.kor(conn, Installningar(webhook=WEBHOOK, **inst), vardens, nu, httpx.MockTransport(webhook))


def kallkorning(conn, kalla: str, titel: str, status: str, fel: str | None = None, startad=NU):
    conn.execute("INSERT INTO datakalla (id, titel, url) VALUES (%s, %s, 'https://x.test') ON CONFLICT DO NOTHING",
                 (kalla, titel))
    korning = conn.execute(
        "INSERT INTO insamlingskorning (utlosare, startad, avslutad, status) VALUES ('schema', %s, %s, %s) RETURNING id",
        (startad, startad, status),
    ).fetchone()["id"]
    conn.execute("INSERT INTO kallkorning (korning_id, datakalla_id, status, fel, startad, avslutad) "
                 "VALUES (%s, %s, %s, %s, %s, %s)", (korning, kalla, status, fel, startad, startad))
    conn.commit()


def nekade(conn, antal: int, tid=NU - timedelta(minutes=5)):
    for _ in range(antal):
        conn.execute("INSERT INTO inloggningslogg (tid, utfall) VALUES (%s, 'ej-behorig')", (tid,))
    conn.commit()


def test_inget_larm_nar_allt_fungerar(conn, webhook):
    kallkorning(conn, "kolada", "Kolada", "lyckad")
    nekade(conn, 29)
    assert kor(conn, webhook) == []
    assert webhook.anrop == []


def test_insamlingen_misslyckades(conn, webhook):
    kallkorning(conn, "kolada", "Kolada", "lyckad")
    kallkorning(conn, "scb", "SCB", "misslyckad", fel="ConnectError: " + "x" * 300)
    kallkorning(conn, "protokoll", "Protokoll", "delvis_fel", fel="Kunde inte tolka KS 2026-11-03")
    assert kor(conn, webhook) == [("larm", "insamling")]
    [larm] = webhook.anrop
    assert larm["lage"] == "larm" and larm["nyckel"] == "insamling"
    assert larm["rubrik"] == "Insamlingen misslyckades"
    assert "2 källor" in larm["meddelande"]
    assert "Protokoll (delvis fel): Kunde inte tolka KS 2026-11-03" in larm["meddelande"]
    assert "SCB (misslyckades): ConnectError" in larm["meddelande"]
    assert "Kolada" not in larm["meddelande"]
    assert len(larm["meddelande"]) < 400


def test_insamlingen_atgardad_nar_kallan_lyckas_igen(conn, webhook):
    kallkorning(conn, "scb", "SCB", "misslyckad", startad=NU - timedelta(days=1))
    kor(conn, webhook, nu=NU - timedelta(hours=1))
    kallkorning(conn, "scb", "SCB", "lyckad")
    assert kor(conn, webhook) == [("atgardat", "insamling")]
    assert webhook.anrop[-1]["rubrik"] == "Åtgärdat: Insamlingen misslyckades"


def test_gammal_misslyckad_kalla_ger_inget_larm(conn, webhook):
    kallkorning(conn, "borttagen", "Borttagen källa", "misslyckad", startad=NU - timedelta(days=8))
    assert kor(conn, webhook) == []


def test_sakerhetskopian_misslyckades(conn, webhook):
    vardens = Vardens(sakerhetskopia=Sakerhetskopia(misslyckad=True, senaste_dump=NU - timedelta(hours=2)))
    assert kor(conn, webhook, vardens) == [("larm", "sakerhetskopia")]
    assert "misslyckades" in webhook.anrop[0]["meddelande"]


def test_sakerhetskopian_ar_for_gammal(conn, webhook):
    vardens = Vardens(sakerhetskopia=Sakerhetskopia(misslyckad=False, senaste_dump=NU - timedelta(hours=27)))
    assert kor(conn, webhook, vardens) == [("larm", "sakerhetskopia")]
    assert "27 timmar gammal" in webhook.anrop[0]["meddelande"]
    ung = Vardens(sakerhetskopia=Sakerhetskopia(misslyckad=False, senaste_dump=NU - timedelta(hours=25)))
    assert kor(conn, webhook, ung) == [("atgardat", "sakerhetskopia")]


def test_ingen_dump_alls(conn, webhook):
    vardens = Vardens(sakerhetskopia=Sakerhetskopia(misslyckad=False, senaste_dump=None))
    assert kor(conn, webhook, vardens) == [("larm", "sakerhetskopia")]
    assert "Ingen dump" in webhook.anrop[0]["meddelande"]


def test_manga_nekade_inloggningar(conn, webhook):
    nekade(conn, 30)
    nekade(conn, 5, tid=NU - timedelta(hours=2))  # äldre än en timme räknas inte
    assert kor(conn, webhook) == [("larm", "inloggningar")]
    assert webhook.anrop[0]["meddelande"].startswith("30 nekade inloggningar")


def test_troskeln_for_nekade_inloggningar_kan_andras(conn, webhook):
    nekade(conn, 3)
    assert kor(conn, webhook, nekade_per_timme=3) == [("larm", "inloggningar")]


def test_manga_misslyckade_ssh_inloggningar(conn, webhook):
    assert kor(conn, webhook, Vardens(ssh_misslyckade=19)) == []
    assert kor(conn, webhook, Vardens(ssh_misslyckade=20)) == [("larm", "ssh")]
    assert "de senaste 10 minuterna" in webhook.anrop[0]["meddelande"]


def test_disken_ar_nastan_full(conn, webhook):
    assert kor(conn, webhook, Vardens(disk_procent=84)) == []
    assert kor(conn, webhook, Vardens(disk_procent=91)) == [("larm", "disk")]
    assert webhook.anrop[0]["meddelande"] == "Disken på servern är 91 % full (gränsen är 85 %)."


def test_samma_larm_skickas_inte_tva_ganger(conn, webhook):
    full = Vardens(disk_procent=95)
    assert kor(conn, webhook, full) == [("larm", "disk")]
    assert kor(conn, webhook, full, nu=NU + timedelta(minutes=5)) == []
    assert kor(conn, webhook, Vardens(disk_procent=96), nu=NU + timedelta(minutes=10)) == []
    assert len(webhook.anrop) == 1


def test_atgardat_och_sedan_nytt_larm(conn, webhook):
    kor(conn, webhook, Vardens(disk_procent=95))
    assert kor(conn, webhook, Vardens(disk_procent=50), nu=NU + timedelta(minutes=5)) == [("atgardat", "disk")]
    atgardat = webhook.anrop[-1]
    assert atgardat == {"lage": "atgardat", "nyckel": "disk", "rubrik": "Åtgärdat: Disken är nästan full",
                        "meddelande": "Problemet sedan 2026-12-01 13:00 är löst."}
    assert kor(conn, webhook, Vardens(disk_procent=50), nu=NU + timedelta(minutes=10)) == []
    # Kommer problemet tillbaka larmas det igen.
    assert kor(conn, webhook, Vardens(disk_procent=95), nu=NU + timedelta(minutes=15)) == [("larm", "disk")]
    assert [a["lage"] for a in webhook.anrop] == ["larm", "atgardat", "larm"]


def test_fall_utan_uppgifter_lamnas_som_de_ar(conn, webhook):
    kor(conn, webhook, Vardens(disk_procent=95))
    # Utan uppgift om disken är problemet varken nytt eller åtgärdat.
    assert kor(conn, webhook, Vardens(), nu=NU + timedelta(minutes=5)) == []
    assert conn.execute("SELECT nyckel FROM larm").fetchall() == [{"nyckel": "disk"}]


def test_inget_skickas_utan_webhook(conn, caplog):
    nekade(conn, 30)
    anrop = []
    transport = httpx.MockTransport(lambda r: anrop.append(r) or httpx.Response(200))
    with caplog.at_level(logging.INFO, logger="kommunkollen.vakt"):
        res = vakt.kor(conn, Installningar(webhook=None), Vardens(disk_procent=90), NU, transport)
    assert anrop == []
    assert {n for _, n in res} == {"inloggningar", "disk"}
    assert "Många nekade inloggningar" in caplog.text
    assert "Disken är nästan full" in caplog.text
    assert "LARM_WEBHOOK saknas" in caplog.text
    # Varningen loggas en gång, inte vid varje kontroll.
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="kommunkollen.vakt"):
        vakt.kor(conn, Installningar(webhook=None), Vardens(disk_procent=90), NU + timedelta(minutes=5), transport)
    assert caplog.text == ""


def test_misslyckat_utskick_forsoks_igen_och_adressen_loggas_inte(conn, webhook, caplog):
    webhook.fel = httpx.ConnectError(f"Kan inte nå {WEBHOOK}")
    with caplog.at_level(logging.DEBUG):
        assert kor(conn, webhook, Vardens(disk_procent=95)) == []
    assert "ConnectError" in caplog.text
    assert "hemligt-id-123" not in caplog.text
    webhook.fel = None
    webhook.status = 500
    assert kor(conn, webhook, Vardens(disk_procent=95), nu=NU + timedelta(minutes=5)) == []
    webhook.status = 200
    assert kor(conn, webhook, Vardens(disk_procent=95), nu=NU + timedelta(minutes=10)) == [("larm", "disk")]


def test_installningar_ur_miljon():
    inst = Installningar.fran({"LARM_WEBHOOK": f" {WEBHOOK} ", "LARM_DISK_PROCENT": "90", "LARM_SSH_FORSOK": ""})
    assert inst.webhook == WEBHOOK
    assert inst.disk_procent == 90
    assert inst.ssh_forsok == 20
    assert inst.nekade_per_timme == 30 and inst.ssh_minuter == 10 and inst.backup_timmar == 26
    assert Installningar.fran({}).webhook is None
    assert "hemligt" not in repr(inst)


def test_main_laser_vardens_uppgifter_pa_stdin(database_url, monkeypatch, caplog):
    """Som skriptet på värden: uppgifter och inställningar som JSON på stdin."""
    data = {
        "installningar": {"LARM_WEBHOOK": "", "LARM_DISK_PROCENT": "80"},
        "disk_procent": 82,
        "ssh_misslyckade": 1,
        "sakerhetskopia": {"misslyckad": False, "senaste_dump": datetime.now(timezone.utc).timestamp() - 3600},
    }
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(data)))
    with caplog.at_level(logging.INFO, logger="kommunkollen.vakt"):
        vakt.main()
    assert "Disken på servern är 82 % full (gränsen är 80 %)" in caplog.text
    with db.connect(database_url) as c:
        assert [r["nyckel"] for r in c.execute("SELECT nyckel FROM larm")] == ["disk"]
