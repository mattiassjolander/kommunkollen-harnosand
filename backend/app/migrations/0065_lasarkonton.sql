-- Läsarkonton (#306): med LASARKONTON=true får varje Google-konto som klarar inloggningen ett konto med rollen
-- lasare. Ett läsarkonto är ett konto utan rollen redaktör eller utgivare.
--
-- Utöver e-postadress och namn sparas bara två datum: när kontot skapades och när det senast loggade in. Ett
-- läsarkonto som inte har loggat in på 12 månader gallras (konton.gallra_lasarkonton, i schemaläggaren). Konton
-- som fanns före migreringen räknas som skapade i dag, så att inget gallras förrän tidigast om 12 månader.

ALTER TABLE konto
    ADD COLUMN skapad            date NOT NULL DEFAULT current_date,
    ADD COLUMN senast_inloggad   date;
