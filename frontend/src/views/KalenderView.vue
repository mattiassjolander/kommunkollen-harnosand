<script setup lang="ts">
// Kalendern över sammanträden (#68, #269) för organen, i fyra vyer: Månad, Vecka, Dag och Lista. Månad är
// standard på dator och Lista på mobil. Toppraden har pilarna och Idag, periodens rubrik och knappar som hoppar till
// föregående och nästa sammanträde med hänsyn till organfiltret. Ett klick på ett sammanträde öppnar en
// detaljpanel. Inställda sammanträden är överstrukna. Flödena går att prenumerera på i telefonen, i Google Kalender
// eller med en kopierad länk, och varje sammanträde går att ladda ner som en .ics-fil. Flödena är öppna även när
// läsningen kräver inloggning, eftersom kalenderappar inte kan logga in, så prenumerationen visas alltid (#291).
// Tillståndet står i URL:en (design.md, Kalendern): ?vy=manad|vecka|dag|lista&datum=ÅÅÅÅ-MM-DD&organ=…
// &flik=kommande|tidigare&sammantrade=id. Gamla adresser med vy=manad&manad=ÅÅÅÅ-MM fungerar fortfarande.
import { computed, inject, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter, type LocationQueryRaw } from 'vue-router'
import { EjInloggad, hamtaKalender, type Kalender, type Kalenderhandelse } from '../api'
import Kalenderlista from '../components/Kalenderlista.vue'
import Kalendermanad from '../components/Kalendermanad.vue'
import Kalendertider from '../components/Kalendertider.vue'
import Sammantradesdetaljer from '../components/Sammantradesdetaljer.vue'
import Sammantradespanel from '../components/Sammantradespanel.vue'
import Urvalsrad from '../components/Urvalsrad.vue'
import { noteraUrval, visaAllt } from '../lasarval'
import {
  VYER,
  dagOchManad,
  giltigtDatum,
  period,
  periodtitel,
  steg,
  veckodagar,
  type Kalendervy,
} from '../kalender'
import { organfarg, organforkortning } from '../organ'

const route = useRoute()
const router = useRouter()
const utloggad = inject<() => void>('utloggad', () => {})

const k = ref<Kalender | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)
const kopierad = ref(false)
const visaPrenumeration = ref(false)

// Mobil: Lista är standard, månaden har prickar och panelen är ett blad nerifrån.
const mobilfraga = window.matchMedia('(max-width: 640px)')
const mobil = ref(mobilfraga.matches)
const matMobil = () => (mobil.value = mobilfraga.matches)
onMounted(() => mobilfraga.addEventListener('change', matMobil))
onUnmounted(() => mobilfraga.removeEventListener('change', matMobil))

// URL:en
const q = (namn: string) => (typeof route.query[namn] === 'string' ? (route.query[namn] as string) : '')
function satt(andring: LocationQueryRaw) {
  const query: LocationQueryRaw = { ...route.query, ...andring }
  for (const [nyckel, v] of Object.entries(query)) if (v === undefined || v === '' || v === null) delete query[nyckel]
  return router.replace({ query })
}
// Gamla adresser: vy=manad&manad=ÅÅÅÅ-MM blir datum=ÅÅÅÅ-MM-01.
if (/^\d{4}-\d{2}$/.test(q('manad'))) satt({ manad: undefined, datum: q('datum') || `${q('manad')}-01` })

const valtOrgan = computed({ get: () => q('organ'), set: (v: string) => void satt({ organ: v || undefined }) })
const vy = computed<Kalendervy>(() => {
  const v = q('vy') as Kalendervy
  return VYER.some((x) => x.id === v) ? v : mobil.value ? 'lista' : 'manad'
})
const valt = computed(() => (/^\d+$/.test(q('sammantrade')) ? Number(q('sammantrade')) : null))
const valtHandelse = computed(() => k.value?.handelser.find((h) => h.id === valt.value) ?? null)
const idag = computed(() => k.value?.idag ?? new Date().toISOString().slice(0, 10))
const datum = computed(() => {
  if (giltigtDatum(q('datum'))) return q('datum')
  if (/^\d{4}-\d{2}$/.test(q('manad'))) return `${q('manad')}-01`
  return valtHandelse.value?.datum ?? idag.value
})

