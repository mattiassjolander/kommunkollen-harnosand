"""Tolkar om de lagrade protokollen: `python -m app.tolka_om`.

Ett protokoll tolkas bara när det är nytt eller ändrat, så efter en förbättrad tolkning körs
det här en gång på servern (`docker compose exec backend /app/.venv/bin/python -m app.tolka_om`).
Inget hämtas från kommunen. Kräver DATABASE_URL.

Med --prov görs omtolkningen i en transaktion som rullas tillbaka. Kommandot skriver ut vad som skulle
ändras i ledamotsregistret (#165): namn som tas bort, slås ihop automatiskt eller blir förslag. Inget sparas,
och databasen migreras inte, så schemat måste redan vara aktuellt.

Provkörningen skriver också ut vilka paragrafer som får nya eller ändrade yrkanden (#284): antalet och några
exempel med yrkandena före och efter, och hur många yrkanden som får att-satser. --exempel anger hur många
paragrafer som visas. Den skriver också ut alla paragrafer med skäl för återremiss (#347).

Den skriver också ut hur många röster som får parti, och hur många som ändras på annat sätt, per sammanträde (#297).

Sammanträden som visar sig vara samma slås ihop, och redaktionens beslut följer med (#327). Kommandot skriver ut en
sammanfattning per sammanslagning: flyttade beslut per sort, vilka som ersattes och varningar. Med --prov visas samma
sak utan att något sparas.

En granskning av ett protokoll upphör när omtolkningen ändrar någon uppgift i det (#176). Kommandot skriver ut vilka
protokoll det gäller, också med --prov.
"""

from __future__ import annotations

import argparse
import os
from collections import Counter
from datetime import datetime, timezone

from . import (db, kalender, kallelsepunkter, lagvarningar, namnvarianter, protokollgranskning, sammanslagning,
               sammantradesplan, sokindex)
from .arenden import koppla
from .protokoll import tolka_om


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m app.tolka_om", description=__doc__.splitlines()[0])
    p.add_argument("--prov", action="store_true", help="visa vad omtolkningen skulle ändra, utan att spara något")
    p.add_argument("--exempel", type=int, default=10, help="antal paragrafer med ändrade yrkanden som visas (--prov)")
    a = p.parse_args(argv)
    url = os.environ["DATABASE_URL"]
    if not a.prov:
        db.migrate(url)
    with db.connect(url) as conn:
        fore = _namn(conn)
        yrkanden_fore = _yrkanden(conn) if a.prov else {}
        roster_fore = _roster(conn) if a.prov else {}
        tid = datetime.now(timezone.utc)
        antal = tolka_om(conn, tid)
        sammanslagna = sammanslagning.skriv(sammanslagning.gjorda(conn, tid))
        upphorda = protokollgranskning.upphorda(conn, tid)
        plan = namnvarianter.underhall(conn)
        nya = sorted(_namn(conn) - fore)
        if a.prov:
            yrkanden_efter = _yrkanden(conn)
            roster_efter = _roster(conn)
            skal = _skal(conn)
            conn.rollback()
            print(f"Provkörning: {antal['sammantraden']} sammanträden skulle tolkas om. Inget sparades.")
            print(f"{antal['nu_tolkade']} skulle kunna tolkas, {antal['nu_ej_tolkade']} skulle inte längre kunna tolkas.")
            print(f"{antal['sammanslagna']} sammanträden skulle slås ihop med ett annat (#229).")
            for rad in sammanslagna:
                print(rad)
            _skriv_granskningar(upphorda)
            _skriv(plan, nya)
            for rad in _yrkandeandringar(yrkanden_fore, yrkanden_efter, a.exempel):
                print(rad)
            for rad in skal:
                print(rad)
            for rad in _rostandringar(roster_fore, roster_efter):
                print(rad)
            return
        kallelsepunkter.komplettera(conn)
        arenden = koppla(conn)
        sammantradesplan.lagra_beslut(conn, kalender.idag())
        # Dokumenten är desamma, så deras text läses inte om. Det gör `python -m app.sokindex --bygg-om`.
        sok = sokindex.indexera(conn, extrahera=False)
        # Lagvarningarna (#243) räknas om. Redaktörens status bevaras.
        lag = lagvarningar.uppdatera(conn, idag=kalender.idag())
    print(
        f"{antal['sammantraden']} sammanträden tolkades om: {antal['nu_tolkade']} kunde nu tolkas, "
        f"{antal['nu_ej_tolkade']} kunde inte längre tolkas."
    )
    print(f"{antal['sammanslagna']} sammanträden slogs ihop med ett annat, och deras adresser leder dit (#229).")
    for rad in sammanslagna:
        print(rad)
    _skriv_granskningar(upphorda)
    _skriv(plan, nya)
    print(f"{arenden['arenden']} ärenden, varav {arenden['kopplade']} med flera behandlingar.")
    print(f"Sökindexet: {sok['nya']} nya, {sok['andrade']} ändrade och {sok['borttagna']} borttagna enheter.")
    print(f"Lagvarningar: {lag['hittade']} hittade, varav {lag['nya']} nya. {lag['borttagna']} togs bort och "
          f"{lag['inaktuella']} med status hittas inte längre.")


