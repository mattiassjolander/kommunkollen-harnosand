<script setup lang="ts">
import { computed, inject, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { EjInloggad, hamtaGranskningar, type Granskningslista } from '../../api'
import { datum, tabelldatum } from '../../format'
import BegreppText from '../../components/BegreppText.vue'
import Organetikett from '../../components/Organetikett.vue'
import Saknatsvar from '../../components/Saknatsvar.vue'
import Uppfoljningsstatus from '../../components/Uppfoljningsstatus.vue'

// Revision (#337): revisionens granskningar och nämndernas svar i protokollen. Svaren är kopplingar som en redaktör har
// bekräftat. En granskning utan rapport visas när den har ett bekräftat svar.

const route = useRoute()
const router = useRouter()
const utloggad = inject<() => void>('utloggad', () => {})

const data = ref<Granskningslista | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

onMounted(async () => {
  try {
    data.value = await hamtaGranskningar()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
})

const alla = computed(() => data.value?.granskningar ?? [])
const aren = computed(() => [...new Set(alla.value.map((g) => g.ar))].sort((a, b) => b - a))
const antal = (ar: number) => alla.value.filter((g) => g.ar === ar).length

// Urvalet står i URL:en, så att det går att dela. Det senaste året visas om inget annat valts.
const fraga = (namn: string) => (typeof route.query[namn] === 'string' ? (route.query[namn] as string) : '')
const satt = (namn: string, v: string) => router.replace({ query: { ...route.query, [namn]: v || undefined } })
const valtAr = computed<string>({
  get: () => {
    const v = fraga('ar')
    return v === 'alla' || aren.value.includes(Number(v)) ? v : String(aren.value[0] ?? 'alla')
  },
  set: (v) => satt('ar', v === String(aren.value[0]) ? '' : v),
})
const valtOrgan = computed<string>({ get: () => fraga('organ'), set: (v) => satt('organ', v) })
const valdTyp = computed<string>({ get: () => fraga('typ'), set: (v) => satt('typ', v) })
const valdStatus = computed<string>({ get: () => fraga('uppfoljning'), set: (v) => satt('uppfoljning', v) })

const sorterade = (par: (readonly [string, string])[]) =>
  [...new Map(par)].sort((a, b) => a[1].localeCompare(b[1], 'sv'))
const organval = computed(() => sorterade(alla.value.flatMap((g) => g.organ.map((o) => [o.id, o.namn] as const))))
const typval = computed(() =>
  sorterade(alla.value.flatMap((g) => (g.typ ? [[g.typ, g.typnamn ?? g.typ] as const] : []))),
)

/** Statusarna som finns, i den ordning de följer varandra. */
const STATUSORDNING = ['beslutad', 'paborjad', 'genomford', 'ej_genomford', 'ingen_uppgift']
const statusval = computed(() =>
  [...new Map(alla.value.flatMap((g) => g.uppfoljning?.statusar ?? []).map((s) => [s.id, s.namn] as const))].sort(
    (a, b) => STATUSORDNING.indexOf(a[0]) - STATUSORDNING.indexOf(b[0]),
  ),
)

const urval = computed(() =>
  alla.value.filter(
    (g) =>
      (valtAr.value === 'alla' || String(g.ar) === valtAr.value) &&
      (!valtOrgan.value || g.organ.some((o) => o.id === valtOrgan.value)) &&
      (!valdTyp.value || g.typ === valdTyp.value) &&
      (!valdStatus.value || !!g.uppfoljning?.statusar.some((s) => s.id === valdStatus.value)),
  ),
)
const rubrik = computed(() => {
  const n = urval.value.length
  const ar = valtAr.value === 'alla' ? '' : ` ${valtAr.value}`
  return n === 1 ? `1 granskning${ar}` : `${n} granskningar${ar}`
})
const antalRek = (n: number) => (n === 1 ? '1 rekommendation' : `${n} rekommendationer`)
/** Antalet rekommendationer, och ur hur många granskningar de är sammanställda. */
const rekommendationer = computed(() => {
  const med = urval.value.filter((g) => g.uppfoljning)
  const n = med.reduce((s, g) => s + g.uppfoljning!.rekommendationer, 0)
  if (!med.length) return null
  return med.length === urval.value.length ? antalRek(n) : `${antalRek(n)}, sammanställda ur ${med.length} av dem`
})
</script>

<template>
  <header class="vyhuvud">
    <h1>Revision</h1>
    <p class="ingress">
      <BegreppText text="Kommunens revisorer granskar hur nämnderna sköter sitt uppdrag. Här ser du vad de har granskat och vilka nämnder som har svarat, enligt protokollen." />
    </p>
  </header>

  <p v-if="laddar">Hämtar uppgifter…</p>
  <p v-else-if="fel" class="fel">Kunde inte hämta uppgifter: {{ fel }}</p>
  <p v-else-if="!alla.length" class="ingress">Inga granskningar har hämtats än.</p>
  <template v-else>
    <div class="filter">
      <label>
        År
        <select v-model="valtAr" data-testid="ar">
          <option v-for="a in aren" :key="a" :value="String(a)">{{ a }} ({{ antal(a) }})</option>
          <option value="alla">Alla ({{ alla.length }})</option>
        </select>
      </label>
      <label>
        Organ
        <select v-model="valtOrgan" data-testid="organ">
          <option value="">Alla</option>
          <option v-for="[id, namn] in organval" :key="id" :value="id">{{ namn }}</option>
        </select>
      </label>
      <label>
        Typ
        <select v-model="valdTyp" data-testid="typ">
          <option value="">Alla</option>
          <option v-for="[id, namn] in typval" :key="id" :value="id">{{ namn }}</option>
        </select>
      </label>
      <label v-if="statusval.length">
        Uppföljning
        <select v-model="valdStatus" data-testid="uppfoljningsfilter">
          <option value="">Alla</option>
          <option v-for="[id, namn] in statusval" :key="id" :value="id">{{ namn }}</option>
        </select>
      </label>
    </div>

    <section class="kort" aria-labelledby="granskningar-rubrik">
      <h2 id="granskningar-rubrik" aria-live="polite">{{ rubrik }}</h2>
      <p v-if="rekommendationer" class="antal" data-testid="antal-rekommendationer">{{ rekommendationer }}</p>
      <p v-if="!urval.length" class="ingress">Ingen granskning matchar urvalet.</p>
      <table v-else class="tabell" data-testid="granskningar">
        <thead>
          <tr>
            <th scope="col">Granskning</th>
            <th scope="col">Typ</th>
            <th scope="col">Publicerad</th>
            <th scope="col">Svar i protokollen</th>
            <th v-if="rekommendationer" scope="col">Uppföljning</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="g in urval" :key="g.id" data-testid="granskning" :data-id="g.id">
            <th scope="row">
              <RouterLink class="titel" :to="`/politik/revision/${g.id}`">{{ g.titel }}</RouterLink>
              <span v-if="!g.har_rapport" class="anteckning">Rapporten finns inte på kommunens sida</span>
            </th>
            <td>
              <template v-if="g.typnamn">{{ g.typnamn }}</template>
              <span v-else class="saknas">Framgår inte</span>
            </td>
            <td class="tal">
              <template v-if="g.publicerad">{{ tabelldatum(g.publicerad) }}</template>
              <span v-else class="saknas">Framgår inte</span>
            </td>
            <td>
              <ul v-if="g.svar.length" class="svar">
                <li v-for="s in g.svar" :key="`${s.sammantrade.id}:${s.paragraf}`" data-testid="svar">
                  <Organetikett :id="s.sammantrade.organ.id" :namn="s.sammantrade.organ.namn" kort />
                  <RouterLink :to="`/politik/sammantraden/${s.sammantrade.id}/paragraf/${s.paragraf}`">
                    {{ tabelldatum(s.sammantrade.datum) }} § {{ s.paragraf }}
                  </RouterLink>
                </li>
              </ul>
              <span v-else-if="g.typ === 'revisionsberattelse'" class="saknas">Ställd till kommunfullmäktige</span>
              <Saknatsvar v-else :organ="g.organ" />
            </td>
            <td v-if="rekommendationer">
              <div v-if="g.uppfoljning" class="uppfoljning" data-testid="uppfoljningen">
                <span>{{ antalRek(g.uppfoljning.rekommendationer) }}</span>
                <Uppfoljningsstatus v-for="s in g.uppfoljning.statusar" :key="s.id" :status="s.id" :namn="s.namn" />
              </div>
              <span v-else class="saknas">Inte sammanställd</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="kallrad" data-testid="kallrad">
        Källa: <a :href="data!.kalla.url" target="_blank" rel="noopener">harnosand.se, {{ data!.kalla.titel }}</a>.
        Svaren är hämtade ur protokollen. Ett svar kan finnas utan att det syns i ett protokoll som Kommunkollen har
        läst.<template v-if="data!.kalla.kontrollerad"> Kontrollerad {{ datum(data!.kalla.kontrollerad) }}.</template>
      </p>
    </section>
  </template>
</template>

<style scoped>
.vyhuvud {
  margin-bottom: 16px;
}
.ingress {
  color: var(--ink-secondary);
  margin: 0;
  max-width: 70ch;
}
.filter {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-bottom: 24px;
  font-size: 13px;
}
.filter label {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--ink-secondary);
}
.filter select {
  font: inherit;
  padding: 4px 8px;
  max-width: 100%;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface-raised);
  color: var(--ink);
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
}
.kort h2 {
  margin-bottom: 12px;
}
.tabell {
  border-collapse: collapse;
  font-size: 13px;
  width: 100%;
}
.tabell th,
.tabell td {
  padding: 8px 16px 8px 0;
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
}
.tabell thead th {
  color: var(--ink-secondary);
  font-weight: 600;
  white-space: nowrap;
}
.tabell tbody th {
  font-weight: 600;
  max-width: 48ch;
}
.tal {
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.saknas {
  color: var(--ink-muted);
}
.anteckning {
  display: block;
  font-size: 12px;
  font-weight: 400;
  color: var(--ink-secondary);
}
.svar {
  list-style: none;
  margin: 0;
  padding: 0;
}
.svar li {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 24px;
  white-space: nowrap;
}
/* Målstorlek (#264): svaren står tätt, så länkarna är 24 px höga. */
.svar a {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
}
.antal {
  margin: -8px 0 12px;
  font-size: 13px;
  color: var(--ink-secondary);
}
.uppfoljning {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
}
.kallrad {
  margin: 12px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.fel {
  color: var(--status-critical);
}
/* Smal skärm: varje rad blir ett block, och tabellhuvudet finns kvar för skärmläsare. */
@media (max-width: 760px) {
  .kort {
    padding: 16px;
  }
  .tabell,
  .tabell tbody,
  .tabell tr,
  .tabell tbody th,
  .tabell td {
    display: block;
  }
  .tabell thead {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .tabell tbody tr {
    border-bottom: 1px solid var(--line);
    padding: 10px 0;
  }
  .tabell tbody th,
  .tabell td {
    border: 0;
    padding: 2px 0;
  }
}
</style>