// Följda organ (#307): API:t ger bara deras sammanträden, utom med Visa allt.
async function hamta() {
  try {
    k.value = await hamtaKalender(visaAllt.value)
    noteraUrval(k.value.urval)
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
onMounted(hamta)

const handelser = computed(() =>
  (k.value?.handelser ?? []).filter((h) => !valtOrgan.value || h.organ.id === valtOrgan.value),
)
const kommande = computed(() => handelser.value.filter((h) => h.datum >= idag.value))
const tidigare = computed(() => handelser.value.filter((h) => h.datum < idag.value).reverse())
const flik = computed<'kommande' | 'tidigare'>(() => {
  if (q('flik') === 'kommande' || q('flik') === 'tidigare') return q('flik') as 'kommande' | 'tidigare'
  return valtHandelse.value && valtHandelse.value.datum < idag.value ? 'tidigare' : 'kommande'
})
const perDag = computed(() => {
  const m = new Map<string, Kalenderhandelse[]>()
  for (const h of handelser.value) m.set(h.datum, [...(m.get(h.datum) ?? []), h])
  return m
})

// Navigeringen: pilarna stannar vid det första och det sista sammanträdet, och hoppknapparna går till närmaste
// sammanträde före och efter perioden som visas.
const perioden = computed(() => period(vy.value, datum.value))
const titel = computed(() => periodtitel(vy.value, datum.value))
const ENHET: Record<Kalendervy, string> = { manad: 'månad', vecka: 'vecka', dag: 'dag', lista: '' }
const foreFinns = computed(() => !!handelser.value.length && perioden.value[0] > handelser.value[0].datum)
const efterFinns = computed(() => !!handelser.value.length && perioden.value[1] < handelser.value.at(-1)!.datum)
const foregaende = computed(() => [...handelser.value].reverse().find((h) => h.datum < perioden.value[0]) ?? null)
const nasta = computed(() => handelser.value.find((h) => h.datum > perioden.value[1]) ?? null)
const hopptext = (h: Kalenderhandelse) => `${h.organ.namn} ${dagOchManad(h.datum)} ${h.datum.slice(0, 4)}`

function flytta(riktning: 1 | -1) {
  satt({ datum: steg(vy.value, datum.value, riktning) })
}
function hoppa(h: Kalenderhandelse | null) {
  if (h) satt({ datum: h.datum })
}
function valjVy(v: Kalendervy) {
  satt({ vy: v })
}
function visaDag(d: string) {
  satt({ vy: 'dag', datum: d })
}

// Detaljpanelen: adressen får ?sammantrade=id, och fokus går tillbaka till sammanträdet när panelen stängs.
const visaPanel = computed(() => vy.value !== 'lista' && valtHandelse.value !== null)
const ankare = ref<HTMLElement | null>(null)
const yta = ref<HTMLElement | null>(null)
const sammantradetI = (id: number) => yta.value?.querySelector<HTMLElement>(`[data-sammantrade-id="${id}"]`) ?? null
function oppna(h: Kalenderhandelse, el: HTMLElement) {
  ankare.value = el
  satt({ sammantrade: String(h.id) })
}
async function stang() {
  const id = valt.value
  await satt({ sammantrade: undefined, datum: q('datum') || datum.value })
  await nextTick()
  if (id !== null) (sammantradetI(id) ?? document.getElementById('periodtitel'))?.focus()
}
// Panelen öppnad från en länk: ankaret är sammanträdet i vyn, om det syns där.
watch(
  () => [valt.value, laddar.value, vy.value, datum.value] as const,
  async ([id]) => {
    if (id === null) return
    await nextTick()
    if (ankare.value?.dataset.sammantradeId !== String(id) || !ankare.value.isConnected) ankare.value = sammantradetI(id)
  },
  { immediate: true },
)

// Prenumerationen
const flode = computed(() => (valtOrgan.value ? k.value?.floden.find((f) => f.organ === valtOrgan.value)?.flode : 'alla'))
const flodesnamn = computed(() =>
  valtOrgan.value ? k.value?.floden.find((f) => f.organ === valtOrgan.value)?.namn : 'alla organ',
)
const httpsUrl = computed(() => `${window.location.origin}/kalender/${flode.value}.ics`)
const webcalUrl = computed(() => httpsUrl.value.replace(/^https?:/, 'webcal:'))
const googleUrl = computed(() => `https://calendar.google.com/calendar/r?cid=${encodeURIComponent(webcalUrl.value)}`)
async function kopiera() {
  try {
    await navigator.clipboard.writeText(httpsUrl.value)
    kopierad.value = true
    setTimeout(() => (kopierad.value = false), 3000)
  } catch {
    window.prompt('Kopiera länken:', httpsUrl.value)
  }
}
watch(valtOrgan, () => (kopierad.value = false))

// Teckenförklaringen: ett klick filtrerar på organet, ett nytt klick på samma organ tar bort filtret.
function vaxla(organ: string) {
  valtOrgan.value = valtOrgan.value === organ ? '' : organ
}
</script>

<template>
  <header class="vyhuvud">
    <h1>Kalender</h1>
    <p class="ingress">
      När kommunfullmäktige, kommunstyrelsen och nämnderna sammanträder, enligt sammanträdesplanerna på harnosand.se.
      Ändringar, som inställda sammanträden och nya tider, kommer med när plattformen hämtar planerna. Efter ett
      sammanträde finns en länk till protokollet.
    </p>
  </header>

  <p v-if="laddar">Hämtar kalendern…</p>
  <p v-else-if="fel" class="fel" role="alert">{{ fel }}</p>
  <template v-else-if="k">
    <Urvalsrad @andrad="hamta" />
    <div v-if="vy !== 'lista'" class="navigering" data-testid="kalendernavigering">
      <div class="stegning">
        <button
          type="button"
          class="knapp pil"
          :disabled="!foreFinns"
          :aria-label="`Föregående ${ENHET[vy]}`"
          data-testid="foregaende-period"
          @click="flytta(-1)"
        >
          ‹
        </button>
        <button type="button" class="knapp" data-testid="idag" @click="satt({ datum: undefined, sammantrade: undefined })">
          Idag
        </button>
        <button
          type="button"
          class="knapp pil"
          :disabled="!efterFinns"
          :aria-label="`Nästa ${ENHET[vy]}`"
          data-testid="nasta-period"
          @click="flytta(1)"
        >
          ›
        </button>
      </div>
      <h2 id="periodtitel" class="periodtitel" tabindex="-1" aria-live="polite" data-testid="periodtitel">{{ titel }}</h2>
      <div class="hopp">
        <button
          type="button"
          class="knapp"
          :disabled="!foregaende"
          :title="foregaende ? hopptext(foregaende) : undefined"
          data-testid="foregaende-sammantrade"
          @click="hoppa(foregaende)"
        >
          <span aria-hidden="true">‹</span> Föregående <span class="lang">sammanträde</span>
        </button>
        <button
          type="button"
          class="knapp"
          :disabled="!nasta"
          :title="nasta ? hopptext(nasta) : undefined"
          data-testid="nasta-sammantrade"
          @click="hoppa(nasta)"
        >
          Nästa <span class="lang">sammanträde</span> <span aria-hidden="true">›</span>
        </button>
      </div>
    </div>

    <div class="verktyg">
      <div class="vyval" role="group" aria-label="Visa som">
        <button
          v-for="v in VYER"
          :key="v.id"
          type="button"
          :class="{ aktiv: vy === v.id }"
          :aria-pressed="vy === v.id"
          :data-testid="`vy-${v.id}`"
          @click="valjVy(v.id)"
        >
          {{ v.namn }}
        </button>
      </div>
      <label class="filter">
        Organ
        <select v-model="valtOrgan" data-testid="organfilter">
          <option value="">{{ k.urval ? 'Alla organ som du följer' : 'Alla organ' }}</option>
          <option v-for="f in k.floden.filter((f) => !k?.urval || k.urval.includes(f.organ))" :key="f.organ" :value="f.organ">
            {{ f.namn }}
          </option>
        </select>
      </label>
      <button
        type="button"
        class="knapp prenknapp"
        :aria-expanded="visaPrenumeration"
        aria-controls="prenumerera"
        data-testid="prenumerera-knapp"
        @click="visaPrenumeration = !visaPrenumeration"
      >
        Prenumerera
      </button>
    </div>

    <section
      v-if="visaPrenumeration"
      id="prenumerera"
      class="prenumerera"
      aria-labelledby="pren-rubrik"
      data-testid="prenumerera"
      :data-flode="flode"
    >
      <h2 id="pren-rubrik">Prenumerera på {{ flodesnamn }}</h2>
      <p v-if="!flode" class="anteckning" data-testid="inget-flode">
        {{ flodesnamn }} har ingen egen prenumeration, eftersom nämnden inte publicerar någon sammanträdesplan.
        Nämndens hållna sammanträden finns i prenumerationen på alla organ.
      </p>
      <ul v-else class="alternativ">
        <li>
          <a class="knapp primar" :href="webcalUrl" data-testid="webcal">Prenumerera i telefonen</a>
          <span class="instruktion">Öppnar kalendern i iPhone och de flesta Android-telefoner. Bekräfta prenumerationen.</span>
        </li>
        <li>
          <a class="knapp" :href="googleUrl" target="_blank" rel="noopener" data-testid="google">Lägg till i Google Kalender</a>
          <span class="instruktion">Öppnar Google Kalender i webbläsaren, där du lägger till kalendern.</span>
        </li>
        <li>
          <button type="button" class="knapp" data-testid="kopiera" @click="kopiera">Kopiera länk</button>
          <span class="instruktion">
            För Outlook och andra kalendrar: välj att lägga till en kalender från internet och klistra in länken.
            <span v-if="kopierad" role="status" data-testid="kopierad"> Länken är kopierad.</span>
          </span>
        </li>
      </ul>
      <p v-if="flode" class="anteckning">
        Kalendern uppdateras automatiskt. Sluttiden är ungefärlig före sammanträdet. Platsen kommer från kallelsen
        när den står där, annars från organets senaste protokoll. Kommunfullmäktige webbsänds.
      </p>
    </section>

    <ul v-if="vy !== 'lista'" class="teckenforklaring" aria-label="Organ" data-testid="teckenforklaring">
      <li v-for="f in k.floden" :key="f.organ">
        <button
          type="button"
          class="organknapp"
          :class="{ vald: valtOrgan === f.organ }"
          :style="{ '--organ': organfarg(f.organ) }"
          :aria-pressed="valtOrgan === f.organ"
          :data-organ="f.organ"
          data-testid="teckenforklaring-organ"
          @click="vaxla(f.organ)"
        >
          <strong>{{ organforkortning(f.organ) }}</strong> {{ f.namn }}
        </button>
      </li>
    </ul>

    <div ref="yta" class="kalenderyta" :data-vy="vy">
      <Kalendermanad
        v-if="vy === 'manad'"
        :datum="datum"
        :idag="idag"
        :per-dag="perDag"
        :mobil="mobil"
        @oppna="oppna"
        @dag="visaDag"
        @valj="(d) => satt({ datum: d })"
      />
      <Kalendertider
        v-else-if="vy === 'vecka'"
        :dagar="veckodagar(datum)"
        :idag="idag"
        :per-dag="perDag"
        @oppna="oppna"
        @dag="visaDag"
      />
      <div v-else-if="vy === 'dag'" class="dagvy">
        <Kalendertider :dagar="[datum]" :idag="idag" :per-dag="perDag" @oppna="oppna" @dag="visaDag" />
        <section class="dagkort" aria-label="Dagens sammanträden" data-testid="dagkort">
          <p v-if="!(perDag.get(datum) ?? []).length" class="saknas">Inga sammanträden den här dagen.</p>
          <article v-for="h in perDag.get(datum) ?? []" :key="h.id" class="kort">
            <Sammantradesdetaljer :h="h" :idag="idag" :rubrikniva="3" />
          </article>
        </section>
      </div>
      <Kalenderlista
        v-else
        :kommande="kommande"
        :tidigare="tidigare"
        :flik="flik"
        :valt="valt"
        :idag="idag"
        @flik="(f) => satt({ flik: f })"
      />
    </div>

    <Sammantradespanel
      v-if="visaPanel && valtHandelse"
      :h="valtHandelse"
      :idag="idag"
      :ankare="ankare"
      :mobil="mobil"
      @stang="stang"
    />
  </template>
</template>

<style scoped>
.vyhuvud {
  margin-bottom: 24px;
}
.ingress {
  color: var(--ink-secondary);
  margin: 0;
  max-width: 70ch;
}
.navigering {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  margin-bottom: 12px;
}
.stegning,
.hopp {
  display: flex;
  gap: 4px;
}
.hopp {
  margin-left: auto;
}
.periodtitel {
  font-size: 18px;
  margin: 0;
}
.periodtitel:focus {
  outline: none;
}
.periodtitel:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.pil {
  font-size: 16px;
  line-height: 1;
  padding: 6px 12px;
}
.verktyg {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 20px;
  margin-bottom: 16px;
}
.filter {
  display: inline-flex;
  gap: 8px;
  align-items: center;
  font-size: 13px;
}
.prenknapp {
  margin-left: auto;
}
.vyval {
  display: flex;
  gap: 4px;
  border-bottom: 1px solid var(--line);
}
.vyval button {
  font: inherit;
  font-size: 13px;
  padding: 6px 12px;
  border: none;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  background: none;
  color: var(--ink-secondary);
  cursor: pointer;
}
.vyval button.aktiv {
  color: var(--ink);
  font-weight: 600;
  border-bottom-color: var(--accent);
}
.prenumerera {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px;
  margin-bottom: 24px;
}
.prenumerera h2 {
  font-size: 16px;
  margin: 0 0 12px;
}
.alternativ {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 10px;
}
.alternativ li {
  display: grid;
  grid-template-columns: 220px 1fr;
  gap: 12px;
  align-items: center;
}
.instruktion {
  font-size: 13px;
  color: var(--ink-secondary);
}
.knapp {
  font: inherit;
  font-size: 13px;
  padding: 6px 14px;
  border-radius: var(--radius);
  border: 1px solid var(--line-strong);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
  text-align: center;
  text-decoration: none;
}
.knapp:hover:not(:disabled) {
  background: var(--accent-wash);
}
.knapp.primar {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--surface);
}
.knapp:disabled {
  opacity: 0.4;
  cursor: default;
}
.anteckning {
  color: var(--ink-muted);
  font-size: 12px;
  margin: 12px 0 0;
}
/* Organfärgen visas bara som kantlinje eller prick bredvid förkortningen eller namnet (design.md, Organfärger). */
.teckenforklaring {
  list-style: none;
  margin: 0 0 12px;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.organknapp {
  font: inherit;
  font-size: 12px;
  padding: 4px 10px 4px 8px;
  border: 1px solid var(--line);
  border-left: 4px solid var(--organ);
  border-radius: var(--radius-mark);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.organknapp:hover {
  border-color: var(--line-strong);
  border-left-color: var(--organ);
}
.organknapp.vald {
  background: var(--accent-wash);
  outline: 2px solid var(--accent);
  outline-offset: -1px;
}
.dagvy {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(280px, 380px);
  gap: 20px;
  align-items: start;
}
.dagkort {
  display: grid;
  gap: 12px;
}
.kort {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface);
  padding: 12px;
}
.saknas {
  color: var(--ink-secondary);
  margin: 0;
}
.fel {
  color: var(--status-critical);
}
@media (max-width: 640px) {
  .alternativ li {
    grid-template-columns: 1fr;
  }
  .lang {
    display: none;
  }
  .hopp {
    margin-left: 0;
  }
  .periodtitel {
    order: -1;
    flex-basis: 100%;
    font-size: 16px;
  }
  .dagvy {
    grid-template-columns: 1fr;
  }
  .prenknapp {
    margin-left: 0;
  }
}
</style>
