/**
 * Text med tabeller (#321). En tabell i ett beslut eller förslag till beslut lagras i samma textfält som resten av
 * texten: en rad per tabellrad, med cellerna åtskilda av tabbtecken. Rader i följd som har tabbtecken blir en tabell,
 * och övriga rader är text som förut.
 */
export type Textdel = { typ: 'text'; text: string } | { typ: 'tabell'; rader: string[][] }

export function textdelar(text: string | null): Textdel[] {
  const delar: Textdel[] = []
  for (const rad of (text ?? '').split('\n')) {
    const sista = delar[delar.length - 1]
    if (rad.includes('\t')) {
      const celler = rad.split('\t')
      if (sista?.typ === 'tabell') sista.rader.push(celler)
      else delar.push({ typ: 'tabell', rader: [celler] })
    } else if (sista?.typ === 'text') {
      sista.text = `${sista.text}\n${rad}`
    } else {
      delar.push({ typ: 'text', text: rad })
    }
  }
  return delar.filter((d) => d.typ === 'tabell' || d.text.trim())
}

/** Texterna i följd som delar: texterna står efter varandra åtskilda av mellanslag, och tabellerna för sig. */
export function lopandeDelar(texter: (string | null)[]): Textdel[] {
  const ut: Textdel[] = []
  for (const del of texter.flatMap((t) => textdelar(t))) {
    const sista = ut[ut.length - 1]
    if (del.typ === 'text' && sista?.typ === 'text') sista.text = `${sista.text} ${del.text}`
    else ut.push(del.typ === 'text' ? { ...del } : del)
  }
  return ut
}
