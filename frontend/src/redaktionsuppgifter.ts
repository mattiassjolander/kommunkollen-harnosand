// Uppgifter om redaktionen som en människa fyller i (#197, #198, #200). Allt som gäller personer, kontakt och pengar
// står här och ingen annanstans, så att det fylls i på ett ställe. Ingenting gissas: en uppgift som inte är ifylld
// är en platshållare, och sidorna visar den synligt (komponenten Redaktionsuppgift), så att den inte publiceras av
// misstag. Fyll i en uppgift genom att ersätta platshållaren med texten.

/** En uppgift som ännu inte är ifylld. */
export const platshallare = (vad: string) => `[ANGES AV REDAKTIONEN: ${vad}]`

export function arPlatshallare(varde: string): boolean {
  return /^\[ANGES AV REDAKTIONEN: .*\]$/.test(varde)
}

/** Rollen som Om-sidan visar för en person i redaktionen (#270). Ansvarig utgivare går före rollerna. */
export function redaktionsroll(m: { roller: readonly string[]; ansvarig_utgivare: boolean }): string {
  if (m.ansvarig_utgivare) return 'Ansvarig utgivare'
  const redaktor = m.roller.includes('redaktor')
  const utgivare = m.roller.includes('utgivare')
  if (redaktor && utgivare) return 'Redaktör och utgivare'
  return redaktor ? 'Redaktör' : utgivare ? 'Utgivare' : 'Läsare'
}

// Redaktörerna och utgivarna, med jävsdeklarationen, står inte här längre. De hanteras av utgivaren på sidan
// Redaktionen och läses från API:t (#270).
export const REDAKTIONSUPPGIFTER = {
  ansvarigUtgivare: 'Mattias Sjölander',
  /** Vem som driver plattformen och i vilken form, till exempel privatperson eller förening. */
  organisation: 'Mattias Sjölander, privatperson',
  /** Politiskt uppdrag för den som driver plattformen. Står bredvid namnet, så att läsaren ser det direkt. */
  uppdrag: 'ledamot i kommunfullmäktige för Miljöpartiet',
  /** Egen webbplats för den som driver plattformen. */
  webbplats: { namn: 'mattiastech.se', url: 'https://mattiastech.se/' },
  epost: 'mattias.sjolander@gmail.com',
  finansiering: {
    betalare: 'Mattias Sjölander, privat',
    driftkostnad: 'Cirka 100 kr per år för server och domän',
    aiKostnad: 'Cirka 250 kr per månad',
  },
}
