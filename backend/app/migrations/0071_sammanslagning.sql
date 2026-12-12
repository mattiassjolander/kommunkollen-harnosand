-- Sammanslagning av sammanträden (#327): redaktionens beslut följer med, och databasen vägrar radera dem.
--
-- När två poster visar sig vara samma sammanträde blir de ett (app.sammanslagning). Tabeller som ingen flyttade
-- raderades tidigare tyst av ON DELETE CASCADE.

-- Varje sammanslagning, med en sammanfattning: de flyttade besluten per sort, vilka som ersattes och varningar.
-- Inga främmande nycklar: raden är en logg och ska finnas kvar även om sammanträdena senare slås ihop med andra.
-- Sammanfattningen har bara id, paragrafer och antal, aldrig vem som fattade ett beslut.
CREATE TABLE sammanslagning (
    id              bigserial PRIMARY KEY,
    tid             timestamptz NOT NULL,
    fran_id         bigint NOT NULL,
    till_id         bigint NOT NULL,
    sammanfattning  jsonb NOT NULL
);
CREATE INDEX ON sammanslagning (tid);

-- Ett sammanträde som har beslut kvar går inte att ta bort. Det gäller också planens versioner, som inte kan läsas
-- in på nytt. Det som räknas fram ur protokollet raderas fortfarande med sammanträdet.
ALTER TABLE rattelse
    DROP CONSTRAINT rattelse_sammantrade_id_fkey,
    ADD CONSTRAINT rattelse_sammantrade_id_fkey
        FOREIGN KEY (sammantrade_id) REFERENCES sammantrade(id) ON DELETE RESTRICT;
ALTER TABLE koppling
    DROP CONSTRAINT koppling_fran_sammantrade_id_fkey,
    ADD CONSTRAINT koppling_fran_sammantrade_id_fkey
        FOREIGN KEY (fran_sammantrade_id) REFERENCES sammantrade(id) ON DELETE RESTRICT,
    DROP CONSTRAINT koppling_till_sammantrade_id_fkey,
    ADD CONSTRAINT koppling_till_sammantrade_id_fkey
        FOREIGN KEY (till_sammantrade_id) REFERENCES sammantrade(id) ON DELETE RESTRICT;
ALTER TABLE detaljplan_koppling
    DROP CONSTRAINT detaljplan_koppling_sammantrade_id_fkey,
    ADD CONSTRAINT detaljplan_koppling_sammantrade_id_fkey
        FOREIGN KEY (sammantrade_id) REFERENCES sammantrade(id) ON DELETE RESTRICT;
ALTER TABLE protokollgranskning
    DROP CONSTRAINT protokollgranskning_sammantrade_id_fkey,
    ADD CONSTRAINT protokollgranskning_sammantrade_id_fkey
        FOREIGN KEY (sammantrade_id) REFERENCES sammantrade(id) ON DELETE RESTRICT;
ALTER TABLE protokollavvikelse
    DROP CONSTRAINT protokollavvikelse_sammantrade_id_fkey,
    ADD CONSTRAINT protokollavvikelse_sammantrade_id_fkey
        FOREIGN KEY (sammantrade_id) REFERENCES sammantrade(id) ON DELETE RESTRICT;
ALTER TABLE artikellank
    DROP CONSTRAINT artikellank_sammantrade_id_fkey,
    ADD CONSTRAINT artikellank_sammantrade_id_fkey
        FOREIGN KEY (sammantrade_id) REFERENCES sammantrade(id) ON DELETE RESTRICT;
ALTER TABLE lagvarning
    DROP CONSTRAINT lagvarning_sammantrade_id_fkey,
    ADD CONSTRAINT lagvarning_sammantrade_id_fkey
        FOREIGN KEY (sammantrade_id) REFERENCES sammantrade(id) ON DELETE RESTRICT;
ALTER TABLE planversion
    DROP CONSTRAINT planversion_sammantrade_id_fkey,
    ADD CONSTRAINT planversion_sammantrade_id_fkey
        FOREIGN KEY (sammantrade_id) REFERENCES sammantrade(id) ON DELETE RESTRICT;

-- En lagvarning identifieras av kontrollen, sammanträdet och en nyckel inom sammanträdet, som protokollavvikelsen.
-- Tidigare stod organet och sammanträdets nyckel (datum och tid) i nyckeln, och en ny tid gav en ny varning utan
-- status. "KF|2026-10-26 13:15|45|Anna Andersson" blir "45|Anna Andersson". En varning vars sammanträde redan har
-- försvunnit behåller sin gamla nyckel.
ALTER TABLE lagvarning DROP CONSTRAINT lagvarning_kontroll_nyckel_key;
UPDATE lagvarning SET nyckel = regexp_replace(nyckel, '^[^|]*\|[^|]*\|?', '') WHERE sammantrade_id IS NOT NULL;

-- Samma varning kan finnas två gånger: en med status från före en ny tid och en ny. Den som hittas blir kvar, med
-- den status som en person satte senast och historiken från båda.
CREATE TEMP TABLE lagvarning_kvar ON COMMIT DROP AS
SELECT id, first_value(id) OVER (PARTITION BY kontroll, sammantrade_id, nyckel ORDER BY hittas DESC, id DESC) AS kvar_id
FROM lagvarning WHERE sammantrade_id IS NOT NULL;
UPDATE lagvarning_status s SET lagvarning_id = k.kvar_id
FROM lagvarning_kvar k WHERE k.id = s.lagvarning_id AND k.id <> k.kvar_id;
UPDATE lagvarning v SET status = s.status, statusdatum = s.statusdatum, anteckning = s.anteckning,
       status_satt_av = s.status_satt_av, status_satt = s.status_satt
FROM (SELECT DISTINCT ON (k.kvar_id) k.kvar_id, x.status, x.statusdatum, x.anteckning, x.status_satt_av, x.status_satt
      FROM lagvarning_kvar k JOIN lagvarning x ON x.id = k.id
      WHERE x.status_satt IS NOT NULL ORDER BY k.kvar_id, x.status_satt DESC) s
WHERE v.id = s.kvar_id;
DELETE FROM lagvarning v USING lagvarning_kvar k WHERE k.id = v.id AND k.id <> k.kvar_id;

ALTER TABLE lagvarning ADD CONSTRAINT lagvarning_kontroll_sammantrade_nyckel_key
    UNIQUE (kontroll, sammantrade_id, nyckel);
