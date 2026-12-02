-- Detaljplaner och planprogram under framtagande (#237): planerna på kommunens sida Detaljplaner under framtagande.
--
-- En plan känns igen på sin sida (`sokvag`, sidans namn i adressen). Det som lästes från sidan senast står på planen.
-- Reglerna för hur sidan läses finns i app.sources.detaljplaner. Ett skede som inte gick att läsa säkert ger skede NULL
-- och en avvikelse. En plan som försvinner ur listan finns kvar, markerad som inte längre under framtagande.

CREATE TABLE detaljplan (
    id                      bigserial PRIMARY KEY,
    sokvag                  text NOT NULL UNIQUE,    -- t.ex. 'hamnparken'
    url                     text NOT NULL,
    namn                    text NOT NULL,           -- länktexten i kommunens meny
    rubrik                  text,                    -- sidans rubrik (h1)
    typ                     text CHECK (typ IN ('detaljplan', 'planprogram')),
    skede                   text CHECK (skede IN ('samrad', 'granskning', 'antagande', 'overklagad', 'laga_kraft')),
    skede_datum             date,
    skeden                  jsonb NOT NULL DEFAULT '[]',   -- skedena på sidan: [{skede, rubrik, datum, text}]
    diarienummer            text[] NOT NULL DEFAULT '{}',
    avvikelser              text[] NOT NULL DEFAULT '{}',
    sidan_uppdaterad        date,                    -- "Sidan uppdaterad" på kommunens sida
    forst_sedd              timestamptz NOT NULL,
    senast_sedd             timestamptz NOT NULL,
    senast_last             timestamptz,             -- när sidan senast gick att hämta och läsa
    inte_under_framtagande  date                     -- när planen försvann ur listan
);

-- Historik över skedena: en rad varje gång plattformen läser ett annat skede än det senast lästa.
CREATE TABLE detaljplan_skede (
    id          bigserial PRIMARY KEY,
    plan_id     bigint NOT NULL REFERENCES detaljplan(id) ON DELETE CASCADE,
    skede       text NOT NULL CHECK (skede IN ('samrad', 'granskning', 'antagande', 'overklagad', 'laga_kraft')),
    datum       date,                                -- datumet på sidan, när skedet lästes
    sedd        timestamptz NOT NULL,                -- när plattformen först läste skedet
    korning_id  bigint REFERENCES insamlingskorning(id)
);

CREATE INDEX ON detaljplan_skede (plan_id, sedd);

-- Planhandlingarna: PDF:erna på plansidan, med plattformens kopia när den har hämtats.
CREATE TABLE detaljplan_dokument (
    id          bigserial PRIMARY KEY,
    plan_id     bigint NOT NULL REFERENCES detaljplan(id) ON DELETE CASCADE,
    url         text NOT NULL,
    titel       text NOT NULL,
    grupp       text,                                -- rubriken som länken står under, t.ex. 'Samrådshandling'
    ordning     integer NOT NULL,
    sha256      text,
    storlek     integer,
    innehall    bytea,
    hamtad      timestamptz,
    korning_id  bigint REFERENCES insamlingskorning(id),
    forst_sedd  timestamptz NOT NULL,
    senast_sedd timestamptz NOT NULL,
    borttagen   date,                                -- när länken försvann från sidan
    UNIQUE (plan_id, url)
);

-- Förslag på kopplingar mellan en plan och behandlingar där planens namn, fastighetsbeteckning eller diarienummer
-- förekommer (app.detaljplaner). Förslagen räknas om, en redaktörs beslut står kvar (ADR-0002).
CREATE TABLE detaljplan_koppling (
    id              bigserial PRIMARY KEY,
    plan_id         bigint NOT NULL REFERENCES detaljplan(id) ON DELETE CASCADE,
    sammantrade_id  bigint NOT NULL REFERENCES sammantrade(id) ON DELETE CASCADE,
    paragraf        integer NOT NULL,
    grund           text NOT NULL CHECK (grund IN ('diarienummer', 'namn', 'fastighetsbeteckning')),
    underlag        text NOT NULL,                   -- det som förekommer i behandlingen
    status          text NOT NULL CHECK (status IN ('forslag', 'bekraftad', 'avvisad')),
    redaktor        text,
    beslutad        timestamptz,
    skapad          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (plan_id, sammantrade_id, paragraf)
);

CREATE INDEX ON detaljplan_koppling (status);
CREATE INDEX ON detaljplan_koppling (sammantrade_id, paragraf);

-- Redaktörens beslut om kopplingarna, som för kopplingar mellan behandlingar (#77).
CREATE TABLE detaljplan_kopplingsbeslut (
    id          bigserial PRIMARY KEY,
    koppling_id bigint NOT NULL REFERENCES detaljplan_koppling(id) ON DELETE CASCADE,
    status      text NOT NULL CHECK (status IN ('forslag', 'bekraftad', 'avvisad')),
    redaktor    text NOT NULL,
    tid         timestamptz NOT NULL,
    motivering  text
);

CREATE INDEX ON detaljplan_kopplingsbeslut (koppling_id, tid);
