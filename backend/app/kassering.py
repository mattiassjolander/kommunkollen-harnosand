"""Skillnaden mellan en återkallad och en kasserad uppgift (#202, #204–#208).

Ett utkast eller en granskad uppgift som inte ska publiceras kasseras och får, precis som en återkallad, status
återkallad med motivering, vem och när (`Flode.kassera` i publicering.py). Att den aldrig publicerades syns på att
publicerad saknas. Läsaren ser bara det som har varit publicerat.
"""

from __future__ import annotations


def aterkallad(alias: str = "") -> str:
    """SQL-villkor för en återkallad uppgift som var publicerad, till skillnad från en kasserad. Läsarens notis om
    att en uppgift är tillbakadragen, och en ny version av den, gäller bara det som var publicerat (#206–#208)."""
    a = f"{alias}." if alias else ""
    return f"({a}status = 'aterkallad' AND {a}publicerad IS NOT NULL)"


def kasserad(rad: dict) -> bool:
    return rad["status"] == "aterkallad" and rad["publicerad"] is None
