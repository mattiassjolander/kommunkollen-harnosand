-- Förslaget till beslut ur kallelsen (#319).
--
-- Sammanträdessidan före protokollet visar förslaget under varje punkt: inledningen ("Kommunstyrelsen föreslår
-- kommunfullmäktige besluta") och texten fram till nästa rubrik på sidan. NULL när förslaget inte kunde läsas, och för
-- kallelser som lästes före #319 tills de läses om (`python -m app.las_kallelser --alla`).

ALTER TABLE kallelsepunkt ADD COLUMN forslag_inledning text, ADD COLUMN forslag text;
