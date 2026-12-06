<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { EjInloggad, Saknas, hamtaDetaljplan, type Plan, type Plandokument } from '../../api'
import { datum, tabelldatum } from '../../format'
import { dokumenttitel } from '../../navigering'
import Planskede from '../../components/Planskede.vue'

// Sidan för en detaljplan eller ett planprogram (#237): skedet med texten det är läst ur, historiken över skedena,
// planhandlingarna med plattformens kopior och behandlingarna som redaktionen har kopplat till planen.

const route = useRoute()
const utloggad = inject<() => void>('utloggad', () => {})

const p = ref<Plan | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)
const saknas = ref(false)

watch(
  () => route.params.id,
  async (id) => {
    laddar.value = true
    saknas.value = false
    fel.value = null
    try {
      p.value = await hamtaDetaljplan(Number(id))
      document.title = dokumenttitel(route.path, p.value.namn)
    } catch (e) {
      if (e instanceof EjInloggad) return utloggad()
      if (e instanceof Saknas) saknas.value = true
      else fel.value = e instanceof Error ? e.message : String(e)
    } finally {
      laddar.value = false
    }
  },
  { immediate: true },
)

const typnamn = computed(() =>
  p.value?.typ === 'planprogram' ? 'Planprogram' : p.value?.typ === 'detaljplan' ? 'Detaljplan' : null,
)

/** Planhandlingarna på sidan, grupperade efter rubriken de står under. Borttagna står sist. */
const grupper = computed(() => {
  const ut: { namn: string; dokument: Plandokument[] }[] = []
  for (const d of p.value?.dokument ?? []) {
    const namn = d.borttagen ? 'Borttagna från kommunens sida' : (d.grupp ?? 'Planhandlingar')
    const g = ut.find((x) => x.namn === namn) ?? ut[ut.push({ namn, dokument: [] }) - 1]
    g.dokument.push(d)
  }
  return ut
})

const GRUND: Record<string, string> = {
  diarienummer: 'samma diarienummer',
  namn: 'planens namn i rubriken',
  fastighetsbeteckning: 'fastighetsbeteckningen i rubriken',
}
const mb = (byte: number) => `${(byte / 1_000_000).toLocaleString('sv-SE', { maximumFractionDigits: 1 })} MB`
</script>

