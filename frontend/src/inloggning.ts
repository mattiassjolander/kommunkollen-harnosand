// Målet efter inloggningen (#367): den som följer en djuplänk till en stängd sida kommer dit efter inloggningen.

/** Frågor i adressen som bara gäller ett besked på startsidan och inte ska följa med till sidan. */
const ENGANGSFRAGOR = ['fel', 'konto']

/** Sidan i `adress` (sökväg med fråga och fragment) utan engångsfrågorna. Resten av frågan ändras inte. */
export function malEfterInloggning(adress: string): string {
  const [, sokvag, fraga, fragment] = /^([^?#]*)(?:\?([^#]*))?(#.*)?$/.exec(adress)!
  const kvar = (fraga ?? '').split('&').filter((d) => d && !ENGANGSFRAGOR.includes(d.split('=')[0]))
  return sokvag + (kvar.length ? `?${kvar.join('&')}` : '') + (fragment ?? '')
}
