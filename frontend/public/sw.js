// Service workern för Kommunkollen som app (#375). Den gör en enda sak: visar sidan utan-internet.html när en sida
// inte går att hämta för att internet saknas.
//
// Den sparar bara filerna i FILER. API-svar, sidor med innehåll och dokument får aldrig sparas i enheten, så att inget
// blir inaktuellt eller ligger kvar efter utloggningen (kravspecen avsnitt 18, integritetspolicyn). Därför finns ingen
// cache.put här, och svaren från nätet lämnas orörda. e2e/app.spec.ts kontrollerar det.
//
// Den registreras bara i den installerade appen (src/app-i-mobilen.ts).

// Räknas ur innehållet i FILER, så att en ändrad fil når enheterna. e2e/app.spec.ts säger vad den ska vara.
const VERSION = 'ccd2366aa24c'
const CACHE = `kommunkollen-utan-internet-${VERSION}`
const SIDA = '/utan-internet.html'
const FILER = [SIDA, '/tema.js']

self.addEventListener('install', (e) => {
  // Hämtas förbi webbläsarens cache, så att en ny version aldrig sparar en gammal fil.
  e.waitUntil(
    caches
      .open(CACHE)
      .then((c) => c.addAll(FILER.map((f) => new Request(f, { cache: 'reload' }))))
      .then(() => self.skipWaiting()),
  )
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
  // Sidan utan internet hämtar tema.js, så att läsarens val av ljust eller mörkt läge gäller också där.
  else if (url.pathname === '/tema.js') e.respondWith(franNatet(e.request, '/tema.js'))
})
