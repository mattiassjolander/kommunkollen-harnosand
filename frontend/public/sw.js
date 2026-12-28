// Service workern för Kommunkollen. Den gör två saker: visar sidan utan-internet.html när en sida inte går att hämta för
// att internet saknas (#375), och visar notiserna till enheten (#376).
//
// Den sparar bara filerna i FILER. API-svar, sidor med innehåll och dokument får aldrig sparas i enheten, så att inget
// blir inaktuellt eller ligger kvar efter utloggningen (kravspecen avsnitt 18, integritetspolicyn). Därför finns ingen
// cache.put här, och svaren från nätet lämnas orörda. e2e/app.spec.ts kontrollerar det.
//
// Den registreras bara i den installerade appen (src/app-i-mobilen.ts) och när läsaren själv slår på notiser
// (src/enhetsnotiser.ts).

// Räknas ur innehållet i FILER, så att en ändrad fil når enheterna. e2e/app.spec.ts säger vad den ska vara.
const VERSION = '222662fdde48'
const CACHE = `kommunkollen-utan-internet-${VERSION}`
const SIDA = '/utan-internet.html'
const FILER = [SIDA, '/tema.js', '/fristaende.css']

/** Hämtas förbi webbläsarens cache, så att en ny version aldrig sparar en gammal fil. */
const sparaFilerna = () =>
  caches.open(CACHE).then((c) => c.addAll(FILER.map((f) => new Request(f, { cache: 'reload' }))))

self.addEventListener('install', (e) => {
  e.waitUntil(sparaFilerna().then(() => self.skipWaiting()))
})

// Slår läsaren av och på notiserna utan att ladda om sidan återanvänder webbläsaren service workern utan en ny
// installation, och då är filerna borttagna (src/enhetsnotiser.ts).
self.addEventListener('message', (e) => {
  if (e.data === 'spara-filerna') e.waitUntil(sparaFilerna())
})

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches
      .keys()
      .then((namn) => Promise.all(namn.filter((n) => n !== CACHE).map((n) => caches.delete(n))))
      .then(() => self.clients.claim()),
  )
})

/** Hämtar från nätet. Bara när det inte går används den sparade filen. */
async function franNatet(begaran, reserv) {
  try {
    return await fetch(begaran)
  } catch {
    return (await caches.match(reserv, { cacheName: CACHE })) ?? Response.error()
  }
}

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || url.origin !== self.location.origin) return
  // API:t rörs aldrig, inte heller inloggningen med Google, som är en sidladdning under /api/auth.
  if (url.pathname.startsWith('/api/')) return
  if (e.request.mode === 'navigate') e.respondWith(franNatet(e.request, SIDA))
  // Sidan utan internet hämtar sin stil och tema.js, så att läsarens val av ljust eller mörkt läge gäller också där.
  else if (FILER.includes(url.pathname)) e.respondWith(franNatet(e.request, url.pathname))
})

// Notiser till enheten (#376). Innehållet kommer krypterat från servern (backend/app/enhetsnotiser.py) och sparas inte.
self.addEventListener('push', (e) => {
  let n = {}
  try {
    n = e.data.json()
  } catch {
    // En notis måste ändå visas, annars kan webbläsaren stänga av notiserna.
  }
  e.waitUntil(
    self.registration.showNotification(n.titel || 'Kommunkollen', {
      body: n.text || 'Det finns något nytt att läsa.',
      icon: '/ikoner/ikon-192.png',
      lang: 'sv',
      // Två notiser om samma dag blir en på enheten.
      tag: n.tagg,
      data: { till: n.till },
    }),
  )
})

self.addEventListener('notificationclick', (e) => {
  e.notification.close()
  // Bara sidor på den egna webbplatsen öppnas. Den som inte är inloggad får logga in och kommer sedan till sidan (#367).
  const url = new URL(e.notification.data?.till || '/', self.location.origin)
  e.waitUntil(self.clients.openWindow(url.origin === self.location.origin ? url.href : '/'))
})
