"""Tabellerna i lagrade beslut och förslag till beslut (#321): `python -m app.tabellomtolkning [--spara]`.

Utan `--spara` är det en torrkörning. Den listar de behandlingar och kallelsepunkter som skulle få en tabell eller
reservrutan ("Tabellen kunde inte läsas ut ur dokumentet"), och sparar inget.

- **Protokollen** tolkas ur de lagrade dokumenten, och beslutet jämförs med det lagrade.
- **Kallelserna** sparas inte, så de vars förslag till beslut har lästs (#319) hämtas från harnosand.se, en i taget.
  `--utan-kallelser` hoppar över dem, och `--fran` anger från vilket sammanträdesdatum (standard alla).

Bara en ändring där texten är densamma utom mellanrummen räknas: tabellens rader blir tabbseparerade, eller
tabellen markeras som oläst. En annan ändring av texten listas som "annan ändring" och sparas inte, eftersom den
inte kommer från tabellerna. Den görs av `python -m app.tolka_om`.

Med `--spara` uppdateras bara de listade behandlingarnas `beslut` och `olasta_tabeller` och kallelsepunkternas
`forslag` och `forslag_olasta_tabeller`, och sökindexet för dem. Inget annat tolkas om.

På servern, först efter merge, ett uttryckligt ja och `pg_dump`:
`docker compose exec backend /app/.venv/bin/python -m app.tabellomtolkning` (torrkörning), sedan med `--spara`.
Kräver DATABASE_URL.
"""

from __future__ import annotations

import argparse
import os
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

from . import db, sokindex, tabeller
from .protokolltolkning import tolka
from .sources import foredragningslista


@dataclass(frozen=True)
class Andring:
    typ: str  # 'behandling' | 'kallelsepunkt'
    id: int
    beskrivning: str  # "KS 2026-12-01 § 186"
    text: str | None  # den nya texten
    olasta: list[int]  # de nya olästa tabellernas sidor
    tabell: bool  # den nya texten har en tabell
    samma_text: bool  # texten är densamma utom mellanrummen

    @property
    def vad(self) -> str:
        delar = (["tabell"] if self.tabell else []) + [f"reservruta s. {s}" for s in self.olasta]
        return ", ".join(delar) if self.samma_text else f"annan ändring ({', '.join(delar) or 'ingen tabell'})"


def _har_tabell(text: str | None) -> bool:
    return bool(text) and any(tabeller.ar_tabellrad(r) for r in text.split("\n"))


def _andring(typ: str, id_: int, beskrivning: str, fore: str | None, fore_olasta: list[int],
             efter: str | None, efter_olasta: list[int]) -> Andring | None:
    """En ändring när den nya texten har en tabell eller en oläst tabell och skiljer sig från den lagrade."""
    if not (_har_tabell(efter) or efter_olasta) or (fore == efter and list(fore_olasta) == list(efter_olasta)):
        return None
    samma = (fore is None) == (efter is None) and tabeller.nyckel(fore or "") == tabeller.nyckel(efter or "")
    return Andring(typ, id_, beskrivning, efter, list(efter_olasta), _har_tabell(efter), samma)


def protokollen(conn, fran: date) -> list[Andring]:
    """Behandlingarna vars beslut skulle få en tabell eller en reservruta, ur de lagrade protokollen."""
    ut: list[Andring] = []
    dokument = conn.execute(
        """
        SELECT DISTINCT ON (d.url) d.id, d.innehall, d.organ FROM dokument d
        WHERE d.typ IN ('protokoll', 'paragrafprotokoll')
          AND EXISTS (SELECT 1 FROM behandling b JOIN sammantrade s ON s.id = b.sammantrade_id
                      WHERE (b.dokument_id = d.id OR (b.dokument_id IS NULL AND s.dokument_id = d.id))
                        AND s.datum >= %s)
        ORDER BY d.url, d.version DESC
        """,
        (fran,),
    ).fetchall()
    for d in dokument:
        t = tolka(bytes(d["innehall"]), d["organ"])
        lagrade = conn.execute(
            """
            SELECT b.id, b.paragraf, b.beslut, b.olasta_tabeller, s.organ, s.datum FROM behandling b
            JOIN sammantrade s ON s.id = b.sammantrade_id
            WHERE b.dokument_id = %(d)s OR (b.dokument_id IS NULL AND s.dokument_id = %(d)s)
            ORDER BY b.ordning
            """,
            {"d": d["id"]},
        ).fetchall()
        per_paragraf: dict[int, list[dict]] = {}
        for b in lagrade:
            per_paragraf.setdefault(b["paragraf"], []).append(b)
        for nb in t.behandlingar:
            kandidater = per_paragraf.get(nb.paragraf, [])
            if len(kandidater) != 1:
                continue  # paragrafen saknas eller står flera gånger: den kan inte paras ihop säkert
            b = kandidater[0]
            if a := _andring("behandling", b["id"], f"{b['organ']} {b['datum']} § {b['paragraf']}",
                             b["beslut"], b["olasta_tabeller"], nb.beslut, nb.olasta_tabeller):
                ut.append(a)
    return ut


