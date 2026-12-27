// Kommunkollen som app i mobilen (#375): om sajten körs som installerad app, webbläsarens installationsfråga,
// informationsrutan på Översikten (Apprutan.vue) och service workern (public/sw.js).
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Router } from 'vue-router'

/** Chromes fråga om installation. Typen finns inte i TypeScript, eftersom den inte är en standard. */
interface Installationsfraga extends Event {
  prompt(): Promise<void>
  userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }>
}

/** Sant när sajten körs som installerad app. iPhone har också det äldre navigator.standalone. */
export function arInstallerad(): boolean {
  return (
    window.matchMedia('(display-mode: standalone)').matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  )
}

const fraga = ref<Installationsfraga | null>(null)
const nyssInstallerad = ref(false)
export const kanInstallera = computed(() => fraga.value !== null)

/** Öppnar webbläsarens installationsfråga. Den går bara att öppna en gång. */
export async function installera() {
  const f = fraga.value
  if (!f) return
  fraga.value = null
  await f.prompt()
}

// Informationsrutan: stängd på den här enheten. Integritetspolicyn räknar upp nyckeln.
const NYCKEL = 'kommunkollen-appruta'

function lasStangd(): boolean {
  try {
    return localStorage.getItem(NYCKEL) === 'stangd'
  } catch {
    return false
  }
}
const stangd = ref(lasStangd())

export function stangApprutan() {
  stangd.value = true
  try {
    localStorage.setItem(NYCKEL, 'stangd')
  } catch {
    // Rutan är då stängd bara tills sidan laddas om.
  }
}

/** Rutan visas på en pekskärm i mobilstorlek, om den inte är stängd och sajten inte körs som app. */
export function useAppruta() {
  const skarm = window.matchMedia('(max-width: 900px) and (pointer: coarse)')
  const mobil = ref(skarm.matches)
  const andrad = () => (mobil.value = skarm.matches)
  onMounted(() => skarm.addEventListener('change', andrad))
  onBeforeUnmount(() => skarm.removeEventListener('change', andrad))
  return computed(() => mobil.value && !stangd.value && !nyssInstallerad.value && !arInstallerad())
}

/** Vites utvecklingsserver får ingen service worker, utom i e2e-testerna (VITE_SERVICE_WORKER). */
export const serviceWorkerKanRegistreras = !!(import.meta.env.PROD || import.meta.env.VITE_SERVICE_WORKER)

/**
 * Registrerar service workern. Det görs bara i den installerade appen, och när läsaren själv slår på notiser
 * (enhetsnotiser.ts), så att inget sparas hos den som bara besöker webbplatsen.
 */
export async function registreraServiceWorker(): Promise<ServiceWorkerRegistration | null> {
  if (!('serviceWorker' in navigator) || !serviceWorkerKanRegistreras) return null
  try {
    return await navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' })
  } catch {
    // Appen fungerar utan, men visar då webbläsarens egen sida när internet saknas.
    return null
  }
}

/** Anropas en gång, innan appen ritas: webbläsaren kan skicka installationsfrågan tidigt. */
export function startaApp() {
  window.addEventListener('beforeinstallprompt', (e) => {
    // Webbläsarens egen ruta visas inte. Läsaren öppnar frågan med knappen på Mitt konto.
    e.preventDefault()
    fraga.value = e as Installationsfraga
  })
  window.addEventListener('appinstalled', () => {
    fraga.value = null
    nyssInstallerad.value = true
    void registreraServiceWorker()
  })
  if (arInstallerad()) void registreraServiceWorker()
}

const HOGST_ALDER_MS = 4 * 60 * 60 * 1000

/**
 * En app på mobilen kan ligga öppen i bakgrunden i dagar och har ingen knapp för att ladda om. Därför laddas sidan om
 * vid nästa byte av vy när den är äldre än fyra timmar, så att en ny version når fram. Saknas internet laddas den också
 * om, och då visar service workern sidan om det. I webbläsaren ändras inget.
 */
export function laddaOmGammalApp(router: Router) {
  const laddad = Date.now()
  router.beforeEach((to, from) => {
    if (!from.matched.length || to.path === from.path || !arInstallerad()) return true
    const utanInternet = !navigator.onLine && !!navigator.serviceWorker?.controller
    if (!utanInternet && (!navigator.onLine || Date.now() - laddad < HOGST_ALDER_MS)) return true
    window.location.assign(to.fullPath)
    return false
  })
}
