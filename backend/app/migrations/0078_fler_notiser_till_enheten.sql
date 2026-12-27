-- Fler notiser till enheten (#377): nya kallelser, bevakade ärenden och rättelser, kl. 08.00 svensk tid.

-- Vilka sorters notiser kontot vill ha på sina enheter. Utan rad gäller standarden (notissorter.VAL): påminnelsen är
-- på, de andra av. `andrad` är när valet senast ändrades, så att den som slår på en sort bara får det som är nytt
-- därefter. Raderna sparas under kontots pseudonyma kod och raderas och gallras med kontot (lasarval.py).
CREATE TABLE enhetsnotisval (
    kod     text NOT NULL,
    sort    text NOT NULL CHECK (sort IN ('paminnelse', 'kallelser', 'bevakade')),
    pa      boolean NOT NULL,
    andrad  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (kod, sort)
);

-- Kallelser och behandlingar som utskicket redan känner till, så att samma sak aldrig ger två notiser. Nyckeln byggs av
-- det som inte ändras när ett dokument tolkas om, får en ny version eller adress, eller när sammanträden slås ihop:
-- organet, dagen eller året, paragrafen och diarienumret. `dag` är dagen då händelsen skickas. NULL = den skickas
-- aldrig, till exempel för att den fanns före den här funktionen. Tabellen har inga uppgifter om läsare och gallras inte.
CREATE TABLE notishandelse (
    nyckel        text PRIMARY KEY,
    sort          text NOT NULL CHECK (sort IN ('grund', 'kallelse', 'behandling', 'punkt')),
    organ         text,
    datum         date,
    paragraf      integer,
    diarienummer  text,
    tid           timestamptz NOT NULL,
    dag           date
);
CREATE INDEX ON notishandelse (dag);

-- Sammanträdena som stod i påminnelsen till enheten: [{"id", "starttid"}]. Med dem går en rättelse bara till den som
-- fick påminnelsen. Raden raderas med enheten och gallras efter 7 dagar.
ALTER TABLE enhetsutskick ADD COLUMN sammantraden jsonb;