def _namn(conn) -> set[str]:
    return {r["namn"] for r in conn.execute("SELECT namn FROM ledamot")}


# Yrkandena per paragraf (#284): (organ, sammanträdets nyckel, paragraf) → [(text, personer, antal att-satser)].
_Yrkanden = dict[tuple[str, str, int], list[tuple[str, tuple[str, ...], int]]]


def _yrkanden(conn) -> _Yrkanden:
    ut: _Yrkanden = {}
    for r in conn.execute(
        """
        SELECT s.organ, s.nyckel, b.paragraf, y.text, y.personer, cardinality(y.att_satser) AS satser
        FROM yrkande y JOIN behandling b ON b.id = y.behandling_id JOIN sammantrade s ON s.id = b.sammantrade_id
        ORDER BY s.organ, s.nyckel, b.paragraf, b.ordning, y.ordning
        """
    ):
        personer = tuple(f"{p['namn']} ({p['parti'] or '?'})" for p in r["personer"])
        ut.setdefault((r["organ"], r["nyckel"], r["paragraf"]), []).append((r["text"], personer, r["satser"]))
    return ut


def _yrkandeandringar(fore: _Yrkanden, efter: _Yrkanden, exempel: int) -> list[str]:
    """Paragraferna vars yrkanden får en annan text eller andra personer, med några exempel."""
    def utan_satser(y: list) -> list:
        return [(text, personer) for text, personer, _ in y]

    nya = sorted(k for k in efter.keys() - fore.keys())
    borta = sorted(k for k in fore.keys() - efter.keys())
    andrade = sorted(k for k in fore.keys() & efter.keys() if utan_satser(fore[k]) != utan_satser(efter[k]))
    med_satser = sum(1 for y in efter.values() for _, _, n in y if n)
    ut = [
        f"Yrkanden: {len(andrade)} paragrafer får ändrade yrkanden, {len(nya)} får yrkanden och "
        f"{len(borta)} förlorar sina yrkanden (#284).",
        f"{med_satser} av {sum(len(y) for y in efter.values())} yrkanden skulle ha att-satser.",
    ]
    for k in [*andrade, *nya, *borta][:exempel]:
        organ, nyckel, paragraf = k
        ut.append(f"  {organ} {nyckel} § {paragraf}: {len(fore.get(k, []))} yrkanden före, {len(efter.get(k, []))} efter")
        for rubrik, lista in (("före", fore.get(k, [])), ("efter", efter.get(k, []))):
            for text, personer, _ in lista:
                kort = text if len(text) <= 100 else f"{text[:99]}…"
                ut.append(f"    {rubrik}: [{', '.join(personer)}] {kort}")
    return ut


