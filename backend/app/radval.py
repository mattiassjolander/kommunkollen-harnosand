"""Vilken rad som gäller när tolkningen har gett samma paragraf flera rader i `behandling` (#357).

Tolkningen ska inte ge skuggrader, alltså rader ur innehållsförteckningen, närvarolistan eller anslaget. Det här är
skyddet vid läsning om det ändå händer: raden med beslut går före en rad utan beslut, och sedan gäller ordningen i
protokollet. All SQL som väljer en rad per paragraf, eller räknar och listar raderna, hämtar regeln härifrån.
"""

from __future__ import annotations


def forst(alias: str = "") -> str:
    """ORDER BY-uttrycket som sätter paragrafens gällande rad först. `alias` är tabellens alias, om den har ett."""
    p = f"{alias}." if alias else ""
    return f"{p}beslut IS NULL, {p}ordning"


def inte_skuggrad(alias: str) -> str:
    """SQL-villkor för listor med alla rader: raden har ett beslut, eller så har ingen rad för paragrafen det.
    Två rader med var sitt beslut är inga skuggrader, och båda visas."""
    return (f"({alias}.beslut IS NOT NULL OR NOT EXISTS (SELECT 1 FROM behandling skugga "
            f"WHERE skugga.sammantrade_id = {alias}.sammantrade_id AND skugga.paragraf = {alias}.paragraf "
            "AND skugga.beslut IS NOT NULL))")
