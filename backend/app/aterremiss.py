"""Vad som är en återremiss i protokollens text (#347). Den enda regeln, för beslut, skäl och yrkanden.

Protokollen skriver "återremittera ärendet" och, sedan våren 2026, "att ärendet remitteras åter", "remitterar ärendet
åter" och "remittera ärendet åter". Substantivet räcker inte: "återremissens frågeställningar ses som besvarade" och
"anta återremissvar" är beslut om en tidigare återremiss.
"""

from __future__ import annotations

import re

# Mellan "remittera" och "åter" får några ord stå, men inget som börjar en ny del: "remitteras till nämnderna och åter
# tas upp i maj" är ingen återremiss. Imperfekt ("som remitterades åter i maj") berättar om en tidigare behandling.
MONSTER = (
    r"(?:\båterremitter\w*"
    r"|\bremitter(?:a|as|ar)(?:\s+(?!(?:till|och|samt|för|att|på|i|som|eller)\b)[\wåäöéÅÄÖÉ-]+){0,4}?\s+åter\b)"
)
_ATERREMISS = re.compile(MONSTER, re.I)


def ar_aterremiss(text: str | None) -> bool:
    """Beslutet återremitterar ärendet."""
    return bool(_ATERREMISS.search(text or ""))
