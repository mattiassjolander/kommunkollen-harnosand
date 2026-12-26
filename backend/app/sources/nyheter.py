"""Nyheter från kommunen (#238): kommunens RSS-flöde "Kommun & styrning" på harnosand.se.

Flödet läses efter fasta regler, och inget gissas:

- **Nyckeln** är postens `guid`, och utan `guid` dess länk. Samma nyckel ger samma nyhet, så en nyhet som står kvar i
  flödet blir ingen dubblett.
- **Titel, datum och länk** måste finnas. Datumet är `pubDate` (RFC 822, med tidszon) och länken en adress som
  börjar med http eller https. En post som saknar något av dem lagras inte och blir ett fel i hämtningen.
- **Beskrivningen** är kommunens korta text i `description`, som text utan HTML. Hela artikeln och bilderna hämtas
  inte.

Flödet har bara de senaste nyheterna. En nyhet som inte längre står i flödet finns kvar hos plattformen. Tolkningen
lagras i `app.nyheter`.
"""

from __future__ import annotations

import html
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime
from email.utils import parsedate_to_datetime

import httpx

from ..utelamnanden import utan_personnummer
from .base import Hamtning

FLODE = ("https://harnosand.se/4.3b6a16b21670afbdb4baddcd/12.3b6a16b21670afbdb4badddb.portlet"
         "?state=rss&sv.contenttype=text/xml;charset=UTF-8")
# Sidan med samma nyheter på kommunens webbplats.
SIDA = "https://harnosand.se/kommun--styrning/nyheter-fran-kommun--styrning.html"
_ADRESS = re.compile(r"^https?://\S+$", re.IGNORECASE)


@dataclass(frozen=True)
class Nyhet:
    guid: str
    titel: str
    publicerad: datetime
    beskrivning: str | None
    url: str


@dataclass
class Nyhetsflode:
    nyheter: list[Nyhet]
    # Poster som inte kunde läsas, med skälet.
    fel: list[str] = field(default_factory=list)


def text(s: str | None) -> str:
    """Synlig text, utan HTML och personnummer (#360) och med blanksteg ihopslagna."""
    if not s:
        return ""
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\xa0", " ").replace("​", "")
    return utan_personnummer(unicodedata.normalize("NFC", " ".join(s.split())))


def _datum(s: str) -> datetime | None:
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError, IndexError):
        return None
    return d if d.tzinfo is not None else None


def las_flode(innehall: bytes) -> Nyhetsflode:
    """Nyheterna i flödet, i flödets ordning. Kastar ValueError om innehållet inte är ett RSS-flöde."""
    if b"<!DOCTYPE" in innehall.upper() or b"<!ENTITY" in innehall.upper():
        # Ett RSS-flöde behöver inga egna entiteter, och de kan användas för att spränga tolkningen.
        raise ValueError("Flödet har en DOCTYPE, vilket ett RSS-flöde inte ska ha")
    rot = ET.fromstring(innehall)
    kanal = rot.find("channel")
    if rot.tag != "rss" or kanal is None:
        raise ValueError("Innehållet är inte ett RSS-flöde")
    nyheter: dict[str, Nyhet] = {}
    fel: list[str] = []
    for i, post in enumerate(kanal.findall("item"), start=1):
        titel = text(post.findtext("title"))
        url = (post.findtext("link") or "").strip()
        guid = (post.findtext("guid") or "").strip() or url
        publicerad = _datum((post.findtext("pubDate") or "").strip())
        saknas = [namn for namn, v in (("titel", titel), ("länk", _ADRESS.match(url)), ("datum", publicerad)) if not v]
        if saknas:
            fel.append(f"Nyhet {i} i flödet ({titel or guid or 'utan titel'}) saknar {' och '.join(saknas)}")
            continue
        if guid in nyheter:
            continue  # samma nyhet två gånger i flödet: den första gäller
        nyheter[guid] = Nyhet(guid=guid, titel=titel, publicerad=publicerad, url=url,
                              beskrivning=text(post.findtext("description")) or None)
    return Nyhetsflode(nyheter=list(nyheter.values()), fel=fel)


class Kommunnyheter:
    """Datakällan "Nyheter från Kommun & styrning"."""

    id = "harnosand-nyheter"
    titel = "Härnösands kommun – nyheter från Kommun & styrning"
    url = FLODE

    def __init__(self, anrop_per_sekund: float | None = 1.0) -> None:
        self.anrop_per_sekund = anrop_per_sekund

    def hamta(self, client: httpx.Client, sedan: datetime | None) -> Hamtning:
        svar = client.get(self.url)
        svar.raise_for_status()
        flode = las_flode(svar.content)
        resultat = Hamtning(fel=list(flode.fel))
        resultat.nyheter.append(flode)
        return resultat
