// Notiser till enheten (#376): läsaren slår på och stänger av påminnelsen dagen före sammanträden på den här enheten.
//
// Inget sparas förrän läsaren själv slår på notiserna. Då registreras service workern (public/sw.js), som visar dem,
// och webbläsaren skapar en adress hos sin notistjänst. Adressen och krypteringsnycklarna sparas på servern med kontots
// pseudonyma kod (backend/app/enhetsnotiser.py). Ändras det som sparas ska IntegritetView.vue ändras samtidigt.
import { hamtaEnheter, laggTillEnhet, taBortEnheter, type Enheter } from './api'
import { arInstallerad, registreraServiceWorker, serviceWorkerKanRegistreras } from './app-i-mobilen'

/** iPhone och iPad. En iPad uppger att den är en Mac men har pekskärm. */
function arIphone(): boolean {
  return /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1)
}

export type Stod = 'ja' | 'installera-forst' | 'nej'

/** På iPhone fungerar notiser bara när appen är öppnad från hemskärmen. */
export function stod(): Stod {
  if (arIphone() && !arInstallerad()) return 'installera-forst'
  const finns = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
  return finns && serviceWorkerKanRegistreras ? 'ja' : 'nej'
}

async function registrering(): Promise<ServiceWorkerRegistration | undefined> {
  return 'serviceWorker' in navigator ? navigator.serviceWorker.getRegistration('/') : undefined
}

async function prenumeration(): Promise<PushSubscription | null> {
  try {
    return (await (await registrering())?.pushManager?.getSubscription()) ?? null
  } catch {
    return null
  }
}

function tillBytes(nyckel: string): Uint8Array<ArrayBuffer> {
  return Uint8Array.from(atob(nyckel.replace(/-/g, '+').replace(/_/g, '/')), (t) => t.charCodeAt(0))
}

/** Sant när adressen är skapad med serverns nuvarande nyckel. Med en annan nyckel kommer inga notiser fram. */
function rattNyckel(p: PushSubscription, nyckel: string): boolean {
  const har = p.options?.applicationServerKey
  return !har || String(new Uint8Array(har)) === String(tillBytes(nyckel))
}

/** Läget för den här enheten och antalet enheter på kontot. */
export async function hamtaLage(): Promise<Enheter> {
  const p = await prenumeration()
  const svar = await hamtaEnheter(p?.endpoint ?? null)
  const pa = !!p && !!svar.publik_nyckel && rattNyckel(p, svar.publik_nyckel) && Notification.permission === 'granted'
  return { ...svar, denna: svar.denna && pa }
}

/** Tar bort adressen och, i en vanlig webbläsare, det som sparades när notiserna slogs på. */
async function rensaEnheten() {
  try {
    const r = await registrering()
    await (await prenumeration())?.unsubscribe()
    // Den installerade appen behöver service workern också utan notiser.
    if (!r || arInstallerad()) return
    await r.unregister()
    for (const namn of await caches.keys()) if (namn.startsWith('kommunkollen-')) await caches.delete(namn)
  } catch {
    // Servern har redan tagit bort adressen, så inga fler notiser skickas.
  }
}

export type Nekad = 'blockerad' | 'inget-svar'

/** Väntar tills service workern är igång. `navigator.serviceWorker.ready` väntar för alltid om den inte kan starta. */
function igang(r: ServiceWorkerRegistration): Promise<void> {
  return new Promise((klar, fel) => {
    const sw = r.active ?? r.waiting ?? r.installing
    if (r.active) return klar()
    if (!sw) return fel(new Error('Service workern saknas'))
    sw.addEventListener('statechange', () => {
      if (sw.state === 'activated') klar()
      else if (sw.state === 'redundant') fel(new Error('Service workern kunde inte starta'))
    })
  })
}

/** Slår på notiserna. Webbläsarens fråga måste ställas direkt i klicket, före alla anrop, annars visar Safari den inte. */
export async function slaPa(nyckel: string): Promise<Enheter | Nekad> {
  const svar = await Notification.requestPermission()
  if (svar !== 'granted') return svar === 'denied' ? 'blockerad' : 'inget-svar'
  try {
    const r = await registreraServiceWorker()
    if (!r) throw new Error('Service workern kunde inte registreras')
    await igang(r)
    r.active?.postMessage('spara-filerna')
    // En gammal adress kan höra till ett annat konto eller en tidigare nyckel, så enheten får alltid en ny.
    const gammal = await r.pushManager.getSubscription()
    await gammal?.unsubscribe()
    const p = await r.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: tillBytes(nyckel) })
    const { keys } = p.toJSON()
    return await laggTillEnhet({
      adress: p.endpoint,
      p256dh: keys?.p256dh ?? '',
      auth: keys?.auth ?? '',
      ersatter: gammal?.endpoint ?? null,
    })
  } catch (e) {
    await rensaEnheten()
    throw e
  }
}

export async function stangAv(): Promise<Enheter> {
  const p = await prenumeration()
  const svar = await taBortEnheter({ adress: p?.endpoint ?? null })
  await rensaEnheten()
  return svar
}

export async function stangAvAlla(): Promise<Enheter> {
  const svar = await taBortEnheter({ alla: true })
  await rensaEnheten()
  return svar
}

/** Enhetens adress till utloggningen, som raderar den på servern. */
export const notisadress = async () => (await prenumeration())?.endpoint ?? null

/** Efter utloggning och borttaget konto: enheten tar inte emot fler notiser, även om servern inte svarade. */
export async function glomEnheten() {
  if (await prenumeration()) await rensaEnheten()
}
