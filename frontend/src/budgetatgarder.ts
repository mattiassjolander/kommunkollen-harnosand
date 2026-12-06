// Ett förslags åtgärder för en nämnd (#57), som översikten (`BudgetforslagView`) och Jämför två förslag
// (`TvaBudgetforslagView`, #283) visar på samma sätt: uppdelade efter beloppets tecken, med en täckningsrad och med
// samma texter när åtgärderna saknas. Inget antas: åtgärder som inte är avlästa står som det.
import type { Budgetatgard, Budgetforslag } from './api'
import { talforandring } from './format'

const ram = (f: Budgetforslag, o: string) => f.uppgifter.ramar.find((r) => r.organ === o) ?? null
const berakning = (f: Budgetforslag, o: string) => f.berakning?.ramar.find((r) => r.organ === o) ?? null

/** Åtgärderna uppdelade efter beloppets tecken. En åtgärd utan belopp står för sig. Tomma grupper tas bort. */
export function atgardsgrupper(f: Budgetforslag, o: string): { rubrik: string; atgarder: Budgetatgard[] }[] {
  const a = ram(f, o)?.atgarder ?? []
  return [
    { rubrik: 'Besparingar', atgarder: a.filter((x) => x.mnkr !== undefined && x.mnkr < 0) },
    { rubrik: 'Satsningar', atgarder: a.filter((x) => x.mnkr !== undefined && x.mnkr > 0) },
    { rubrik: 'Utan belopp', atgarder: a.filter((x) => !x.mnkr) },
  ].filter((g) => g.atgarder.length)
}

/** Varför en nämnd saknar åtgärder i förslaget. En ändrad ram utan åtgärder står i täckningen. */
export function atgardsstatus(f: Budgetforslag, o: string): string | null {
  const r = ram(f, o)
  if (!r) return 'Tar inte upp nämnden'
  if (r.atgarder?.length || berakning(f, o)?.atgarder.saknas) return null
  return r.atgarder ? 'Inga besparingar eller satsningar anges' : 'Åtgärderna är inte avlästa'
}

/** "åtgärder för −3,0 av −3,0 mnkr", eller att förslaget ändrar ramen utan att ange några. */
export function tackningstext(f: Budgetforslag, o: string): string | null {
  const b = berakning(f, o)
  if (!b) return null
  const t = b.atgarder
  if (t.saknas) return 'Inga åtgärder anges'
  if (!t.antal) return null
  if (t.mnkr === null) return t.antal === 1 ? '1 åtgärd utan belopp' : `${t.antal} åtgärder utan belopp`
  return b.forandring !== null
    ? `åtgärder för ${talforandring(t.mnkr, 'mnkr').replace(/ mnkr$/, '')} av ${talforandring(b.forandring, 'mnkr')}`
    : `åtgärder för ${talforandring(t.mnkr, 'mnkr')}`
}

/** Täckningsraden står som saknad uppgift när förslaget ändrar ramen utan att ange åtgärder. */
export const tackningSaknas = (f: Budgetforslag, o: string) => !!berakning(f, o)?.atgarder.saknas
