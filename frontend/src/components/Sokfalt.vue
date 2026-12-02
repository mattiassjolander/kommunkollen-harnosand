<script setup lang="ts">
// Sökfältet med sökförslag (#246), i sidhuvudets sökruta och på sidan Sök. Förslagen är genvägar till sidor
// (ledamöter, organ, styrande dokument och ärenden) och filtreras i webbläsaren, så att skrivandet inte ger några
// förfrågningar till servern. Sista raden kör den vanliga sökningen. WAI-ARIA combobox-mönstret: pil upp och pil
// ned flyttar mellan förslagen, Enter öppnar det markerade (utan markering skickas formuläret) och Esc stänger.
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { datum } from '../format'
import { filtrera, gruppera, hamtaForslag, MINSTA_LANGD, type Sokforslag, type Traff } from '../sokforslag'

// snabbtangent: tangenten som sätter fokus i fältet (/ i sidhuvudet, #251), för aria-keyshortcuts.
const props = defineProps<{ id: string; etikett: string; placeholder: string; testid: string; snabbtangent?: string }>()
const text = defineModel<string>({ required: true })

const route = useRoute()
const router = useRouter()
const falt = ref<HTMLInputElement | null>(null)
const lista = ref<Sokforslag[]>([])
// Listan visas, och antalet meddelas, först när förslagen är hämtade: annars skulle den säga "Inga sökförslag".
const begard = ref(false)
const oppen = computed(() => begard.value && lista.value.length > 0)
const aktiv = ref(-1)

const listId = computed(() => `${props.id}-forslag`)
const radId = (i: number) => `${props.id}-forslag-${i}`
const fraga = computed(() => text.value.trim())
const traffar = computed(() => (oppen.value ? filtrera(lista.value, fraga.value) : []))
const grupper = computed(() => {
  let i = 0
  return gruppera(traffar.value).map((g) => ({ ...g, rader: g.traffar.map((t) => ({ t, i: i++ })) }))
})
// Förslagen och sista raden, "Sök på … i allt".
const antalRader = computed(() => traffar.value.length + 1)
const meddelande = computed(() => {
  if (!oppen.value) return ''
  const n = traffar.value.length
  return n === 0 ? 'Inga sökförslag' : n === 1 ? '1 sökförslag' : `${n} sökförslag`
})

async function hamta() {
  if (!lista.value.length) lista.value = await hamtaForslag()
}

function oppna() {
  begard.value = fraga.value.length >= MINSTA_LANGD
  aktiv.value = -1
  void hamta()
}

function stang() {
  begard.value = false
  aktiv.value = -1
}

function valj(i: number) {
  const t = traffar.value[i]
  stang()
  if (t) router.push(t.forslag.lank)
  else falt.value?.form?.requestSubmit()
}

function tangent(e: KeyboardEvent) {
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    if (!oppen.value) {
      oppna()
      if (!oppen.value) return
    }
    e.preventDefault()
    const steg = e.key === 'ArrowDown' ? 1 : -1
    aktiv.value = aktiv.value < 0 && steg < 0 ? antalRader.value - 1 : (aktiv.value + steg + antalRader.value) % antalRader.value
  } else if (e.key === 'Enter') {
    if (oppen.value && aktiv.value >= 0) {
      e.preventDefault()
      valj(aktiv.value)
    } else stang() // formuläret skickas: den vanliga sökningen
  } else if (e.key === 'Escape' && oppen.value) {
    e.preventDefault()
    stang()
  }
}

watch(() => route.fullPath, stang)
// Den markerade raden syns alltid, också när listan skrollar.
watch(aktiv, async (i) => {
  await nextTick()
  if (i >= 0) document.getElementById(radId(i))?.scrollIntoView({ block: 'nearest' })
})

const meta = (t: Traff) => {
  const delar: string[] = []
  if (t.forslag.typ === 'arende') {
    if (!t.diarienummer && t.forslag.diarienummer?.length) delar.push(t.forslag.diarienummer[0])
    if (t.forslag.datum) delar.push(datum(t.forslag.datum))
  }
  return delar.join(' · ')
}
</script>

