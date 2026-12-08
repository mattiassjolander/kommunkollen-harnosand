-- Kallelsens sidantal (#314).
--
-- Sammanträdessidan före protokollet länkar varje punkt i föredragningslistan till kommunens PDF på punktens sida,
-- med sidorna i texten ("Underlag s. 142–159"). Den sista punktens underlag går till dokumentets slut, så sidantalet
-- sparas när föredragningslistan läses. Kallelser som lästes före #314 saknar det tills de läses om
-- (`python -m app.las_kallelser --sidantal`). Ingen kopia av PDF:en sparas.

ALTER TABLE kallelse ADD COLUMN sidor integer;