def kallelserna(conn, client: httpx.Client, fran: date) -> tuple[list[Andring], list[str]]:
    """Kallelsepunkterna vars förslag till beslut skulle få en tabell eller en reservruta, och felen. Bara kallelser
    vars förslag har lästs hämtas."""
    ut: list[Andring] = []
    fel: list[str] = []
    kallelser = conn.execute(
        """
        SELECT k.id, k.organ, k.datum, k.titel, k.url FROM kallelse k
        WHERE k.punkter_status IN ('last', 'delvis_fel') AND k.ersatt_av IS NULL AND k.datum >= %s
          AND EXISTS (SELECT 1 FROM kallelsepunkt p WHERE p.kallelse_id = k.id AND p.forslag IS NOT NULL)
        ORDER BY k.datum, k.id
        """,
        (fran,),
    ).fetchall()
    for k in kallelser:
        with tempfile.TemporaryDirectory(prefix="kallelse-") as katalog:
            fil = Path(katalog) / "kallelse.pdf"
            try:
                with client.stream("GET", k["url"]) as svar:
                    svar.raise_for_status()
                    with fil.open("wb") as f:
                        for bit in svar.iter_bytes():
                            f.write(bit)
            except httpx.HTTPError as e:
                fel.append(f"{k['organ']} {k['datum']} {k['titel']}: {type(e).__name__}")
                continue
            lista = foredragningslista.las(fil, k["organ"])
        lagrade = conn.execute("SELECT id, ordning, paragraf, rubrik, tabellrubrik, forslag, forslag_olasta_tabeller "
                               "FROM kallelsepunkt WHERE kallelse_id = %s ORDER BY ordning", (k["id"],)).fetchall()
        if len(lagrade) != len(lista.punkter):
            fel.append(f"{k['organ']} {k['datum']} {k['titel']}: punkterna har ändrats, läs om kallelsen")
            continue
        for p, np in zip(lagrade, lista.punkter):
            if (p["paragraf"], p["tabellrubrik"]) != (np.paragraf, np.tabellrubrik):
                continue
            nr = f" § {p['paragraf']}" if p["paragraf"] else f" punkt {p['ordning'] + 1}"
            if a := _andring("kallelsepunkt", p["id"], f"{k['organ']} {k['datum']} {k['titel']}{nr}",
                             p["forslag"], p["forslag_olasta_tabeller"], np.forslag.text if np.forslag else None,
                             list(np.forslag.olasta_tabeller) if np.forslag else []):
                ut.append(a)
    return ut, fel


def spara(conn, andringar: list[Andring]) -> int:
    """Sparar ändringarna där texten är densamma utom mellanrummen. Ger antalet sparade."""
    sparade = 0
    for a in andringar:
        if not a.samma_text:
            continue
        if a.typ == "behandling":
            conn.execute("UPDATE behandling SET beslut = %s, olasta_tabeller = %s WHERE id = %s",
                         (a.text, a.olasta, a.id))
        else:
            conn.execute("UPDATE kallelsepunkt SET forslag = %s, forslag_olasta_tabeller = %s WHERE id = %s",
                         (a.text, a.olasta, a.id))
        sparade += 1
    return sparade


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m app.tabellomtolkning", description=__doc__.splitlines()[0])
    p.add_argument("--spara", action="store_true", help="spara ändringarna (annars en torrkörning)")
    p.add_argument("--fran", type=date.fromisoformat, default=date(1900, 1, 1), help="från sammanträdesdatum (standard alla)")
    p.add_argument("--utan-kallelser", action="store_true", help="hämta inga kallelser")
    a = p.parse_args(argv)
    url = os.environ["DATABASE_URL"]
    if a.spara:
        db.migrate(url)
    with db.connect(url) as conn:
        andringar = protokollen(conn, a.fran)
        fel: list[str] = []
        if not a.utan_kallelser:
            with httpx.Client(timeout=120, follow_redirects=True) as client:
                k, fel = kallelserna(conn, client, a.fran)
            andringar += k
        rubrik = "Ändringar" if a.spara else "Torrkörning, inget sparas. Ändringar"
        print(f"{rubrik}: {len(andringar)} ({sum(x.typ == 'behandling' for x in andringar)} behandlingar, "
              f"{sum(x.typ == 'kallelsepunkt' for x in andringar)} kallelsepunkter).")
        for x in andringar:
            print(f"  {x.typ} {x.id}: {x.beskrivning}: {x.vad}")
        for f in fel:
            print(f"  Fel: {f}")
        if not a.spara:
            return
        sparade = spara(conn, andringar)
        sok = sokindex.indexera(conn, typer=("behandling", "arende", "kallelsepunkt"), extrahera=False)
        conn.commit()
    print(f"{sparade} sparades. Sökindexet: {sok['nya']} nya, {sok['andrade']} ändrade och {sok['borttagna']} borttagna.")


if __name__ == "__main__":
    main()
