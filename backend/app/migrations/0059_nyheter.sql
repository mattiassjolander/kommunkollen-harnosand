-- Nyheter från kommunen och länkar till tidningsartiklar (#238).
--
-- Nyheterna hämtas ur kommunens RSS-flöde "Kommun & styrning". En nyhet känns igen på postens guid (eller länken
-- när guid saknas). Titel, datum, kommunens korta beskrivning och länk sparas, men inte hela artikeln eller bilderna.
-- En nyhet som inte längre står i flödet finns kvar. Reglerna för hur flödet läses finns i app.sources.nyheter.

CREATE TABLE nyhet (
    id              bigserial PRIMARY KEY,
    guid            text NOT NULL UNIQUE,
    titel           text NOT NULL,
    publicerad      timestamptz NOT NULL,          -- pubDate i flödet
    beskrivning     text,                          -- kommunens korta text, utan HTML
    url             text NOT NULL CHECK (url ~* '^https?://'),
    forst_sedd      timestamptz NOT NULL,
    andrad          timestamptz,                   -- när titel, datum, beskrivning eller länk senast ändrades i flödet
    korning_id      bigint REFERENCES insamlingskorning(id)
);

CREATE INDEX ON nyhet (publicerad DESC, id DESC);

-- Länkar till tidningsartiklar om ett sammanträde eller en behandling, som en redaktör lägger till för hand.
-- Tidningarna samlas inte in automatiskt. Länken följer granskningsflödet (ADR-0002): utkast → granskad → publicerad,
-- och ingen godkänner sin egen länk. En behandling anges med sammanträde och paragraf, som rättelserna, eftersom
-- behandlingarna läses om när ett protokoll tolkas om. Paragraf NULL betyder att länken gäller hela sammanträdet.

CREATE TABLE artikellank (
    id              bigserial PRIMARY KEY,
    sammantrade_id  bigint NOT NULL REFERENCES sammantrade(id) ON DELETE CASCADE,
    paragraf        integer,
    url             text NOT NULL CHECK (url ~* '^https?://'),
    titel           text NOT NULL,
    kalla           text NOT NULL,                 -- tidningen, t.ex. Tidningen Ångermanland
    datum           date NOT NULL,                 -- artikelns datum
    status          text NOT NULL DEFAULT 'utkast'
                    CHECK (status IN ('utkast', 'granskad', 'publicerad', 'aterkallad')),
    redaktor        text NOT NULL,
    skapad          timestamptz NOT NULL,
    granskad_av     text,
    granskad        timestamptz,
    publicerad_av   text,
    publicerad      timestamptz,
    aterkallad_av   text,
    aterkallad      timestamptz,
    aterkallelse    text
);

CREATE INDEX ON artikellank (sammantrade_id, paragraf);
CREATE INDEX ON artikellank (status);
