-- Återremisser och ärenden (#347).

-- Skälen för återremissen, när de står för sig i paragrafen: under "Skäl för återremiss", en anteckning eller
-- voteringen. De är ledamöternas motivering och ingår inte i beslutstexten. Texten har ett stycke per rad.
CREATE TABLE aterremisskal (
    id            bigserial PRIMARY KEY,
    behandling_id bigint NOT NULL REFERENCES behandling(id) ON DELETE CASCADE,
    ordning       integer NOT NULL,
    text          text NOT NULL,
    personer      jsonb NOT NULL DEFAULT '[]'     -- [{namn, parti}], tom när protokollet inte anger någon
);
CREATE INDEX ON aterremisskal (behandling_id);

-- Kopplingsregeln rubrik (samma rubrik, alltid ett förslag) och kopplingar som en redaktör gör för hand.
ALTER TABLE koppling DROP CONSTRAINT koppling_grund_check;
ALTER TABLE koppling ADD CONSTRAINT koppling_grund_check
    CHECK (grund IN ('diarienummer', 'hanvisning', 'motionstitel', 'rubrik', 'manuell'));

-- Skälen fanns inte när de äldre granskningarna gjordes. De får inte avsluta en granskning bara för att de nu läses
-- (#176), men ingår i fingeravtrycket för granskningar som görs från och med nu.
ALTER TABLE protokollgranskning ADD COLUMN skal_ingar boolean NOT NULL DEFAULT false;
