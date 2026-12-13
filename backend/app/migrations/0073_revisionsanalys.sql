-- Revision (#337, steg 2): analysen av en granskning, med revisionens bedömning, rekommendationerna och vad som har hänt.
--
-- Skillen `harnosandskollen-revision` läser in en analys som utkast (ADR-0009). Den går som en helhet från utkast via
-- granskad till publicerad (ADR-0002, app.publicering). En ny analys av samma granskning är en egen rad. Den ersätter
-- den publicerade först när den själv publiceras, så att läsaren har den gamla kvar medan den nya granskas.
--
-- Bedömningen, rekommendationerna, svaren och åtgärderna är ordagranna citat med sida. `sammanfattning` är plattformens
-- egna ord och visas märkt Analys. `dokument_andrat` sätts när en rapport eller ett publicerat svar som analysen citerar
-- får en ny version, tills en redaktör har tagit ställning. Analysen förblir publicerad.

CREATE TABLE revisionsanalys (
    id              bigserial PRIMARY KEY,
    granskning_id   bigint NOT NULL REFERENCES revisionsgranskning(id),
    version         integer NOT NULL,        -- rapportens version som citaten är kontrollerade mot
    syfte           text NOT NULL,
    syfte_sida      integer NOT NULL,
    bedomning       text NOT NULL,
    bedomning_sida  integer NOT NULL,
    sammanfattning  text,
    nyckel          text NOT NULL,           -- identifierar innehållet, så att samma fil inte läses in två gånger
    dokument_andrat date,
    status          text NOT NULL DEFAULT 'utkast'
                    CHECK (status IN ('utkast', 'granskad', 'publicerad', 'ersatt', 'avvisad', 'aterkallad')),
    redaktorer      text[] NOT NULL,         -- de som har läst in den. De får inte godkänna den.
    skapad          timestamptz NOT NULL,
    granskad_av     text,
    granskad        timestamptz,
    publicerad_av   text,
    publicerad      timestamptz,
    avvisad_av      text,
    avvisad         timestamptz,
    avvisning       text,
    aterkallad_av   text,
    aterkallad      timestamptz,
    aterkallelse    text
);

CREATE UNIQUE INDEX ON revisionsanalys (granskning_id) WHERE status = 'publicerad';
CREATE UNIQUE INDEX ON revisionsanalys (granskning_id) WHERE status IN ('utkast', 'granskad');

-- Granskningarna som en uppföljande granskning följer upp.
CREATE TABLE revisionsanalys_tidigare (
    analys_id       bigint NOT NULL REFERENCES revisionsanalys(id) ON DELETE CASCADE,
    granskning_id   bigint NOT NULL REFERENCES revisionsgranskning(id),
    PRIMARY KEY (analys_id, granskning_id)
);

CREATE INDEX ON revisionsanalys_tidigare (granskning_id);

CREATE TABLE revisionsrekommendation (
    id              bigserial PRIMARY KEY,
    analys_id       bigint NOT NULL REFERENCES revisionsanalys(id) ON DELETE CASCADE,
    ordning         integer NOT NULL,
    citat           text NOT NULL,
    sida            integer NOT NULL,
    riktad_till     text NOT NULL,           -- som rapporten skriver det, t.ex. "kommunstyrelsen och samtliga nämnder"
    organ           text[] NOT NULL CHECK (cardinality(organ) > 0),
    UNIQUE (analys_id, ordning)
);

-- Ett organs svar på rekommendationen, eller en uppgift om en åtgärd. Uppgifterna med samma `atgard` gäller samma åtgärd
-- vid olika tillfällen. Uppföljningsstatusen räknas ut ur dem (app.revisionsanalys) och lagras inte.
CREATE TABLE revisionsuppgift (
    id                  bigserial PRIMARY KEY,
    rekommendation_id   bigint NOT NULL REFERENCES revisionsrekommendation(id) ON DELETE CASCADE,
    ordning             integer NOT NULL,
    organ               text NOT NULL,
    atgard              integer,             -- åtgärdens nummer inom rekommendationen. NULL för ett svar.
    status              text CHECK (status IN ('beslutad', 'paborjad', 'genomford', 'ej_genomford')),
    datum               date NOT NULL,       -- källans datum
    citat               text NOT NULL,
    sida                integer NOT NULL,
    kalltyp             text NOT NULL CHECK (kalltyp IN ('rapport', 'svar', 'protokoll', 'handlingar')),
    revisionsdokument_id bigint REFERENCES revisionsdokument(id),   -- rapport och svar
    version             integer,
    sammantrade_id      bigint REFERENCES sammantrade(id) ON DELETE RESTRICT,   -- protokoll och handlingar
    dokument_id         bigint REFERENCES dokument(id),             -- protokollet, plattformens kopia
    url                 text,                -- handlingarna hos kommunen. Plattformen sparar ingen kopia (#314).
    CHECK ((atgard IS NULL) = (status IS NULL)),
    CHECK (CASE WHEN kalltyp IN ('rapport', 'svar') THEN revisionsdokument_id IS NOT NULL AND version IS NOT NULL
                WHEN kalltyp = 'protokoll' THEN sammantrade_id IS NOT NULL AND dokument_id IS NOT NULL
                ELSE sammantrade_id IS NOT NULL AND url IS NOT NULL END),
    UNIQUE (rekommendation_id, ordning)
);

CREATE INDEX ON revisionsuppgift (revisionsdokument_id);
CREATE INDEX ON revisionsuppgift (sammantrade_id);
