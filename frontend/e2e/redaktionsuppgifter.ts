import { expect, type Locator } from '@playwright/test'
import { arPlatshallare } from '../src/redaktionsuppgifter'

// Uppgifterna i src/redaktionsuppgifter.ts fylls i av redaktionen. Testerna läser samma fil, så de klarar både
// platshållare och ifyllda värden utan att behöva ändras.

/** Uppgiften syns i `omrade`: som tydligt märkt platshållare tills den är ifylld, annars med sitt värde. */
export async function visarUppgift(omrade: Locator, varde: string) {
  if (arPlatshallare(varde)) {
    await expect(omrade.getByTestId('platshallare').filter({ hasText: varde }).first()).toBeVisible()
  } else {
    await expect(omrade).toContainText(varde)
  }
}

/** Redaktionens e-post: en platshållare, eller en mejllänk när den är ifylld. */
export async function visarEpost(omrade: Locator, epost: string) {
  if (arPlatshallare(epost)) await visarUppgift(omrade, epost)
  else await expect(omrade.getByRole('link', { name: epost })).toHaveAttribute('href', `mailto:${epost}`)
}

/** Platshållarnas utseende kan bara kontrolleras medan det finns någon kvar på sidan. */
export async function forstaPlatshallare(sida: Locator): Promise<Locator | null> {
  const platshallare = sida.getByTestId('platshallare')
  return (await platshallare.count()) ? platshallare.first() : null
}
