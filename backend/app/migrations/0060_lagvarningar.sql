-- Lagvarningar (#243): uppgifterna tyder på att något kan avvika från en bestämd paragraf i kommunallagen
-- (SFS 2017:725). Bara för redaktionen, aldrig för läsare.
--
-- Kontrollerna (`app/lagvarningar.py`) är regelbaserade och läser uppgifter som redan finns i databasen. De körs
-- efter varje insamling och omtolkning. En varning identifieras av `kontroll` och `nyckel`, som bygger på organet,
-- sammanträdets nyckel och paragrafen och inte på databasens id. Därför bevaras redaktörens status när protokollen
-- tolkas om. En varning som inte längre hittas tas bort om ingen har satt någon status, och sparas annars med
-- `hittas = false`.
--
-- `lagrum` är kapitel och paragraf, till exempel '5:47' för 5 kap. 47 §. `paragrafer` är de paragrafer i
-- sammanträdet som varningen gäller, och `underlag` de uppgifter varningen bygger på, med källa och sida.
--
-- Status sätts av en redaktör: ny, bedömd som avvikelse, inte en avvikelse eller anmäld, med datum och
-- anteckning. Varje ändring sparas i `lagvarning_status`.

CREATE TABLE lagvarning (
    id              bigserial PRIMARY KEY,
    kontroll        text NOT NULL CHECK (kontroll IN ('jav', 'beslutforhet', 'motion')),
    nyckel          text NOT NULL,
    lagrum          text NOT NULL,
    organ           text NOT NULL,
    sammantrade_id  bigint REFERENCES sammantrade(id) ON DELETE SET NULL,
    datum           date,
    paragraf        integer,
    paragrafer      integer[] NOT NULL DEFAULT '{}',
    sida            integer,
    dokument_id     bigint REFERENCES dokument(id) ON DELETE SET NULL,
    text            text NOT NULL,
    underlag        jsonb NOT NULL DEFAULT '[]',
    hittad          timestamptz NOT NULL,
    hittas          boolean NOT NULL DEFAULT true,
    status          text NOT NULL DEFAULT 'ny' CHECK (status IN ('ny', 'avvikelse', 'inte_avvikelse', 'anmald')),
    statusdatum     date,
    anteckning      text,
    status_satt_av  text,
    status_satt     timestamptz,
    UNIQUE (kontroll, nyckel)
);

CREATE INDEX ON lagvarning (sammantrade_id);
CREATE INDEX ON lagvarning (status);

CREATE TABLE lagvarning_status (
    id              bigserial PRIMARY KEY,
    lagvarning_id   bigint NOT NULL REFERENCES lagvarning(id) ON DELETE CASCADE,
    status          text NOT NULL,
    statusdatum     date NOT NULL,
    anteckning      text,
    satt_av         text NOT NULL,
    satt            timestamptz NOT NULL DEFAULT now()
);
