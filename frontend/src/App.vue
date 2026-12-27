<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  hamtaInloggningsmetod,
  hamtaJag,
  hamtaKopplingar,
  hamtaNamnforslag,
  hamtaRattelser,
  loggaUt,
  type Inloggningsmetod,
  type Jag,
} from './api'
import Brodsmula from './components/Brodsmula.vue'
import Huvudnavigering from './components/Huvudnavigering.vue'
import Sokruta from './components/Sokruta.vue'
import Statusindikator from './components/Statusindikator.vue'
import Hogtidsrad from './components/Hogtidsrad.vue'
import Notisikon from './components/Notisikon.vue'
import OppenRam from './components/OppenRam.vue'
import { aterstallUrval } from './lasarval'
import Hogtidssymbol from './components/Hogtidssymbol.vue'
import Temavaljare from './components/Temavaljare.vue'
import Tomteluva from './components/Tomteluva.vue'
import { useHogtidstema } from './hogtidstema'
import { malEfterInloggning } from './inloggning'
import { glomEnheten, notisadress } from './enhetsnotiser'
import { dokumenttitel, LANKRAD } from './navigering'
import LoggaIn from './views/LoggaIn.vue'
import OppenStartsida from './views/OppenStartsida.vue'

const jag = ref<Jag | null>(null)
const metod = ref<Inloggningsmetod | null>(null)
const route = useRoute()
const router = useRouter()
// Med öppen läsning visas inloggningssidan när man klickat "Logga in", eller när Google-inloggningen kom tillbaka med
// ett fel.
const visaInloggning = ref(new URLSearchParams(window.location.search).has('fel'))

async function kontrollera() {
  ;[jag.value, metod.value] = await Promise.all([hamtaJag(), hamtaInloggningsmetod()])
  if (jag.value) visaInloggning.value = false
}

const oppenLasning = computed(() => metod.value?.anonym_lasning ?? false)
// Kräver läsningen inloggning ser den som inte är inloggad bara de öppna sidorna (`oppen` i main.ts). På alla andra
// adresser visas den öppna startsidan, och adressen är kvar så att läsaren kommer dit efter inloggningen (#367).
const stangd = computed(() => !!metod.value && !jag.value && !oppenLasning.value)
const visaStartsida = computed(() => stangd.value && !route.meta.oppen)
watch([visaStartsida, () => route.path], ([visas], [visades]) => {
  if (visas) document.title = 'Kommunkollen Härnösand'
  else if (visades) document.title = dokumenttitel(route.path, route.meta.titel as string | undefined)
  if (stangd.value && !route.hash) window.scrollTo(0, 0)
}, { flush: 'post' })

/** Anropas av vyer som får 401 (t.ex. när sessionen gått ut). */
function utloggad() {
  jag.value = null
  visaInloggning.value = true
}
provide('utloggad', utloggad)
provide('jag', jag)
// Följda organ och Visa allt (#307) hör till den som är inloggad.
watch(() => jag.value?.epost, aterstallUrval)
// Kalendern döljer prenumerationen medan läsningen är stängd, eftersom kalenderappar inte kan logga in (#220).
provide('oppenLasning', oppenLasning)

// Högtidstemat ändrar bara ramen: en symbol vid ordmärket, en rad i sidhuvudet och i december en luva på logotypen
// (design.md, Högtidsteman).
const { tema: hogtid, visaTeman, sattVisaTeman } = useHogtidstema()

async function loggaUtOchStanna() {
  // Notiserna (#376) stängs av på den här enheten, både på servern och i webbläsaren.
  await loggaUt(await notisadress())
  await glomEnheten()
  jag.value = null
  if (stangd.value) await router.push('/')
}

function avbrytInloggning() {
  visaInloggning.value = false
  void router.replace(malEfterInloggning(route.fullPath))
}

// Antal som väntar i Redaktion: rättelser som inte är publicerade, kopplingsförslag och namnförslag.
const roller = computed(() => jag.value?.roller ?? [])
const vantar = ref<Partial<Record<'rattelser' | 'kopplingar' | 'namnvarianter', number>>>({})
async function raknaVantande() {
  const r = roller.value
  const ut: typeof vantar.value = {}
  const jobb: Promise<void>[] = []
  if (r.includes('redaktor') || r.includes('utgivare'))
    jobb.push(
      Promise.all([hamtaRattelser('utkast'), hamtaRattelser('granskad')]).then(([a, b]) => {
        ut.rattelser = a.length + b.length
      }),
    )
  if (r.includes('redaktor'))
    jobb.push(
      hamtaKopplingar('forslag').then((k) => {
        ut.kopplingar = k.length
      }),
      hamtaNamnforslag('forslag').then((f) => {
        ut.namnvarianter = f.length
      }),
    )
  await Promise.allSettled(jobb)
  vantar.value = ut
}

