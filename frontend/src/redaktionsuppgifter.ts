// Uppgifter om redaktionen som en människa fyller i (#197, #198, #200). Allt som gäller personer, kontakt och pengar
// står här och ingen annanstans, så att det fylls i på ett ställe. Ingenting gissas: en uppgift som inte är ifylld
// är en platshållare, och sidorna visar den synligt (komponenten Redaktionsuppgift), så att den inte publiceras av
// misstag. Fyll i en uppgift genom att ersätta platshållaren med texten.

/** En uppgift som ännu inte är ifylld. */
export const platshallare = (vad: string) => `[ANGES AV REDAKTIONEN: ${vad}]`

export function arPlatshallare(varde: string): boolean {
  return /^\[ANGES AV REDAKTIONEN: .*\]$/.test(varde)
}

export interface Redaktionsmedlem {
  namn: string
  /** Roll i redaktionen, till exempel ansvarig utgivare, redaktör eller utgivare. */
  roll: string
  /** Jävsdeklaration. Skriv "Inga" när svaret är inga, och lämna aldrig en uppgift tom. */
  partimedlemskap: string
  politiskaUppdrag: string
  anstallningIKommunen: string
}

export const REDAKTIONSUPPGIFTER = {
  ansvarigUtgivare: platshallare('ansvarig utgivare'),
  /** Vem som driver plattformen och i vilken form, till exempel privatperson eller förening. */
  organisation: platshallare('vem som driver plattformen och organisationsform'),
  epost: platshallare('redaktionens e-postadress'),
  /** Personuppgiftsansvarig enligt dataskyddsförordningen (#198): namn eller organisation och organisationsnummer. */
  personuppgiftsansvarig: platshallare('personuppgiftsansvarig, namn eller organisation'),
  redaktion: [
    {
      namn: platshallare('namn'),
      roll: platshallare('roll i redaktionen'),
      partimedlemskap: platshallare('partimedlemskap'),
      politiskaUppdrag: platshallare('politiska uppdrag'),
      anstallningIKommunen: platshallare('anställning eller uppdrag i Härnösands kommun'),
    },
  ] as Redaktionsmedlem[],
  finansiering: {
    betalare: platshallare('vem som betalar driften'),
    driftkostnad: platshallare('ungefärlig driftkostnad per månad, server och domän'),
    aiKostnad: platshallare('ungefärlig kostnad för AI per månad'),
  },
}
