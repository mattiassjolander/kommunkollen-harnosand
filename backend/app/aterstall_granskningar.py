"""Återställer granskningar av protokoll som upphörde i onödan: `python -m app.aterstall_granskningar [--utfor]`.

Kolumnen `olasta_tabeller` (#321) räknades med i granskningarnas fingeravtryck, så vid nästa omtolkning upphörde
alla granskningar, också av protokoll vars tolkning var oförändrad. Kolumnen ingår inte längre
(protokollgranskning.py), och fingeravtrycken från före #321 går därför att jämföra igen:

- **Granskningen upphörde, men tolkningen är densamma som när protokollet granskades:** den gäller igen, med samma
  person och datum. Bara den senaste granskningen av ett protokoll räknas. Har redaktionen granskat protokollet igen
  eller tagit tillbaka granskningen ändras inget.
- **Tolkningen har ändrats:** granskningen är fortfarande avslutad, och protokollet behöver granskas igen.
- **Granskningen gäller, men fingeravtrycket räknades med kolumnen:** den får det nya fingeravtrycket, så att den
  inte upphör vid nästa omtolkning. Det gäller bara om tolkningen är oförändrad.

Utan --utfor visas bara vad som skulle göras. Körs en gång på servern, före nästa omtolkning (docs/drift.md).
Det går att köra flera gånger. Kräver DATABASE_URL.
"""

from __future__ import annotations

import argparse
import os

import psycopg

from . import db
from .protokollgranskning import fingeravtryck, fingeravtryck_med_olasta_tabeller


def aterstall(conn: psycopg.Connection) -> dict[str, list[str]]:
    """Protokollen ("KF 2026-06-15") per utfall: aterstallda, andrade (tolkningen har ändrats) och omraknade."""
    ut: dict[str, list[str]] = {"aterstallda": [], "andrade": [], "omraknade": []}
    # Sammanträdena låses, så att ingen granskar eller tolkar om dem samtidigt.
    sammantraden = conn.execute(
        """
        SELECT id, organ, datum FROM sammantrade s
        WHERE EXISTS (SELECT 1 FROM protokollgranskning g WHERE g.sammantrade_id = s.id)
        ORDER BY datum, organ, id FOR UPDATE
        """).fetchall()
    for s in sammantraden:
        g = conn.execute(
            "SELECT id, status, fingeravtryck, skal_ingar FROM protokollgranskning WHERE sammantrade_id = %s "
            "ORDER BY granskad DESC, id DESC LIMIT 1", (s["id"],)).fetchone()
        protokoll = f"{s['organ']} {s['datum']}"
        nu = fingeravtryck(conn, s["id"], skal=g["skal_ingar"])
        if g["status"] == "andrad":
            if g["fingeravtryck"] == nu:
                conn.execute("UPDATE protokollgranskning SET status = 'gallande', andrad = NULL WHERE id = %s",
                             (g["id"],))
                ut["aterstallda"].append(protokoll)
            else:
                ut["andrade"].append(protokoll)
        elif (g["status"] == "gallande" and g["fingeravtryck"] != nu
              and g["fingeravtryck"] == fingeravtryck_med_olasta_tabeller(conn, s["id"])):
            conn.execute("UPDATE protokollgranskning SET fingeravtryck = %s WHERE id = %s", (nu, g["id"]))
            ut["omraknade"].append(protokoll)
    return ut


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m app.aterstall_granskningar", description=__doc__.splitlines()[0])
    p.add_argument("--utfor", action="store_true", help="spara (annars bara en torrkörning)")
    a = p.parse_args(argv)
    with db.connect(os.environ["DATABASE_URL"]) as conn:
        ut = aterstall(conn)
        if a.utfor:
            conn.commit()
        else:
            conn.rollback()
    print(f"{len(ut['aterstallda'])} granskningar {'återställdes' if a.utfor else 'kan återställas'}:")
    for x in ut["aterstallda"]:
        print(f"  {x}")
    print(f"{len(ut['andrade'])} granskningar är fortfarande avslutade, och protokollen behöver granskas igen:")
    for x in ut["andrade"]:
        print(f"  {x}: tolkningen har ändrats")
    print(f"{len(ut['omraknade'])} gällande granskningar {'fick' if a.utfor else 'skulle få'} ett nytt fingeravtryck.")
    if not a.utfor:
        print("Inget ändrades (kör med --utfor).")


if __name__ == "__main__":
    main()
