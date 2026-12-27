"""Läsarens val (#307, #308): följda organ, bevakade ärenden och notisinställningar, på sidan Mitt konto.

- **Följda organ.** Läsaren väljer bland organen. Med minst ett valt organ visar Översikten, Nytt sedan
  senast, kalendern och notisikonen bara de organen. Utan val visas allt. Det som inte hör till något organ, som
  nyheterna från kommunen, visas alltid.
- **Bevakade ärenden.** Ett ärende pekas ut med sina diarienummer, i ärendespårningens diarieserie
  (`arenden.serie`), eftersom ärendenas id kan ändras när kopplingarna räknas om (ADR-0003). Samlingspunkter som
  "Ärenden för kännedom" har stående diarienummer och räknas inte. Ett ärende utan diarienummer kan inte bevakas.
  Nya behandlingar och kallelsepunkter i ett bevakat ärende visas i gruppen Bevakade ärenden i Nytt, oavsett organ.
- Partier och politiker kan inte bevakas (#307, beslut 3): det kan avslöja en politisk åsikt.
- **Notisinställningar (#308).** Läsaren väljer vilka grupper i Nytt sedan senast som räknas som nytt. Allt är
  påslaget som standard, och bara de avstängda sparas. En avstängd grupp räknas inte i notisikonens antal och syns
  inte i panelen. I vyn /nytt står den under raden "Dolt enligt dina inställningar". Notiser till enheten (#376) är en
  egen sak, i enhetsnotiser.py.

Valen sparas under kontots pseudonyma kod (`inloggningslogg.kod`), aldrig med e-postadressen, och skrivs inte i
någon logg. De raderas med kontot (`konton.radera_kod`), och val vars kod inte längre hör till något konto gallras
(`gallra`), till exempel när utgivaren har ändrat kontots e-postadress.
"""

from __future__ import annotations

import psycopg

from . import behandlingar
from .arenden import SAMLING, serie
from .sources.harnosand import ORGAN

Nyckel = tuple[str, str]  # (serie, diarienummer)


class Ogiltigt(ValueError):
    """Valet går inte att spara (422)."""


class Saknas(LookupError):
    """Ärendet finns inte (404)."""


# Följda organ


def foljda(conn: psycopg.Connection, kod: str) -> list[str]:
    """De följda organen i appens vanliga ordning. Tom lista = inget val, allt visas."""
    valda = {r["organ"] for r in conn.execute("SELECT organ FROM foljt_organ WHERE kod = %s", (kod,))}
    return [o for o in ORGAN if o in valda]


def spara_foljda(conn: psycopg.Connection, kod: str, organ) -> list[str]:
    if not isinstance(organ, list) or not all(isinstance(o, str) for o in organ):
        raise Ogiltigt("Organen ska vara en lista")
    okanda = sorted(set(organ) - set(ORGAN))
    if okanda:
        raise Ogiltigt(f"Organet {okanda[0]} finns inte")
    conn.execute("DELETE FROM foljt_organ WHERE kod = %s", (kod,))
    for o in dict.fromkeys(organ):
        conn.execute("INSERT INTO foljt_organ (kod, organ) VALUES (%s, %s)", (kod, o))
    conn.commit()
    return foljda(conn, kod)


def urval(conn: psycopg.Connection, kod: str | None, alla: bool = False) -> list[str] | None:
    """Organen som en vy ska visa för kontot, eller None för alla (ingen inloggning, inget val eller Visa allt)."""
    if kod is None or alla:
        return None
    return foljda(conn, kod) or None


# Bevakade ärenden


def _nycklar(rader: list[dict]) -> set[Nyckel]:
    """Diarienumren i behandlingarna, utom samlingspunkternas stående nummer."""
    return {(serie(r["organ"], d), d) for r in rader if not SAMLING.search(r["rubrik"] or "")
            for d in r["diarienummer"] or []}


def arendets_nycklar(conn: psycopg.Connection, arende_id: int) -> set[Nyckel]:
    if not conn.execute("SELECT 1 FROM arende WHERE id = %s", (arende_id,)).fetchone():
        raise Saknas(f"Ärendet {arende_id} finns inte")
    return _nycklar(behandlingar.las(conn, arende=arende_id))