<template>
  <div class="sokfalt">
    <label class="dold" :for="id">{{ etikett }}</label>
    <input
      :id="id"
      ref="falt"
      v-model="text"
      type="search"
      name="q"
      :placeholder="placeholder"
      autocomplete="off"
      role="combobox"
      aria-autocomplete="list"
      :aria-keyshortcuts="snabbtangent"
      :aria-expanded="oppen"
      :aria-controls="listId"
      :aria-activedescendant="oppen && aktiv >= 0 ? radId(aktiv) : undefined"
      :data-testid="testid"
      @focus="hamta"
      @input="oppna"
      @keydown="tangent"
      @blur="stang"
    />
    <div v-show="oppen" :id="listId" class="forslag" role="listbox" aria-label="Sökförslag" data-testid="sokforslag">
      <div v-for="g in grupper" :key="g.typ" role="group" :aria-labelledby="`${listId}-${g.typ}`">
        <div :id="`${listId}-${g.typ}`" class="grupp">{{ g.namn }}</div>
        <div
          v-for="{ t, i } in g.rader"
          :id="radId(i)"
          :key="t.forslag.lank"
          role="option"
          class="rad"
          :aria-selected="aktiv === i"
          :data-typ="t.forslag.typ"
          data-testid="sokforslag-rad"
          @mousedown.prevent
          @click="valj(i)"
        >
          <span class="rubrik"
            ><template v-for="(d, n) in t.rubrik" :key="n"
              ><mark v-if="d.markerad">{{ d.text }}</mark
              ><template v-else>{{ d.text }}</template></template
            ></span
          >
          <span v-if="t.diarienummer || meta(t)" class="meta">
            <template v-if="t.diarienummer"
              ><template v-for="(d, n) in t.diarienummer" :key="n"
                ><mark v-if="d.markerad">{{ d.text }}</mark
                ><template v-else>{{ d.text }}</template></template
              ><template v-if="meta(t)"> · </template></template
            >{{ meta(t) }}
          </span>
        </div>
      </div>
      <div
        :id="radId(traffar.length)"
        role="option"
        class="rad alla"
        :aria-selected="aktiv === traffar.length"
        data-testid="sokforslag-alla"
        @mousedown.prevent
        @click="valj(traffar.length)"
      >
        Sök på ”{{ fraga }}” i allt
      </div>
    </div>
    <div class="dold" role="status" aria-live="polite" data-testid="sokforslag-antal">{{ meddelande }}</div>
  </div>
</template>

<style scoped>
.sokfalt {
  position: relative;
  display: flex;
  flex: 1;
  min-width: 0;
}
.sokfalt input {
  flex: 1;
  min-width: 0;
}
.dold {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
/* Ett flytande lager (design.md, Layout): yta, hårlinje och svag skugga. Sidhuvudet byter textfärg och accent,
   så listan använder ytans egna färger. */
.forslag {
  --ink: var(--ink-yta);
  --ink-muted: var(--ink-muted-yta);
  --accent: var(--accent-yta);
  position: absolute;
  z-index: 20;
  top: calc(100% + 4px);
  left: 0;
  width: max(100%, min(440px, calc(100vw - 32px)));
  max-height: min(480px, 70vh);
  overflow-y: auto;
  padding: 4px 0;
  background: var(--surface-raised);
  color: var(--ink);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: var(--shadow-float);
  font-size: 13px;
  text-align: left;
}
.grupp {
  padding: 8px 12px 4px;
  font-size: 12px;
  color: var(--ink-muted);
}
.rad {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 6px 12px;
  cursor: pointer;
}
.rad:hover,
.rad[aria-selected='true'] {
  background: var(--accent-wash);
}
.rad[aria-selected='true'] {
  box-shadow: inset 3px 0 0 var(--accent);
}
.meta {
  font-size: 12px;
  color: var(--ink-muted);
  font-variant-numeric: tabular-nums;
}
.alla {
  margin-top: 4px;
  border-top: 1px solid var(--line);
  padding-top: 8px;
  color: var(--accent);
}
mark {
  background: none;
  color: inherit;
  font-weight: 600;
}
</style>