// Smal skärm (design.md *Navigering*): navigeringen fälls ihop till en menyknapp i sidhuvudet.
const menyOppen = ref(false)
const menyknapp = ref<HTMLButtonElement | null>(null)
const meny = ref<HTMLElement | null>(null)
async function oppnaMeny() {
  menyOppen.value = true
  await nextTick()
  meny.value?.querySelector<HTMLElement>('a, button')?.focus()
}
function stangMeny(aterstall = true) {
  if (!menyOppen.value) return
  menyOppen.value = false
  if (aterstall) menyknapp.value?.focus()
}
function tangent(e: KeyboardEvent) {
  if (e.key === 'Escape') stangMeny()
}

watch(
  () => route.path,
  () => {
    stangMeny(false)
    // Räknas om när man går till redaktionens vyer, där siffrorna ändras.
    if (roller.value.length && route.path.startsWith('/redaktion')) void raknaVantande()
  },
)
watch(roller, () => void raknaVantande())

onMounted(() => {
  void kontrollera()
  window.addEventListener('keydown', tangent)
})
onBeforeUnmount(() => window.removeEventListener('keydown', tangent))
</script>

<template>
  <template v-if="metod">
    <OppenRam v-if="stangd" :startsida="visaStartsida">
      <OppenStartsida v-if="visaStartsida" :metod="metod" @inloggad="kontrollera" />
      <RouterView v-else />
    </OppenRam>
    <LoggaIn v-else-if="!jag && visaInloggning" :metod="metod" @inloggad="kontrollera" @avbryt="avbrytInloggning" />
    <div v-else class="ram" :class="{ 'meny-oppen': menyOppen }">
      <a class="hoppa" href="#innehall" data-testid="hoppa-till-innehall">Hoppa till innehållet</a>
      <aside id="navigering" ref="meny" class="nav" aria-label="Navigering">
        <div class="ordmarke">
          <span class="platslogotyp" data-testid="platslogotyp">
            <img class="ljus" src="/platsvarumarke/logotyp-bla.png" alt="Härnösand Höga Kusten" />
            <img class="morkt" src="/platsvarumarke/logotyp-vit.png" alt="Härnösand Höga Kusten" />
            <Tomteluva v-if="hogtid?.luva" class="luva" />
          </span>
          <span class="namnrad">
            <span class="namn">Kommunkollen</span>
            <Hogtidssymbol v-if="hogtid?.symbol" :symbol="hogtid.symbol" :ljus="hogtid.ljus" />
          </span>
          <button type="button" class="stang" aria-label="Stäng menyn" @click="stangMeny()">✕</button>
        </div>
        <div class="lista">
          <Huvudnavigering :roller="roller" :vantar="vantar" @valt="stangMeny(false)" />
        </div>
        <div class="fot">
          <div class="avsandare">
            <img class="rundlogotyp" src="/platsvarumarke/logotyp-rund-bla.png" alt="" />
            <p>Oberoende granskning. Inte en kanal för Härnösands kommun.</p>
          </div>
          <!-- Länkraden Om · Integritet · Tillgänglighet (#197). Sidorna anges med lankrad i navigering.ts. -->
          <nav class="lankrad" aria-label="Om webbplatsen" data-testid="lankrad">
            <template v-for="(l, i) in LANKRAD" :key="l.till">
              <span v-if="i" aria-hidden="true"> · </span>
              <RouterLink :to="l.till">{{ l.namn }}</RouterLink>
            </template>
          </nav>
          <div class="anvandare" data-testid="anvandare">
            <template v-if="jag">
              <span class="anvnamn">{{ jag.namn }}</span>
              <span class="roller">{{ jag.roller.join(', ') }}</span>
              <RouterLink to="/konto" class="lank" data-testid="mitt-konto-lank">Mitt konto</RouterLink>
              <button type="button" class="lank" @click="loggaUtOchStanna">Logga ut</button>
            </template>
            <button v-else type="button" class="lank" @click="visaInloggning = true">Logga in</button>
          </div>
        </div>
      </aside>
      <div v-if="menyOppen" class="skugga" aria-hidden="true" @click="stangMeny()"></div>
      <div class="kolumn">
        <!-- Sidhuvudet, innehållet och sidfoten delar behållaren .behallare, så att kanterna linjerar (#251). -->
        <header class="sidhuvud" data-testid="sidhuvud">
          <div class="behallare huvudrad">
            <button
              ref="menyknapp"
              type="button"
              class="menyknapp"
              aria-controls="navigering"
              :aria-expanded="menyOppen"
              data-testid="menyknapp"
              @click="menyOppen ? stangMeny() : oppnaMeny()"
            >
              <span aria-hidden="true">☰</span> Meny
            </button>
            <!-- På sidan Sök har sidans egen ruta fokus. -->
            <Sokruta v-if="route.path !== '/sok'" />
            <Statusindikator />
            <!-- Nytt sedan senast (#258): notisikonen för den som är inloggad. -->
            <Notisikon v-if="jag" :key="jag.epost" />
            <Temavaljare />
          </div>
          <div v-if="hogtid?.text" class="hogtidsyta">
            <div class="behallare">
              <Hogtidsrad :tema="hogtid" />
            </div>
          </div>
        </header>
        <main id="innehall" class="innehall behallare" tabindex="-1">
          <Brodsmula />
          <RouterView />
        </main>
        <footer class="sidfot">
          <div class="behallare" data-testid="sidfot">
            <!-- Begreppsförklaringar (#236). -->
            <RouterLink to="/begrepp" class="sidfotslank">Begrepp</RouterLink>
            <span aria-hidden="true"> · </span>
            <button type="button" class="lank" data-testid="visa-teman" @click="sattVisaTeman(!visaTeman)">
              {{ visaTeman ? 'Visa inte teman' : 'Visa teman' }}
            </button>
          </div>
        </footer>
      </div>
    </div>
  </template>
</template>

<style scoped>
.ram {
  display: grid;
  grid-template-columns: var(--navbredd) 1fr;
  min-height: 100vh;
}
/* Sidomenyn är 220 px och 248 px från 1280 px skärmbredd, så att ingen menypost bryts över två rader (#175). */
.ram {
  --navbredd: 220px;
}
@media (min-width: 1280px) {
  .ram {
    --navbredd: 248px;
  }
}
/* Navigeringen står still när sidan skrollar. Logotypen och användarrutan syns alltid längst ner,
   och bara länklistan skrollar om den inte får plats (design.md *Navigering*). */
.nav {
  position: sticky;
  top: 0;
  height: 100vh;
  height: 100dvh;
  border-right: 1px solid var(--line);
  padding: 24px 16px 16px;
  background: var(--nav);
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.ordmarke {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-bottom: 20px;
  padding: 0 4px;
}
.platslogotyp {
  position: relative;
  display: block;
  width: 160px;
}
.platslogotyp img {
  width: 100%;
  height: auto;
}
/* Tomteluvan på H i logotypen 1–24 december (design.md, Platsvarumärket). Måtten är andelar av logotypen:
   24 px bred, 6 px utanför vänsterkanten och 13 px ovanför överkanten vid 160 px. */
.luva {
  position: absolute;
  left: -3.75%;
  top: -34.5%;
  width: 15%;
  height: auto;
  transform: rotate(-12deg);
  pointer-events: none;
}
.platslogotyp .ljus {
  display: var(--logotyp-ljus);
}
.platslogotyp .morkt {
  display: var(--logotyp-morkt);
}
.namnrad {
  display: flex;
  align-items: center;
  gap: 8px;
}
.namn {
  font-weight: 600;
  font-size: 16px;
}
.lista {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  margin: 0 -4px;
  padding: 0 4px;
}
.fot {
  flex-shrink: 0;
  padding-top: 12px;
}
.avsandare {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 4px 12px;
  font-size: 12px;
  color: var(--ink-secondary);
}
.avsandare p {
  margin: 0;
}
.lankrad {
  padding: 0 4px 12px;
  font-size: 12px;
  color: var(--ink-muted);
}
.lankrad a {
  color: var(--ink-secondary);
}
.lankrad a:hover,
.lankrad a.router-link-active {
  color: var(--accent);
}
.rundlogotyp {
  width: 44px;
  height: auto;
  flex-shrink: 0;
}
.anvandare {
  border-top: 1px solid var(--line);
  padding-top: 12px;
  display: flex;
  flex-direction: column;
  font-size: 13px;
}
.anvnamn {
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
}
.roller {
  color: var(--ink-muted);
  font-size: 12px;
}
.lank {
  align-self: flex-start;
  margin-top: 8px;
  /* Klickytan är minst 24 px hög (WCAG 2.5.8). */
  min-height: 24px;
  display: inline-flex;
  align-items: center;
  padding: 0;
  border: 0;
  background: none;
  color: var(--accent);
  font: inherit;
  cursor: pointer;
  text-decoration: underline;
}
.stang,
.menyknapp,
.skugga {
  display: none;
}
.kolumn {
  min-width: 0;
}
.sidhuvud {
  /* Blått sidhuvud ur platsvarumärket. Texten i statusindikatorn blir vit. */
  --ink: var(--sidhuvud-ink);
  --ink-secondary: var(--sidhuvud-ink);
  --ink-muted: var(--sidhuvud-ink);
  --accent: var(--sidhuvud-ink);
  background: var(--sidhuvud);
  color: var(--sidhuvud-ink);
}
/* Den gemensamma behållaren för sidhuvudets innehåll, main och sidfoten: samma maxbredd och sidmarginal,
   vänsterställd mot sidomenyn. Bakgrunderna går över hela bredden (#251). */
.behallare {
  max-width: 1440px;
  padding-left: 48px;
  padding-right: 48px;
}
/* Bred skärm: sökrutan till vänster, fritt utrymme, statusraden och temaknappen till höger. */
.huvudrad {
  display: flex;
  align-items: center;
  gap: 8px 16px;
  padding-top: 12px;
  padding-bottom: 12px;
}
.huvudrad > :deep(.indikator) {
  margin-left: auto;
}
/* Högtidsraden och nedräkningen till Härnösands dag står på en egen tunn rad under sidhuvudets rad. */
.hogtidsyta {
  border-top: 1px solid rgba(255, 255, 255, 0.25);
}
.hogtidsyta .behallare {
  padding-top: 4px;
  padding-bottom: 6px;
}
/* Länken för att hoppa förbi navigeringen syns när den har fokus (#199, WCAG 2.4.1). */
.hoppa {
  position: absolute;
  left: 8px;
  top: -48px;
  z-index: 100;
  padding: 8px 12px;
  background: var(--surface-raised);
  color: var(--accent);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
}
.hoppa:focus {
  top: 8px;
}
.innehall:focus {
  outline: none;
}
.innehall {
  padding-top: 32px;
  padding-bottom: 32px;
}
.sidfot {
  padding: 16px 0 24px;
  border-top: 1px solid var(--line);
  font-size: 12px;
  color: var(--ink-secondary);
}
.sidfot .lank {
  margin-top: 0;
}
.sidfot .sidfotslank {
  color: var(--accent);
}
/* Smal skärm: navigeringen blir en meny som öppnas med en knapp i sidhuvudet. */
@media (max-width: 900px) {
  .ram {
    grid-template-columns: 1fr;
  }
  .nav {
    position: fixed;
    z-index: 20;
    inset: 0 auto 0 0;
    width: min(300px, 85vw);
    border-right: 1px solid var(--line);
    visibility: hidden;
    transform: translateX(-100%);
  }
  .meny-oppen .nav {
    visibility: visible;
    transform: none;
    box-shadow: 0 0 24px rgba(0, 0, 0, 0.2);
  }
  .ordmarke {
    flex-direction: row;
    flex-wrap: wrap;
    align-items: center;
    position: relative;
    padding-right: 52px;
  }
  .platslogotyp {
    width: 120px;
  }
  .stang {
    display: block;
    position: absolute;
    top: 0;
    right: 0;
    /* Målstorlek 44 × 44 px på pekskärm (#261). */
    width: 44px;
    height: 44px;
    border: 1px solid var(--line);
    border-radius: var(--radius);
    background: var(--surface-raised);
    color: var(--ink);
    cursor: pointer;
  }
  .skugga {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 10;
    background: rgba(0, 0, 0, 0.35);
  }
  .menyknapp {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 10px;
    border: 1px solid var(--sidhuvud-ink);
    border-radius: var(--radius);
    background: transparent;
    color: var(--sidhuvud-ink);
    font: inherit;
    font-size: 14px;
    cursor: pointer;
    height: 44px;
    min-width: 44px;
  }
  .behallare {
    padding-left: 16px;
    padding-right: 16px;
  }
  /* Rad 1: Meny, statusikonen och temaknappen. Rad 2: sökrutan i full bredd. */
  .huvudrad {
    flex-wrap: wrap;
    padding-top: 8px;
  }
  .huvudrad > :deep(.sokruta) {
    order: 1;
    flex-basis: 100%;
    max-width: none;
  }
  .innehall {
    padding-top: 16px;
    padding-bottom: 16px;
  }
  .sidfot {
    padding: 12px 0 16px;
  }
}
</style>
