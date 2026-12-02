<script setup lang="ts">
// Lagvarningar (#243): uppgifterna tyder på att något kan avvika från en bestämd paragraf i kommunallagen. Bara för
// redaktionen. Varje varning anger lagrummet, en kort förklaring och uppgifterna den bygger på med länk till
// sammanträdet, paragrafen och protokollsidan. Plattformen gör ingen rättslig bedömning: en redaktör sätter status.
// Filtren speglas i URL:en (design.md, Filter).
import { computed, inject, onMounted, reactive, ref, watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  EjInloggad,
  hamtaLagvarningar,
  sattLagvarningsstatus,
  type Jag,
  type Lagvarning,
  type Lagvarningar,
  type Lagvarningsstatus,
} from '../../api'
import { datum, sammantradesdatum, tal } from '../../format'

const route = useRoute()
const router = useRouter()
const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const arRedaktor = computed(() => jag.value?.roller.includes('redaktor') ?? false)
const behorig = computed(() => !!jag.value?.roller.some((r) => r === 'redaktor' || r === 'utgivare'))

function fraga(namn: string) {
  return computed<string>({
    get: () => (typeof route.query[namn] === 'string' ? (route.query[namn] as string) : ''),
    set: (v) => router.replace({ query: { ...route.query, [namn]: v || undefined } }),
  })
}
const lagrum = fraga('lagrum')
const valtOrgan = fraga('organ')
const status = fraga('status')

const l = ref<Lagvarningar | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

