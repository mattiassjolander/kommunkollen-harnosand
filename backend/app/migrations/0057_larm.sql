-- Larm till Home Assistant (#240): de problem som vakten har larmat om och som inte är åtgärdade än.
--
-- En rad per pågående problem. Raden skapas när larmet har skickats (eller loggats, utan LARM_WEBHOOK) och tas
-- bort när meddelandet "åtgärdat" har skickats. Så skickas samma larm inte igen förrän problemet har varit löst.

CREATE TABLE larm (
    nyckel      text PRIMARY KEY,           -- vilket fall: insamling, sakerhetskopia, inloggningar, ssh, disk
    rubrik      text NOT NULL,
    meddelande  text NOT NULL,
    sedan       timestamptz NOT NULL DEFAULT now()
);
