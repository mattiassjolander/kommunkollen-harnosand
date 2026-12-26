import { spawnSync } from 'node:child_process'
import { expect, test } from '@playwright/test'

// Integritetspolicyn (/integritet, Besökare) lovar att det man söker efter inte skrivs i serverloggen. Testet söker i
// en riktig webbläsare, så att Referer blir som hos en besökare, och läser sedan hela containerns logg: både
// åtkomstloggen och felloggen. Backend körs inte här, så varje /api-anrop ger också ett fel i nginx.

const BAS = process.env.NGINX_STANGD
const CONTAINER = process.env.NGINX_STANGD_CONTAINER
const SOKORD = 'hemligtsokord'

function logg(): string[] {
  const svar = spawnSync('docker', ['logs', CONTAINER!], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 })
  if (svar.status !== 0) throw new Error(`docker logs misslyckades: ${svar.error ?? svar.stderr}`)
  return (svar.stdout + svar.stderr).split('\n')
}

test('sökordet skrivs inte i serverloggen', async ({ page }) => {
  expect(BAS, 'NGINX_STANGD').toBeTruthy()
  expect(CONTAINER, 'NGINX_STANGD_CONTAINER').toBeTruthy()

  await page.goto(`${BAS}/sok?q=${SOKORD}`)
  await page.reload()
  // Anrop från söksidan: webbläsaren skickar söksidans adress som Referer.
  const statusar = await page.evaluate(async (ord) => {
    const adresser = [
      '/robots.txt',
      '/api/status',
      `/api/sok?q=${ord}`,
      `/api/ledamoter?q=${ord}`,
      `/api/behandlingar?q=${ord}`,
      '/api/sist',
    ]
    const svar: number[] = []
    for (const a of adresser) svar.push((await fetch(a)).status)
    return svar
  }, SOKORD)
  expect(statusar).toEqual([200, 502, 502, 502, 502, 502])
  // Loggen är komplett när det sista anropet syns.
  await expect.poll(() => logg().some((r) => r.includes('/api/sist'))).toBe(true)

  const rader = logg()
  expect(rader.filter((r) => r.includes(SOKORD))).toEqual([])

  // Det policyn säger att loggen innehåller finns kvar: tid, IP-adress, adress, svarskod, sidan man kom från och
  // webbläsaren. Söksidan loggas en gång för direktladdningen och en gång för omladdningen.
  const atkomst = (adress: string) =>
    rader.filter((r) => /^[\d.:a-f]+ - \S+ \[[^\]]+\] "/.test(r) && r.includes(`"GET ${adress} HTTP/1.1"`))
  expect(atkomst('/sok').length).toBeGreaterThanOrEqual(2)
  const [status] = atkomst('/api/status').filter((r) => r.includes(`"${BAS}/sok"`))
  expect(status).toContain('" 502 ')
  expect(status).toContain('Mozilla/5.0')
})
