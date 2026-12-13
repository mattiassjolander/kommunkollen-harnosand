<script setup lang="ts">
// Redaktionens vy över analyserna av revisionens granskningar (#337). Skillen harnosandskollen-revision läser in dem som
// utkast. En utgivare som inte läst in analysen granskar och publicerar den som en helhet, eller avvisar den. Analyser
// vars dokument har ändrats står överst tills en redaktör har tagit ställning.
import { computed, inject, reactive, ref, type Ref } from 'vue'
import {
  Andrad,
  EjInloggad,
  aterkallaRevisionsanalys,
  avvisaRevisionsanalys,
  granskaRevisionsanalys,
  hamtaRevisionsanalyser,
  publiceraRevisionsanalys,
  taStallningTillRevisionsanalys,
  type Jag,
  type Redaktionsanalys,
} from '../../api'
import Rekommendationer from '../../components/Rekommendationer.vue'
import Revisionsbedomning from '../../components/Revisionsbedomning.vue'
import { datum } from '../../format'

const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const arRedaktor = computed(() => jag.value?.roller.includes('redaktor') ?? false)
const arUtgivare = computed(() => jag.value?.roller.includes('utgivare') ?? false)

const v = ref<{ analyser: Redaktionsanalys[]; andrade: Redaktionsanalys[] } | null>(null)
const fel = ref<string | null>(null)

async function ladda() {
  fel.value = null
  try {
    v.value = await hamtaRevisionsanalyser()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  }
}
ladda()

const GRANSKNING: Record<string, string> = {
  utkast: 'Utkast',
  granskad: 'Granskad',
  publicerad: 'Publicerad',
  avvisad: 'Avvisad',
  aterkallad: 'Återkallad',
  ersatt: 'Ersatt av en nyare analys',
}
const GALLER = ['utkast', 'granskad', 'publicerad']
const galler = computed(() => v.value?.analyser.filter((a) => GALLER.includes(a.granskning)) ?? [])
const tidigare = computed(() => v.value?.analyser.filter((a) => !GALLER.includes(a.granskning)) ?? [])

const egen = (a: Redaktionsanalys) => !!jag.value && a.redaktorer.includes(jag.value.epost)
const motivering = reactive<Record<number, string>>({})
const sparar = ref<number | null>(null)
const atgardsfel = reactive<Record<number, string>>({})

// Har uppgiften ändrats sedan den hämtades visas den nya versionen, och knappen gäller därefter den (#330).
async function utfor(a: Redaktionsanalys, steg: () => Promise<unknown>) {
  sparar.value = a.id
  delete atgardsfel[a.id]
  try {
    await steg()
    delete motivering[a.id]
    await ladda()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    if (e instanceof Andrad) await ladda()
    atgardsfel[a.id] = e instanceof Error ? e.message : String(e)
  } finally {
    sparar.value = null
  }
}
const avsluta = (a: Redaktionsanalys) =>
  utfor(a, () => (a.granskning === 'publicerad' ? aterkallaRevisionsanalys : avvisaRevisionsanalys)(a, motivering[a.id]))
</script>

