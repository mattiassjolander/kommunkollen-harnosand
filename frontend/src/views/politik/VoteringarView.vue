<script setup lang="ts">
// Voteringar: hur partierna röstade, sida vid sida (#295). Urvalet speglas i URL:en (design.md, Filter):
// ?ar=2026 eller ?ar=mandatperiod&period=2022, och ?organ=KS eller ?organ=alla för alla organ. Standard är
// kommunfullmäktige och den pågående mandatperioden. Backend räknar allt. Partierna står i bokstavsordning, med
// förkortning och utan partifärger.
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { EjInloggad, hamtaVoteringsoversikt, type Voteringsoversikt, type Voteringsrad } from '../../api'
import { datum, tabelldatum, tal } from '../../format'
import UtanforSummor from '../../components/UtanforSummor.vue'

const route = useRoute()
const router = useRouter()
const utloggad = inject<() => void>('utloggad', () => {})

const o = ref<Voteringsoversikt | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

const SIDA = 25
const antal = ref(SIDA)

const fraga = (namn: string) => (typeof route.query[namn] === 'string' ? (route.query[namn] as string) : '')

// Urvalet som ett värde i listan: "2026" eller "mandatperiod-2022".
const valt = computed({
  get: () => {
    const u = o.value?.urval
    if (fraga('ar') === 'mandatperiod' || (!fraga('ar') && u?.period)) return `mandatperiod-${fraga('period') || u?.period || ''}`
    return fraga('ar') || (u?.ar ? String(u.ar) : '')
  },
  set: (v: string) => {
    const [ar, period] = v.startsWith('mandatperiod-') ? ['mandatperiod', v.slice('mandatperiod-'.length)] : [v, undefined]
    router.replace({ query: { ...route.query, ar, period } })
  },
})
const organ = computed({
  get: () => fraga('organ') || o.value?.urval.organ.id || 'KF',
  set: (v: string) => router.replace({ query: { ...route.query, organ: v } }),
})

