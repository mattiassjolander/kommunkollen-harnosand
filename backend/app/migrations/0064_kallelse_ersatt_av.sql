-- Kallelser och handlingar som bytt adress hos kommunen (#303).
--
-- Insamlingen känner igen kallelserna på adressen. När kommunen byter adress på en publicerad handling blir den
-- nya adressen en ny rad, och den gamla ger 404. En kallelse som inte längre finns i organets lista, och som har
-- samma organ, datum, typ och exakt samma titel som en kallelse i listan med en annan adress, får den kallelsen
-- som ersättare. En ersatt kallelse visas inte och används inte, men raden och dess punkter ligger kvar som
-- historik. Insamlingen räknar ersatta adresser per källa.

ALTER TABLE kallelse ADD COLUMN ersatt_av bigint REFERENCES kallelse(id);
ALTER TABLE kallkorning ADD COLUMN antal_ersatta integer NOT NULL DEFAULT 0;