def nycklar(conn: psycopg.Connection, kod: str) -> set[Nyckel]:
    return {(r["serie"], r["diarienummer"])
            for r in conn.execute("SELECT serie, diarienummer FROM bevakning WHERE kod = %s", (kod,))}


def bevaka(conn: psycopg.Connection, kod: str, arende_id: int) -> None:
    valda = arendets_nycklar(conn, arende_id)
    if not valda:
        raise Ogiltigt("Ärendet har inget diarienummer och kan inte bevakas")
    for s, d in sorted(valda):
        conn.execute(
            "INSERT INTO bevakning (kod, serie, diarienummer) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING", (kod, s, d)
        )
    conn.commit()


def sluta_bevaka(conn: psycopg.Connection, kod: str, valda: set[Nyckel]) -> None:
    for s, d in valda:
        conn.execute("DELETE FROM bevakning WHERE kod = %s AND serie = %s AND diarienummer = %s", (kod, s, d))
    conn.commit()


def sluta_bevaka_arende(conn: psycopg.Connection, kod: str, arende_id: int) -> None:
    sluta_bevaka(conn, kod, arendets_nycklar(conn, arende_id))


def bevakar(conn: psycopg.Connection, kod: str, arende_id: int) -> bool:
    return bool(arendets_nycklar(conn, arende_id) & nycklar(conn, kod))


def bevakade_arenden(conn: psycopg.Connection, valda: set[Nyckel]) -> dict[int, set[Nyckel]]:
    """Ärendena som har någon av diarienumren, med de diarienummer som stämmer.

    Diarienumren är protokollets, kallelsens eller en publicerad rättelses (`behandlingar.las`). Kandidaterna
    väljs först i SQL, så att bara deras behandlingar läses."""
    if not valda:
        return {}
    dnr = sorted({d for _, d in valda})
    kandidater = [r["arende_id"] for r in conn.execute(
        """SELECT a.arende_id FROM behandling b
           JOIN arende_behandling a ON a.sammantrade_id = b.sammantrade_id AND a.paragraf = b.paragraf
           LEFT JOIN kallelse_diarienummer k ON k.sammantrade_id = b.sammantrade_id AND k.paragraf = b.paragraf
           WHERE b.diarienummer && %(dnr)s OR k.diarienummer && %(dnr)s
           UNION
           SELECT a.arende_id FROM rattelse r
           JOIN arende_behandling a ON a.sammantrade_id = r.sammantrade_id AND a.paragraf = r.paragraf
           WHERE r.status = 'publicerad' AND r.objekt = 'behandling' AND r.falt = 'diarienummer'""",
        {"dnr": dnr},
    )]
    if not kandidater:
        return {}
    per_arende: dict[int, list[dict]] = {}
    for r in behandlingar.las(conn, arenden=kandidater):
        per_arende.setdefault(r["arende_id"], []).append(r)
    ut = {}
    for arende_id, rader in per_arende.items():
        traffar = _nycklar(rader) & valda
        if traffar:
            ut[arende_id] = traffar
    return ut


def bevakningar(conn: psycopg.Connection, kod: str) -> list[dict]:
    """Bevakningarna för sidan Mitt konto: ärendet med rubrik och senaste behandling, och diarienumren.

    Ett diarienummer som inte längre finns i något ärende visas för sig, utan länk, så att läsaren kan ta bort det."""
    valda = nycklar(conn, kod)
    arenden = bevakade_arenden(conn, valda)
    ut = []
    for arende_id, traffar in arenden.items():
        rader = behandlingar.las(conn, arende=arende_id)
        sista = rader[-1] if rader else None
        ut.append({
            "arende": {"id": arende_id, "rubrik": sista and sista["rubrik"],
                       "senast": sista and sista["datum"] and sista["datum"].isoformat()},
            "diarienummer": sorted(d for _, d in traffar),
            "nycklar": [{"serie": s, "diarienummer": d} for s, d in sorted(traffar)],
        })
    ut.sort(key=lambda b: (b["arende"]["senast"] or "", b["arende"]["id"]), reverse=True)
    kvar = valda - {n for t in arenden.values() for n in t}
    ut += [{"arende": None, "diarienummer": [d], "nycklar": [{"serie": s, "diarienummer": d}]}
           for s, d in sorted(kvar)]
    return ut


