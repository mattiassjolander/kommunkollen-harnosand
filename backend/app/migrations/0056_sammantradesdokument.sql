-- Ett sammanträde kan ha flera dokument (#229): protokollet, paragrafprotokoll och delar av protokollet.
--
-- sammantrade.dokument_id är fortfarande huvudkällan: protokollet, eller ett paragrafprotokoll eller en del
-- tills protokollet finns. Här står alla sammanträdets dokument, också huvudkällan, med sin roll.

CREATE TABLE sammantradesdokument (
    dokument_id     bigint PRIMARY KEY REFERENCES dokument(id) ON DELETE CASCADE,
    sammantrade_id  bigint NOT NULL REFERENCES sammantrade(id) ON DELETE CASCADE,
    roll            text NOT NULL CHECK (roll IN ('protokoll', 'paragrafprotokoll', 'del')),
    -- Paragrafprotokollets paragrafer, för länktexten "Paragrafprotokoll § 155".
    paragrafer      integer[] NOT NULL DEFAULT '{}',
    -- En del av protokollet: sidorna i PDF:en och protokollets sidor ("Protokoll, sida 1 av 58").
    sidor           integer,
    av_sidor        integer
);
CREATE INDEX ON sammantradesdokument (sammantrade_id);

INSERT INTO sammantradesdokument (dokument_id, sammantrade_id, roll)
SELECT s.dokument_id, s.id, d.typ FROM sammantrade s JOIN dokument d ON d.id = s.dokument_id
WHERE s.dokument_id IS NOT NULL;

-- Dokumentet en behandling kommer ifrån, när det inte är sammanträdets huvudkälla: en behandling som bara
-- finns i ett paragrafprotokoll. NULL = sammanträdets protokoll.
ALTER TABLE behandling ADD COLUMN dokument_id bigint REFERENCES dokument(id);

-- Närvaron i ett paragrafprotokoll som behandlingar har hämtats ur. Den gäller bara de behandlingarna:
-- sammanträdets närvaro är huvudkällans (tabellen narvaro).
CREATE TABLE dokumentnarvaro (
    id                  bigserial PRIMARY KEY,
    sammantrade_id      bigint NOT NULL REFERENCES sammantrade(id) ON DELETE CASCADE,
    dokument_id         bigint NOT NULL REFERENCES dokument(id) ON DELETE CASCADE,
    ordning             integer NOT NULL,
    namn                text NOT NULL,
    parti               text,
    roll                text,
    kategori            text NOT NULL CHECK (kategori IN ('beslutande', 'ej_tjanstgorande', 'franvarande', 'ovrig')),
    tjanstgor_for       text,
    tjanstgor_for_parti text,
    paragrafer          integer[],
    jav                 integer[] NOT NULL DEFAULT '{}',
    tom_plats           boolean NOT NULL DEFAULT false
);
CREATE INDEX ON dokumentnarvaro (sammantrade_id, dokument_id);

-- Sammanträden som har slagits ihop med ett annat (#229). Den gamla adressen leder till det sammanslagna.
CREATE TABLE sammantradesomdirigering (
    fran_id  bigint PRIMARY KEY,
    till_id  bigint NOT NULL REFERENCES sammantrade(id) ON DELETE CASCADE
);
