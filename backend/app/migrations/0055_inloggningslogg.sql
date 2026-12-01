-- Inloggningsloggen (#227): vem som har loggat in och när, utan e-postadresser.
--
-- En lyckad inloggning sparar namnet från Google-kontot, en pseudonym kod (en kort HMAC av e-postadressen
-- med SESSION_SECRET), rollerna vid inloggningen och metoden. Ett nekat försök sparar bara tid och skäl.
-- E-postadress, IP-adress och webbläsare sparas aldrig. Poster äldre än 3 månader gallras
-- (inloggningslogg.py).

CREATE TABLE inloggningslogg (
    id      bigserial PRIMARY KEY,
    tid     timestamptz NOT NULL DEFAULT now(),
    utfall  text NOT NULL CHECK (utfall IN ('lyckad', 'ej-behorig', 'misslyckad')),
    kod     text,
    namn    text,
    roller  text[],
    metod   text CHECK (metod IN ('google', 'test')),
    -- En lyckad inloggning har alla uppgifter. Ett nekat försök har ingen identitet alls.
    CHECK (CASE WHEN utfall = 'lyckad'
                THEN kod IS NOT NULL AND namn IS NOT NULL AND roller IS NOT NULL AND metod IS NOT NULL
                ELSE kod IS NULL AND namn IS NULL AND roller IS NULL AND metod IS NULL END)
);

CREATE INDEX ON inloggningslogg (tid);
