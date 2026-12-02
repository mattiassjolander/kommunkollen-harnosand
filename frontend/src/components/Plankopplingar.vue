<script setup lang="ts">
// Kopplingar mellan detaljplaner och behandlingar (#237), i redaktionens kopplingsflöde (ADR-0002). Plattformen
// föreslår en koppling när planens namn, fastighetsbeteckning eller diarienummer förekommer i behandlingens rubrik.
// En redaktör bekräftar eller avvisar, och kan ändra beslutet i efterhand med motivering.
import { inject, ref, watch } from 'vue'
import { beslutaPlankoppling, EjInloggad, hamtaPlankopplingar, type Kopplingsbeslut, type Plankoppling } from '../api'
import { datumTid, sammantradesdatum } from '../format'

type Beslut = Kopplingsbeslut['status']

const props = defineProps<{ flik: Beslut; mina: boolean }>()
const utloggad = inject<() => void>('utloggad', () => {})

const BESLUT: Record<Beslut, string> = { forslag: 'Tillbaka till förslag', bekraftad: 'Bekräfta', avvisad: 'Avvisa' }
const HISTORIK: Record<Beslut, string> = { forslag: 'Lades tillbaka som förslag', bekraftad: 'Bekräftad', avvisad: 'Avvisad' }
const GRUND: Record<Plankoppling['grund'], string> = {
  diarienummer: 'Samma diarienummer',
  namn: 'Planens namn i rubriken',
  fastighetsbeteckning: 'Fastighetsbeteckningen i rubriken',
}

const kopplingar = ref<Plankoppling[]>([])
const laddar = ref(true)
const fel = ref<string | null>(null)
const arbetar = ref<number | null>(null)
const andrar = ref<number | null>(null)
const nyttBeslut = ref<Beslut>('bekraftad')
const motivering = ref('')

