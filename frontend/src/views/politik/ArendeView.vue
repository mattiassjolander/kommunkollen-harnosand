<script setup lang="ts">
// Ärendespårning (vy 8): ärendets väg genom organen i tidsordning, med kopplingarna mellan
// behandlingarna (ADR-0003). Den som är inloggad kan bevaka ärendet (#307): nytt i ärendet visas då i gruppen
// Bevakade ärenden i Nytt sedan senast. Ärendet pekas ut med sina diarienummer.
import { computed, inject, ref, watch, type Ref } from 'vue'
import Artikellankar from '../../components/Artikellankar.vue'
import AttSatser from '../../components/AttSatser.vue'
import { useRoute } from 'vue-router'
import {
  bevakaArende,
  EjInloggad,
  hamtaArende,
  Saknas,
  slutaBevakaArende,
  type Arende,
  type Jag,
  type Koppling,
} from '../../api'
import { uppdateraNytt } from '../../nytt'
import { sammantradesdatum } from '../../format'
import Kallelsemarkering from '../../components/Kallelsemarkering.vue'
import Kopplingsmarkering from '../../components/Kopplingsmarkering.vue'
import Tolkningsmarkering from '../../components/Tolkningsmarkering.vue'
import Markningar from '../../components/Markningar.vue'

const route = useRoute()
const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const arRedaktor = computed(() => jag.value?.roller.includes('redaktor') ?? false)

/** Redaktörens väg till beslutet om en koppling, för att se historiken eller ändra det (#77). */
function beslutslank(k: Koppling) {
  return { path: '/redaktion/kopplingar', query: { ...(k.status === 'forslag' ? {} : { status: k.status }), koppling: String(k.id) } }
}

const a = ref<Arende | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

