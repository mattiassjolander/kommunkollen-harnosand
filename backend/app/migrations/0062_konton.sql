-- Konton och redaktionen (#270). Vilka som får logga in, med vilka roller, och jävsdeklarationen för Om-sidan.
--
-- Kontona flyttar hit från AUTH_ANVANDARE, som läses in en gång när tabellen är tom (konton.las_in). E-postadressen
-- syns bara för utgivare på sidan Redaktionen och kommer aldrig in i historiken. Jävsuppgifterna är tomma (NULL)
-- tills utgivaren har fyllt i dem, och Om-sidan visar då en platshållare.

CREATE TABLE konto (
    id                      serial PRIMARY KEY,
    epost                   text NOT NULL UNIQUE CHECK (epost = lower(epost) AND epost LIKE '%_@_%'),
    namn                    text,
    roller                  text[] NOT NULL CHECK (roller <@ ARRAY['lasare', 'redaktor', 'utgivare']),
    partimedlemskap         text,
    politiska_uppdrag       text,
    anstallning_i_kommunen  text,
    ansvarig_utgivare       boolean NOT NULL DEFAULT false
);

-- Markeringen Ansvarig utgivare kan bara sitta på en person.
CREATE UNIQUE INDEX konto_en_ansvarig_utgivare ON konto (ansvarig_utgivare) WHERE ansvarig_utgivare;

-- Historiken över ändringar av konton: vem, när och vad, med namn och aldrig med e-postadress.
CREATE TABLE kontohistorik (
    id          serial PRIMARY KEY,
    tid         timestamptz NOT NULL DEFAULT now(),
    handelse    text NOT NULL CHECK (handelse IN ('tillagd', 'andrad', 'borttagen')),
    namn        text,
    utford_av   text NOT NULL,
    andringar   text[] NOT NULL DEFAULT '{}'
);

-- Senast aktiv: när ett inloggat konto senast anropade API:t. Bara tidpunkten, aldrig vilket anrop. Kontot pekas ut
-- med inloggningsloggens pseudonyma kod (#227) och gallras efter 3 månader som loggen (inloggningslogg.gallra).
CREATE TABLE senast_aktiv (
    kod  text PRIMARY KEY,
    tid  timestamptz NOT NULL DEFAULT now()
);
