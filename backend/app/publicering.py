"""Publiceringsflödet (#330, ADR-0002): utkast → granskad → publicerad, och därefter återkallad eller ersatt.

En utgivare granskar, publicerar, återkallar och kasserar (eller avvisar) uppgifter. Det går till på samma sätt för
alla typer: ingen godkänner sitt eget, uppgiften ska ha rätt status och vara den version som utgivaren såg, och ett
beslut att ta bort något motiveras. Modulen sköter det. Varje typ skapar ett `Flode` som bara anger skillnaderna: vad
som är uppgiftens innehåll, vad en publicering ersätter, vad som räknas om, extra villkor och hur texterna lyder. Att
skapa, ändra och göra en ny version ligger kvar i typens egen modul.

De fyra stegen anropas lika för alla typer: `flode.granska(conn, id, data, utgivare)`, och `publicera`, `aterkalla` och
`kassera`. `data` är {versionsmarkor, motivering}.

**Versionsmarkören** är ett fingeravtryck av uppgiftens innehåll, uträknat i databasen. Den ändras när innehållet
ändras, oavsett om det är en redaktör, en inläsning eller insamlingen som skriver, och aldrig annars: status, vem och
när ingår inte. Den lagras inte, så ingen som skriver i tabellen behöver komma ihåg att räkna upp den.

**Låsningen.** Ett steg låser uppgiften och de uppgifter som publiceringen kan påverka (samma nyckel, eller samma
person) i id-ordning och i en enda fråga, och läser dem därefter. Två samtidiga godkännanden går därför efter varandra
utan dödläge, och det andra ser det första. Den som ändrar en uppgift låser den med `sparra` innan den läser status.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import psycopg

ANDRAD = "Uppgiften har ändrats sedan du öppnade den. Läs igenom den igen."
UTAN_MARKOR = ("Sidan är öppnad i en äldre version av webbplatsen. Ladda om sidan och läs igenom uppgiften igen innan "
               "du fortsätter.")
VANTANDE = ("utkast", "granskad")

# Kolumner som hör till flödet och inte till uppgiftens innehåll. De finns i alla eller flera av tabellerna.
FLODESKOLUMNER = frozenset({
    "id", "status", "redaktor", "redaktorer", "skapad", "andrad", "granskad_av", "granskad", "publicerad_av",
    "publicerad", "aterkallad_av", "aterkallad", "aterkallelse", "avvisad_av", "avvisad", "avvisning",
})


class Ogiltig(ValueError):
    """Uppgiften, motiveringen eller versionsmarkören är inte giltig."""


class EjTillatet(PermissionError):
    """Användaren får inte göra det här med uppgiften."""


class Konflikt(Exception):
    """Uppgiften har inte den status som steget kräver, eller krockar med en annan uppgift."""


class Andrad(Konflikt):
    """Uppgiften har ändrats sedan användaren öppnade den."""

    def __init__(self, text: str = ANDRAD) -> None:
        super().__init__(text)


@dataclass(frozen=True)
class Texter:
    bestamd: str  # "rättelsen"
    publicerad: str  # "en publicerad rättelse"
    granskad: str  # "en granskad rättelse"
    egen: str  # beskedet till den som försöker godkänna sitt eget
    namn: str | None = None  # i "Budgetförslaget 7 finns inte", om det inte är som bestamd
    aterkallas: str = ""  # tillägg efter "Ange varför rättelsen återkallas"


# Alla flöden per tabell. Ett test jämför dem med databasens tabeller, så att en ny tabell inte kan stå utanför.
FLODEN: dict[str, Flode] = {}


def _stor(text: str) -> str:
    return text[0].upper() + text[1:]


def _den_har(fras: str) -> str:
    """"den här" till "en publicerad rättelse", "det här" till "ett publicerat förslag" och annars "de här"."""
    return {"en": "den här", "ett": "det här"}.get(fras.split()[0], "de här")


def _motivering(data: Mapping, saknas: str) -> str:
    text = data.get("motivering")
    if not isinstance(text, str) or not text.strip():
        raise Ogiltig(saknas)
    return text.strip()


class Flode:
    """En typs väg genom publiceringsflödet.

    - `innehall`: kolumnerna som är uppgiftens innehåll och ingår i versionsmarkören.
    - `ovrigt`: typens kolumner som varken är innehåll eller flöde, till exempel listans ordning.
    - `tillhorande`: SQL-uttryck för innehåll i andra tabeller, till exempel processens steg. {t} är uppgiftens rad.
    - `samma`: kolumnerna som tillsammans anger vad uppgiften gäller. En publicering ersätter den publicerade uppgiften
      med samma värden. Har innehållet `ersatter_id` ersätts också den versionen. Tomt: inget ersätts.
    - `lasgrupp`: SQL-villkor för de rader {t} som låses tillsammans med raden {mal}, om det inte är de med `samma`.
    - `villkor(conn, rad, steg)`: extra villkor före granskning och publicering. Reser Konflikt.
    - `efter_publicering(conn, rad)`, `efter_aterkallelse(conn, rad)`: det som räknas om.
    - `las(conn, id)`: uppgiften som redaktionen ser den.
    - `avvisas`: uppgiften avvisas i stället för att kasseras, med egna kolumner och egen status.
    """

    def __init__(self, tabell: str, *, innehall: tuple[str, ...], redaktor: str, texter: Texter,
                 las: Callable[[psycopg.Connection, int], dict], ovrigt: tuple[str, ...] = (), tillhorande: str = "",
                 samma: tuple[str, ...] = (), lasgrupp: str = "", avvisas: bool = False,
                 villkor: Callable[[psycopg.Connection, dict, str], None] | None = None,
                 efter_publicering: Callable[[psycopg.Connection, dict], None] | None = None,
                 efter_aterkallelse: Callable[[psycopg.Connection, dict], None] | None = None) -> None:
        self.tabell, self.innehall, self.ovrigt, self.texter = tabell, innehall, ovrigt, texter
        self.avvisas = avvisas
        self._redaktor, self._las, self._tillhorande, self._samma = redaktor, las, tillhorande, samma
        self._villkor, self._efter_publicering = villkor, efter_publicering
        self._efter_aterkallelse = efter_aterkallelse
        self._ersatter = "ersatter_id" in innehall
        delar = ["{t}.id = {mal}.id"]
        if self._ersatter:
            delar.append("{t}.id = {mal}.ersatter_id")
        if samma:
            delar.append("(" + " AND ".join(f"{{t}}.{k} IS NOT DISTINCT FROM {{mal}}.{k}" for k in samma) + ")")
        self._lasgrupp = (lasgrupp or " OR ".join(delar)).format(t="t", mal="mal")
        FLODEN[tabell] = self

    # Versionsmarkören

    def markor(self, alias: str | None = None) -> str:
        """SQL-uttryck för versionsmarkören, att läsa tillsammans med raden som redaktionen ser."""
        t = alias or self.tabell
        delar = [f"{t}.{k}" for k in self.innehall]
        if self._tillhorande:
            delar.append(self._tillhorande.format(t=t))
        # jsonb skriver tal, datum och listor på ett sätt, oavsett anslutningens inställningar.
        return f"md5(jsonb_build_array({', '.join(delar)})::text)"

    @staticmethod
    def _angiven(data: Any) -> str:
        markor = data.get("versionsmarkor") if isinstance(data, Mapping) else None
        if not isinstance(markor, str) or not markor:
            raise Ogiltig(UTAN_MARKOR)
        return markor

    # Låsning

    def _hamta(self, conn: psycopg.Connection, villkor: str, varde: Any) -> list[dict]:
        kolumner = dict.fromkeys(("id", "status", self._redaktor, *self.innehall))
        return conn.execute(
            f"SELECT {', '.join(f't.{k}' for k in kolumner)}, {self.markor('t')} AS versionsmarkor "
            f"FROM {self.tabell} t WHERE t.{villkor} = %s ORDER BY t.id", (varde,)).fetchall()

    def _las_grupp(self, conn: psycopg.Connection, kolumn: str, varde: Any) -> list[dict]:
        """Låser raderna och de som hör ihop med dem, i id-ordning, och läser raderna. Läsningen är en egen fråga, så
        att den ser det som ändrades medan låsningen väntade."""
        conn.execute(
            f"SELECT t.id FROM {self.tabell} t WHERE EXISTS (SELECT 1 FROM {self.tabell} mal "
            f"WHERE mal.{kolumn} = %s AND ({self._lasgrupp})) ORDER BY t.id FOR UPDATE OF t", (varde,))
        return self._hamta(conn, kolumn, varde)

    def _en(self, conn: psycopg.Connection, id_: int) -> dict:
        rader = self._las_grupp(conn, "id", id_)
        if not rader:
            raise LookupError(f"{self.texter.namn or _stor(self.texter.bestamd)} {id_} finns inte")
        return rader[0]

    def sparra(self, conn: psycopg.Connection, id_: int) -> None:
        """Låser uppgiften tills transaktionen är klar. För den som ändrar uppgiften utanför stegen."""
        conn.execute(f"SELECT id FROM {self.tabell} WHERE id = %s FOR UPDATE", (id_,))

    def sparra_samma(self, conn: psycopg.Connection, **nyckel: Any) -> None:
        """Låser alla versioner av uppgiften med nyckeln, för en inläsning som väljer vilken den ändrar."""
        conn.execute(f"SELECT id FROM {self.tabell} WHERE {' AND '.join(f'{k} = %({k})s' for k in nyckel)} "
                     "ORDER BY id FOR UPDATE", nyckel)

    def kontrollera_version(self, conn: psycopg.Connection, id_: int, data: Any) -> None:
        """För en redaktör som sparar ett utkast: låser uppgiften och nekar om den har ändrats sedan den öppnades."""
        if self._en(conn, id_)["versionsmarkor"] != self._angiven(data):
            raise Andrad

    # Stegen för en uppgift

    def granska(self, conn: psycopg.Connection, id_: int, data: Any, utgivare: str, nu: datetime | None = None) -> dict:
        """En utgivare som inte har skrivit utkastet har läst det och godkänner det."""
        return self._godkann(conn, id_, data, utgivare, "granskad", nu)

    def publicera(self, conn: psycopg.Connection, id_: int, data: Any, utgivare: str,
                  nu: datetime | None = None) -> dict:
        """En utgivare som inte har skrivit den granskade uppgiften publicerar den. Den ersätter den förra versionen."""
        return self._godkann(conn, id_, data, utgivare, "publicerad", nu)

    def aterkalla(self, conn: psycopg.Connection, id_: int, data: Any, utgivare: str,
                  nu: datetime | None = None) -> dict:
        """En utgivare återkallar en publicerad uppgift direkt, med motivering. Ingen annan godkänner det."""
        rad, t = self._en(conn, id_), self.texter
        self._samma_version(rad, data)
        if rad["status"] != "publicerad":
            raise Konflikt(f"Bara {t.publicerad} kan återkallas, {_den_har(t.publicerad)} är {rad['status']}")
        motivering = _motivering(data, f"Ange varför {t.bestamd} återkallas{t.aterkallas}")
        self._satt(conn, id_, "aterkallad", utgivare, nu, aterkallelse=motivering)
        if self._efter_aterkallelse:
            self._efter_aterkallelse(conn, rad)
        return self._las(conn, id_)

    def kassera(self, conn: psycopg.Connection, id_: int, data: Any, utgivare: str,
                nu: datetime | None = None) -> dict:
        """En utgivare kasserar ett utkast eller en granskad uppgift som inte ska publiceras, till exempel en dubblett
        (#202, #204–#208). Den finns kvar som historik med motivering, vem och när, och att den aldrig var publicerad
        syns på att `publicerad` saknas. Det är inget godkännande, så utgivaren får kassera sin egen registrering."""
        rad, t = self._en(conn, id_), self.texter
        verb = "avvisas" if self.avvisas else "kasseras"
        self._samma_version(rad, data)
        if rad["status"] not in VANTANDE:
            raise Konflikt(f"Bara ett utkast eller {t.granskad} kan {verb}, {_den_har(t.granskad)} är {rad['status']}")
        motivering = _motivering(data, f"Ange varför {t.bestamd} {verb}")
        if self.avvisas:
            self._satt(conn, id_, "avvisad", utgivare, nu, avvisning=motivering)
        else:
            self._satt(conn, id_, "aterkallad", utgivare, nu, aterkallelse=motivering)
        return self._las(conn, id_)

    # Stegen för en grupp: helt eller inte alls

    def grupp(self, conn: psycopg.Connection, till: str, kolumn: str, varde: Any, data: Any, utgivare: str, *,
              gruppen: str, uppgifterna: str, namn: Callable[[dict], str], nu: datetime | None = None) -> list[dict]:
        """Granskar (`till` = granskad) eller publicerar alla uppgifter i gruppen som står på tur. De som redan är
        hanterade var för sig lämnas. data är {versioner: {id: versionsmarkor}} för uppgifterna som utgivaren såg. Har
        någon ändrats, eller tillkommit, nekas hela gruppen och beskedet anger `namn` på dem det gäller."""
        rader = self._las_grupp(conn, kolumn, varde)
        if not rader:
            raise LookupError(f"{gruppen} {varde} finns inte")
        fran = _FORE[till]
        pa_tur = [r for r in rader if r["status"] == fran]
        for r in pa_tur:
            self._inte_egen(r, utgivare)
        sedda = data.get("versioner") if isinstance(data, Mapping) else None
        if not isinstance(sedda, Mapping) or not sedda:
            raise Ogiltig(UTAN_MARKOR)
        sedda = {str(k): v for k, v in sedda.items()}
        andrade = [r for r in rader
                   if (str(r["id"]) in sedda or r in pa_tur) and sedda.get(str(r["id"])) != r["versionsmarkor"]]
        if andrade:
            personer = sorted({namn(r) for r in andrade})
            raise Andrad(f"{ANDRAD} Det gäller {_uppraknat(personer)}.")
        if not pa_tur:
            raise Konflikt(f"{gruppen} har inga {uppgifterna} som är {fran}")
        for r in pa_tur:
            try:
                self._till(conn, r, till, utgivare, nu)
            except Konflikt as e:
                raise Konflikt(f"{namn(r)}: {e}") from e
        return [self._las(conn, r["id"]) for r in pa_tur]

    # Det gemensamma

    def _samma_version(self, rad: dict, data: Any) -> None:
        if rad["versionsmarkor"] != self._angiven(data):
            raise Andrad

    def _inte_egen(self, rad: dict, utgivare: str) -> None:
        egna = rad[self._redaktor]
        if utgivare in (egna if isinstance(egna, list) else [egna]):
            raise EjTillatet(self.texter.egen)

    def _godkann(self, conn: psycopg.Connection, id_: int, data: Any, utgivare: str, till: str,
                 nu: datetime | None) -> dict:
        rad = self._en(conn, id_)
        self._inte_egen(rad, utgivare)
        self._samma_version(rad, data)
        if rad["status"] != _FORE[till]:
            raise Konflikt(f"{_stor(self.texter.bestamd)} är {rad['status']}, inte {_FORE[till]}")
        self._till(conn, rad, till, utgivare, nu)
        return self._las(conn, id_)

    def _till(self, conn: psycopg.Connection, rad: dict, till: str, utgivare: str, nu: datetime | None) -> None:
        if self._villkor:
            self._villkor(conn, rad, till)
        if till == "publicerad":
            self._ersatt_tidigare(conn, rad)
        self._satt(conn, rad["id"], till, utgivare, nu)
        if till == "publicerad" and self._efter_publicering:
            self._efter_publicering(conn, rad)

    def _ersatt_tidigare(self, conn: psycopg.Connection, rad: dict) -> None:
        """Den publicerade uppgiften med samma nyckel, och versionen som den nya bygger på, också om den inte hann
        publiceras."""
        if self._samma:
            conn.execute(
                f"UPDATE {self.tabell} SET status = 'ersatt' WHERE status = 'publicerad' AND "
                + " AND ".join(f"{k} IS NOT DISTINCT FROM %({k})s" for k in self._samma),
                {k: rad[k] for k in self._samma})
        if self._ersatter and rad["ersatter_id"] is not None:
            conn.execute(f"UPDATE {self.tabell} SET status = 'ersatt' WHERE id = %s "
                         "AND status IN ('utkast', 'granskad', 'publicerad')", (rad["ersatter_id"],))

    def _satt(self, conn: psycopg.Connection, id_: int, status: str, utgivare: str, nu: datetime | None,
              **motivering: str) -> None:
        """Statusen, och vem och när i kolumnerna som heter som den."""
        varden = {"status": status, f"{status}_av": utgivare, status: nu or datetime.now(timezone.utc), **motivering}
        conn.execute(f"UPDATE {self.tabell} SET {', '.join(f'{k} = %({k})s' for k in varden)} WHERE id = %(id_)s",
                     varden | {"id_": id_})


_FORE = {"granskad": "utkast", "publicerad": "granskad"}


def _uppraknat(namn: list[str]) -> str:
    return namn[0] if len(namn) == 1 else ", ".join(namn[:-1]) + " och " + namn[-1]
