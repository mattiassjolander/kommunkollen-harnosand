// Besöksstatistik med Cloudflare Web Analytics (#242). nginx lägger in <meta name="webbanalys"> och beacon-skriptet
// i index.html när WEBBANALYS_TOKEN är satt (se nginx.conf). Sidor under /redaktion får bara meta-markeringen.
import type { Router } from 'vue-router'

/** Sant när statistiken är påslagen på servern, även på sidor under /redaktion där skriptet inte finns. */
export function webbanalysPa(): boolean {
  return document.querySelector('meta[name="webbanalys"]') !== null
}

export function arRedaktion(sokvag: string): boolean {
  return sokvag === '/redaktion' || sokvag.startsWith('/redaktion/')
}

/**
 * Inloggade sidor räknas inte. Beacon-skriptet räknar också byten av vy inne i appen, så ett byte till eller från
 * /redaktion laddar om sidan: då får sidan under /redaktion inget skript, och de publika sidorna får det igen.
 */
export function laddaOmVidRedaktionsgrans(router: Router) {
  let forsta = true
  router.beforeEach((to, from) => {
    if (forsta) {
      forsta = false
      return true
    }
    if (!webbanalysPa() || arRedaktion(to.path) === arRedaktion(from.path)) return true
    window.location.assign(to.fullPath)
    return false
  })
}