async function ladda() {
  laddar.value = true
  fel.value = null
  try {
    o.value = await hamtaVoteringsoversikt(fraga('ar') || undefined, fraga('period') || undefined, fraga('organ') || undefined)
    antal.value = SIDA
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
onMounted(ladda)
watch(() => [route.query.ar, route.query.period, route.query.organ], ladda)

const visade = computed(() => o.value?.voteringar.slice(0, antal.value) ?? [])
const perioden = computed(() => {
  const u = o.value?.urval
  if (!u) return ''
  return u.ar ? `${u.ar}` : `${datum(u.fran)}–${datum(u.till)}`
})
const kallrad = computed(() =>
  o.value
    ? `Källa: voteringslistorna i ${o.value.urval.organ.namn.toLowerCase()}s protokoll ${perioden.value}, automatiskt tolkade, med redaktionens publicerade rättelser.`
    : '',
)

const kort = (text: string | null, max = 60) => {
  if (!text) return 'anges inte'
  return text.length > max ? `${text.slice(0, max - 1).trimEnd()}…` : text
}
const VANN = { ja: 'Ja-förslaget vann', nej: 'Nej-förslaget vann' } as const
const vann = (r: Voteringsrad) =>
  r.vinnare
    ? VANN[r.vinnare]
    : r.resultat
      ? `Ordföranden konstaterar att ${kort(r.resultat, 160)}`
      : 'Utfallet anges inte'
const lank = (r: Voteringsrad) => `/politik/sammantraden/${r.sammantrade.id}/paragraf/${r.paragraf}`
const rostord = (n: number) => `${tal(n)} ${n === 1 ? 'röst' : 'röster'}`
const utanParti = computed(() => {
  const u = o.value?.underlag
  if (!u) return ''
  const delar = [
    u.roster_utan_parti
      ? `${rostord(u.roster_utan_parti)} utan parti i protokollet räknas inte för något parti.`
      : 'Alla röster har ett parti i protokollet.',
  ]
  if (u.roster_partilosa) delar.push(`${rostord(u.roster_partilosa)} från partilösa ledamöter räknas inte heller för något parti.`)
  return delar.join(' ')
})
const lika = (m: { lika: number | null; jamforbara: number | null; andel: number | null }) =>
  m.andel === null ? '–' : `${m.andel} % (${m.lika} av ${m.jamforbara})`
</script>

<template>
  <header class="vyhuvud">
    <h1>Voteringar</h1>
    <p class="ingress">
      Hur partierna röstade i voteringarna, sida vid sida, och hur ofta två partier röstade på samma sätt. Antal
      reservationer och motioner per parti finns i <RouterLink to="/politik/topplistor">Topplistor</RouterLink>.
    </p>
  </header>

  <div class="filter">
    <label>
      Period
      <select v-model="valt" data-testid="voteringsurval">
        <option v-for="a in [...(o?.val.ar ?? [])].reverse()" :key="a" :value="String(a)">{{ a }}</option>
        <option v-for="p in o?.val.perioder ?? []" :key="p.valar" :value="`mandatperiod-${p.valar}`">
          Mandatperioden {{ p.namn }}
        </option>
      </select>
    </label>
    <label>
      Organ
      <select v-model="organ" data-testid="voteringsorgan">
        <option v-for="x in o?.val.organ ?? []" :key="x.id" :value="x.id">{{ x.namn }}</option>
      </select>
    </label>
  </div>

  <p v-if="fel" class="fel" role="alert">Kunde inte hämta voteringarna: {{ fel }}</p>
  <p v-else-if="laddar && !o" class="saknas">Hämtar voteringarna …</p>
  <template v-else-if="o">
    <UtanforSummor :organ="o.utanfor" valj />
    <div :aria-busy="laddar" class="innehall">
      <section class="kort" aria-labelledby="partiernas-roster" data-testid="partiernas-roster">
        <h2 id="partiernas-roster">Hur partierna röstade</h2>
        <p class="regel">
          En rad per votering i {{ o.urval.organ.namn.toLowerCase() }} {{ perioden }}, nyast först. Partiets röst
          räknas på partiets närvarande ledamöter. Röstade alla likadant står Ja, Nej eller Avstår. Röstade de olika
          står Delat med fördelningen ja–nej–avstår. Frånvarande räknas inte, och – betyder att ingen av partiets
          ledamöter var närvarande. Partiet är det som gäller vid sammanträdet.
        </p>
        <p v-if="!o.voteringar.length" class="saknas" data-testid="inga-voteringar">
          Inga voteringar med röstlista i {{ o.urval.organ.namn.toLowerCase() }} {{ perioden }}.
        </p>
        <template v-else>
          <div class="rulla" tabindex="0" role="region" aria-labelledby="partiernas-roster">
            <table class="tabell roster">
              <thead>
                <tr>
                  <th scope="col" class="votering">Votering</th>
                  <th v-for="p in o.partier" :key="p" scope="col" class="partikol">{{ p }}</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="r in visade"
                  :key="`${r.sammantrade.id}-${r.paragraf}-${r.votering}`"
                  data-testid="voteringsrad"
                  :data-datum="r.sammantrade.datum"
                  :data-paragraf="r.paragraf"
                  :data-votering="r.votering"
                >
                  <th scope="row" class="votering">
                    <span class="meta">{{ tabelldatum(r.sammantrade.datum) }} · {{ r.sammantrade.organ.namn }}</span>
                    <RouterLink :to="lank(r)" class="rubrik">§ {{ r.paragraf }} {{ r.rubrik }}</RouterLink>
                    <span class="meta" data-testid="forslag">
                      Ja: {{ kort(r.ja_forslag) }} · Nej: {{ kort(r.nej_forslag) }}
                    </span>
                    <span class="meta" data-testid="vinnare">{{ vann(r) }}</span>
                  </th>
                  <td
                    v-for="p in o.partier"
                    :key="p"
                    class="partikol"
                    :class="{ delat: r.partier?.[p]?.rost === 'delat', tom: !r.partier?.[p]?.rost }"
                    data-testid="partirost"
                    :data-parti="p"
                  >
                    {{ r.partier?.[p]?.text ?? '–' }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <button v-if="antal < o.voteringar.length" type="button" class="mer" data-testid="visa-fler" @click="antal += SIDA">
            Visa fler ({{ tal(o.voteringar.length - antal) }} kvar)
          </button>
        </template>
        <p class="kallrad">
          {{ tal(Math.min(antal, o.voteringar.length)) }} av {{ tal(o.voteringar.length) }} voteringar visas.
          {{ kallrad }}
        </p>
      </section>

      <section class="kort" aria-labelledby="rostade-lika" data-testid="rostade-lika">
        <h2 id="rostade-lika">Röstade lika</h2>
        <p class="regel">
          Andelen voteringar där två partier röstade på samma sätt, av de voteringar där båda partierna hade en
          entydig röst. Avstår räknas som en egen röst. En votering där något av partierna röstade delat eller inte var
          närvarande räknas inte för det paret.
        </p>
        <p v-if="!o.partier.length" class="saknas">Inga voteringar att jämföra.</p>
        <div v-else class="rulla" tabindex="0" role="region" aria-labelledby="rostade-lika">
          <table class="tabell matris">
            <thead>
              <tr>
                <th scope="col">Parti</th>
                <th v-for="p in o.partier" :key="p" scope="col" class="num">{{ p }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in o.roster_lika" :key="r.parti" data-testid="likarad" :data-parti="r.parti">
                <th scope="row">{{ r.parti }}</th>
                <td
                  v-for="m in r.mot"
                  :key="m.parti"
                  class="num"
                  :class="{ tom: m.andel === null }"
                  data-testid="lika"
                  :data-parti="m.parti"
                >
                  {{ lika(m) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="kallrad">{{ kallrad }}</p>
      </section>
    </div>

    <section class="kort" aria-labelledby="underlag-rubrik" data-testid="underlag">
      <h2 id="underlag-rubrik">Underlag</h2>
      <p data-testid="underlag-antal">
        {{ tal(o.underlag.voteringar) }} voteringar i {{ o.urval.organ.namn.toLowerCase() }} {{ perioden }}, varav
        {{ tal(o.underlag.med_roster) }} med röstlista. Rösterna räknas ur de automatiskt tolkade voteringslistorna med
        redaktionens publicerade rättelser.
      </p>
      <template v-if="o.underlag.utan_roster.length">
        <p>Voteringarna saknar röstlista och räknas inte:</p>
        <ul data-testid="utan-roster">
          <li v-for="r in o.underlag.utan_roster" :key="`${r.sammantrade.id}-${r.paragraf}-${r.votering}`">
            <RouterLink :to="lank(r)">{{ r.sammantrade.organ.namn }} {{ tabelldatum(r.sammantrade.datum) }} § {{ r.paragraf }}</RouterLink>
            {{ r.rubrik }}
          </li>
        </ul>
      </template>
      <p data-testid="utan-parti">{{ utanParti }}</p>
      <template v-if="o.underlag.delat.length">
        <p>Partier som röstade delat, med antalet voteringar:</p>
        <ul data-testid="delat">
          <li v-for="d in o.underlag.delat" :key="d.parti" :data-parti="d.parti">
            {{ d.parti }}: {{ tal(d.voteringar) }} {{ d.voteringar === 1 ? 'votering' : 'voteringar' }}
          </li>
        </ul>
      </template>
      <p v-else-if="o.underlag.med_roster">Inget parti röstade delat.</p>
      <p><RouterLink to="/politik/avvikelser">Se alla avvikelser i protokollen</RouterLink></p>
    </section>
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
.filter {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.filter label {
  display: grid;
  gap: 4px;
  font-size: 13px;
  color: var(--ink-secondary);
}
.filter select {
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 6px 8px;
  min-height: 32px;
}
.innehall {
  display: grid;
  gap: 16px;
  margin-bottom: 16px;
}
.innehall[aria-busy='true'] {
  opacity: 0.6;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px 24px;
  min-width: 0;
}
.kort h2 {
  font-size: 15px;
  margin: 0 0 4px;
}
.regel {
  margin: 0 0 12px;
  font-size: 13px;
  color: var(--ink-secondary);
  max-width: 70ch;
}
.rulla {
  overflow-x: auto;
}
.rulla:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.tabell {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.tabell th,
.tabell td {
  text-align: left;
  padding: 6px 8px;
  border-bottom: 1px solid var(--line);
  vertical-align: top;
}
.tabell thead th {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-secondary);
}
.tabell tbody th {
  font-weight: normal;
}
.tabell .num {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.roster .votering {
  min-width: 18rem;
  background: var(--surface);
}
.roster .partikol {
  width: 5rem;
  text-align: center;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.rubrik {
  display: block;
  margin: 2px 0;
}
.delat {
  font-weight: 600;
}
.tom {
  color: var(--ink-muted);
}
.matris td {
  white-space: nowrap;
}
.meta {
  display: block;
  font-size: 12px;
  color: var(--ink-secondary);
}
.mer {
  margin-top: 12px;
  font: inherit;
  font-size: 13px;
  color: var(--accent);
  background: none;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 4px 12px;
  min-height: 28px;
  cursor: pointer;
}
.mer:hover {
  background: var(--accent-wash);
  border-color: var(--accent);
}
.kallrad {
  margin: 8px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.saknas {
  color: var(--ink-muted);
  font-style: italic;
}
.fel {
  color: var(--status-critical);
}
a {
  color: var(--accent);
}
/* På smal skärm står voteringskolumnen kvar när tabellen rullas i sidled, så att raden går att följa. */
@media (max-width: 700px) {
  .kort {
    padding: 12px 16px;
  }
  .roster .votering {
    position: sticky;
    left: 0;
    z-index: 1;
    min-width: 11rem;
    max-width: 11rem;
    box-shadow: 1px 0 0 var(--line);
  }
  .matris th[scope='row'],
  .matris thead th:first-child {
    position: sticky;
    left: 0;
    background: var(--surface);
    box-shadow: 1px 0 0 var(--line);
  }
}
</style>
