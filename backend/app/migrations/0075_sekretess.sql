-- Paragrafer som omfattas av sekretess (#355).
--
-- Överförmyndarnämndens protokoll har paragrafer med bara en rubrik och uppgiften att ärendet omfattas av sekretess.
-- Läsaren ser uppgiften i stället för ett beslut, och det räknas inte som ett fel i tolkningen.
ALTER TABLE behandling ADD COLUMN sekretess boolean NOT NULL DEFAULT false;
