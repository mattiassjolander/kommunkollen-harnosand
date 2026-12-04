"""Partiernas budgetförslag (#48, #58, kravspec 17A).

Förslagen läggs lokalt i `data/budgetforslag/<budgetår>/` med filnamnet efter partiförkortningarna
bakom förslaget (`S.pdf`, `L+M.pdf`, `S-tillagg.pdf`). Budgetåret är året budgeten gäller. Bredvid
filerna beskriver `budget.json` varje förslag: ram per nämnd, skattesatsens förändring och budgeterat
resultat för budgetåret, med sidhänvisning för varje siffra. Filen tas fram en gång per år genom att
läsa dokumenten (de har olika tabelluppläggning och en del är inskannade).

Alla förslag för ett budgetår utgår från samma planförutsättningar (`planforutsattningar.xlsx` i
mappen, se `planforutsattningar.py`). Ett förslag lagrar ramar i mnkr, skattesatsens förändring i öre
och resultatet i procent av skatteintäkter och generella bidrag. Förändringen per nämnd, resultatet
i mnkr och det beräknade resultatet räknas fram.

`python -m app.budgetforslag MAPP --redaktor EPOST` läser planförutsättningarna och förslagen i mappen
och skapar utkast, liksom budget jämfört med utfall (`uppfoljning.json` i årsmappen, se `uppfoljning.py`).
Med `-` som mapp läses en tar-ström från stdin, så att mappen kan skickas till servern:

    tar -C data -c budgetforslag | ssh server 'docker compose exec -T backend
        /app/.venv/bin/python -m app.budgetforslag - --redaktor EPOST'

Ett utkast rättas av en redaktör och publiceras av en utgivare (utkast → granskad → publicerad).
Ingen godkänner ett förslag som hen själv läst in eller ändrat. Läsaren ser bara publicerade
förslag, bredvid varandra och bredvid den antagna budgeten för året när den finns.

En utgivare kan återkalla ett publicerat förslag direkt, med motivering, när det innehåller fel (#76).
Förslaget försvinner då ur jämförelsen och en notis står i stället, tills en rättad version har
publicerats. Voteringarna och yrkandena i protokollet påverkas inte.

Ett utkast eller ett granskat förslag som inte ska publiceras, till exempel fel fil, kasseras av en utgivare med
motivering (#206). Det blir återkallat men har aldrig publicerats, så läsaren ser ingen notis. Det finns kvar som
historik, och nästa inläsning av filen skapar ett nytt utkast.

Ett publicerat eller återkallat förslag ändras genom en ny version (#76, del 2): ett utkast med samma uppgifter
och en motivering, som rättas här och publiceras som vanligt. Läsaren ser den märkt "Ändrad efter publicering"
och kan öppna den förra versionen. En ny inläsning av en ändrad fil skapar också en ny version.

Ett förslag kan ha en summering med samma frågor för alla förslag (`MALL`), som märks Analys, och en
hänvisning till behandlingen i kommunfullmäktige där det ställdes. Ur behandlingen kopplas partiets
yrkande och voteringarna automatiskt (#48).

Ett budgetår kan ha flera budgetbehandlingar (#247), till exempel när en ny majoritet lägger fram en ny årsplan
efter ett val. Årsmappen är årets första budgetbehandling. Varje ytterligare budgetbehandling har en undermapp,
t.ex. `2027/november/`, med en egen `budget.json` och en egen `planforutsattningar.xlsx` (bara fliken för
budgetåret) om förutsättningarna har ändrats. Annars gäller budgetårets. Nyckeln får undermappen som prefix
(`november/M+S`), så att samma partier i olika budgetbehandlingar inte krockar.

Budgetbehandlingarna ordnas med årsmappen först och sedan undermapparna efter fullmäktiges datum. Den gällande
årsplanen är den antagna budgeten (antagen, typ budget) i den senaste budgetbehandlingen som har en. En tidigare
antagen årsplan visas fortfarande, märkt "Tidigare årsplan" med länk till den som ersatte den. Varje
budgetbehandling jämförs för sig, mot sin egen årsplan, och den nyare får "Ändringar mot tidigare årsplan": ram
per nämnd, skattesats och resultat, räknade ur de lagrade uppgifterna. Före antagandet läses en ny årsplan in som
ett vanligt förslag med antagen = nej. Den blir gällande först när en redaktör markerar den som antagen och den
publiceras. Inget byts automatiskt efter ett datum.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from . import planforutsattningar as pf
from . import db, kassering, protokoll, skatteunderlag, uppfoljning
from .planforutsattningar import EjTillatet, Konflikt, Ogiltig

__all__ = ["EjTillatet", "Konflikt", "Ogiltig"]

FILTYPER = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
BESKRIVNING = "budget.json"
_PARTI = re.compile(r"[A-ZÅÄÖ]{1,4}")
_NYCKEL = re.compile(r"(?P<partier>[A-Za-zÅÄÖåäö]+(?:\+[A-ZÅÄÖ]{1,4})*)(?:-(?P<variant>[\w-]+))?")
# Undermappen för en ytterligare budgetbehandling (#247), t.ex. `november`.
_MAPP = re.compile(r"[a-zåäö][a-zåäö0-9-]*")


def _nt(nyckeltal: dict, budgetar: int, budgetbehandling: str = "") -> dict | None:
    """Planförutsättningarnas nyckeltal för budgetbehandlingen: egna om den har några, annars budgetårets.
    `nyckeltal` har nycklarna (budgetår, budgetbehandling), eller budgetåret för årets första."""
    if budgetbehandling and (budgetar, budgetbehandling) in nyckeltal:
        return nyckeltal[(budgetar, budgetbehandling)]
    return nyckeltal.get((budgetar, ""), nyckeltal.get(budgetar))


# Uppgifterna


def _tal(v: Any, falt: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise Ogiltig(f"{falt} ska vara ett tal")
    return float(v)


def _sida(v: Any, falt: str, sidor: bool) -> dict:
    """{"sida": n} för en PDF. Ett Word-dokument har inga fasta sidor, så där anges ingen."""
    if not sidor:
        if v is not None:
            raise Ogiltig(f"{falt}: ett Word-dokument har inga fasta sidor, ange ingen sida")
        return {}
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        raise Ogiltig(f"{falt}: sidan ska vara ett heltal från 1")
    return {"sida": v}


def _ar(post: dict, budgetar: int, falt: str) -> int | None:
    """Året i en post i det tidigare formatet med planår. Saknas det gäller posten budgetåret."""
    v = post.get("ar")
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or not budgetar - 1 <= v <= budgetar + 4:
        raise Ogiltig(f"{falt}: året ska ligga mellan {budgetar - 1} och {budgetar + 4}")
    return v


def _valfria(post: dict, falt: str, namn: tuple[str, ...]) -> dict:
    """De av fälten `namn` som finns, som tal. Minst ett krävs."""
    ut = {n: _tal(post[n], f"{falt} ({n})") for n in namn if post.get(n) is not None}
    if not ut:
        raise Ogiltig(f"{falt}: ange {' eller '.join(namn)}")
    return ut


def _textposter(v: Any, falt: str, sidor: bool, vad: str, lista: str) -> list[dict]:
    """Åtgärder eller investeringsprojekt: [{text, mnkr?, sida}]. Ogiltig vid fel."""
    if v is None:
        return []
    if not isinstance(v, list):
        raise Ogiltig(f"{falt}: {lista} ska vara en lista")
    ut = []
    for i, a in enumerate(v):
        f = f"{falt}, {vad} {i + 1}"
        if not isinstance(a, dict):
            raise Ogiltig(f"{f} ska vara ett objekt med text, mnkr och sida")
        okanda = set(a) - {"text", "mnkr", "sida"}
        if okanda:
            raise Ogiltig(f"{f}: okända fält: {', '.join(sorted(okanda))}")
        text = a.get("text")
        if not isinstance(text, str) or not text.strip():
            raise Ogiltig(f"{f}: text saknas")
        post: dict = {"text": " ".join(text.split())}
        if a.get("mnkr") is not None:
            post["mnkr"] = round(_tal(a["mnkr"], f"{f} (mnkr)"), 3)
        ut.append(post | _sida(a.get("sida"), f, sidor))
    return ut


def atgarder(v: Any, falt: str, sidor: bool) -> list[dict]:
    """Åtgärderna för en ram (#57): [{text, mnkr?, sida}]. Texten är ett citat eller en kort sammanfattning
    av det som står i förslaget, beloppet är ramens förändring i mnkr om förslaget anger det, och sidan
    krävs för en PDF men anges inte för ett Word-dokument."""
    return _textposter(v, falt, sidor, "åtgärd", "atgarder")


def investeringar(v: Any, budgetar: int, sidor: bool, nt: dict | None) -> dict:
    """Förslagets investeringsbudget (#266): {namnder: [{organ, mnkr | forandring, sida, projekt?}], totalt?}.

    Nämnderna heter som i planförutsättningarna. En förändring räknas om till mnkr mot planförutsättningens
    investeringsbudget för nämnden. `projekt` är förslagets investeringsprojekt för nämnden, som åtgärderna: text,
    mnkr (negativt för en minskning) och sida. `totalt` är förslagets egen totalsumma, {mnkr, sida}, som
    kontrolleras mot summan per nämnd.

    Att fältet finns betyder att redaktören har läst av investeringarna. En tom lista betyder att förslaget inte
    ändrar planförutsättningens investeringar, och utan fältet är investeringarna inte avlästa. Ogiltig vid fel."""
    if not isinstance(v, dict):
        raise Ogiltig("investeringar ska vara ett objekt: {namnder: [...], totalt: {mnkr, sida}}")
    okanda = set(v) - {"namnder", "totalt"}
    if okanda:
        raise Ogiltig(f"investeringar: okända fält: {', '.join(sorted(okanda))}")
    namnder_in = v.get("namnder") or []
    if not isinstance(namnder_in, list):
        raise Ogiltig("investeringar: namnder ska vara en lista")
    plan = (nt or {}).get("investeringar", {})
    kanda = set((nt or {}).get("ramar", {})) | set(plan)
    namnder = []
    for i, n in enumerate(namnder_in):
        f = f"investering {i + 1}"
        if not isinstance(n, dict):
            raise Ogiltig(f"{f} ska vara ett objekt med organ, mnkr eller forandring, sida och projekt")
        okanda = set(n) - {"organ", "mnkr", "forandring", "sida", "projekt"}
        if okanda:
            raise Ogiltig(f"{f}: okända fält: {', '.join(sorted(okanda))}")
        organ = n.get("organ")
        if not isinstance(organ, str) or not organ.strip():
            raise Ogiltig(f"{f}: organ saknas")
        organ = organ.strip()
        if nt is not None and organ not in kanda:
            raise Ogiltig(f"{f}: okänd nämnd {organ}, nämnderna heter som i planförutsättningarna för {budgetar}")
        varden = _valfria(n, f, ("mnkr", "forandring"))
        if "mnkr" in varden:
            mnkr = varden["mnkr"]
        elif nt is None:
            raise Ogiltig(f"{f} ({organ}): ange mnkr, förändringen räknas bara om när planförutsättningarna för "
                          f"{budgetar} finns")
        elif organ not in plan:
            raise Ogiltig(f"{f}: {organ} har ingen investeringsbudget i planförutsättningarna för {budgetar}, ange mnkr")
        else:
            mnkr = plan[organ] + varden["forandring"]
        post = {"organ": organ, "mnkr": round(mnkr, 3)} | _sida(n.get("sida"), f, sidor)
        if n.get("projekt") is not None:
            post["projekt"] = _textposter(n["projekt"], f"{f} ({organ})", sidor, "projekt", "projekt")
        namnder.append(post)
    if len({n["organ"] for n in namnder}) != len(namnder):
        raise Ogiltig("investeringar: samma nämnd står flera gånger")
    ut: dict = {"namnder": namnder}
    t = v.get("totalt")
    if t is not None:
        if not isinstance(t, dict) or set(t) - {"mnkr", "sida"} or t.get("mnkr") is None:
            raise Ogiltig("investeringar: totalt ska vara {mnkr, sida}")
        ut["totalt"] = {"mnkr": round(_tal(t["mnkr"], "investeringar totalt (mnkr)"), 3)} | _sida(
            t.get("sida"), "investeringar totalt", sidor)
    return ut


# En förändring under 0,05 mnkr är avrundning, inte en ändrad ram.
OFORANDRAD_MNKR = 0.05


def tackning(ram: dict, forandring: float | None) -> dict:
    """Hur stor del av ramens förändring åtgärderna förklarar: antal och summan av beloppen (None om inget
    belopp anges).

    `avlast` är sant när redaktören har läst av åtgärderna för ramen: fältet `atgarder` finns, och en tom
    lista betyder att förslaget inte anger några. `saknas` är sant när ramen ändras men förslaget enligt
    avläsningen inte anger några åtgärder."""
    avlast = "atgarder" in ram
    atg = ram.get("atgarder") or []
    belopp = [a["mnkr"] for a in atg if "mnkr" in a]
    andras = forandring is not None and abs(forandring) >= OFORANDRAD_MNKR
    return {"antal": len(atg), "mnkr": round(sum(belopp), 3) if belopp else None, "avlast": avlast,
            "saknas": avlast and not atg and andras}


# Summeringen: samma frågor, i samma ordning, för alla förslag. Svaren återger vad förslaget säger
# och värderar det inte. En fråga som förslaget inte tar upp besvaras med {"anges_inte": true}.
MALL: list[tuple[str, str]] = [
    ("prioriteringar", "Vilka verksamheter prioriterar förslaget?"),
    ("besparingar", "Var föreslår förslaget lägre kostnader?"),
    ("skatt_och_avgifter", "Vad föreslår förslaget om skattesats, avgifter och taxor?"),
    ("resultat", "Vilket resultat budgeterar förslaget, och hur motiveras det?"),
    ("investeringar", "Vad föreslår förslaget om investeringar och lån?"),
    ("ovrigt", "Vad föreslår förslaget utöver budgetmodellen, till exempel uppdrag eller organisation?"),
]
_DATUM = re.compile(r"\d{4}-\d{2}-\d{2}")


def summering(v: Any, sidor: bool) -> dict:
    """Validerar summeringen: ett svar per fråga i `MALL`, {text, sidor} eller {anges_inte: true}.
    Sidorna krävs för en PDF och anges inte för ett Word-dokument."""
    if not isinstance(v, dict):
        raise Ogiltig("summering ska vara ett objekt med ett svar per fråga")
    fragor = [f for f, _ in MALL]
    okanda = set(v) - set(fragor)
    if okanda:
        raise Ogiltig(f"summering: okända frågor: {', '.join(sorted(okanda))}")
    if saknas := [f for f in fragor if f not in v]:
        raise Ogiltig(f"summering: svar saknas för {', '.join(saknas)}")
    ut = {}
    for f in fragor:
        svar = v[f]
        if not isinstance(svar, dict):
            raise Ogiltig(f"summering {f} ska vara {{text, sidor}} eller {{anges_inte: true}}")
        if svar.get("anges_inte") is True:
            if set(svar) != {"anges_inte"}:
                raise Ogiltig(f"summering {f}: ett svar med anges_inte har ingen text")
            ut[f] = {"anges_inte": True}
            continue
        if set(svar) - {"text", "sidor"}:
            raise Ogiltig(f"summering {f}: okända fält: {', '.join(sorted(set(svar) - {'text', 'sidor'}))}")
        text = svar.get("text")
        if not isinstance(text, str) or not text.strip():
            raise Ogiltig(f"summering {f}: text saknas")
        s_in = svar.get("sidor")
        if not sidor:
            if s_in:
                raise Ogiltig(f"summering {f}: ett Word-dokument har inga fasta sidor, ange inga sidor")
            ut[f] = {"text": text.strip()}
            continue
        if (not isinstance(s_in, list) or not s_in
                or not all(isinstance(x, int) and not isinstance(x, bool) and x >= 1 for x in s_in)):
            raise Ogiltig(f"summering {f}: sidor ska vara en lista med sidnummer från 1")
        ut[f] = {"text": text.strip(), "sidor": sorted(set(s_in))}
    return ut


def behandling(v: Any) -> dict:
    """Hänvisningen till behandlingen där förslaget ställdes: {organ, datum, paragraf}. Organet är KF om
    det utelämnas."""
    if not isinstance(v, dict) or set(v) - {"organ", "datum", "paragraf"}:
        raise Ogiltig("behandling ska vara {organ, datum, paragraf}, t.ex. {\"datum\": \"2026-06-15\", \"paragraf\": 108}")
    organ = v.get("organ", "KF")
    if not isinstance(organ, str) or not organ.strip():
        raise Ogiltig("behandling: organet saknas")
    if not isinstance(v.get("datum"), str) or not _DATUM.fullmatch(v["datum"]):
        raise Ogiltig("behandling: datum ska anges som ÅÅÅÅ-MM-DD")
    p = v.get("paragraf")
    if isinstance(p, bool) or not isinstance(p, int) or p < 1:
        raise Ogiltig("behandling: paragrafen ska vara ett heltal från 1")
    return {"organ": organ.strip(), "datum": v["datum"], "paragraf": p}


def skattejustering(nt: dict, ore: int) -> float:
    """Skatteintäkternas förändring i mnkr när skattesatsen ändras med `ore` öre."""
    return nt["skatteintakter"] * ore / 100 / nt["skattesats"]


def bas(nt: dict, ore: int) -> float:
    """Basen för resultatet i procent: förslagets skatteintäkter och generella bidrag och utjämning."""
    return nt["skatteintakter"] + nt["bidrag"] + skattejustering(nt, ore)


def uppgifter(data: Any, budgetar: int, sidor: bool = True, nt: dict | None = None) -> dict:
    """Validerar uppgifterna och för dem till budgetmodellen för budgetåret. Ogiltig vid fel.

    `nt` är nyckeltalen ur årets planförutsättningar (`planforutsattningar.nyckeltal`), None om de saknas.
    Uppgifterna är det som står i dokumentet, med sida när dokumentet har fasta sidor (`sidor`, PDF):

    - `ramar`: per nämnd, {mnkr} eller {forandring} mot planförutsättningen. Lagras som mnkr. En ram kan ha
      `atgarder`, en lista med besparingar och satsningar (`atgarder`, #57). En tom lista betyder att
      förslaget inte anger några, och utan fältet är åtgärderna inte avlästa (`tackning`).
    - `skattesats`: {ore}, {forandring} i procentenheter (−0,10 för "10 öre lägre") eller {procent}.
      Lagras som förändring i öre, eller som procent när planförutsättningar saknas. Utelämnad är 0 öre.
    - `resultat`: {procent} av skatteintäkter och generella bidrag, eller {mnkr}. Lagras som procent.
    - `behandling`: {organ, datum, paragraf} där förslaget ställdes (`behandling`).
    - `summering`: ett svar per fråga i `MALL` (`summering`). Den märks Analys när den visas.
    - `investeringar`: investeringsbudgeten per nämnd med investeringsprojekt (`investeringar`, #266). Utan fältet
      är investeringarna inte avlästa.

    Det tidigare formatet med planår (listor med `ar`) och `utgangslage` tas emot: bara budgetåret läses.
    """
    if not isinstance(data, dict):
        raise Ogiltig("Uppgifterna ska vara ett objekt")
    okanda = set(data) - {"skattesats", "resultat", "ramar", "utgangslage", "behandling", "summering", "investeringar"}
    if okanda:
        raise Ogiltig(f"Okända fält: {', '.join(sorted(okanda))}")

    skatt_in = data.get("skattesats")
    if skatt_in is None or skatt_in == {"ore": 0}:  # förslaget anger ingen skattesats: oförändrad
        skatt: dict = {"ore": 0}
    else:
        if not isinstance(skatt_in, dict):
            raise Ogiltig("skattesats ska vara {ore, sida}, {forandring, sida} eller {procent, sida}")
        v = _valfria(skatt_in, "skattesats", ("ore", "forandring", "procent"))
        sida = _sida(skatt_in.get("sida"), "skattesats", sidor)
        if "procent" in v and not 10 <= v["procent"] <= 40:
            raise Ogiltig("skattesatsen ska anges i procent, t.ex. 23.34")
        if "ore" in v:
            ore = v["ore"]
        elif "forandring" in v:
            ore = v["forandring"] * 100
        elif nt is not None:
            ore = (v["procent"] - nt["skattesats"]) * 100
        else:
            ore = None
        if ore is not None and abs(ore - round(ore)) > 0.001:
            raise Ogiltig("skattesatsens förändring ska vara hela öre")
        skatt = ({"ore": int(round(ore))} if ore is not None else {"procent": v["procent"]}) | sida
    ore_ = skatt.get("ore", 0)

    res_in = data.get("resultat")
    if isinstance(res_in, list):  # planår: bara budgetåret
        res_in = next((r for i, r in enumerate(res_in) if _ar(r, budgetar, f"resultat {i + 1}") in (None, budgetar)), None)
    resultat = None
    if res_in is not None:
        if not isinstance(res_in, dict):
            raise Ogiltig("resultat ska vara {procent, sida} eller {mnkr, sida}")
        v = _valfria(res_in, "resultat", ("procent", "mnkr"))
        if "procent" in v:
            procent = v["procent"]
        elif nt is not None:
            procent = round(v["mnkr"] / bas(nt, ore_) * 100, 3)
        else:
            raise Ogiltig(f"resultat: ange procent, mnkr räknas bara om när planförutsättningarna för {budgetar} finns")
        if not -50 <= procent <= 50:
            raise Ogiltig("resultat: procenten ska vara en andel av skatter och bidrag, t.ex. 2.3")
        resultat = {"procent": procent} | _sida(res_in.get("sida"), "resultat", sidor)

    ramar = []
    for i, r in enumerate(data.get("ramar") or []):
        f = f"ram {i + 1}"
        if not isinstance(r, dict):
            raise Ogiltig(f"{f} ska vara ett objekt")
        if _ar(r, budgetar, f) not in (None, budgetar):
            continue  # planår
        organ = r.get("organ")
        if not isinstance(organ, str) or not organ.strip():
            raise Ogiltig(f"{f}: organ saknas")
        organ = organ.strip()
        v = _valfria(r, f, ("mnkr", "forandring"))
        if "mnkr" in v:
            mnkr = v["mnkr"]
        elif nt is None:
            raise Ogiltig(f"{f} ({organ}): ange mnkr, förändringen räknas bara om när planförutsättningarna för "
                          f"{budgetar} finns")
        elif organ not in nt["ramar"]:
            raise Ogiltig(f"{f}: {organ} finns inte i planförutsättningarna för {budgetar}, ange mnkr")
        else:
            mnkr = nt["ramar"][organ] + v["forandring"]
        ram = {"organ": organ, "mnkr": round(mnkr, 3)} | _sida(r.get("sida"), f, sidor)
        if r.get("atgarder") is not None:  # en tom lista: förslaget anger inga åtgärder för ramen
            ram["atgarder"] = atgarder(r["atgarder"], f"{f} ({organ})", sidor)
        ramar.append(ram)
    if len({r["organ"] for r in ramar}) != len(ramar):
        raise Ogiltig("Samma nämnd står flera gånger")
    ut = {"skattesats": skatt, "resultat": resultat, "ramar": ramar}
    if data.get("behandling") is not None:
        ut["behandling"] = behandling(data["behandling"])
    if data.get("summering") is not None:
        ut["summering"] = summering(data["summering"], sidor)
    if data.get("investeringar") is not None:
        ut["investeringar"] = investeringar(data["investeringar"], budgetar, sidor, nt)
    return ut


def tidigare_format(u: dict) -> bool:
    """Uppgifter i formatet före #58, med planår och utgångsläge."""
    return "utgangslage" in u or isinstance(u.get("resultat"), list)


def berakning(u: dict, nt: dict | None) -> dict:
    """Det som räknas fram ur förslaget och planförutsättningarna.

    - ram och förändring per nämnd mot planförutsättningen (nämnder som förslaget inte tar upp är oförändrade),
    - skattesatsen (planförutsättningen ± förändringen) och skatteintäkternas förändring,
    - resultatet i procent och mnkr (av förslagets skatteintäkter och generella bidrag),
    - beräknat resultat: planförutsättningens resultat − summan av förändringarna + skatteförändringen,
    - differensen mellan förslagets resultat och det beräknade.

    Utan planförutsättningar (`nt` None) visas bara förslagets egna siffror."""
    ore = u["skattesats"].get("ore")
    res = u["resultat"]
    if nt is None:
        return {"planforutsattningar": False,
                "skattesats": {"procent": u["skattesats"].get("procent"), "ore": ore, "plan": None},
                "skattejustering": None,
                "ramar": [{"organ": r["organ"], "mnkr": r["mnkr"], "plan": None, "forandring": None,
                           "atgarder": tackning(r, None)} for r in u["ramar"]],
                "forandring": None, "resultat": {"procent": res["procent"], "mnkr": None} if res else None,
                "plan_resultat": None, "beraknat": None, "differens": None,
                "investeringar": investeringsberakning(u, None)}
    ore = ore or 0
    ramar = []
    for r in u["ramar"]:
        plan = nt["ramar"].get(r["organ"])
        forandring = round(r["mnkr"] - plan, 3) if plan is not None else None
        ramar.append({"organ": r["organ"], "mnkr": r["mnkr"], "plan": plan, "forandring": forandring,
                      "atgarder": tackning(r, forandring)})
    forandring = round(sum(r["forandring"] or 0 for r in ramar), 3)
    justering = skattejustering(nt, ore)
    beraknat = nt["resultat"] - forandring + justering
    mnkr = res["procent"] / 100 * bas(nt, ore) if res else None
    return {
        "planforutsattningar": True,
        "skattesats": {"procent": round(nt["skattesats"] + ore / 100, 2), "ore": ore, "plan": nt["skattesats"]},
        "skattejustering": round(justering, 1),
        "ramar": ramar,
        "forandring": forandring,
        "resultat": {"procent": res["procent"], "mnkr": round(mnkr, 1)} if res else None,
        "plan_resultat": nt["resultat"],
        "beraknat": round(beraknat, 1),
        "differens": round(mnkr - beraknat, 1) if mnkr is not None else None,
        "investeringar": investeringsberakning(u, nt),
    }


def investeringsberakning(u: dict, nt: dict | None) -> dict:
    """Förslagets investeringar per nämnd och totalt mot planförutsättningens investeringsbudget (#266).

    Bara det förslaget anger räknas: belopp och förändring. Effekter på resultat, avskrivningar, räntor, upplåning
    eller kassaflöde räknas inte fram. `avlast` är falskt när redaktören inte har läst av investeringarna, och då
    anges inga belopp. En avläst nämnd som förslaget inte tar upp är oförändrad (`anges` falskt). `projekt` är
    antalet investeringsprojekt och summan av deras belopp, mot förändringen. `angivet` är förslagets egen
    totalsumma och `avvikelse` den minus summan per nämnd."""
    plan = nt.get("investeringar", {}) if nt else {}
    plan_totalt = round(sum(plan.values()), 3) if plan else None
    inv = u.get("investeringar")
    if inv is None:
        return {"avlast": False, "namnder": [], "mnkr": None, "plan": plan_totalt, "forandring": None,
                "angivet": None, "avvikelse": None}
    angivna = {n["organ"]: n for n in inv["namnder"]}
    namnder = []
    for organ in dict.fromkeys([*plan, *angivna]):
        n, p = angivna.get(organ), plan.get(organ)
        mnkr = n["mnkr"] if n else p
        proj = (n or {}).get("projekt") or []
        belopp = [x["mnkr"] for x in proj if "mnkr" in x]
        namnder.append({"organ": organ, "mnkr": mnkr, "plan": p, "anges": n is not None,
                        "forandring": round(mnkr - p, 3) if p is not None else None,
                        "projekt": {"antal": len(proj), "mnkr": round(sum(belopp), 3) if belopp else None}})
    summa = round(sum(n["mnkr"] for n in namnder), 3)
    angivet = inv.get("totalt")
    return {"avlast": True, "namnder": namnder, "mnkr": summa, "plan": plan_totalt,
            "forandring": round(summa - plan_totalt, 3) if plan_totalt is not None else None,
            "angivet": angivet, "avvikelse": round(angivet["mnkr"] - summa, 3) if angivet else None}


def _partier(v: Any) -> list[str]:
    if not isinstance(v, list) or not v or not all(isinstance(p, str) and _PARTI.fullmatch(p) for p in v):
        raise Ogiltig("partier ska vara en lista med partiförkortningar, t.ex. [\"L\", \"M\"]")
    return sorted(set(v))


# Inläsning


@dataclass
class Forslag:
    budgetar: int
    nyckel: str
    filnamn: str
    innehall: bytes
    partier: list[str]
    titel: str
    typ: str
    antagen: bool
    uppgifter: dict
    anmarkning: str
    # Undermappen för en ytterligare budgetbehandling (#247), '' för årsmappen.
    budgetbehandling: str = ""

    @property
    def inlast(self) -> dict:
        return {"sha256": hashlib.sha256(self.innehall).hexdigest(), "partier": self.partier, "titel": self.titel,
                "typ": self.typ, "antagen": self.antagen, "uppgifter": self.uppgifter, "anmarkning": self.anmarkning}


def undermappar(rot: Path) -> list[tuple[int, str, Path]]:
    """(budgetår, budgetbehandling, mapp) för årsmapparna i `rot` och deras undermappar för ytterligare
    budgetbehandlingar (#247). Ogiltig för en undermapp vars namn inte är små bokstäver, t.ex. `november`.
    Undermappen `uppfoljning/` har uppföljningens dokument och är ingen budgetbehandling."""
    ut = []
    for katalog in sorted(p for p in rot.iterdir() if p.is_dir()):
        if not re.fullmatch(r"\d{4}", katalog.name):
            continue
        ut.append((int(katalog.name), "", katalog))
        for under in sorted(p for p in katalog.iterdir() if p.is_dir()):
            if under.name == uppfoljning.DOKUMENTMAPP:
                continue  # uppföljningens dokument (#83), ingen budgetbehandling
            if not _MAPP.fullmatch(under.name):
                raise Ogiltig(f"{katalog.name}/{under.name}: en budgetbehandling ska ha en mapp med små bokstäver, "
                              "t.ex. november")
            ut.append((int(katalog.name), under.name, under))
    return ut


def las_mapp(rot: Path, nyckeltal: dict | None = None) -> list[Forslag]:
    """Förslagen i `rot/<budgetår>/` och i undermapparna för ytterligare budgetbehandlingar (#247), räknade mot
    planförutsättningarna (`nyckeltal`, per budgetår eller per (budgetår, budgetbehandling), se `_nt`).

    Ogiltig med fil och fel när något inte stämmer."""
    nyckeltal = nyckeltal or {}
    forslag = []
    for budgetar, bb, katalog in undermappar(rot):
        forslag += _las_katalog(katalog, budgetar, bb, _nt(nyckeltal, budgetar, bb))
    return forslag


def _las_katalog(katalog: Path, budgetar: int, bb: str, nt: dict | None) -> list[Forslag]:
    """Förslagen i en budgetbehandlings mapp. Nyckeln får undermappen som prefix (`november/M+S`)."""
    plats = f"{budgetar}/{bb}" if bb else str(budgetar)
    prefix = f"{bb}/" if bb else ""
    beskrivning = katalog / BESKRIVNING
    besk = json.loads(beskrivning.read_text(encoding="utf-8")) if beskrivning.exists() else {}
    poster = besk.get("forslag", {})
    # En behandling för hela budgetbehandlingen gäller alla förslag som inte anger en egen.
    gemensam = besk.get("behandling")
    filer = sorted(p for p in katalog.iterdir() if p.is_file() and p.suffix.lower() in FILTYPER)
    for namn in set(poster) - {f.name for f in filer}:
        raise Ogiltig(f"{plats}/{BESKRIVNING}: filen {namn} finns inte")
    forslag = []
    for fil in filer:
        m = _NYCKEL.fullmatch(fil.stem)
        if not m:
            raise Ogiltig(f"{plats}/{fil.name}: filnamnet ska vara partiförkortningarna, t.ex. L+M.pdf")
        post = poster.get(fil.name)
        sidor = fil.suffix.lower() == ".pdf"
        nyckel = prefix + fil.stem
        try:
            if post is None:
                partier = m["partier"].split("+")
                forslag.append(Forslag(budgetar, nyckel, fil.name, fil.read_bytes(), _partier(partier),
                                       f"Budgetförslag {budgetar}", "tillagg" if m["variant"] else "budget", False,
                                       uppgifter({"behandling": gemensam}, budgetar, sidor, nt),
                                       f"Uppgifter saknas i {BESKRIVNING}.", bb))
                continue
            okanda = set(post) - {"partier", "titel", "typ", "antagen", "anmarkning", "skattesats", "resultat",
                                  "ramar", "utgangslage", "behandling", "summering", "investeringar"}
            if okanda:
                raise Ogiltig(f"Okända fält: {', '.join(sorted(okanda))}")
            partier = post.get("partier") or m["partier"].split("+")
            typ = post.get("typ", "tillagg" if m["variant"] else "budget")
            if typ not in ("budget", "tillagg"):
                raise Ogiltig("typ ska vara budget eller tillagg")
            forslag.append(Forslag(
                budgetar, nyckel, fil.name, fil.read_bytes(), _partier(partier),
                str(post.get("titel") or f"Budgetförslag {budgetar}"), typ, bool(post.get("antagen", False)),
                uppgifter({"behandling": gemensam} | {k: post[k] for k in ("skattesats", "resultat", "ramar",
                                                                          "behandling", "summering", "investeringar")
                                                          if k in post},
                          budgetar, sidor, nt),
                str(post.get("anmarkning") or ""), bb,
            ))
        except Ogiltig as e:
            raise Ogiltig(f"{plats}/{fil.name}: {e}") from e
    return forslag


def las_in(conn: psycopg.Connection, forslag: list[Forslag], redaktor: str, nu: datetime) -> dict:
    """Skapar eller uppdaterar utkast. Ett publicerat förslag ändras aldrig, utan får ett nytt utkast. Ett kasserat
    förslag räknas inte: filen läses in som ett nytt utkast."""
    antal = {"nya": 0, "uppdaterade": 0, "oforandrade": 0}
    for f in forslag:
        senaste = conn.execute(
            "SELECT id, status, inlast FROM budgetforslag WHERE budgetar = %s AND nyckel = %s AND status <> 'ersatt' "
            "AND (status <> 'aterkallad' OR publicerad IS NOT NULL) ORDER BY id DESC LIMIT 1", (f.budgetar, f.nyckel),
        ).fetchone()
        # En ändrad fil ger en ny version av det publicerade eller återkallade förslaget.
        ersatter = senaste["id"] if senaste and senaste["status"] in ("publicerad", "aterkallad") else None
        if senaste and senaste["inlast"] == f.inlast:
            antal["oforandrade"] += 1
            continue
        varden = {"b": f.budgetar, "n": f.nyckel, "p": f.partier, "t": f.titel, "typ": f.typ, "a": f.antagen,
                  "fil": f.filnamn, "bb": f.budgetbehandling, "sha": f.inlast["sha256"], "o": f.innehall, "i": Jsonb(f.inlast),
                  "u": Jsonb(f.uppgifter), "anm": f.anmarkning, "r": [redaktor], "nu": nu, "e": ersatter,
                  "andring": pf.INLASNING if ersatter else None}
        if senaste and senaste["status"] in ("utkast", "granskad"):
            conn.execute(
                """
                UPDATE budgetforslag SET partier = %(p)s, titel = %(t)s, typ = %(typ)s, antagen = %(a)s, filnamn = %(fil)s,
                  sha256 = %(sha)s, original = %(o)s, inlast = %(i)s, uppgifter = %(u)s, anmarkning = %(anm)s,
                  status = 'utkast', redaktorer = %(r)s, andrad = %(nu)s, granskad_av = NULL, granskad = NULL
                WHERE id = %(id)s
                """, {**varden, "id": senaste["id"]},
            )
            antal["uppdaterade"] += 1
        else:
            conn.execute(
                """
                INSERT INTO budgetforslag (budgetar, budgetbehandling, nyckel, partier, titel, typ, antagen, filnamn, sha256,
                  original, inlast, uppgifter, anmarkning, status, redaktorer, skapad, andrad, ersatter_id, andring)
                VALUES (%(b)s, %(bb)s, %(n)s, %(p)s, %(t)s, %(typ)s, %(a)s, %(fil)s, %(sha)s, %(o)s, %(i)s, %(u)s, %(anm)s,
                  'utkast', %(r)s, %(nu)s, %(nu)s, %(e)s, %(andring)s)
                """, varden,
            )
            antal["nya"] += 1
    conn.commit()
    return antal


def for_over(conn: psycopg.Connection, nyckeltal: dict, redaktor: str, nu: datetime) -> dict:
    """För över förslag i formatet före #58 till budgetmodellen för budgetåret.

    Planåren tas bort, ett resultat i mnkr räknas om till procent och en skattesats i procent till en
    förändring i öre, mot årets planförutsättningar. Redaktörens ändringar följer med. Ett öppet utkast
    ändras och blir utkast igen, ett publicerat förslag får ett nytt utkast (om inget redan är öppet),
    och ett ersatt eller återkallat ändras där det står och behåller sin status. Committar inte."""
    antal = {"utkast": 0, "nya_utkast": 0, "ersatta": 0}
    rader = conn.execute(
        "SELECT id, budgetar, budgetbehandling, nyckel, filnamn, status, uppgifter, inlast, redaktorer FROM budgetforslag "
        "ORDER BY id"
    ).fetchall()
    oppna = {(r["budgetar"], r["nyckel"]) for r in rader if r["status"] in ("utkast", "granskad")}
    for r in rader:
        if not tidigare_format(r["uppgifter"]):
            continue
        nt, sidor = _nt(nyckeltal, r["budgetar"], r["budgetbehandling"]), r["filnamn"].lower().endswith(".pdf")
        try:
            ny = uppgifter(r["uppgifter"], r["budgetar"], sidor, nt)
            inlast = {**r["inlast"], "uppgifter": uppgifter(r["inlast"]["uppgifter"], r["budgetar"], sidor, nt)}
        except Ogiltig as e:
            raise Ogiltig(f"{r['budgetar']}/{r['filnamn']}: {e}") from e
        if r["status"] == "publicerad":
            if (r["budgetar"], r["nyckel"]) in oppna:
                continue  # det öppna utkastet förs över och ersätter det publicerade
            conn.execute(
                """
                INSERT INTO budgetforslag (budgetar, budgetbehandling, nyckel, partier, titel, typ, antagen, filnamn, sha256,
                  original, inlast, uppgifter, anmarkning, status, redaktorer, skapad, andrad)
                SELECT budgetar, budgetbehandling, nyckel, partier, titel, typ, antagen, filnamn, sha256, original, %s, %s, anmarkning,
                  'utkast', %s, %s, %s FROM budgetforslag WHERE id = %s
                """, (Jsonb(inlast), Jsonb(ny), [redaktor], nu, nu, r["id"]),
            )
            antal["nya_utkast"] += 1
        elif r["status"] in ("ersatt", "aterkallad"):
            conn.execute("UPDATE budgetforslag SET uppgifter = %s, inlast = %s WHERE id = %s",
                         (Jsonb(ny), Jsonb(inlast), r["id"]))
            antal["ersatta"] += 1
        else:
            redaktorer = r["redaktorer"] if redaktor in r["redaktorer"] else [*r["redaktorer"], redaktor]
            conn.execute(
                "UPDATE budgetforslag SET uppgifter = %s, inlast = %s, status = 'utkast', redaktorer = %s, andrad = %s, "
                "granskad_av = NULL, granskad = NULL WHERE id = %s", (Jsonb(ny), Jsonb(inlast), redaktorer, nu, r["id"]),
            )
            antal["utkast"] += 1
    return antal


# Koppling till behandlingen och voteringarna


def _yrkandegrupper(yrkanden: list[dict]) -> list[list[dict]]:
    """Yrkandena grupperade: ett yrkande som föreslår något och de som ställer sig bakom det."""
    grupper: list[list[dict]] = []
    for y in yrkanden:
        if not grupper or " föreslår " in f" {y['text']} " or "yrkar" in y["text"]:
            grupper.append([y])
        else:
            grupper[-1].append(y)
    return grupper


def koppling(conn: psycopg.Connection, b: dict | None, partier: list[str]) -> dict | None:
    """Behandlingen där förslaget ställdes, med partiets yrkande och voteringarna.

    Hänvisningen (organ, datum, paragraf) är en uppgift som redaktören granskar. Yrkandet och sidan i
    voteringen kopplas automatiskt: yrkandet vars förslagsställare tillhör något av förslagets partier,
    och den sida i voteringen (ja eller nej) där förslagsställarens namn står."""
    if b is None:
        return None
    ut = {**b, "hittad": False, "sammantrade_id": None, "rubrik": None, "yrkanden": [], "voteringar": []}
    rad = conn.execute(
        "SELECT s.id FROM sammantrade s JOIN behandling x ON x.sammantrade_id = s.id "
        "WHERE s.organ = %s AND s.datum = %s AND x.paragraf = %s ORDER BY s.id LIMIT 1",
        (b["organ"], b["datum"], b["paragraf"]),
    ).fetchone()
    las = protokoll.las_behandling(conn, rad["id"], b["paragraf"]) if rad else None
    if las is None:
        return ut
    grupp = next((g for g in _yrkandegrupper(las["yrkanden"])
                  if g[0]["personer"] and g[0]["personer"][0]["parti"] in partier), [])
    stallare = [p["namn"] for p in grupp[0]["personer"]] if grupp else []

    def sida(v: dict) -> str | None:
        for s_, text in (("ja", v["ja_forslag"]), ("nej", v["nej_forslag"])):
            if text and any(n in text or n.split()[0] in text for n in stallare):
                return s_
        return None

    return ut | {
        "hittad": True, "sammantrade_id": las["sammantrade"]["id"], "rubrik": las["rubrik"],
        "yrkanden": [{"text": y["text"], "personer": y["personer"]} for y in grupp],
        "voteringar": [{"nummer": v["nummer"], "ja_forslag": v["ja_forslag"], "nej_forslag": v["nej_forslag"],
                        "vinnare": v["vinnare"], "lista": v["lista"], "sida": sida(v)} for v in las["voteringar"]],
    }


def _summering(u: dict) -> list[dict] | None:
    """Summeringen i mallens ordning, med frågan. None om förslaget inte har någon."""
    s = u.get("summering")
    if s is None:
        return None
    return [{"id": f, "fraga": fraga, **s[f]} for f, fraga in MALL]


# Redigering och publicering

_KOLUMNER = ("id, budgetar, budgetbehandling, nyckel, partier, titel, typ, antagen, filnamn, sha256, uppgifter, anmarkning, status, "
             "redaktorer, skapad, andrad, granskad_av, granskad, publicerad_av, publicerad, inlast, aterkallad_av, aterkallad, "
             "aterkallelse, ersatter_id, andring")


def _ut(conn: psycopg.Connection, r: dict, nyckeltal: dict, redaktion: bool = False) -> dict:
    ut = {k: r[k] for k in ("id", "budgetar", "budgetbehandling", "nyckel", "partier", "titel", "typ", "antagen", "filnamn", "anmarkning",
                            "status", "uppgifter")}
    ut["original"] = f"/api/budgetforslag/{r['id']}/original"
    ut["publicerad"] = r["publicerad"].isoformat() if r["publicerad"] else None
    nt = _nt(nyckeltal, r["budgetar"], r["budgetbehandling"])
    ut["berakning"] = None if tidigare_format(r["uppgifter"]) else berakning(r["uppgifter"], nt)
    ut["behandling"] = koppling(conn, r["uppgifter"].get("behandling"), r["partier"])
    ut["summering"] = _summering(r["uppgifter"])
    ut["andring"] = pf.andring(conn, "budgetforslag", r)
    if redaktion:
        ut |= {"redaktorer": r["redaktorer"], "granskad_av": r["granskad_av"], "publicerad_av": r["publicerad_av"],
               "andrad": r["andrad"].isoformat(), "inlast": r["inlast"]["uppgifter"],
               "granskad": r["granskad"].isoformat() if r["granskad"] else None,
               "aterkallad_av": r["aterkallad_av"], "aterkallelse": r["aterkallelse"],
               "aterkallad": r["aterkallad"].isoformat() if r["aterkallad"] else None,
               "mall": [{"id": f, "fraga": fraga} for f, fraga in MALL]}
    return ut


def _nyckeltal(conn: psycopg.Connection, publicerade: bool) -> dict[tuple[int, str], dict]:
    """Nyckeltalen per (budgetår, budgetbehandling) som har egna planförutsättningar (se `_nt`)."""
    return {k: pf.nyckeltal(u) for k, u in pf.per_budgetbehandling(conn, publicerade).items()}


def _hamta(conn: psycopg.Connection, forslag_id: int) -> dict:
    r = conn.execute(f"SELECT {_KOLUMNER} FROM budgetforslag WHERE id = %s", (forslag_id,)).fetchone()
    if r is None:
        raise LookupError(f"Budgetförslaget {forslag_id} finns inte")
    return r


def lista(conn: psycopg.Connection, status: str | None = None) -> list[dict]:
    rader = conn.execute(
        f"SELECT {_KOLUMNER} FROM budgetforslag WHERE (%(s)s::text IS NULL OR status = %(s)s) "
        "ORDER BY budgetar DESC, budgetbehandling, antagen DESC, nyckel, id DESC", {"s": status},
    ).fetchall()
    nt = _nyckeltal(conn, publicerade=False)
    return [_ut(conn, r, nt, redaktion=True) for r in rader]


def las(conn: psycopg.Connection, forslag_id: int) -> dict:
    return _ut(conn, _hamta(conn, forslag_id), _nyckeltal(conn, publicerade=False), redaktion=True)


def andra(conn: psycopg.Connection, forslag_id: int, data: dict, redaktor: str, nu: datetime) -> dict:
    """Ändrar ett utkast: {uppgifter?, partier?, titel?, antagen?, anmarkning?}. Ett granskat förslag blir utkast igen."""
    r = _hamta(conn, forslag_id)
    if r["status"] not in ("utkast", "granskad"):
        raise Konflikt(f"Förslaget är {r['status']} och kan inte ändras")
    okanda = set(data) - {"uppgifter", "partier", "titel", "antagen", "anmarkning"}
    if okanda:
        raise Ogiltig(f"Okända fält: {', '.join(sorted(okanda))}")
    nt = _nt(_nyckeltal(conn, publicerade=False), r["budgetar"], r["budgetbehandling"])
    nytt = {
        "uppgifter": uppgifter(data["uppgifter"], r["budgetar"], r["filnamn"].lower().endswith(".pdf"), nt)
        if "uppgifter" in data else r["uppgifter"],
        "partier": _partier(data["partier"]) if "partier" in data else r["partier"],
        "titel": str(data.get("titel", r["titel"])).strip() or r["titel"],
        "antagen": bool(data.get("antagen", r["antagen"])),
        "anmarkning": str(data.get("anmarkning", r["anmarkning"])),
    }
    redaktorer = r["redaktorer"] if redaktor in r["redaktorer"] else [*r["redaktorer"], redaktor]
    conn.execute(
        """
        UPDATE budgetforslag SET uppgifter = %s, partier = %s, titel = %s, antagen = %s, anmarkning = %s,
          redaktorer = %s, andrad = %s, status = 'utkast', granskad_av = NULL, granskad = NULL WHERE id = %s
        """,
        (Jsonb(nytt["uppgifter"]), nytt["partier"], nytt["titel"], nytt["antagen"], nytt["anmarkning"], redaktorer, nu,
         forslag_id),
    )
    conn.commit()
    return las(conn, forslag_id)


def _godkann(conn: psycopg.Connection, forslag_id: int, utgivare: str, fran: str) -> dict:
    r = _hamta(conn, forslag_id)
    if utgivare in r["redaktorer"]:
        raise EjTillatet("Ingen godkänner ett förslag som hen själv läst in eller ändrat")
    if r["status"] != fran:
        raise Konflikt(f"Förslaget är {r['status']}, inte {fran}")
    return r


def granska(conn: psycopg.Connection, forslag_id: int, utgivare: str, nu: datetime) -> dict:
    _godkann(conn, forslag_id, utgivare, "utkast")
    conn.execute("UPDATE budgetforslag SET status = 'granskad', granskad_av = %s, granskad = %s WHERE id = %s",
                 (utgivare, nu, forslag_id))
    conn.commit()
    return las(conn, forslag_id)


def publicera(conn: psycopg.Connection, forslag_id: int, utgivare: str, nu: datetime) -> dict:
    r = _godkann(conn, forslag_id, utgivare, "granskad")
    conn.execute("UPDATE budgetforslag SET status = 'ersatt' WHERE status = 'publicerad' AND budgetar = %s AND nyckel = %s",
                 (r["budgetar"], r["nyckel"]))
    conn.execute("UPDATE budgetforslag SET status = 'publicerad', publicerad_av = %s, publicerad = %s WHERE id = %s",
                 (utgivare, nu, forslag_id))
    if r["ersatter_id"] is not None:
        # Versionen den ersätter, om den inte hann publiceras.
        conn.execute("UPDATE budgetforslag SET status = 'ersatt' WHERE id = %s AND status IN ('utkast', 'granskad')",
                     (r["ersatter_id"],))
    conn.commit()
    # Sökindexet uppdateras efter svaret med `uppdatera_sokindex`: texten läses ur originalet, ibland med OCR, och
    # det kan ta längre tid än proxyn väntar (Cloudflare svarar 524 efter 100 sekunder).
    return las(conn, forslag_id)


def _uppdatera_sokindex(conn: psycopg.Connection) -> None:
    """Sökindexet har de publicerade förslagens text (#142)."""
    from . import sokindex

    sokindex.uppdatera(conn, typer=("budgetforslag",))


_sokindexlas = threading.Lock()


def uppdatera_sokindex(database_url: str) -> None:
    """Lägger de publicerade förslagens text i sökindexet, efter publiceringen och utanför anropet.

    En uppdatering i taget, så att två publiceringar i följd inte läser samma original samtidigt. Ett fel loggas och
    stoppar inget. Det som inte hann indexeras tas med vid nästa publicering eller insamling."""
    with _sokindexlas, db.connect(database_url) as conn:
        _uppdatera_sokindex(conn)
        conn.commit()


def ny_version(conn: psycopg.Connection, forslag_id: int, data: dict, redaktor: str, nu: datetime) -> dict:
    """En ny version av ett publicerat eller återkallat förslag, som utkast med samma uppgifter och original."""
    r = _hamta(conn, forslag_id)
    if r["status"] not in ("publicerad", "aterkallad") or kassering.kasserad(r):
        status = "kasserat" if kassering.kasserad(r) else r["status"]
        raise Konflikt(f"Förslaget är {status}. Bara en publicerad eller återkallad version får en ny version")
    mot = pf.motivering(data)
    if conn.execute("SELECT 1 FROM budgetforslag WHERE budgetar = %s AND nyckel = %s AND status IN ('utkast', 'granskad')",
                    (r["budgetar"], r["nyckel"])).fetchone():
        raise Konflikt("Det finns redan ett utkast för förslaget. Rätta det i stället")
    if conn.execute("SELECT 1 FROM budgetforslag WHERE budgetar = %s AND nyckel = %s AND id > %s "
                    "AND status IN ('publicerad', 'aterkallad') AND publicerad IS NOT NULL",
                    (r["budgetar"], r["nyckel"], forslag_id)).fetchone():
        raise Konflikt("Det finns en senare version av förslaget. Skapa den nya versionen från den")
    ny = conn.execute(
        """
        INSERT INTO budgetforslag (budgetar, budgetbehandling, nyckel, partier, titel, typ, antagen, filnamn, sha256,
          original, inlast, uppgifter, anmarkning, status, redaktorer, skapad, andrad, ersatter_id, andring)
        SELECT budgetar, budgetbehandling, nyckel, partier, titel, typ, antagen, filnamn, sha256, original, inlast, uppgifter, anmarkning,
          'utkast', %s, %s, %s, id, %s FROM budgetforslag WHERE id = %s
        RETURNING id
        """, ([redaktor], nu, nu, mot, forslag_id),
    ).fetchone()["id"]
    conn.commit()
    return las(conn, ny)


def tidigare(conn: psycopg.Connection, forslag_id: int) -> dict:
    """En förra version för läsaren, räknad mot de publicerade planförutsättningarna. LookupError om den inte är en
    publicerad version som har ersatts."""
    if not pf.tidigare_visas(conn, "budgetforslag", forslag_id):
        raise LookupError(f"Budgetförslaget {forslag_id} finns inte")
    r = _hamta(conn, forslag_id)
    return _ut(conn, r, _nyckeltal(conn, publicerade=True)) | {"status": r["status"]}


def aterkalla(conn: psycopg.Connection, forslag_id: int, data: dict, utgivare: str, nu: datetime) -> dict:
    """En utgivare återkallar ett publicerat förslag direkt, med motivering. Ingen annan godkänner det."""
    r = _hamta(conn, forslag_id)
    if r["status"] != "publicerad":
        raise Konflikt(f"Bara ett publicerat förslag kan återkallas, det här är {r['status']}")
    motivering = (data.get("motivering") or "").strip()
    if not motivering:
        raise Ogiltig("Ange varför förslaget återkallas, till exempel vem som påpekade felet och när")
    conn.execute(
        "UPDATE budgetforslag SET status = 'aterkallad', aterkallad_av = %s, aterkallad = %s, aterkallelse = %s "
        "WHERE id = %s", (utgivare, nu, motivering, forslag_id),
    )
    _uppdatera_sokindex(conn)
    conn.commit()
    return las(conn, forslag_id)


def kassera(conn: psycopg.Connection, forslag_id: int, data: dict, utgivare: str, nu: datetime) -> dict:
    """En utgivare kasserar ett utkast eller ett granskat förslag som inte ska publiceras, till exempel fel fil (#206).
    Det blir återkallat med motivering, vem och när, och finns kvar som historik. Läsaren ser det aldrig."""
    kassering.kassera(conn, "budgetforslag", _hamta(conn, forslag_id), data, utgivare, vad="ett granskat förslag",
                      uppgiften="förslaget", konflikt=Konflikt, ogiltig=Ogiltig, nu=nu, den_har="det här")
    conn.commit()
    return las(conn, forslag_id)


def original(conn: psycopg.Connection, forslag_id: int, redaktion: bool) -> tuple[bytes, str, str]:
    """(innehåll, mediatyp, filnamn). Ett opublicerat förslag visas bara för redaktionen."""
    r = conn.execute("SELECT original, filnamn, status, budgetar, budgetbehandling FROM budgetforslag WHERE id = %s",
                     (forslag_id,)).fetchone()
    if r is None or (r["status"] != "publicerad" and not redaktion and not pf.tidigare_visas(conn, "budgetforslag", forslag_id)):
        raise LookupError(f"Budgetförslaget {forslag_id} finns inte")
    return bytes(r["original"]), FILTYPER[Path(r["filnamn"]).suffix.lower()], "-".join(str(x) for x in (r["budgetar"], r["budgetbehandling"], r["filnamn"]) if x)


# Jämförelse


def _differens(varde: float | None, mot: float | None) -> dict | None:
    if varde is None or mot is None:
        return None
    return {"mnkr": round(varde - mot, 1), "procent": round((varde - mot) / abs(mot) * 100, 1) if mot else None}


def budgetar(conn: psycopg.Connection) -> list[dict]:
    """Budgetåren med publicerade förslag, och år där förslag är återkallade, så att läsaren ser notisen."""
    return conn.execute(
        "SELECT budgetar, count(*) FILTER (WHERE status = 'publicerad') AS forslag, "
        "coalesce(bool_or(antagen AND typ = 'budget') FILTER (WHERE status = 'publicerad'), false) AS antagen "
        f"FROM budgetforslag WHERE status = 'publicerad' OR {kassering.aterkallad()} GROUP BY budgetar ORDER BY budgetar DESC"
    ).fetchall()


def aterkallade(conn: psycopg.Connection, ar: int, budgetbehandling: str = "") -> list[dict]:
    """De återkallade förslagen i budgetbehandlingen som inte har fått en rättad publicerad version, i jämförelsens
    ordning."""
    return conn.execute(
        """
        SELECT * FROM (
          SELECT DISTINCT ON (a.nyckel) a.nyckel, a.partier, a.titel, a.typ, a.antagen FROM budgetforslag a
          WHERE a.budgetar = %(ar)s AND a.budgetbehandling = %(bb)s AND a.status = 'aterkallad'
            AND a.publicerad IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM budgetforslag p WHERE p.budgetar = a.budgetar AND p.nyckel = a.nyckel AND p.status = 'publicerad')
          ORDER BY a.nyckel, a.aterkallad DESC
        ) x ORDER BY antagen DESC, typ, nyckel
        """, {"ar": ar, "bb": budgetbehandling},
    ).fetchall()


_MANADER = ("januari", "februari", "mars", "april", "maj", "juni", "juli", "augusti", "september", "oktober",
            "november", "december")


def _kf_datum(rader: list[dict]) -> str | None:
    """Fullmäktiges datum för en budgetbehandling: årsplanens behandling, annars det datum som flest av förslagen
    hänvisar till (det tidigaste vid lika). None om inget förslag hänvisar till en behandling i KF."""
    def datum(r: dict) -> str | None:
        b = r["uppgifter"].get("behandling") if isinstance(r["uppgifter"], dict) else None
        return b["datum"] if b and b.get("organ", "KF") == "KF" else None

    arsplan = next((datum(r) for r in rader if r["antagen"] and r["typ"] == "budget" and datum(r)), None)
    if arsplan:
        return arsplan
    alla = [d for r in rader if (d := datum(r))]
    return min(set(alla), key=lambda d: (-alla.count(d), d)) if alla else None


def _namn(bb: str, datum: str | None, ar: int) -> str:
    """Budgetbehandlingens namn i valet: fullmäktiges månad och år ("Juni 2026"), annars undermappens namn
    ("November"), och för årsmappen utan datum "Budgetår 2027"."""
    if datum:
        return f"{_MANADER[int(datum[5:7]) - 1].capitalize()} {datum[:4]}"
    return bb.capitalize() if bb else f"Budgetår {ar}"


def budgetbehandlingar(conn: psycopg.Connection, ar: int) -> list[dict]:
    """Budgetårets budgetbehandlingar (#247) med publicerade eller återkallade förslag, i ordning: årsmappen först och
    sedan undermapparna efter fullmäktiges datum (utan datum sist). Varje budgetbehandling har sin årsplan (den antagna
    budgeten, eller None) och om den är den gällande: årsplanen i den senaste budgetbehandlingen som har en."""
    rader = conn.execute(
        f"SELECT id, budgetbehandling, nyckel, partier, titel, typ, antagen, uppgifter, status FROM budgetforslag "
        f"WHERE budgetar = %s AND (status = 'publicerad' OR {kassering.aterkallad()}) ORDER BY id", (ar,),
    ).fetchall()
    ut = []
    for bb in dict.fromkeys(r["budgetbehandling"] for r in rader):
        publ = [r for r in rader if r["budgetbehandling"] == bb and r["status"] == "publicerad"]
        datum = _kf_datum(publ)
        a = next((r for r in publ if r["antagen"] and r["typ"] == "budget"), None)
        arsplan = None
        if a:
            b = a["uppgifter"].get("behandling")
            arsplan = {"id": a["id"], "nyckel": a["nyckel"], "titel": a["titel"], "partier": a["partier"],
                       "behandling": {k: b[k] for k in ("organ", "datum", "paragraf")} if b else None}
        ut.append({"budgetbehandling": bb, "namn": _namn(bb, datum, ar), "datum": datum, "forslag": len(publ),
                   "arsplan": arsplan, "gallande": False})
    ut.sort(key=lambda x: (x["budgetbehandling"] != "", x["datum"] or "9999-99-99", x["budgetbehandling"]))
    if gallande := next((x for x in reversed(ut) if x["arsplan"]), None):
        gallande["gallande"] = True
    return ut


def _planforutsattningar(conn: psycopg.Connection, ar: int, bb: str) -> tuple[dict | None, str]:
    """De publicerade planförutsättningarna för budgetbehandlingen och vilken budgetbehandling de hör till: egna om
    den har några (också opublicerade eller återkallade), annars budgetårets."""
    egna = bb and conn.execute(
        f"SELECT 1 FROM planforutsattningar WHERE budgetar = %s AND budgetbehandling = %s "
        f"AND (status IN ('utkast', 'granskad', 'publicerad', 'ersatt') OR {kassering.aterkallad()})", (ar, bb),
    ).fetchone()
    fran = bb if egna else ""
    return pf.publicerad(conn, ar, fran), fran


def _arsplanens_siffror(f: dict) -> dict:
    b = f["berakning"] or {}
    res = b.get("resultat") or {}
    return {"ramar": {x["organ"]: x["mnkr"] for x in f["uppgifter"]["ramar"]},
            "skattesats": (b.get("skattesats") or {}).get("procent"),
            "resultat": res.get("mnkr"), "resultat_procent": res.get("procent")}


def andringar_mot_tidigare(tidigare: dict, gallande: dict) -> dict:
    """Ändringar mot tidigare årsplan (#247): ram per nämnd, skattesats och resultat, tidigare → gällande med
    skillnaden. Allt räknas ur de lagrade uppgifterna. En nämnd som en av årsplanerna inte anger har ingen skillnad."""
    t, g = _arsplanens_siffror(tidigare), _arsplanens_siffror(gallande)

    def diff(a: float | None, b: float | None, decimaler: int = 1) -> float | None:
        return round(b - a, decimaler) if a is not None and b is not None else None

    organ = list(dict.fromkeys([*t["ramar"], *g["ramar"]]))
    return {
        "tidigare": {k: tidigare[k] for k in ("id", "nyckel", "titel", "partier", "budgetbehandling")},
        "gallande": {k: gallande[k] for k in ("id", "nyckel", "titel", "partier", "budgetbehandling")},
        "ramar": [{"organ": o, "tidigare": t["ramar"].get(o), "gallande": g["ramar"].get(o),
                   "differens": diff(t["ramar"].get(o), g["ramar"].get(o))} for o in organ],
        "skattesats": {"tidigare": t["skattesats"], "gallande": g["skattesats"],
                       "differens_ore": round(d * 100) if (d := diff(t["skattesats"], g["skattesats"], 2)) is not None
                       else None},
        "resultat": {"tidigare": t["resultat"], "gallande": g["resultat"], "differens": diff(t["resultat"], g["resultat"]),
                     "tidigare_procent": t["resultat_procent"], "gallande_procent": g["resultat_procent"]},
    }


def _publicerat_forslag(conn: psycopg.Connection, ar: int, forslag_id: int) -> dict:
    """Ett publicerat förslag räknat mot sin budgetbehandlings publicerade planförutsättningar."""
    r = _hamta(conn, forslag_id)
    plan, _ = _planforutsattningar(conn, ar, r["budgetbehandling"])
    return _ut(conn, r, {(ar, r["budgetbehandling"]): pf.nyckeltal(plan)} if plan else {})


def jamforelse(conn: psycopg.Connection, ar: int, budgetbehandling: str | None = None) -> dict:
    """De publicerade förslagen i en budgetbehandling bredvid varandra, mot planförutsättningarna och budgetbehandlingens
    årsplan (den antagna budgeten). Utan `budgetbehandling` visas den med den gällande årsplanen, annars den senaste.
    LookupError om budgetbehandlingen inte finns för budgetåret.

    Förändringarna och det beräknade resultatet räknas bara mot publicerade planförutsättningar.
    Skillnaden mot den antagna budgeten räknas per nämnd, för resultatet i mnkr och för skattesatsen i öre.
    En årsplan som har ersatts av en senare antagen årsplan har `ersattes_av`, och en budgetbehandling vars årsplan
    ersatte en tidigare har `andringar` mot den (#247)."""
    bbs = budgetbehandlingar(conn, ar)
    if budgetbehandling is None:
        vald = next((x for x in bbs if x["gallande"]), bbs[-1] if bbs else None)
        bb = vald["budgetbehandling"] if vald else ""
    elif budgetbehandling in {x["budgetbehandling"] for x in bbs} or (not bbs and budgetbehandling == ""):
        bb = budgetbehandling
    else:
        raise LookupError(f"Budgetbehandlingen {budgetbehandling or 'för årsmappen'} finns inte för {ar}")
    rader = conn.execute(
        f"SELECT {_KOLUMNER} FROM budgetforslag WHERE status = 'publicerad' AND budgetar = %s AND budgetbehandling = %s "
        "ORDER BY antagen DESC, typ, nyckel", (ar, bb),
    ).fetchall()
    plan, plan_fran = _planforutsattningar(conn, ar, bb)
    nt = {ar: pf.nyckeltal(plan)} if plan else {}
    forslag = [_ut(conn, r, nt) for r in rader]
    antagen = next((f for f in forslag if f["antagen"] and f["typ"] == "budget"), None)
    # Årsplanerna i budgetbehandlingarnas ordning: den före och den efter den här.
    med_arsplan = [x for x in bbs if x["arsplan"]]
    plats = next((i for i, x in enumerate(med_arsplan) if x["budgetbehandling"] == bb), None)
    for f in forslag:
        f["ersattes_av"] = None
    andringar = None
    if antagen is not None and plats is not None:
        if plats + 1 < len(med_arsplan):
            senare = med_arsplan[plats + 1]
            antagen["ersattes_av"] = {**senare["arsplan"], "budgetbehandling": senare["budgetbehandling"],
                                      "namn": senare["namn"]}
        if plats > 0:
            tidigare = _publicerat_forslag(conn, ar, med_arsplan[plats - 1]["arsplan"]["id"])
            andringar = andringar_mot_tidigare(tidigare, antagen)
    # Nämnderna i planförutsättningarnas ordning, sedan i den ordning de står i förslagen.
    organ = list(dict.fromkeys([*(nt[ar]["ramar"] if nt else []), *(x["organ"] for f in forslag for x in f["uppgifter"]["ramar"])]))
    for f in forslag:
        if antagen is None or f is antagen:
            f["differens"] = None
            continue
        u, a = f["berakning"], antagen["berakning"]
        ore_u, ore_a = u["skattesats"]["ore"], a["skattesats"]["ore"]
        ram_a = {x["organ"]: x["mnkr"] for x in a["ramar"]}
        f["differens"] = {
            "skattesats": ore_u - ore_a if ore_u is not None and ore_a is not None else None,
            "resultat": _differens((u["resultat"] or {}).get("mnkr"), (a["resultat"] or {}).get("mnkr")),
            "ramar": [{"organ": x["organ"], **d} for x in u["ramar"] if (d := _differens(x["mnkr"], ram_a.get(x["organ"])))],
        }
    # Planförutsättningarnas skatteintäkter och generella bidrag och utjämning mot SKR:s prognoser (#62).
    skr = skatteunderlag.jamforelse(conn, ar, round(nt[ar]["skatteintakter"] + nt[ar]["bidrag"], 3) if nt else None)
    # Det som är återkallat för rättning visas som en notis, utan uppgifter ur den återkallade versionen (#76).
    aterkallat = {"planforutsattningar": plan is None and pf.aterkallad(conn, ar, plan_fran),
                  "forslag": [{k: x[k] for k in ("nyckel", "partier", "titel", "typ")} for x in aterkallade(conn, ar, bb)]}
    return {"budgetar": ar, "budgetbehandling": bb, "budgetbehandlingar": bbs, "organ": organ,
            "antagen": antagen["id"] if antagen else None, "planforutsattningar": plan,
            # Sant när en ytterligare budgetbehandling använder budgetårets planförutsättningar (#247).
            "arvda_planforutsattningar": bool(bb) and plan_fran == "",
            "andringar": andringar, "mall": [{"id": f, "fraga": fraga} for f, fraga in MALL],
            "forslag": forslag, "skr": skr, "aterkallat": aterkallat}


def _ramvarden(f: dict, plan: dict | None) -> dict[str, float]:
    """Ramen per nämnd: förslagets, och planförutsättningens för en nämnd som förslaget inte tar upp (oförändrad)."""
    ut = {p["post"]: p["mnkr"] for p in (plan or {}).get("tabeller", {}).get("namnder", []) if p["post"] != pf.TOTALT}
    return ut | {r["organ"]: r["mnkr"] for r in f["uppgifter"]["ramar"]}


def _minus(b: float | None, a: float | None, decimaler: int = 3) -> float | None:
    return round(b - a, decimaler) if a is not None and b is not None else None


def skillnad(a: dict, b: dict, plan_a: dict | None, plan_b: dict | None) -> dict:
    """B − A för två förslag (#266): ram och investeringar per nämnd och totalt, skattesatsen i öre och resultatet i
    mnkr och procentenheter. Ett värde som saknas i något av förslagen har ingen skillnad. Investeringar som inte är
    avlästa har ingen skillnad."""
    ra, rb = _ramvarden(a, plan_a), _ramvarden(b, plan_b)
    ia, ib = (a["berakning"] or {}).get("investeringar") or {}, (b["berakning"] or {}).get("investeringar") or {}
    inv_a = {n["organ"]: n["mnkr"] for n in ia.get("namnder", [])} if ia.get("avlast") else {}
    inv_b = {n["organ"]: n["mnkr"] for n in ib.get("namnder", [])} if ib.get("avlast") else {}
    ska = ((a["berakning"] or {}).get("skattesats") or {}).get("procent")
    skb = ((b["berakning"] or {}).get("skattesats") or {}).get("procent")
    resa, resb = (a["berakning"] or {}).get("resultat") or {}, (b["berakning"] or {}).get("resultat") or {}
    return {
        "ramar": {o: _minus(rb.get(o), ra.get(o)) for o in dict.fromkeys([*ra, *rb])},
        "ramar_totalt": _minus(sum(rb.values()), sum(ra.values())) if ra and rb else None,
        "investeringar": {o: _minus(inv_b.get(o), inv_a.get(o)) for o in dict.fromkeys([*inv_a, *inv_b])},
        "investeringar_totalt": _minus(ib.get("mnkr"), ia.get("mnkr")) if ia.get("avlast") and ib.get("avlast") else None,
        "skattesats_ore": round((skb - ska) * 100) if ska is not None and skb is not None else None,
        "resultat": _minus(resb.get("mnkr"), resa.get("mnkr"), 1),
        "resultat_procent": _minus(resb.get("procent"), resa.get("procent"), 2),
    }


def jamfor(conn: psycopg.Connection, ar: int, a: str | None, b: str | None) -> dict:
    """Två publicerade förslag för samma budgetår, A och B, för en jämförelse med delbar adress (#266).

    Förslagen kan komma från olika budgetbehandlingar (nycklar som `november/M+S`). Varje förslag räknas mot sin egen
    budgetbehandlings publicerade planförutsättningar, och `olika_planforutsattningar` är sant när de skiljer sig.
    `alternativ` är budgetårets publicerade förslag att välja mellan. En nyckel som inte är ett publicerat förslag
    står i `saknas`. Skillnaden B − A räknas när båda finns. LookupError om budgetåret saknar publicerade förslag."""
    bbs = budgetbehandlingar(conn, ar)
    namn = {x["budgetbehandling"]: x["namn"] for x in bbs}
    ordning = {x["budgetbehandling"]: i for i, x in enumerate(bbs)}
    rader = conn.execute(
        f"SELECT {_KOLUMNER} FROM budgetforslag WHERE status = 'publicerad' AND budgetar = %s "
        "ORDER BY antagen DESC, typ, nyckel", (ar,),
    ).fetchall()
    if not rader:
        raise LookupError(f"Det finns inga publicerade budgetförslag för {ar}")
    rader.sort(key=lambda r: ordning.get(r["budgetbehandling"], len(ordning)))
    alternativ = [{k: r[k] for k in ("nyckel", "partier", "titel", "typ", "antagen", "budgetbehandling")}
                  | {"namn": namn.get(r["budgetbehandling"])} for r in rader]
    planer: dict[str, tuple[dict | None, str]] = {}
    saknas = []

    def forslaget(nyckel: str | None) -> tuple[dict | None, dict | None]:
        if not nyckel:
            return None, None
        r = next((x for x in rader if x["nyckel"] == nyckel), None)
        if r is None:
            saknas.append(nyckel)
            return None, None
        bb = r["budgetbehandling"]
        if bb not in planer:
            planer[bb] = _planforutsattningar(conn, ar, bb)
        plan, fran = planer[bb]
        f = _ut(conn, r, {(ar, bb): pf.nyckeltal(plan)} if plan else {})
        return f | {"namn": namn.get(bb), "planforutsattningar_fran": fran}, plan

    fa, plan_a = forslaget(a)
    fb, plan_b = forslaget(b)
    olika = bool(fa and fb) and (plan_a or {}).get("id") != (plan_b or {}).get("id")

    def namnder(*tabeller: list[dict]) -> list[str]:
        return list(dict.fromkeys(p["post"] for t in tabeller for p in t if p["post"] != pf.TOTALT))

    def plantabell(plan: dict | None, tabell: str) -> list[dict]:
        return (plan or {}).get("tabeller", {}).get(tabell, [])

    valda = [f for f in (fa, fb) if f]
    organ = list(dict.fromkeys([*namnder(plantabell(plan_a, "namnder"), plantabell(plan_b, "namnder")),
                                *(r["organ"] for f in valda for r in f["uppgifter"]["ramar"])]))
    investeringsorgan = list(dict.fromkeys([
        *namnder(plantabell(plan_a, "investeringar"), plantabell(plan_b, "investeringar")),
        *(n["organ"] for f in valda for n in ((f["berakning"] or {}).get("investeringar") or {}).get("namnder", []))]))
    return {"budgetar": ar, "budgetbehandlingar": bbs, "alternativ": alternativ, "saknas": saknas,
            "a": fa, "b": fb, "planforutsattningar": {"a": plan_a, "b": plan_b}, "olika_planforutsattningar": olika,
            "organ": organ, "investeringsorgan": investeringsorgan,
            "skillnad": skillnad(fa, fb, plan_a, plan_b) if fa and fb else None}


# Kommandot


def _fran_tar(strom: io.BufferedReader, mal: Path) -> Path:
    with tarfile.open(fileobj=strom, mode="r|*") as tar:
        tar.extractall(mal, filter="data")
    kataloger = [p for p in mal.iterdir() if p.is_dir()]
    # `tar -c budgetforslag` ger en toppkatalog, `tar -C budgetforslag -c .` ger årsmapparna direkt.
    return kataloger[0] if len(kataloger) == 1 and not re.fullmatch(r"\d{4}", kataloger[0].name) else mal


def main(argv: list[str] | None = None) -> None:
    from . import db

    p = argparse.ArgumentParser(prog="python -m app.budgetforslag",
                                description="Läser in planförutsättningarna och partiernas budgetförslag som utkast.")
    p.add_argument("mapp", help=f"mappen med {pf.FILNAMN} och <budgetår>/, eller - för en tar-ström på stdin")
    p.add_argument("--redaktor", required=True, help="e-post för redaktören som läser in (kan inte själv publicera)")
    a = p.parse_args(argv)
    url = os.environ["DATABASE_URL"]
    db.migrate(url)
    redaktor, nu = a.redaktor.strip().lower(), datetime.now(timezone.utc)
    with tempfile.TemporaryDirectory() as tmp:
        rot = _fran_tar(sys.stdin.buffer, Path(tmp)) if a.mapp == "-" else Path(a.mapp)
        with db.connect(url) as conn:
            try:
                fil = rot / pf.FILNAMN
                planer = pf.las_excel(fil) if fil.exists() else []
                # En budgetbehandling i en undermapp kan ha egna planförutsättningar för budgetåret (#247).
                for budgetar_, bb, katalog in undermappar(rot):
                    if bb and (katalog / pf.FILNAMN).exists():
                        try:
                            planer += pf.las_excel(katalog / pf.FILNAMN, budgetar_, bb)
                        except Ogiltig as e:
                            raise Ogiltig(f"{budgetar_}/{bb}/{e}") from e
                # Förslagen räknas mot de planförutsättningar som läses in nu, annars de senaste i databasen.
                nyckeltal = _nyckeltal(conn, publicerade=False) | {
                    (x.budgetar, x.budgetbehandling): pf.nyckeltal(x.uppgifter) for x in planer}
                forslag = las_mapp(rot, nyckeltal)
                uppf = uppfoljning.las_mapp(rot)
                antal_pf = pf.las_in(conn, planer, redaktor, nu)
                overforda = for_over(conn, nyckeltal, redaktor, nu)
                antal_u = uppfoljning.las_in(conn, uppf, redaktor, nu)
            except Ogiltig as e:
                conn.rollback()
                sys.exit(f"Inläsningen avbröts: {e}")
            antal = las_in(conn, forslag, redaktor, nu)
    if planer:
        print(f"{len(planer)} planförutsättningar: {antal_pf['nya']} nya utkast, {antal_pf['uppdaterade']} uppdaterade, "
              f"{antal_pf['oforandrade']} oförändrade.")
    if any(overforda.values()):
        print(f"Förda till budgetåret: {overforda['utkast']} utkast, {overforda['nya_utkast']} nya utkast för "
              f"publicerade förslag, {overforda['ersatta']} ersatta.")
    if uppf:
        print(f"{len(uppf)} uppföljningar: {antal_u['nya']} nya utkast, {antal_u['uppdaterade']} uppdaterade, "
              f"{antal_u['oforandrade']} oförändrade.")
    print(f"{len(forslag)} budgetförslag: {antal['nya']} nya utkast, {antal['uppdaterade']} uppdaterade, "
          f"{antal['oforandrade']} oförändrade.")


if __name__ == "__main__":
    main()
