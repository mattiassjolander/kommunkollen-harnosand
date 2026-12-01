"""Användarmanualen för redaktionen (#241).

Texten står i `manual/hjalp.md` och skärmbilderna i `manual/bilder/`. Bilderna tas med Playwright mot testdata
(`frontend/e2e/hjalp.spec.ts` med SKARMBILDER=1), aldrig mot produktionsdata. Manualen och bilderna serveras bara
till redaktörer och utgivare, så läsare får 403.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

import markdown

KATALOG = Path(__file__).parent / "manual"
BILDER = KATALOG / "bilder"
BILDNAMN = re.compile(r"^[a-z0-9-]+\.png$")


@cache
def las() -> dict:
    """Manualen som HTML, och innehållsförteckningen med rubrikerna på nivå 2."""
    md = markdown.Markdown(extensions=["toc", "tables", "attr_list"])
    html = md.convert((KATALOG / "hjalp.md").read_text(encoding="utf-8"))

    def platta(tokens: list[dict]) -> list[dict]:
        return [x for t in tokens for x in [t, *platta(t["children"])]]

    innehall = [{"id": t["id"], "rubrik": t["name"]} for t in platta(md.toc_tokens) if t["level"] == 2]
    return {"html": html, "innehall": innehall}


def bilder() -> list[str]:
    return sorted(p.name for p in BILDER.glob("*.png"))


def bild(namn: str) -> Path | None:
    """Sökvägen till en skärmbild, eller None om namnet inte är en bild i manualens mapp."""
    # Namnet slås upp bland filerna som finns, så att sökvägen aldrig byggs av det som skickas in.
    return {p.name: p for p in BILDER.glob("*.png") if BILDNAMN.match(p.name)}.get(namn)