<template>
  <p v-if="laddar">Hämtar uppgifter…</p>
  <p v-else-if="saknas">Planen finns inte.</p>
  <p v-else-if="fel" class="fel">Kunde inte hämta uppgifter: {{ fel }}</p>
  <template v-else-if="p">
    <header class="vyhuvud">
      <p class="tillbaka"><RouterLink to="/politik/detaljplaner">‹ Detaljplaner</RouterLink></p>
      <h1>{{ p.namn }}</h1>
      <p v-if="p.rubrik && p.rubrik.toLocaleLowerCase('sv') !== p.namn.toLocaleLowerCase('sv')" class="underrubrik">
        {{ p.rubrik }}
      </p>
      <p class="meta" data-testid="meta">
        <template v-if="typnamn">{{ typnamn }} · </template>
        <template v-if="p.under_framtagande">Under framtagande</template>
        <span v-else class="avslutad" data-testid="inte-under-framtagande">
          Inte längre under framtagande sedan {{ datum(p.inte_under_framtagande) }}
        </span>
        · <a :href="p.kommunens_url" target="_blank" rel="noopener" data-testid="kommunens-sida">Planens sida hos kommunen</a>
      </p>
    </header>

    <section class="kort" aria-labelledby="skede-rubrik" data-testid="skede">
      <h2 id="skede-rubrik">Skede</h2>
      <p v-if="p.skede" class="skedesrad">
        <strong><Planskede :skede="p.skede.skede" :namn="p.skede.namn" /></strong>
        <template v-if="p.skede.datum"> · {{ datum(p.skede.datum) }} enligt sidan</template>
      </p>
      <template v-else>
        <p class="skedesrad"><strong>Skedet kunde inte läsas.</strong></p>
        <p v-if="p.senast_kanda_skede" class="not" data-testid="senast-kanda-skede">
          Senast lästa skede: {{ p.senast_kanda_skede.namn }}<template v-if="p.senast_kanda_skede.datum">,
            {{ datum(p.senast_kanda_skede.datum) }}</template>
          (läst {{ datum(p.senast_kanda_skede.sedd) }}).
        </p>
      </template>
      <ul v-if="p.avvikelser.length" class="avvikelser" data-testid="avvikelser">
        <li v-for="a in p.avvikelser" :key="a"><span class="etikett">Avvikelse</span> {{ a }}</li>
      </ul>
      <p v-if="!p.under_framtagande" class="not">
        Planen står inte längre på kommunens sida Detaljplaner under framtagande. Skedet är det senast kända.
      </p>

      <template v-if="p.skeden.length">
        <h3>Skedena på kommunens sida</h3>
        <dl class="skeden" data-testid="skeden">
          <template v-for="s in p.skeden" :key="s.skede">
            <dt>
              {{ s.rubrik }} <span v-if="s.datum" class="tal skedesdatum">{{ datum(s.datum) }}</span>
            </dt>
            <dd>{{ s.text }}</dd>
          </template>
        </dl>
        <p class="not">
          Texten återges som den står under rubriken på kommunens sida. Datumet är det första fullständiga datumet i
          texten.
        </p>
      </template>
      <p v-if="p.diarienummer.length" class="not" data-testid="diarienummer">
        Diarienummer: {{ p.diarienummer.join(', ') }}
      </p>
    </section>

    <section class="kort" aria-labelledby="historik-rubrik" data-testid="historik">
      <h2 id="historik-rubrik">Historik</h2>
      <table v-if="p.historik.length" class="tabell">
        <thead>
          <tr>
            <th scope="col">Skede</th>
            <th scope="col">Datum enligt sidan</th>
            <th scope="col">Först läst</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(h, i) in p.historik" :key="i" data-testid="historikrad">
            <td>{{ h.namn }}</td>
            <td class="tal">{{ h.datum ? tabelldatum(h.datum) : '' }}</td>
            <td class="tal">{{ tabelldatum(h.sedd) }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="not">Plattformen har inte läst något skede för planen.</p>
      <p class="not">
        Varje gång plattformen läser ett annat skede än förra gången sparas det här. Kommunens sida ändras utan
        historik, så det som hände innan plattformen började läsa sidan {{ datum(p.forst_sedd) }} finns bara under
        Skedena på kommunens sida.
      </p>
    </section>

    <section class="kort" aria-labelledby="beh-rubrik" data-testid="behandlingar">
      <h2 id="beh-rubrik">Behandlingar i protokollen</h2>
      <ul v-if="p.behandlingar.length" class="lista">
        <li v-for="b in p.behandlingar" :key="`${b.sammantrade.id}:${b.paragraf}`" data-testid="kopplad-behandling">
          <RouterLink :to="`/politik/sammantraden/${b.sammantrade.id}/paragraf/${b.paragraf}`">
            {{ b.sammantrade.organ.namn }} {{ datum(b.sammantrade.datum) }} § {{ b.paragraf }} {{ b.rubrik }}
          </RouterLink>
          <span class="not"> ({{ GRUND[b.grund] }})</span>
        </li>
      </ul>
      <p v-else class="not" data-testid="inga-behandlingar">
        Redaktionen har inte kopplat några behandlingar till planen. Plattformen föreslår kopplingar till behandlingar
        där planens namn, fastighetsbeteckning eller diarienummer förekommer, och en redaktör bekräftar dem.
      </p>
    </section>

    <section class="kort" aria-labelledby="dok-rubrik" data-testid="planhandlingar">
      <h2 id="dok-rubrik">Planhandlingar</h2>
      <p v-if="!p.dokument.length" class="not">Planens sida har inga planhandlingar.</p>
      <template v-for="g in grupper" :key="g.namn">
        <h3>{{ g.namn }}</h3>
        <ul class="lista">
          <li v-for="d in g.dokument" :key="d.id" data-testid="planhandling">
            <a v-if="!d.borttagen" :href="d.kommunens_url" target="_blank" rel="noopener">{{ d.titel }}</a>
            <template v-else>{{ d.titel }} <span class="not">(borttagen {{ datum(d.borttagen) }})</span></template>
            <template v-if="d.kopia">
              · <a :href="d.kopia" target="_blank" rel="noopener" data-testid="kopia">Plattformens kopia</a>
              <span v-if="d.storlek" class="not"> ({{ mb(d.storlek) }})</span>
            </template>
          </li>
        </ul>
      </template>
    </section>

    <p class="kallrad" data-testid="kallrad">
      Källa: <a :href="p.kommunens_url" target="_blank" rel="noopener">harnosand.se, {{ p.namn }}</a>
      <template v-if="p.sidan_uppdaterad"> (sidan uppdaterad {{ datum(p.sidan_uppdaterad) }})</template> ·
      Senast läst {{ datum(p.senast_last) }} ·
      <a :href="p.kalla.url" target="_blank" rel="noopener">{{ p.kalla.titel }}</a> kontrollerad
      {{ datum(p.kalla.kontrollerad) }}
    </p>
  </template>
</template>

<style scoped>
.vyhuvud {
  margin-bottom: 16px;
}
.tillbaka {
  margin: 0 0 4px;
  font-size: 13px;
}
.underrubrik {
  margin: 0;
  color: var(--ink-secondary);
}
.meta {
  color: var(--ink-secondary);
  font-size: 13px;
  margin: 4px 0 0;
}
.avslutad {
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
  overflow-x: auto;
}
.kort h2 {
  margin-bottom: 12px;
}
.kort h3 {
  font-size: 14px;
  margin: 20px 0 8px;
}
.skedesrad {
  margin: 0;
}
.avvikelser {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
  font-size: 13px;
}
.avvikelser li {
  padding: 2px 0;
}
.etikett {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-secondary);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
  margin-right: 4px;
}
.skeden {
  display: grid;
  grid-template-columns: minmax(120px, max-content) minmax(0, 1fr);
  gap: 8px 24px;
  margin: 0;
  font-size: 13px;
}
.skeden dt {
  font-weight: 600;
}
.skeden dd {
  margin: 0;
  max-width: 70ch;
}
.skedesdatum {
  display: block;
}
.tal {
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
  font-weight: 400;
  color: var(--ink-secondary);
}
.not {
  color: var(--ink-muted);
  font-size: 13px;
  margin: 8px 0 0;
}
.lista {
  margin: 0;
  padding-left: 20px;
  font-size: 13px;
}
/* Målstorlek (#264): handlingarna står tätt, så länkarna är 24 px höga. */
.lista a {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
}
.lista .not {
  margin: 0;
}
.tabell {
  border-collapse: collapse;
  font-size: 13px;
  width: 100%;
}
.tabell th,
.tabell td {
  padding: 6px 16px 6px 0;
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
}
.tabell thead th {
  color: var(--ink-secondary);
  font-weight: 600;
}
.kallrad {
  margin: 0 0 24px;
  font-size: 12px;
  color: var(--ink-muted);
}
.fel {
  color: var(--status-critical);
}
@media (max-width: 600px) {
  .skeden {
    grid-template-columns: minmax(0, 1fr);
  }
  .skeden dd {
    margin-bottom: 8px;
  }
}
</style>
