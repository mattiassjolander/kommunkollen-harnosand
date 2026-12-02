-- Läsmarkeringen för Nytt sedan senast (#239): när kontot senast klickade "Rensa alla" i notisrutan.
--
-- Kontot pekas ut med inloggningsloggens pseudonyma kod (#227), aldrig med e-postadressen. En markering som är
-- äldre än 3 månader gallras tillsammans med inloggningsloggen (inloggningslogg.gallra).

CREATE TABLE lasmarkering (
    kod     text PRIMARY KEY,
    rensad  timestamptz NOT NULL DEFAULT now()
);
