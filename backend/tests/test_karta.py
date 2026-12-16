"""Kartan över koden (#349): varje filväg som docs/karta.md nämner ska finnas.

Testet kontrollerar inte att kartan är komplett, bara att den inte pekar på något som har flyttats eller tagits bort.
Filvägar i `kod` räknas från repots rot och länkar i [text](mål) från docs/.
"""

from __future__ import annotations

import re
from pathlib import Path

ROT = Path(__file__).resolve().parents[2]
KARTA = ROT / "docs" / "karta.md"

FILANDELSER = (".md", ".py", ".ts", ".vue", ".css", ".sql", ".json", ".yaml", ".yml", ".conf", ".sh", ".html")


def _ar_filvag(text: str) -> bool:
    """En filväg har ett snedstreck eller en filändelse, inga mellanslag och börjar inte med / (adresser och API)."""
    if not text or " " in text or text.startswith(("/", "-", ".")) or "*" in text or "<" in text:
        return False
    return "/" in text or text.endswith(FILANDELSER)


def filvagar(karta: str) -> list[str]:
    return [t for t in re.findall(r"`([^`\n]+)`", karta) if _ar_filvag(t)]


def lankar(karta: str) -> list[str]:
    mal = (m.split("#")[0] for m in re.findall(r"\]\(([^)\s]+)\)", karta))
    return [m for m in mal if m and "://" not in m]


def test_varje_filvag_i_kartan_finns():
    karta = KARTA.read_text(encoding="utf-8")
    vagar = filvagar(karta)
    assert len(vagar) > 50, "Kartan ser inte ut att innehålla några filvägar"
    saknas = sorted({v for v in vagar if not (ROT / v).exists()})
    assert not saknas, f"Filvägar i docs/karta.md som inte finns: {saknas}"


def test_varje_lank_i_kartan_finns():
    karta = KARTA.read_text(encoding="utf-8")
    mal = lankar(karta)
    assert mal, "Kartan ser inte ut att innehålla några länkar"
    saknas = sorted({m for m in mal if not (KARTA.parent / m).exists()})
    assert not saknas, f"Länkar i docs/karta.md som inte finns: {saknas}"


def test_filvagarna_kanns_igen():
    # Ett test av testet: adresser, API-vägar, tokens och CSS-klasser är inga filvägar.
    exempel = ("`frontend/src/main.ts` `CLAUDE.md` `backend/app/migrations/` `/politik/kalender` `/api/sok` "
               "`--accent` `.chip` `--parti-*` `data-theme` `/api/<typ>/{id}/granskning`")
    assert filvagar(exempel) == ["frontend/src/main.ts", "CLAUDE.md", "backend/app/migrations/"]
