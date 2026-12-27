-- Notiser till enheten (#376): påminnelsen kl. 17.00 dagen före ett sammanträde i ett organ som kontot följer.
--
-- En rad per enhet (webbläsare eller installerad app) där läsaren själv har slagit på notiser. Adressen hos
-- webbläsarens notistjänst och krypteringsnycklarna sparas under kontots pseudonyma kod (inloggningslogg.kod), aldrig
-- med e-postadressen, och skrivs inte i någon logg. Raden raderas när läsaren stänger av notiserna, loggar ut på
-- enheten eller tar bort kontot, när kontot gallras och när notistjänsten svarar att adressen inte gäller längre
-- (enhetsnotiser.py och lasarval.py).
CREATE TABLE notisenhet (
    id      bigserial PRIMARY KEY,
    kod     text NOT NULL,
    adress  text NOT NULL UNIQUE,
    p256dh  text NOT NULL,
    auth    text NOT NULL,
    skapad  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON notisenhet (kod);

-- Ett utskick till en enhet. Raden skrivs innan notisen skickas, så att samma notis aldrig skickas två gånger, inte
-- heller efter en omstart eller med flera processer. Sorten och nyckeln säger vilken notis det är: för påminnelsen är
-- nyckeln mötesdagen. 'vantar' betyder att notistjänsten säkert inte tog emot notisen, så att den får skickas igen.
CREATE TABLE enhetsutskick (
    enhet_id      bigint NOT NULL REFERENCES notisenhet(id) ON DELETE CASCADE,
    sort          text NOT NULL,
    nyckel        text NOT NULL,
    status        text NOT NULL CHECK (status IN ('pagar', 'skickad', 'vantar', 'misslyckad')),
    forsok        integer NOT NULL DEFAULT 1,
    nasta_forsok  timestamptz,
    tid           timestamptz NOT NULL,
    PRIMARY KEY (enhet_id, sort, nyckel)
);
CREATE INDEX ON enhetsutskick (tid);

-- Ett utskick som är genomgånget för alla enheter. Därefter skickas bara det som väntar på ett nytt försök, så att den
-- som börjar följa ett organ på kvällen inte får en påminnelse då.
CREATE TABLE utskickstillfalle (
    sort    text NOT NULL,
    nyckel  text NOT NULL,
    klart   timestamptz NOT NULL,
    PRIMARY KEY (sort, nyckel)
);
