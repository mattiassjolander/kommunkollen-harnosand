-- Tabeller i beslut och förslag till beslut (#321).
--
-- En tabell som kan läsas ut säkert sparas i samma textfält som i dag (`behandling.beslut`, `kallelsepunkt.forslag`):
-- en textrad per tabellrad, med cellerna åtskilda av tabbtecken. En tabell som inte kan läsas ut säkert sparas som i
-- dag, och sidan i PDF:en (från 1) sparas här, så att webbplatsen kan visa en reservruta med en länk till sidan.
-- Befintliga protokoll och kallelser får tabellerna när de tolkas eller läses om.

ALTER TABLE behandling ADD COLUMN olasta_tabeller integer[] NOT NULL DEFAULT '{}';
ALTER TABLE kallelsepunkt ADD COLUMN forslag_olasta_tabeller integer[] NOT NULL DEFAULT '{}';