async function ladda() {
  if (!behorig.value) return void (laddar.value = false)
  laddar.value = true
  fel.value = null
  try {
    l.value = await hamtaLagvarningar({ lagrum: lagrum.value, organ: valtOrgan.value, status: status.value })
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
onMounted(ladda)
watch([lagrum, valtOrgan, status, behorig], ladda)

// Redaktörens statusformulär, ett per varning.
const formular = reactive<Record<number, { status: Lagvarningsstatus; datum: string; anteckning: string }>>({})
const sparar = ref<number | null>(null)
const statusfel = reactive<Record<number, string>>({})
function andra(v: Lagvarning) {
  formular[v.id] = { status: v.status, datum: v.statusdatum ?? '', anteckning: v.anteckning ?? '' }
}
async function spara(v: Lagvarning) {
  const f = formular[v.id]
  sparar.value = v.id
  delete statusfel[v.id]
  try {
    Object.assign(v, await sattLagvarningsstatus(v.id, f.status, f.datum, f.anteckning))
    delete formular[v.id]
    await ladda()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    statusfel[v.id] = e instanceof Error ? e.message : String(e)
  } finally {
    sparar.value = null
  }
}
</script>

<template>
  <header class="vyhuvud">
    <h1>Lagvarningar</h1>
    <p class="ingress">
      Uppgifter som tyder på att något kan avvika från en bestämd paragraf i kommunallagen. Kontrollerna är
      regelbaserade och bygger bara på det som plattformen säkert har läst in. En varning är ingen bedömning: den kan
      bero på en ofullständig uppgift, och en redaktör bedömer saken och sätter status. Lagvarningarna visas bara för
      redaktionen.
    </p>
  </header>

  <p v-if="!behorig" class="saknas" data-testid="ej-behorig">Lagvarningar visas bara för redaktörer och utgivare.</p>
  <template v-else>
    <div class="filter" role="group" aria-label="Filter">
      <label>
        Lagrum
        <select v-model="lagrum" data-testid="filter-lagrum">
          <option value="">Alla</option>
          <option v-for="x in l?.lagrum ?? []" :key="x.id" :value="x.id">{{ x.namn }} ({{ tal(x.antal) }})</option>
        </select>
      </label>
      <label>
        Organ
        <select v-model="valtOrgan" data-testid="filter-organ">
          <option value="">Alla organ</option>
          <option v-for="o in l?.organ ?? []" :key="o.id" :value="o.id">{{ o.namn }} ({{ tal(o.antal) }})</option>
        </select>
      </label>
      <label>
        Status
        <select v-model="status" data-testid="filter-status">
          <option value="">Alla</option>
          <option v-for="s in l?.statusar ?? []" :key="s.id" :value="s.id">{{ s.namn }} ({{ tal(s.antal) }})</option>
        </select>
      </label>
    </div>

    <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
    <p v-else-if="laddar && !l">Hämtar lagvarningar…</p>
    <template v-else-if="l">
      <section class="nyckeltal" aria-label="Antal per status">
        <div v-for="s in l.statusar" :key="s.id" class="tal" :data-status="s.id">
          <span class="varde">{{ tal(s.antal) }}</span>
          <span class="etikett">{{ s.namn }}</span>
        </div>
      </section>

      <section class="kort" aria-labelledby="lista-rubrik">
        <h2 id="lista-rubrik">{{ tal(l.varningar.length) }} lagvarningar</h2>
        <p v-if="!l.varningar.length" class="saknas" data-testid="inga">Inga lagvarningar för urvalet.</p>
        <ul v-else class="varningar">
          <li
            v-for="v in l.varningar"
            :id="`lagvarning-${v.id}`"
            :key="v.id"
            data-testid="lagvarning"
            :data-kontroll="v.kontroll"
            :data-status="v.status"
            :class="{ inaktuell: !v.hittas }"
          >
            <div class="rad">
              <span class="lagrum" data-testid="lagrum">{{ v.lagrum.namn }}</span>
              <span class="kontroll">{{ v.kontrollnamn }}</span>
              <span class="status" :data-status="v.status" data-testid="status">
                {{ v.statusdatum ? `${v.statusnamn} ${datum(v.statusdatum)}` : v.statusnamn }}
              </span>
            </div>
            <p class="var">
              <RouterLink v-if="v.sammantrade" :to="`/politik/sammantraden/${v.sammantrade.id}`">
                {{ v.organ.namn }} {{ sammantradesdatum(v.sammantrade.datum) }}
              </RouterLink>
              <span v-else>{{ v.organ.namn }}</span>
              <template v-if="v.sammantrade && v.paragraf !== null">
                ·
                <RouterLink :to="`/politik/sammantraden/${v.sammantrade.id}/paragraf/${v.paragraf}`">
                  {{ v.rubrik ? `§ ${v.paragraf} ${v.rubrik}` : `§ ${v.paragraf}` }}
                </RouterLink>
              </template>
            </p>
            <p class="text" data-testid="text">{{ v.text }}</p>
            <p class="forklaring" data-testid="forklaring">{{ v.forklaring }}</p>
            <div class="underlag">
              <span class="underrubrik">Underlag</span>
              <ul>
                <li v-for="(u, i) in v.underlag" :key="i" data-testid="underlag">
                  {{ u.text }}
                  <template v-if="u.sammantrade">
                    ·
                    <RouterLink
                      :to="
                        u.paragraf !== null
                          ? `/politik/sammantraden/${u.sammantrade.id}/paragraf/${u.paragraf}`
                          : `/politik/sammantraden/${u.sammantrade.id}`
                      "
                    >
                      {{ u.sammantrade.organ.namn }} {{ sammantradesdatum(u.sammantrade.datum) }}
                      <template v-if="u.paragraf !== null">§ {{ u.paragraf }}</template>
                    </RouterLink>
                  </template>
                  <template v-if="u.dokument">
                    ·
                    <a :href="u.dokument" rel="noopener" target="_blank" data-testid="protokollsida">
                      {{ u.sida ? `protokollet, sidan ${u.sida}` : 'protokollet' }}
                    </a>
                  </template>
                  <template v-if="u.till">
                    · <RouterLink :to="u.till">källan</RouterLink>
                  </template>
                </li>
              </ul>
            </div>
            <p v-if="v.anteckning" class="anteckning" data-testid="anteckning">{{ v.anteckning }}</p>
            <p v-if="!v.hittas" class="inaktuelltext">Kontrollen hittar inte längre varningen i uppgifterna.</p>

            <template v-if="arRedaktor">
              <button v-if="!formular[v.id]" type="button" class="lank" data-testid="andra-status" @click="andra(v)">
                Ändra status
              </button>
              <form v-else class="statusformular" @submit.prevent="spara(v)">
                <label>
                  Status
                  <select v-model="formular[v.id].status" data-testid="ny-status">
                    <option v-for="st in l.statusar" :key="st.id" :value="st.id">{{ st.namn }}</option>
                  </select>
                </label>
                <label>
                  Datum
                  <input v-model="formular[v.id].datum" type="date" data-testid="statusdatum" />
                </label>
                <label class="bred">
                  Anteckning
                  <input v-model="formular[v.id].anteckning" type="text" data-testid="ny-anteckning" />
                </label>
                <button type="submit" :disabled="sparar === v.id" data-testid="spara-status">Spara</button>
                <button type="button" class="lank" @click="delete formular[v.id]">Avbryt</button>
                <p v-if="statusfel[v.id]" class="fel" role="alert">{{ statusfel[v.id] }}</p>
              </form>
            </template>
          </li>
        </ul>
      </section>
    </template>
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
.filter label,
.statusformular label {
  display: grid;
  gap: 4px;
  font-size: 13px;
  color: var(--ink-secondary);
}
.filter select,
.statusformular select,
.statusformular input {
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 6px 8px;
}
.nyckeltal {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}
.tal {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 12px 16px;
  display: grid;
  gap: 2px;
}
.tal .varde {
  font-size: 24px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.tal .etikett {
  font-size: 13px;
  color: var(--ink);
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px 24px;
  margin-bottom: 16px;
}
.kort h2 {
  font-size: 15px;
  margin: 0 0 8px;
}
.varningar {
  list-style: none;
  padding: 0;
  margin: 0;
  font-size: 13px;
  color: var(--ink-secondary);
}
.varningar > li {
  padding: 12px 0 12px 12px;
  border-left: 2px solid var(--line);
  margin-bottom: 8px;
}
.varningar > li.inaktuell {
  opacity: 0.75;
}
.rad {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 10px;
  align-items: baseline;
}
.lagrum,
.kontroll {
  color: var(--ink);
  font-weight: 600;
}
.status {
  font-size: 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
  color: var(--ink-secondary);
}
.status[data-status='avvikelse'],
.status[data-status='anmald'] {
  border-color: var(--accent);
  color: var(--ink);
}
.var,
.text,
.forklaring {
  margin: 4px 0 0;
}
.text {
  color: var(--ink);
}
.forklaring {
  font-size: 12px;
}
.underlag {
  margin-top: 6px;
  font-size: 12px;
}
.underlag ul {
  margin: 2px 0 0;
  padding-left: 18px;
}
.underrubrik {
  color: var(--ink-muted);
}
.anteckning,
.inaktuelltext {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.statusformular {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  align-items: end;
  margin-top: 8px;
}
.statusformular .bred {
  flex: 1 1 240px;
}
.statusformular .fel {
  flex-basis: 100%;
  margin: 0;
}
button {
  font: inherit;
  font-size: 13px;
  padding: 6px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
button.lank {
  border: none;
  background: none;
  padding: 0;
  color: var(--accent);
  margin-top: 4px;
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
</style>
