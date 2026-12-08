-- Notisinställningar (#308): grupperna i Nytt sedan senast som läsaren har stängt av på sidan Mitt konto.
--
-- Bara de avstängda sparas, så att allt är påslaget som standard och en ny grupp är påslagen. En avstängd grupp
-- räknas inte i notisikonens antal och syns inte i panelen. I vyn /nytt står den under raden "Dolt enligt dina
-- inställningar". Valen sparas under kontots pseudonyma kod (inloggningslogg.kod), som de följda organen (#307), och
-- raderas och gallras på samma sätt (lasarval.radera och lasarval.gallra). Inga tidsstämplar sparas.

CREATE TABLE avstangd_notis (
    kod    text NOT NULL,
    grupp  text NOT NULL,
    PRIMARY KEY (kod, grupp)
);
