-- Yrkandets text uppdelad i inledning och att-satser (#284).
--
-- Inledningen är texten före den första att-satsen ("Jonas Bergström (S) yrkar"), och att-satserna börjar vid en
-- punkt i en lista eller på en rad som börjar med "att". Hela texten står kvar i `text`, för sökningen och
-- märkningarna. Yrkanden som tolkades före #284 har inledningen NULL tills protokollet tolkas om, och visas då
-- som hela texten.

ALTER TABLE yrkande
    ADD COLUMN inledning  text,
    ADD COLUMN att_satser text[] NOT NULL DEFAULT '{}';