def _skal(conn) -> list[str]:
    """Paragraferna med skäl för återremiss (#347), och vem som lämnat dem."""
    rader = conn.execute(
        """
        SELECT s.organ, s.nyckel, b.paragraf, r.personer FROM aterremisskal r
        JOIN behandling b ON b.id = r.behandling_id JOIN sammantrade s ON s.id = b.sammantrade_id
        ORDER BY s.organ, s.nyckel, b.paragraf, r.ordning
        """).fetchall()
    ut = [f"Skäl för återremiss: {len(rader)} skäl i {len({(r['organ'], r['nyckel'], r['paragraf']) for r in rader})} "
          "paragrafer (#347)."]
    return ut + [f"  {r['organ']} {r['nyckel']} § {r['paragraf']}: "
                 + (", ".join(f"{p['namn']} ({p['parti'] or '?'})" for p in r["personer"]) or "utan angiven person")
                 for r in rader]


# Rösterna per votering (#297): (organ, sammanträdets nyckel, paragraf, votering) →
# [(namn, parti, röst, ersatt, ersatt_parti)].
_Roster = dict[tuple[str, str, int, int], list[tuple]]


def _roster(conn) -> _Roster:
    ut: _Roster = {}
    for r in conn.execute(
        """
        SELECT s.organ, s.nyckel, b.paragraf, v.ordning AS votering, r.namn, r.parti, r.rost, r.ersatt, r.ersatt_parti
        FROM rost r JOIN votering v ON v.id = r.votering_id JOIN behandling b ON b.id = v.behandling_id
        JOIN sammantrade s ON s.id = b.sammantrade_id
        ORDER BY s.organ, s.nyckel, b.paragraf, b.ordning, v.ordning, r.ordning
        """
    ):
        ut.setdefault((r["organ"], r["nyckel"], r["paragraf"], r["votering"]), []).append(
            (r["namn"], r["parti"], r["rost"], r["ersatt"], r["ersatt_parti"]))
    return ut


def _rostandringar(fore: _Roster, efter: _Roster) -> list[str]:
    """Antalet röster per sammanträde som får parti, och som ändras på annat sätt. En röst som får parti
    kan också få ett annat namn ("Jonas Bergström, ordförande S" blir "Jonas Bergström"), men samma röst
    och samma ersatta ledamot."""
    far_parti: Counter = Counter()
    andra: Counter = Counter()
    for k in fore.keys() | efter.keys():
        f, e = fore.get(k, []), efter.get(k, [])
        if len(f) != len(e):
            andra[k[:2]] += max(len(f), len(e))
            continue
        for a, b in zip(f, e):
            if a == b:
                continue
            if a[1] is None and b[1] is not None and a[2:] == b[2:]:
                far_parti[k[:2]] += 1
            else:
                andra[k[:2]] += 1
    ut = [f"Röster: {sum(far_parti.values())} röster får parti och {sum(andra.values())} röster ändras på annat "
          "sätt (#297)."]
    for organ, nyckel in sorted(far_parti.keys() | andra.keys()):
        ut.append(f"  {organ} {nyckel}: {far_parti[organ, nyckel]} röster får parti, "
                  f"{andra[organ, nyckel]} ändras på annat sätt")
    return ut


def _skriv_granskningar(upphorda: list[str]) -> None:
    print(f"{len(upphorda)} granskningar av protokoll upphör, eftersom tolkningen ändras (#176){':' if upphorda else '.'}")
    for protokoll in upphorda:
        print(f"  {protokoll}")


def _skriv(plan: dict, nya: list[str]) -> None:
    print(f"Nya namn i registret ({len(nya)}):")
    for n in nya:
        print(f"  {n}")
    for rad in namnvarianter.skriv_plan(plan):
        print(rad)


if __name__ == "__main__":
    main()
