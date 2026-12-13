"""Revisionens rapporter och nämndernas publicerade svar (#337): sidan Revisionen på harnosand.se.

Sidan har en rubrik per år (`h2`, till exempel "2026"). Under den står en tabell med länkar till rapporternas PDF:er och
datumet de publicerades. Under rubriken "Här kan du ta del av nämndernas svar" (`h3`) står svaren på samma sätt.

- En fil under en årsrubrik är en **rapport**, eller ett **svar** när den står under svarsrubriken.
- Dokumenten om själva revisionen (`INTE_RAPPORTER`: reglementet, arbetsordningen, granskningsgrupperna och
  Härnösandsmodellen) ligger på samma sida men är varken rapporter eller svar.
- Titeln är filnamnet utan `.pdf`, med understreck utbytta mot mellanslag och utan kommunens namn sist.

Länkarna har formen `/download/18.<id>/<tidsstämpel>/<filnamn>.pdf`. Hur en utbytt fil känns igen och hur rapporten
tolkas står i `app.revision`. Bara filer som inte redan är hämtade laddas ner (`kanda_revisionsfiler`, som insamlingen
fyller i).
"""

from __future__ import annotations

import html
import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import unquote, urljoin

import httpx

from .base import Hamtning
from .harnosand import BAS

SIDA = urljoin(BAS, "/kommun--styrning/politik-och-demokrati/revisionen.html")

INTE_RAPPORTER = re.compile(r"reglemente|arbetsordning|granskningsgrupp|härnösandsmodell", re.IGNORECASE)

_DEL = re.compile(r'<h[1-6]\b[^>]*>(?P<rubrik>.*?)</h[1-6]>|<a\b[^>]*href="(?P<href>/download/(?P<id>18\.[0-9a-f]+)/\d+/[^"]+?\.pdf)"',
                  re.IGNORECASE | re.DOTALL)
_AR = re.compile(r"(20\d{2})")
_DATUM = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_SVAR = re.compile(r"\bsvar\b", re.IGNORECASE)
_KOMMUN = re.compile(r"\s+härnösands\s+kommun$", re.IGNORECASE)


@dataclass(frozen=True)
class Revisionslank:
    url: str
    sitevision_id: str  # '18.<id>'
    filnamn: str
    slag: str  # 'rapport' | 'svar'
    ar: int  # årsrubriken som länken står under
    publicerad: date | None  # kolumnen Publicerad

    @property
    def titel(self) -> str:
        t = re.sub(r"\.pdf$", "", self.filnamn, flags=re.IGNORECASE).replace("_", " ")
        return _KOMMUN.sub("", " ".join(t.split()))


@dataclass
class Revisionslista:
    """Rapporterna och svaren på sidan, i sidans ordning, och innehållet i de filer som hämtades nu."""

    lankar: list[Revisionslank]
    filer: dict[str, bytes] = field(default_factory=dict)
    # Bara de angivna rapporterna (för inspelningar och test). None: alla.
    urval: list[str] | None = None


def _text(s: str) -> str:
    return unicodedata.normalize("NFC", " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\xa0", " ").split()))


def lankar_pa_sidan(sida: str) -> list[Revisionslank]:
    """Rapporterna och svaren enligt reglerna i modulens beskrivning, utan dubbletter."""
    ar: int | None = None
    slag = "rapport"
    ut: dict[str, Revisionslank] = {}
    delar = list(_DEL.finditer(sida))
    for i, m in enumerate(delar):
        if m["rubrik"] is not None:
            rubrik = _text(m["rubrik"])
            if a := _AR.fullmatch(rubrik):
                ar, slag = int(a[1]), "rapport"
            elif ar is not None and _SVAR.search(rubrik):
                slag = "svar"
            continue
        href = html.unescape(m["href"])
        filnamn = unicodedata.normalize("NFC", unquote(href.rsplit("/", 1)[-1]))
        if ar is None or INTE_RAPPORTER.search(filnamn):
            continue
        # Datumet står i samma tabellrad, alltså före nästa länk eller rubrik.
        slut = delar[i + 1].start() if i + 1 < len(delar) else len(sida)
        d = _DATUM.search(_text(sida[sida.find("</a>", m.end()): slut]))
        url = urljoin(BAS, href)
        ut.setdefault(url, Revisionslank(url=url, sitevision_id=m["id"], filnamn=filnamn, slag=slag, ar=ar,
                                         publicerad=date(*map(int, d.groups())) if d else None))
    return list(ut.values())


class Revisionen:
    """Datakällan "Revisionen"."""

    id = "harnosand-revision"
    titel = "Härnösands kommun – revisionens rapporter och nämndernas svar"
    url = SIDA

    def __init__(self, urval: list[str] | None = None, anrop_per_sekund: float | None = 1.0) -> None:
        self.urval = urval or None
        self.anrop_per_sekund = anrop_per_sekund
        # Adresser (med tidsstämpel) som redan är hämtade. Fylls i av insamlingen.
        self.kanda_revisionsfiler: set[str] = set()

    def hamta(self, client: httpx.Client, sedan: datetime | None) -> Hamtning:
        svar = client.get(self.url)
        svar.raise_for_status()
        lankar = lankar_pa_sidan(svar.text)
        if self.urval is not None:
            lankar = [k for k in lankar if any(u in k.filnamn for u in self.urval)]
        if not any(k.slag == "rapport" for k in lankar):
            # En sida utan rapporter är troligen en ändrad sida. Inget får märkas borttaget.
            raise ValueError("Sidan innehåller inga rapporter från revisionen")
        lista = Revisionslista(lankar=lankar, urval=self.urval)
        resultat = Hamtning(revision=[lista])
        ej_hamtade = 0
        for lank in lankar:
            if lank.url in self.kanda_revisionsfiler:
                continue
            try:
                pdf = client.get(lank.url)
                pdf.raise_for_status()
                lista.filer[lank.url] = pdf.content
            except httpx.HTTPError as e:
                ej_hamtade += 1
                resultat.fel.append(f"{lank.filnamn}: {type(e).__name__}: {e}")
        if ej_hamtade == len(lankar):
            raise httpx.HTTPError(f"Ingen av {len(lankar)} filer från revisionen kunde hämtas")
        return resultat


# Rapporterna som är inspelade för test och lokal utveckling.
INSPELADE = ("IT-säkerhet.pdf|konsultinköp|investeringsprocessen|ledning av överförmyndarnämnden|delegationsordningar|"
             "Revisionsberättelse 2025")


def urval_fran_miljo() -> list[str] | None:
    """REVISION_URVAL: delar av filnamn, skilda åt med |, för inspelningar och test. Tomt: alla."""
    return [u for u in os.environ.get("REVISION_URVAL", "").split("|") if u] or None
