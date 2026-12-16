"""Dagens datum för hela appen, så att tester och lokal utveckling kan låsa det."""

from __future__ import annotations

import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Stockholm")


def idag() -> date:
    """Dagens datum i Sverige. KOMMUNKOLLEN_IDAG (ÅÅÅÅ-MM-DD) låser datumet i e2e-tester och lokal utveckling."""
    if v := os.environ.get("KOMMUNKOLLEN_IDAG"):
        return date.fromisoformat(v)
    return datetime.now(TZ).date()
