-- Bildsidor och paragrafer som inte kan läsas (#358).
--
-- Enstaka sidor i ett protokoll kan vara bilder. De läses med OCR, och paragraferna på dem märks. En paragraf i
-- ärendelistan som ändå inte kunde läsas visas som oläsbar, med en länk till sidan. Den är ingen behandling och räknas
-- inte i statistiken. Uppgifterna står på sammanträdet, så att granskningarna av protokollen fortsätter att gälla.
ALTER TABLE sammantrade ADD COLUMN ocr_paragrafer integer[] NOT NULL DEFAULT '{}';
ALTER TABLE sammantrade ADD COLUMN olasta_paragrafer jsonb NOT NULL DEFAULT '[]';
ALTER TABLE dokumenttext ADD COLUMN ocr_sidor integer[] NOT NULL DEFAULT '{}';

-- Sökindexets text läses om för protokollen med bildsidor. Texten är bara en kopia av det som står i PDF:en.
DELETE FROM dokumenttext t USING sammantradesdokument d
WHERE d.dokument_id = t.dokument_id AND NOT t.ocr AND t.sidor[1] ~ '\S'
  AND EXISTS (SELECT 1 FROM unnest(t.sidor) s WHERE s !~ '\S');