async function ladda() {
  laddar.value = true
  fel.value = null
  try {
    a.value = await hamtaArende(String(route.params.id))
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Saknas ? 'Ärendet finns inte.' : e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
watch(() => route.params.id, ladda, { immediate: true })
// Bevakningen hör till den som är inloggad.
watch(() => jag.value?.epost, () => void ladda())

// Bevaka ärendet (#307)
const bevakar = ref(false)
const bevakningsbesked = ref('')
const bevakningsfel = ref('')
async function vaxlaBevakning() {
  if (!a.value) return
  bevakar.value = true
  bevakningsfel.value = ''
  try {
    if (a.value.bevakas) await slutaBevakaArende(a.value.id)
    else await bevakaArende(a.value.id)
    a.value = { ...a.value, bevakas: !a.value.bevakas }
    bevakningsbesked.value = a.value.bevakas
      ? 'Du bevakar ärendet. Nytt i ärendet visas i Nytt sedan senast.'
      : 'Du bevakar inte längre ärendet.'
    void uppdateraNytt()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    bevakningsfel.value = e instanceof Error ? e.message : 'Det gick inte. Försök igen.'
  } finally {
    bevakar.value = false
  }
}

const lank = (s: { id: number }, paragraf: number) => `/politik/sammantraden/${s.id}/paragraf/${paragraf}`
const nyckel = (s: { id: number }, paragraf: number) => `${s.id}:${paragraf}`

/** Kopplingen som för ärendet till behandlingen, från en tidigare behandling i ärendet. */
const inkommande = computed(() => {
  const ut = new Map<string, Koppling[]>()
  if (!a.value) return ut
  const medlemmar = new Set(a.value.behandlingar.map((b) => nyckel(b.sammantrade, b.paragraf)))
  for (const k of a.value.kopplingar) {
    const till = nyckel(k.till.sammantrade, k.till.paragraf)
    if (medlemmar.has(till) && medlemmar.has(nyckel(k.fran.sammantrade, k.fran.paragraf))) {
      ut.set(till, [...(ut.get(till) ?? []), k])
    }
  }
  return ut
})

/** Förslag och avvisade kopplingar till behandlingar utanför ärendet. */
const ovriga = computed(() =>
  (a.value?.kopplingar ?? []).filter((k) => k.status === 'forslag' || k.status === 'avvisad'),
)
</script>

<template>
  <p v-if="laddar">Hämtar uppgifter…</p>
  <p v-else-if="fel" class="fel">{{ fel }}</p>

  <template v-else-if="a">
    <header class="vyhuvud">
      <p class="overrubrik">Ärende · {{ a.behandlingar.length }} behandlingar</p>
      <h1>{{ a.rubrik || 'Rubrik saknas' }}</h1>
      <p v-if="a.diarienummer.length" class="ingress" data-testid="arende-diarienummer">
        Diarienummer {{ a.diarienummer.join(', ') }}
      </p>
      <div v-if="jag && a.bevakas !== null" class="bevakning" data-testid="arende-bevakning">
        <button
          v-if="a.kan_bevakas"
          type="button"
          class="knapp"
          :class="{ aktiv: a.bevakas }"
          :disabled="bevakar"
          data-testid="bevaka-arendet"
          @click="vaxlaBevakning"
        >
          {{ a.bevakas ? 'Sluta bevaka' : 'Bevaka ärendet' }}
        </button>
        <p v-else class="ingress">Ärendet har inget diarienummer och kan inte bevakas.</p>
        <p class="besked" role="status" data-testid="bevakningsbesked">
          <template v-if="bevakningsbesked">
            {{ bevakningsbesked }} Dina bevakningar finns på <RouterLink to="/konto">Mitt konto</RouterLink>.
          </template>
        </p>
        <p v-if="bevakningsfel" class="fel" role="alert">{{ bevakningsfel }}</p>
      </div>
      <p class="ingress">
        Ett ärende kan få nya diarienummer när det går vidare till ett annat organ. Behandlingarna kopplas ihop via
        diarienummer och via hänvisningar i beslutsunderlaget.
      </p>
      <p v-if="a.markningar.length" class="markningsrad" data-testid="arendets-markningar">
        <Markningar :markningar="a.markningar" />
      </p>
      <p class="markering"><Tolkningsmarkering /></p>
    </header>

    <section class="kort" aria-labelledby="slut-rubrik" data-testid="slutligt-beslut">
      <h2 id="slut-rubrik">Slutligt beslut</h2>
      <template v-if="a.slutligt_beslut">
        <p class="anteckning">
          <RouterLink :to="lank({ id: a.slutligt_beslut.sammantrade_id }, a.slutligt_beslut.paragraf)">
            {{ a.slutligt_beslut.organ.namn }}, {{ sammantradesdatum(a.slutligt_beslut.datum) }} §
            {{ a.slutligt_beslut.paragraf }}
          </RouterLink>
        </p>
        <!-- Punktlista från två att-satser, annars löptext (#296). -->
        <AttSatser class="beslut" data-testid="beslutstext" :inledning="a.slutligt_beslut.inledning"
          :att-satser="a.slutligt_beslut.att_satser" :lista-fran="2" />
      </template>
      <p v-else class="saknas">
        Inget slutligt beslut finns i protokollen än. Det senaste beslutet är ett förslag till ett annat organ.
      </p>
    </section>

    <section class="kort" aria-labelledby="vag-rubrik">
      <h2 id="vag-rubrik">Ärendets väg</h2>
      <ol class="vag" data-testid="arendets-vag">
        <li
          v-for="b in a.behandlingar"
          :key="nyckel(b.sammantrade, b.paragraf)"
          data-testid="vag-behandling"
          :data-organ="b.sammantrade.organ.id"
        >
          <p
            v-for="k in inkommande.get(nyckel(b.sammantrade, b.paragraf)) ?? []"
            :key="k.id"
            class="koppling"
            data-testid="vag-koppling"
          >
            <Kopplingsmarkering :koppling="k" />
            <RouterLink v-if="arRedaktor && k.status !== 'automatisk'" :to="beslutslank(k)" class="beslutslank" data-testid="till-beslut">
              Beslutet
            </RouterLink>
          </p>
          <p class="steg">
            <strong>{{ b.sammantrade.organ.namn }}</strong>
            <span class="anteckning">{{ sammantradesdatum(b.sammantrade.datum) }}</span>
          </p>
          <RouterLink :to="lank(b.sammantrade, b.paragraf)" class="stegrubrik">
            § {{ b.paragraf }} {{ b.rubrik }}
          </RouterLink>
          <Markningar :markningar="b.markningar" class="stegchips" />
          <p v-if="b.diarienummer.length" class="anteckning">
            Diarienummer {{ b.diarienummer.join(', ') }}
            <Kallelsemarkering v-if="b.diarienummer_kallelse" :kalla="b.diarienummer_kallelse" />
          </p>
          <p v-if="b.beslut" class="utdrag">{{ b.beslut }}</p>
        </li>
      </ol>
    </section>

    <Artikellankar :lankar="a.artikellankar ?? []" visa-behandling />

    <section v-if="ovriga.length" class="kort" aria-labelledby="ovr-rubrik" data-testid="ovriga-kopplingar">
      <h2 id="ovr-rubrik">Möjliga kopplingar som inte ingår</h2>
      <p class="ingress">
        Hänvisningar som plattformen inte kunnat koppla säkert. En redaktör bekräftar eller avvisar dem.
      </p>
      <ul class="lista">
        <li v-for="k in ovriga" :key="k.id">
          <RouterLink :to="lank(k.fran.sammantrade, k.fran.paragraf)">
            {{ k.fran.sammantrade.organ.namn }} {{ k.fran.sammantrade.datum }} § {{ k.fran.paragraf }}
          </RouterLink>
          →
          <RouterLink :to="lank(k.till.sammantrade, k.till.paragraf)">
            {{ k.till.sammantrade.organ.namn }} {{ k.till.sammantrade.datum }} § {{ k.till.paragraf }}
          </RouterLink>
          <span class="anteckning"><Kopplingsmarkering :koppling="k" /></span>
          <RouterLink v-if="arRedaktor" :to="beslutslank(k)" class="beslutslank" data-testid="till-beslut">
            {{ k.status === 'forslag' ? 'Besluta' : 'Beslutet' }}
          </RouterLink>
        </li>
      </ul>
    </section>
  </template>
</template>

<style scoped>
.bevakning {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  margin: 12px 0;
}
.bevakning .besked {
  margin: 0;
  font-size: 13px;
  color: var(--ink-secondary);
}
.knapp {
  font: inherit;
  font-size: 13px;
  min-height: 32px;
  padding: 6px 14px;
  border-radius: var(--radius);
  border: 1px solid var(--accent);
  background: var(--surface);
  color: var(--accent);
  cursor: pointer;
}
.knapp.aktiv {
  border-color: var(--line-strong);
  color: var(--ink);
}
.knapp:disabled {
  cursor: progress;
  opacity: 0.7;
}
.markningsrad {
  margin: 8px 0 0;
}
.stegchips {
  margin-left: 8px;
}
.beslutslank {
  font-size: 12px;
  margin-left: 8px;
  color: var(--accent);
}
.vyhuvud {
  margin-bottom: 24px;
}
.overrubrik {
  font-size: 13px;
  color: var(--ink-secondary);
  margin: 0 0 4px;
}
.ingress {
  color: var(--ink-secondary);
  margin: 0 0 4px;
  max-width: 70ch;
}
.markering {
  margin: 12px 0 0;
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
.beslut {
  white-space: pre-line;
  max-width: 80ch;
  margin: 0;
}
.saknas {
  color: var(--ink-muted);
  font-style: italic;
  margin: 0;
}
.anteckning {
  font-size: 12px;
  color: var(--ink-muted);
  margin: 0;
}
.vag {
  list-style: none;
  margin: 0;
  padding: 0 0 0 20px;
  border-left: 2px solid var(--line);
}
.vag li {
  position: relative;
  padding: 0 0 20px;
}
.vag li::before {
  content: '';
  position: absolute;
  left: -27px;
  top: 6px;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--surface);
  border: 2px solid var(--accent);
}
.vag li:last-child {
  padding-bottom: 0;
}
.koppling {
  margin: 0 0 8px;
}
.steg {
  display: flex;
  gap: 8px;
  align-items: baseline;
  margin: 0;
}
.stegrubrik {
  display: block;
  color: var(--accent);
  margin: 2px 0;
}
.utdrag {
  margin: 4px 0 0;
  max-width: 80ch;
  font-size: 13px;
  color: var(--ink-secondary);
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  white-space: pre-line;
}
.lista {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
  font-size: 13px;
}
.lista li {
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
}
.lista a {
  color: var(--accent);
}
.lista .anteckning {
  display: block;
}
.fel {
  color: var(--status-critical);
}
</style>