# Notisinställningar (#308)

# Valen i den ordning de står på sidan Mitt konto, och grupperna i Nytt som varje val gäller (nytt.GRUPPER).
# Protokoll och beslut är ett val. Förslag och lagvarningar finns bara för redaktör och utgivare.
NOTISVAL: dict[str, tuple[str, ...]] = {
    "protokoll": ("protokoll", "beslut"),
    "voteringar": ("voteringar",),
    "kallelser": ("kallelser",),
    "bevakade": ("bevakade",),
    "nyheter": ("nyheter",),
    "publicerat": ("publicerat",),
    "forslag": ("forslag",),
    "lagvarningar": ("lagvarningar",),
}


def avstangda(conn: psycopg.Connection, kod: str) -> list[str]:
    """De avstängda valen i sidans ordning. Tom lista = allt är påslaget."""
    valda = {r["grupp"] for r in conn.execute("SELECT grupp FROM avstangd_notis WHERE kod = %s", (kod,))}
    return [v for v in NOTISVAL if v in valda]


def spara_avstangda(conn: psycopg.Connection, kod: str, val) -> list[str]:
    if not isinstance(val, list) or not all(isinstance(v, str) for v in val):
        raise Ogiltigt("De avstängda grupperna ska vara en lista")
    okanda = sorted(set(val) - set(NOTISVAL))
    if okanda:
        raise Ogiltigt(f"Gruppen {okanda[0]} finns inte")
    conn.execute("DELETE FROM avstangd_notis WHERE kod = %s", (kod,))
    for v in dict.fromkeys(val):
        conn.execute("INSERT INTO avstangd_notis (kod, grupp) VALUES (%s, %s)", (kod, v))
    conn.commit()
    return avstangda(conn, kod)


def dolda_grupper(conn: psycopg.Connection, kod: str) -> set[str]:
    """Grupperna i Nytt (nytt.GRUPPER) som kontot har stängt av."""
    return {g for v in avstangda(conn, kod) for g in NOTISVAL[v]}


# Radering och gallring


def radera(conn: psycopg.Connection, kod: str) -> None:
    """Tar bort kontots val och enheterna med notiser (#376, #377). Anropas av konton.radera_kod, när kontot tas bort."""
    conn.execute("DELETE FROM foljt_organ WHERE kod = %s", (kod,))
    conn.execute("DELETE FROM bevakning WHERE kod = %s", (kod,))
    conn.execute("DELETE FROM avstangd_notis WHERE kod = %s", (kod,))
    conn.execute("DELETE FROM notisenhet WHERE kod = %s", (kod,))
    conn.execute("DELETE FROM enhetsnotisval WHERE kod = %s", (kod,))


def gallra(conn: psycopg.Connection, koder: set[str]) -> int:
    """Tar bort val vars kod inte finns bland `koder`, kontonas pseudonyma koder. Returnerar antalet koder."""
    lista = sorted(koder)
    borttagna = {r["kod"] for r in conn.execute(
        "DELETE FROM foljt_organ WHERE NOT kod = ANY(%s) RETURNING kod", (lista,))}
    borttagna |= {r["kod"] for r in conn.execute(
        "DELETE FROM bevakning WHERE NOT kod = ANY(%s) RETURNING kod", (lista,))}
    borttagna |= {r["kod"] for r in conn.execute(
        "DELETE FROM avstangd_notis WHERE NOT kod = ANY(%s) RETURNING kod", (lista,))}
    borttagna |= {r["kod"] for r in conn.execute(
        "DELETE FROM notisenhet WHERE NOT kod = ANY(%s) RETURNING kod", (lista,))}
    borttagna |= {r["kod"] for r in conn.execute(
        "DELETE FROM enhetsnotisval WHERE NOT kod = ANY(%s) RETURNING kod", (lista,))}
    return len(borttagna)