<template>
  <header class="vyhuvud">
    <h1>Revisionen</h1>
    <p class="ingress">
      Revisionens bedömning och rekommendationer, och vad organen har svarat och gjort. Skillen läser in analyserna med
      ordagranna citat och källor. En utgivare som inte har läst in analysen granskar och publicerar den, eller avvisar
      den. Formatet står i docs/revision.md. Det publicerade finns under
      <RouterLink to="/politik/revision">Revision</RouterLink>.
    </p>
  </header>

  <p v-if="fel" class="fel">Kunde inte hämta uppgifter: {{ fel }}</p>
  <p v-else-if="!v">Hämtar uppgifter…</p>
  <template v-else>
    <section v-if="v.andrade.length" class="kort" aria-labelledby="andrade-rubrik" data-testid="andrade">
      <h2 id="andrade-rubrik">Dokumentet har ändrats</h2>
      <p class="not">
        En rapport eller ett svar som analysen citerar har fått en ny version. Läs den nya versionen. Står citaten kvar
        och håller analysen, ta ställning så att märkningen tas bort. Annars kör skillen för granskningen igen.
      </p>
      <ul class="rader">
        <li v-for="a in v.andrade" :key="a.id">
          <RouterLink :to="`/politik/revision/${a.om.id}`">{{ a.om.titel }} ({{ a.om.ar }})</RouterLink>,
          ändrad {{ datum(a.dokument_andrat) }}
          <button v-if="arRedaktor" type="button" :disabled="sparar === a.id" data-testid="ta-stallning"
                  @click="utfor(a, () => taStallningTillRevisionsanalys(a.id))">
            Håller fortfarande
          </button>
        </li>
      </ul>
    </section>

    <p v-if="!galler.length" class="ingress" data-testid="tomt">Inga analyser är inlästa än.</p>
    <section v-for="a in galler" :key="a.id" class="kort" :aria-labelledby="`analys-${a.id}`" data-testid="revisionsanalys">
      <h2 :id="`analys-${a.id}`">{{ a.om.titel }}</h2>
      <p class="not" data-testid="granskning">
        {{ GRANSKNING[a.granskning] }} · Inläst {{ datum(a.skapad) }} av {{ a.redaktorer.join(', ') }}
        <template v-if="a.granskad_av"> · Granskad av {{ a.granskad_av }}</template>
        <template v-if="a.publicerad_av"> · Publicerad av {{ a.publicerad_av }}</template>
        · <RouterLink :to="`/politik/revision/${a.om.id}`">Granskningens sida</RouterLink>
      </p>
      <Revisionsbedomning :a="a" />
      <details class="rek" :open="a.granskning !== 'publicerad'">
        <summary>{{ a.rekommendationer.length === 1 ? '1 rekommendation' : `${a.rekommendationer.length} rekommendationer` }}</summary>
        <Rekommendationer :a="a" />
      </details>

      <div v-if="arUtgivare" class="atgarder">
        <template v-if="a.granskning !== 'publicerad'">
          <span v-if="egen(a)" class="not">Du har läst in analysen och kan inte själv godkänna den.</span>
          <button v-else-if="a.granskning === 'utkast'" type="button" :disabled="sparar === a.id" data-testid="granska"
                  @click="utfor(a, () => granskaRevisionsanalys(a))">
            Granskad
          </button>
          <button v-else type="button" :disabled="sparar === a.id" data-testid="publicera"
                  @click="utfor(a, () => publiceraRevisionsanalys(a))">
            Publicera
          </button>
        </template>
        <button v-if="motivering[a.id] === undefined" type="button" data-testid="avvisa" @click="motivering[a.id] = ''">
          {{ a.granskning === 'publicerad' ? 'Återkalla' : 'Avvisa' }}
        </button>
      </div>
      <form v-if="motivering[a.id] !== undefined" class="atgarder" @submit.prevent="avsluta(a)">
        <label class="bred">
          Motivering
          <input v-model="motivering[a.id]" type="text" data-testid="motivering" />
        </label>
        <button type="submit" :disabled="sparar === a.id">{{ a.granskning === 'publicerad' ? 'Återkalla' : 'Avvisa' }}</button>
        <button type="button" @click="delete motivering[a.id]">Avbryt</button>
      </form>
      <p v-if="atgardsfel[a.id]" class="fel" role="alert" data-testid="stegfel">{{ atgardsfel[a.id] }}</p>
    </section>

    <section v-if="tidigare.length" class="kort" aria-labelledby="tidigare-rubrik" data-testid="tidigare">
      <h2 id="tidigare-rubrik">Tidigare analyser</h2>
      <ul class="rader">
        <li v-for="a in tidigare" :key="a.id">
          {{ a.om.titel }}: {{ GRANSKNING[a.granskning] }}, inläst {{ datum(a.skapad) }}.
          <template v-if="a.avvisning || a.aterkallelse">Motivering: {{ a.avvisning ?? a.aterkallelse }}</template>
        </li>
      </ul>
    </section>
  </template>
</template>

<style scoped>
.vyhuvud {
  margin-bottom: 16px;
}
.ingress {
  color: var(--ink-secondary);
  max-width: 70ch;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
}
.kort h2 {
  margin-bottom: 4px;
}
.rek {
  margin-top: 16px;
}
.rek > summary {
  padding: 4px 0;
  margin-bottom: 8px;
  font-weight: 600;
  cursor: pointer;
}
.rader {
  margin: 8px 0 0;
  padding-left: 20px;
  font-size: 13px;
}
.rader li + li {
  margin-top: 8px;
}
.atgarder {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: flex-end;
  margin-top: 16px;
  font-size: 13px;
}
.atgarder label {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.bred {
  flex: 1 1 240px;
}
.not {
  color: var(--ink-muted);
  font-size: 13px;
  margin: 0 0 16px;
}
.atgarder .not {
  margin: 0;
}
.fel {
  color: var(--status-critical);
}
@media (max-width: 600px) {
  .kort {
    padding: 16px;
  }
}
</style>
