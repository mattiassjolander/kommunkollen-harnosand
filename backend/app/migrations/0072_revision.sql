-- Revision (#337, steg 1): revisionens granskningar, rapporterna och nämndernas publicerade svar.
--
-- En granskning har oftast en rapport på kommunens sida Revisionen (`kalla` rapport). Protokollen har också svar på
-- granskningar vars rapport inte finns på sidan (`kalla` protokoll). De visas först när en redaktör har bekräftat
-- kopplingen till en behandling. Hittas rapporten senare föreslås kopplingen för
-- den, och den gamla avvisas när den nya bekräftas.
--
-- Uppgifterna på granskningen läses ur rapporten efter fasta regler (app.revisionstolkning). Det som inte framgår är
-- NULL, och en oklar typ ger en avvikelse.

CREATE TABLE revisionsgranskning (
    id              bigserial PRIMARY KEY,
    titel           text NOT NULL,
    ar              integer NOT NULL,        -- årsrubriken på sidan, eller året för den första behandlingen
    kalla           text NOT NULL CHECK (kalla IN ('rapport', 'protokoll')),
    typ             text CHECK (typ IN ('fordjupad', 'uppfoljande', 'grundlaggande', 'delarsrapport', 'bokslut',
                                        'revisionsberattelse', 'forstudie')),
    rapportdatum    date,
    organ           text[] NOT NULL DEFAULT '{}',   -- de granskade organen, också de vars protokoll inte läses
    sista_svarsdag  date,
    utford_av       text,                    -- revisionsbyrån. Personer namnges inte (beslut 4).
    har_foljebrev   boolean NOT NULL DEFAULT false,
    avvikelser      text[] NOT NULL DEFAULT '{}',
    skapad          timestamptz NOT NULL
);

-- Filerna på sidan: rapporterna och de svar som nämnderna har publicerat där.
CREATE TABLE revisionsdokument (
    id              bigserial PRIMARY KEY,
    granskning_id   bigint REFERENCES revisionsgranskning(id),  -- NULL för ett svar vars rapport inte går att avgöra
    slag            text NOT NULL CHECK (slag IN ('rapport', 'svar')),
    sitevision_id   text NOT NULL,           -- det senaste id:t, '18.<id>'
    url             text NOT NULL,           -- den senaste länken på kommunens sida
    filnamn         text NOT NULL,
    titel           text NOT NULL,
    ar              integer NOT NULL,        -- årsrubriken på sidan
    publicerad      date,                    -- kolumnen Publicerad
    organ           text,                    -- organet som svarar
    forst_sedd      timestamptz NOT NULL,
    senast_sedd     timestamptz NOT NULL,
    borttagen       date                     -- när kommunen tog bort filen från sidan
);

CREATE UNIQUE INDEX ON revisionsdokument (granskning_id) WHERE slag = 'rapport';
CREATE INDEX ON revisionsdokument (sitevision_id);

CREATE TABLE revisionsdokument_version (
    id              bigserial PRIMARY KEY,
    dokument_id     bigint NOT NULL REFERENCES revisionsdokument(id),
    version         integer NOT NULL,
    url             text NOT NULL,
    publicerad      date,
    sha256          text NOT NULL,
    storlek         integer NOT NULL,
    innehall        bytea NOT NULL,
    hamtad          timestamptz NOT NULL,
    korning_id      bigint REFERENCES insamlingskorning(id),
    ersatt          timestamptz,             -- när en nyare version hämtades
    sidor           text[] NOT NULL DEFAULT '{}',
    ocr             boolean NOT NULL DEFAULT false,
    textfel         text,                    -- varför texten inte kunde läsas
    UNIQUE (dokument_id, version)
);

-- Förslag på kopplingar mellan en granskning och de behandlingar där organen svarar (app.revision). Förslagen räknas
-- om, en redaktörs beslut står kvar (ADR-0002). Ett sammanträde med beslut tas aldrig bort, det slås ihop (#327).
CREATE TABLE revision_koppling (
    id              bigserial PRIMARY KEY,
    granskning_id   bigint NOT NULL REFERENCES revisionsgranskning(id) ON DELETE CASCADE,
    sammantrade_id  bigint NOT NULL REFERENCES sammantrade(id) ON DELETE RESTRICT,
    paragraf        integer NOT NULL,
    grund           text NOT NULL CHECK (grund IN ('rubrik', 'beslut')),
    underlag        text NOT NULL,           -- det som förekommer i behandlingen
    status          text NOT NULL CHECK (status IN ('forslag', 'bekraftad', 'avvisad')),
    redaktor        text,
    beslutad        timestamptz,
    skapad          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (granskning_id, sammantrade_id, paragraf)
);

CREATE INDEX ON revision_koppling (status);
CREATE INDEX ON revision_koppling (sammantrade_id, paragraf);

CREATE TABLE revision_kopplingsbeslut (
    id          bigserial PRIMARY KEY,
    koppling_id bigint NOT NULL REFERENCES revision_koppling(id) ON DELETE CASCADE,
    status      text NOT NULL CHECK (status IN ('forslag', 'bekraftad', 'avvisad')),
    redaktor    text NOT NULL,
    tid         timestamptz NOT NULL,
    motivering  text
);

CREATE INDEX ON revision_kopplingsbeslut (koppling_id, tid);

-- Sökenheten "sida i en revisionsrapport eller ett publicerat svar".
ALTER TABLE sokenhet DROP CONSTRAINT sokenhet_typ_check;
ALTER TABLE sokenhet ADD CONSTRAINT sokenhet_typ_check CHECK (typ IN ('behandling', 'protokollsida', 'budgetforslag',
    'arende', 'ledamot', 'kallelsepunkt', 'styrande_dokument', 'revision'));
