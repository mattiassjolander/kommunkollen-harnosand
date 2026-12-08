-- Följ nämnder och bevaka ärenden (#307): läsarens val på sidan Mitt konto.
--
-- Valen sparas under kontots pseudonyma kod (inloggningslogg.kod), som läsmarkeringen (#239), och aldrig med
-- e-postadressen. De raderas när kontot tas bort (konton.radera_kod) eller gallras (konton.gallra_lasarkonton),
-- och val vars kod inte hör till något konto gallras i schemaläggaren (lasarval.gallra). Redaktionen ser dem inte.
--
-- Ett bevakat ärende pekas ut med sina diarienummer, i diarieserien som ärendespårningen använder (arenden.serie),
-- eftersom ärendenas id kan ändras när kopplingarna räknas om. Inga tidsstämplar sparas.

CREATE TABLE foljt_organ (
    kod     text NOT NULL,
    organ   text NOT NULL,
    PRIMARY KEY (kod, organ)
);

CREATE TABLE bevakning (
    kod           text NOT NULL,
    serie         text NOT NULL,
    diarienummer  text NOT NULL,
    PRIMARY KEY (kod, serie, diarienummer)
);
