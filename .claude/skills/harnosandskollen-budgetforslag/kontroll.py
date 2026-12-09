"""Kontrollerar planförutsättningarna och budgetförslagen i en mapp, utan databas.

    uv run --directory backend python ../.claude/skills/harnosandskollen-budgetforslag/kontroll.py ../data/budgetforslag --ar 2027

Läser mappen på samma sätt som inläsningen (`app.budgetforslag.las_mapp`), så ett fel som stoppar
inläsningen stoppar också kontrollen. Skriver per budgetår:

- kontrollsummorna i planförutsättningarna,
- per förslag: skattesats, budgeterat och beräknat resultat med skillnaden, ram och förändring per nämnd,
  åtgärdernas täckning (en nämnd vars åtgärder inte är avlästa avviker), investeringarna per nämnd mot
  planförutsättningens investeringsbudget (#266: projekten mot förändringen per nämnd och förslagets angivna
  totalsumma mot summan per nämnd, mer än 0,5 mnkr avviker, och investeringar som inte är avlästa avviker), och
  vilken version av planförutsättningarna förslaget räknat från,
- för uppföljningen (`uppfoljning.json`, #83 och #322): avvikelsen som dokumentet anger mot den räknade för årets
  resultat och nämnderna, och raderna i Investeringar och finansiering med avvikelsen med dokumentets tecken. Med
  `--databas` kontrolleras utfallet för låneskulden och de likvida medlen mot SCB i databasen. Utan den görs den
  kontrollen i utkastet efter inläsningen.

Rader som behöver en anmärkning eller en rättelse märks AVVIKER.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app import budgetforslag as bf
from app import planforutsattningar as pf
from app import uppfoljning as uf

# Förslagen redovisar oftast hela mnkr, så avrundningen ger skillnader under de här gränserna.
SKILLNAD_MNKR = 2.0  # budgeterat − beräknat resultat
# Förslagets egen planförutsättning (ram − förändring) mot den gemensamma. Förändringen är förslagets eget
# beslut och avrundas inte, så bara ramens avrundning till hela mnkr (högst 0,5) skiljer dem åt.
VERSION_MNKR = 0.5
PROCENT_PE = 0.1  # förslagets resultat i procent mot dess mnkr räknat på basen
KONTROLL_MNKR = 0.3  # kontrollsumma i planförutsättningarna: beloppen har en decimal, så avrundningen ger några tiondelar


def _flagga(avviker: bool) -> str:
    return "  AVVIKER" if avviker else ""


def _tal(v: float | None, dec: int = 1) -> str:
    return "–" if v is None else f"{v:.{dec}f}"


def _budgetarets(post: dict | list | None, ar: int) -> dict | None:
    """Posten för budgetåret i det tidigare formatet med planår, annars posten själv."""
    if isinstance(post, list):
        return next((p for p in post if p.get("ar") in (None, ar)), None)
    return post


def version(ra: dict, ar: int, nt: dict) -> list[str]:
    """Det som visar vilken version av planförutsättningarna förslaget räknat från."""
    ut = []
    for r in ra.get("ramar") or []:
        if r.get("ar") not in (None, ar) or r.get("mnkr") is None or r.get("forandring") is None:
            continue
        egen, gemensam = r["mnkr"] - r["forandring"], nt["ramar"].get(r["organ"])
        if gemensam is None:
            ut.append(f"    {r['organ']}: finns inte i planförutsättningarna{_flagga(True)}")
            continue
        ut.append(f"    {r['organ']}: ram − förändring {_tal(egen)}, gemensam plan {_tal(gemensam)}"
                  f"{_flagga(abs(egen - gemensam) > VERSION_MNKR + 0.001)}")
    skatt = ra.get("skattesats") or {}
    if skatt.get("procent") is not None and skatt.get("ore") is None and skatt.get("forandring") is None:
        ut.append(f"    skattesats {skatt['procent']} %, gemensam {nt['skattesats']} % (läses som förändring "
                  f"{round((skatt['procent'] - nt['skattesats']) * 100)} öre)")
    return ut


def resultatet(ra: dict, ar: int, nt: dict, ore: int) -> list[str]:
    """Förslagets resultat i procent mot dess eget belopp i mnkr, när det anger båda."""
    r = _budgetarets(ra.get("resultat"), ar) or {}
    if r.get("procent") is None or r.get("mnkr") is None:
        return []
    procent = r["mnkr"] / bf.bas(nt, ore) * 100
    return [(f"    förslagets {r['mnkr']} mnkr är {procent:.2f} % av basen, förslaget anger {r['procent']} %"
            f"{_flagga(abs(procent - r['procent']) > PROCENT_PE)}")]


def investeringarna(inv: dict) -> list[str]:
    """Investeringarna per nämnd (#266): summan av projekten mot förändringen per nämnd, och förslagets angivna
    totalsumma mot summan per nämnd. Investeringar som inte är avlästa avviker."""
    if not inv["avlast"]:
        return [f"  investeringarna är inte avlästa{_flagga(True)}"]
    ut = [f"  investeringar: {_tal(inv['mnkr'])} mnkr, plan {_tal(inv['plan'])}, förändring {_tal(inv['forandring'])}"]
    for n in inv["namnder"]:
        if not n["anges"]:
            continue
        p = n["projekt"]
        projekt = (f"{p['antal']} projekt " + (f"för {_tal(p['mnkr'])}" if p["mnkr"] is not None else "utan belopp")
                   if p["antal"] else "inga projekt")
        avviker = (p["mnkr"] is not None and n["forandring"] is not None
                   and abs(p["mnkr"] - n["forandring"]) > VERSION_MNKR + 0.001)
        ut.append(f"    {n['organ']}: {_tal(n['mnkr'])}, plan {_tal(n['plan'])}, förändring {_tal(n['forandring'])}, "
                  f"{projekt}{_flagga(avviker)}")
    oforandrade = [n["organ"] for n in inv["namnder"] if not n["anges"]]
    if oforandrade:
        ut.append(f"    oförändrade: {', '.join(oforandrade)}")
    if inv["angivet"] is not None:
        ut.append(f"    angiven totalsumma {_tal(inv['angivet']['mnkr'])} mot summan per nämnd {_tal(inv['mnkr'])}"
                  f"{_flagga(abs(inv['avvikelse']) > VERSION_MNKR + 0.001)}")
    return ut


def forslaget(f: bf.Forslag, ra: dict, nt: dict | None) -> None:
    b = bf.berakning(f.uppgifter, nt)
    print(f"\n-- {f.filnamn}: {'+'.join(f.partier)}, {f.titel}{' (antagen)' if f.antagen else ''}")
    if f.anmarkning:
        print(f"  anmärkning: {f.anmarkning}")
    skatt = b["skattesats"]
    print(f"  skattesats: {_tal(skatt['procent'], 2)} % ({skatt['ore'] if skatt['ore'] is not None else '–'} öre), "
          f"skatteintäkternas förändring {_tal(b['skattejustering'])} mnkr")
    res = b["resultat"]
    if res is None:
        print(f"  budgeterat resultat: saknas{_flagga(True)}")
    else:
        print(f"  budgeterat resultat: {res['procent']} % = {_tal(res['mnkr'])} mnkr")
    if nt is not None:
        print(f"  beräknat resultat: {_tal(b['plan_resultat'])} − {_tal(b['forandring'])} + "
              f"{_tal(b['skattejustering'])} = {_tal(b['beraknat'])} mnkr")
        d = b["differens"]
        print(f"  skillnad budgeterat − beräknat: {_tal(d)} mnkr"
              f"{_flagga(d is None or abs(d) >= SKILLNAD_MNKR)}")
    print("  ramar (mnkr, plan, förändring, åtgärder):")
    for r in b["ramar"]:
        t = r["atgarder"]
        if not t["avlast"]:
            tackning = "åtgärderna är inte avlästa"
        elif t["antal"]:
            tackning = (f"{t['antal']} {'åtgärd' if t['antal'] == 1 else 'åtgärder'} " + (f"för {_tal(t['mnkr'])}" if t['mnkr'] is not None else "utan belopp"))
        else:
            tackning = "inga åtgärder anges"
        print(f"    {r['organ']}: {_tal(r['mnkr'])}, {_tal(r['plan'])}, {_tal(r['forandring'])}, {tackning}"
              f"{_flagga((nt is not None and r['plan'] is None) or not t['avlast'])}")
    if nt is not None:
        tas_inte_upp = [o for o in nt["ramar"] if o not in {r["organ"] for r in b["ramar"]}]
        if tas_inte_upp:
            print(f"    tas inte upp (räknas som oförändrade): {', '.join(tas_inte_upp)}")
    for rad in investeringarna(b["investeringar"]):
        print(rad)
    if nt is not None:
        rader = version(ra, f.budgetar, nt) + resultatet(ra, f.budgetar, nt, skatt["ore"] or 0)
        if rader:
            print("  version av planförutsättningarna:")
            print("\n".join(rader))


def uppfoljningen(u: uf.Uppfoljning, scb: dict | None) -> None:
    """Uppföljningen för året: dokumentets avvikelser mot de räknade, och Investeringar och finansiering (#322)."""
    b = uf.berakning(u.uppgifter, None, scb=scb)
    print(f"\n-- {u.filnamn}: " + ", ".join(u.uppgifter[k]["titel"] for k in uf.DOKUMENT if k in u.uppgifter))
    for namn, k in [("årets resultat", b["resultat"]["kontroll"]),
                    *((n["organ"], n["kontroll"]) for n in b["namnder"])]:
        if k:
            print(f"  {namn}: avvikelse anges {_tal(k['angiven'])} (s. {k['sida']}), räknad {_tal(k['raknad'])}"
                  f"{_flagga(not k['stammer'])}")
    f = b["finansiering"]
    if f is None:
        print(f"  investeringar och finansiering är inte avlästa{_flagga(True)}")
        return
    print("  investeringar och finansiering (budget, prognos, utfall, avvikelse):")
    for r in f["rader"]:
        varden = ", ".join(f"{_tal(r[k]['mnkr'])} s. {r[k]['sida']}" if r[k] else "anges inte"
                           for k in ("budget", "prognos", "utfall", "avvikelse"))
        print(f"    {r['titel']}: {varden}")
        k = r["kontroll"]
        if k:
            print(f"      avvikelsen {k['tecken'] or ''}: anges {_tal(k['angiven'])}, räknad {_tal(k['raknad'])}"
                  f"{_flagga(not k['stammer'])}")
        s = r["scb"]
        if s is None:
            continue
        if scb is None:
            print("      SCB: kontrolleras i utkastet efter inläsningen (kör med --databas för att se den här)")
        elif s["mnkr"] is None:
            print("      SCB: har inget värde för året än")
        elif s["differens"] is not None:
            print(f"      SCB ({s['matt']}): {_tal(s['mnkr'])}, skillnad {_tal(s['differens'])}"
                  f"{_flagga(not s['stammer'])}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Kontrollerar planförutsättningarna och budgetförslagen i en mapp.")
    p.add_argument("mapp", type=Path, help=f"mappen med {pf.FILNAMN} och <budgetår>/")
    p.add_argument("--ar", type=int, help="bara det här budgetåret")
    p.add_argument("--databas", help="Postgres-adress, för att kontrollera uppföljningen mot SCB:s värden")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        fil = a.mapp / pf.FILNAMN
        planer = {x.budgetar: x.uppgifter for x in pf.las_excel(fil)} if fil.exists() else {}
        nyckeltal = {(ar, ""): pf.nyckeltal(u) for ar, u in planer.items()}
        # En ytterligare budgetbehandling i en undermapp kan ha egna planförutsättningar för budgetåret (#247).
        for ar, bb, katalog in bf.undermappar(a.mapp):
            if bb and (katalog / pf.FILNAMN).exists():
                [egen] = pf.las_excel(katalog / pf.FILNAMN, ar, bb)
                nyckeltal[(ar, bb)] = pf.nyckeltal(egen.uppgifter)
        forslag = bf.las_mapp(a.mapp, nyckeltal)
        uppfoljningar = {u.budgetar: u for u in uf.las_mapp(a.mapp)}
    except pf.Ogiltig as e:
        sys.exit(f"Inläsningen skulle avbrytas: {e}")
    for ar in sorted({f.budgetar for f in forslag} | set(planer) | set(uppfoljningar)):
        if a.ar and ar != a.ar:
            continue
        print(f"\n===== Budgetår {ar}")
        nt = nyckeltal.get((ar, ""))
        if nt is None:
            print("Inga planförutsättningar: förslagen visas utan förändring och beräknat resultat.")
        else:
            print(f"Planförutsättningar: skattesats {nt['skattesats']} %, skatteintäkter {_tal(nt['skatteintakter'])}, "
                  f"bidrag {_tal(nt['bidrag'])}, resultat {_tal(nt['resultat'])}, nämnderna "
                  f"{_tal(sum(nt['ramar'].values()))} mnkr")
            for k in pf.kontroller(planer[ar]):
                if "procent" in k:
                    print(f"  {k['post']}: {k['procent']} %")
                else:
                    print(f"  kontroll {k['tabell']} {k['post']}: angivet {_tal(k['angivet'])}, summa {_tal(k['summa'])}, "
                          f"differens {_tal(k['differens'])}{_flagga(abs(k['differens']) > KONTROLL_MNKR)}")
        for bb in dict.fromkeys(x.budgetbehandling for x in forslag if x.budgetar == ar):
            if bb:
                egna = (ar, bb) in nyckeltal
                print(f"\n--- Budgetbehandling {bb}: {'egna' if egna else 'budgetårets'} planförutsättningar")
            beskrivning = a.mapp / str(ar) / bb / bf.BESKRIVNING if bb else a.mapp / str(ar) / bf.BESKRIVNING
            poster = json.loads(beskrivning.read_text(encoding="utf-8")).get("forslag", {}) if beskrivning.exists() else {}
            for f in (x for x in forslag if x.budgetar == ar and x.budgetbehandling == bb):
                forslaget(f, poster.get(f.filnamn, {}), bf._nt(nyckeltal, ar, bb))
        if ar in uppfoljningar:
            scb = None
            if a.databas:
                from app import db

                with db.connect(a.databas) as conn:
                    scb = uf.scbvarden(conn, ar)
            uppfoljningen(uppfoljningar[ar], scb)


if __name__ == "__main__":
    main()