async function ladda() {
  laddar.value = true
  fel.value = null
  andrar.value = null
  try {
    kopplingar.value = await hamtaPlankopplingar(props.flik, props.flik !== 'forslag' && props.mina)
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
watch(() => [props.flik, props.mina], ladda, { immediate: true })

async function spara(k: Plankoppling, status: Beslut, med?: string) {
  arbetar.value = k.id
  fel.value = null
  try {
    const ny = await beslutaPlankoppling(k.id, status, med)
    kopplingar.value = kopplingar.value.map((x) => (x.id === k.id ? ny : x))
    andrar.value = null
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    arbetar.value = null
  }
}

const alternativ = (k: Plankoppling): Beslut[] =>
  (['bekraftad', 'avvisad', 'forslag'] as Beslut[]).filter((b) => b !== k.status)
function oppna(k: Plankoppling) {
  andrar.value = k.id
  nyttBeslut.value = alternativ(k)[0]
  motivering.value = ''
  fel.value = null
}
function andra(k: Plankoppling) {
  if (!motivering.value.trim()) {
    fel.value = 'Skriv en motivering till ändringen.'
    return
  }
  spara(k, nyttBeslut.value, motivering.value)
}
const lank = (k: Plankoppling) =>
  `/politik/sammantraden/${k.behandling.sammantrade.id}/paragraf/${k.behandling.paragraf}`
</script>

<template>
  <section class="plankopplingar" aria-labelledby="plankoppling-rubrik" data-testid="plankopplingar">
    <h2 id="plankoppling-rubrik">Detaljplaner</h2>
    <p class="ingress">
      Behandlingar där en detaljplans eller ett planprograms namn, fastighetsbeteckning eller diarienummer förekommer.
      En bekräftad koppling visas på planens sida och på behandlingen.
    </p>
    <p v-if="laddar">Hämtar kopplingar…</p>
    <template v-else>
      <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
      <p class="antal" data-testid="antal-plankopplingar">
        {{ kopplingar.length }}
        {{ flik === 'forslag' ? 'förslag att granska' : flik === 'bekraftad' ? 'bekräftade' : 'avvisade' }}
      </p>
      <ul class="ko">
        <li v-for="k in kopplingar" :key="k.id" class="kort" data-testid="plankoppling" :data-koppling="k.id">
          <div class="par">
            <div>
              <p class="anteckning">{{ k.plan.typ === 'planprogram' ? 'Planprogram' : 'Detaljplan' }}</p>
              <RouterLink :to="`/politik/detaljplaner/${k.plan.id}`">{{ k.plan.namn }}</RouterLink>
            </div>
            <div>
              <p class="anteckning">
                {{ k.behandling.sammantrade.organ.namn }}, {{ sammantradesdatum(k.behandling.sammantrade.datum) }}
              </p>
              <RouterLink :to="lank(k)">§ {{ k.behandling.paragraf }} {{ k.behandling.rubrik }}</RouterLink>
            </div>
          </div>
          <p class="grund">{{ GRUND[k.grund] }}: ”{{ k.underlag }}”</p>

          <div v-if="k.status === 'forslag' && flik === 'forslag'" class="knappar">
            <button
              type="button"
              class="knapp primar"
              :disabled="arbetar === k.id"
              data-testid="bekrafta-plan"
              @click="spara(k, 'bekraftad')"
            >
              Bekräfta koppling
            </button>
            <button
              type="button"
              class="knapp"
              :disabled="arbetar === k.id"
              data-testid="avvisa-plan"
              @click="spara(k, 'avvisad')"
            >
              Avvisa
            </button>
          </div>
          <template v-else>
            <p v-if="k.redaktor" class="beslutsfattare" data-testid="plan-beslutsfattare">
              {{ HISTORIK[k.status] }} av {{ k.redaktor }}, {{ datumTid(k.beslutad) }}
            </p>
            <details v-if="k.historik.length > 1" class="historik">
              <summary>Historik ({{ k.historik.length }} beslut)</summary>
              <ol>
                <li v-for="(h, i) in k.historik" :key="i">
                  <strong>{{ HISTORIK[h.status] }}</strong> av {{ h.redaktor }}, {{ datumTid(h.tid) }}
                  <span v-if="h.motivering" class="motivering">: ”{{ h.motivering }}”</span>
                </li>
              </ol>
            </details>
            <button v-if="andrar !== k.id && k.status !== 'forslag'" type="button" class="knapp" @click="oppna(k)">
              Ändra beslut
            </button>
            <form v-else-if="andrar === k.id" class="andra" @submit.prevent="andra(k)">
              <fieldset>
                <legend>Nytt beslut</legend>
                <label v-for="b in alternativ(k)" :key="b">
                  <input v-model="nyttBeslut" type="radio" :value="b" :name="`nytt-planbeslut-${k.id}`" /> {{ BESLUT[b] }}
                </label>
              </fieldset>
              <label class="motiveringsfalt">
                Motivering (krävs)
                <textarea v-model="motivering" rows="2" required />
              </label>
              <div class="knappar">
                <button type="submit" class="knapp primar" :disabled="arbetar === k.id">Spara beslut</button>
                <button type="button" class="knapp" @click="andrar = null">Avbryt</button>
              </div>
            </form>
          </template>
        </li>
      </ul>
    </template>
  </section>
</template>

<style scoped>
.plankopplingar {
  margin-top: 32px;
}
.ingress {
  color: var(--ink-secondary);
  margin: 0 0 8px;
  max-width: 70ch;
}
.antal {
  font-size: 13px;
  color: var(--ink-secondary);
}
.ko {
  list-style: none;
  margin: 0 0 24px;
  padding: 0;
  display: grid;
  gap: 16px;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 20px 24px;
}
.par {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 24px;
}
@media (max-width: 800px) {
  .par {
    grid-template-columns: 1fr;
  }
}
.par a {
  color: var(--accent);
}
.anteckning {
  font-size: 12px;
  color: var(--ink-muted);
  margin: 0 0 2px;
}
.grund {
  margin: 12px 0;
  font-size: 13px;
  color: var(--ink-secondary);
}
.beslutsfattare {
  font-size: 13px;
  color: var(--ink-secondary);
  margin: 0 0 8px;
}
.historik {
  font-size: 13px;
  margin: 0 0 12px;
}
.historik ol {
  margin: 6px 0 0;
  padding-left: 20px;
}
.motivering {
  color: var(--ink-secondary);
}
.andra {
  display: grid;
  gap: 10px;
  font-size: 13px;
  max-width: 60ch;
}
.andra fieldset {
  border: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
}
.andra legend {
  font-weight: 600;
  margin-bottom: 4px;
}
.motiveringsfalt {
  display: grid;
  gap: 4px;
}
.motiveringsfalt textarea {
  font: inherit;
  padding: 6px 8px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink);
}
.knappar {
  display: flex;
  gap: 8px;
}
.knapp {
  font: inherit;
  font-size: 13px;
  padding: 6px 14px;
  border-radius: var(--radius);
  border: 1px solid var(--line);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.knapp.primar {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--surface);
}
.knapp:disabled {
  opacity: 0.6;
  cursor: default;
}
.fel {
  color: var(--status-critical);
}
</style>
