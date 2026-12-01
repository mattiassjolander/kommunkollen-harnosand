-- Flera budgetbehandlingar per budgetår (#247).
--
-- En budgetbehandling är kommunfullmäktiges behandling av budgeten för ett budgetår vid ett sammanträde.
-- Ett budgetår har oftast en, men kan få fler, till exempel när en ny majoritet lägger fram en ny årsplan.
--
-- Budgetbehandlingen anges av mappen förslaget lästes in från: '' är årsmappen
-- (`data/budgetforslag/<budgetår>/`), som är årets första budgetbehandling, och t.ex. 'november' är
-- undermappen `data/budgetforslag/<budgetår>/november/`. Befintliga förslag och planförutsättningar hamnar
-- i årets första budgetbehandling. Ett förslags nyckel har undermappen som prefix ('november/M+S'), så den
-- är fortfarande unik per budgetår.
--
-- Planförutsättningarna gäller en budgetbehandling. En undermapp utan egna planförutsättningar använder
-- budgetårets (årsmappens).

ALTER TABLE budgetforslag ADD COLUMN budgetbehandling text NOT NULL DEFAULT '';
ALTER TABLE planforutsattningar ADD COLUMN budgetbehandling text NOT NULL DEFAULT '';

DROP INDEX planforutsattningar_en_publicerad;
DROP INDEX planforutsattningar_ett_oppet;
CREATE UNIQUE INDEX planforutsattningar_en_publicerad ON planforutsattningar (budgetar, budgetbehandling)
    WHERE status = 'publicerad';
CREATE UNIQUE INDEX planforutsattningar_ett_oppet ON planforutsattningar (budgetar, budgetbehandling)
    WHERE status IN ('utkast', 'granskad');
