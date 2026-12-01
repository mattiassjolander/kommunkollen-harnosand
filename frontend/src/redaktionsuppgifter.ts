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
  ansvarigUtgivare: 'Mattias Sjölander',
  /** Vem som driver plattformen och i vilken form, till exempel privatperson eller förening. */
  organisation: 'Mattias Sjölander, privatperson',
  epost: 'mattias.sjolander@gmail.com',
  // Jävsdeklarationen: det som inte är angett står kvar som platshållare och fylls i av var och en.
  redaktion: [
    {
      namn: 'Mattias Sjölander',
      roll: 'Ansvarig utgivare',
      partimedlemskap: 'Miljöpartiet de gröna',
      politiskaUppdrag: 'Ledamot i kommunfullmäktige',
      anstallningIKommunen: platshallare('anställning eller uppdrag i Härnösands kommun'),
    },
    {
      namn: 'Helena Elfvendal',
      roll: 'Redaktör',
      partimedlemskap: 'Miljöpartiet de gröna',
      politiskaUppdrag: 'Ledamot i kommunfullmäktige och andre vice ordförande i samhällsnämnden',
      anstallningIKommunen: platshallare('anställning eller uppdrag i Härnösands kommun'),
    },
    {
      namn: 'Knapp-Britta Thyr',
      roll: 'Redaktör',
      partimedlemskap: 'Miljöpartiet de gröna',
      politiskaUppdrag:
        'Ledamot i kommunfullmäktige, oppositionsråd och andre vice ordförande i kommunstyrelsen',
      anstallningIKommunen: platshallare('anställning eller uppdrag i Härnösands kommun'),
    },
    {
      namn: 'Gil Roitto',
      roll: 'Redaktör',
      partimedlemskap: 'Miljöpartiet de gröna',
      politiskaUppdrag: 'Ersättare i kommunfullmäktige och i kommunstyrelsen',
      anstallningIKommunen: platshallare('anställning eller uppdrag i Härnösands kommun'),
    },
  ] as Redaktionsmedlem[],
  finansiering: {
    betalare: 'Mattias Sjölander, privat',
    driftkostnad: 'Cirka 100 kr per år för server och domän',
    aiKostnad: 'Cirka 250 kr per månad',
  },
}
