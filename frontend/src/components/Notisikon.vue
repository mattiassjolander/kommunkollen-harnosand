<script setup lang="ts">
// Notisikonen i sidhuvudet (#258): Nytt sedan senast för den som är inloggad. En klocka med antalet nya saker, och
// en panel med grupperna, de senaste posterna och länken till vyn /nytt. Panelen beter sig som statuspanelen:
// den stängs med Esc (fokus går tillbaka till ikonen), vid klick utanför och när man byter sida, och bara en av
// sidhuvudets paneler är öppen åt gången. Att öppna panelen nollställer inget, bara "Rensa alla" gör det.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { datumTid } from '../format'
import { antalNytt, forled, kortAntal, panelensNytt, rensaAllt, RUBRIK, uppdateraNytt } from '../nytt'
import { oppenPanel } from '../sidhuvudpanel'
import Urvalsrad from './Urvalsrad.vue'

const oppen = ref(false)
const rensar = ref(false)
const fel = ref('')
const rot = ref<HTMLElement | null>(null)
const knapp = ref<HTMLButtonElement | null>(null)
const route = useRoute()

const etikett = computed(() =>
  antalNytt.value ? `Nytt sedan senast: ${antalNytt.value} nya` : 'Nytt sedan senast: inget nytt',
)

function vaxla() {
  oppen.value = !oppen.value
  // Antalet hämtas om när panelen öppnas, inte i bakgrunden.
  if (oppen.value) void uppdateraNytt()
}
function stang(aterstall: boolean) {
  if (!oppen.value) return
  oppen.value = false
  if (aterstall) void nextTick(() => knapp.value?.focus())
}
watch(oppen, (o) => {
  if (o) oppenPanel.value = 'nytt'
  else if (oppenPanel.value === 'nytt') oppenPanel.value = null
})
watch(oppenPanel, (p) => {
  if (p !== 'nytt') stang(false)
})
function tangent(e: KeyboardEvent) {
  if (e.key === 'Escape' && oppen.value) {
    e.stopPropagation()
    stang(true)
  }
}
function klick(e: PointerEvent) {
  if (oppen.value && rot.value && !rot.value.contains(e.target as Node)) stang(false)
}
watch(
  () => route.path,
  () => stang(false),
)

async function rensa() {
  rensar.value = true
  fel.value = ''
  try {
    await rensaAllt()
    stang(true)
  } catch {
    fel.value = 'Det gick inte att rensa. Försök igen.'
  } finally {
    rensar.value = false
  }
}

onMounted(() => {
  document.addEventListener('keydown', tangent)
  document.addEventListener('pointerdown', klick)
  void uppdateraNytt()
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', tangent)
  document.removeEventListener('pointerdown', klick)
})
</script>

<template>
  <div ref="rot" class="notis" data-testid="notis">
    <button
      ref="knapp"
      type="button"
      class="notisknapp"
      aria-controls="notis-panel"
      :aria-expanded="oppen"
      :aria-label="etikett"
      title="Nytt sedan senast"
      data-testid="notisknapp"
      @click="vaxla"
    >
      <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true" focusable="false">
        <path
          d="M10 2.5a5 5 0 0 0-5 5v3.2L3.5 13.5h13L15 10.7V7.5a5 5 0 0 0-5-5z"
          fill="none"
          stroke="currentColor"
          stroke-width="1.75"
          stroke-linejoin="round"
        />
        <path d="M8 16a2 2 0 0 0 4 0" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" />
      </svg>
      <span v-if="antalNytt" class="siffra tal" aria-hidden="true" data-testid="notisantal">{{
        kortAntal(antalNytt)
      }}</span>
    </button>
    <div
      v-show="oppen"
      id="notis-panel"
      class="panel"
      role="region"
      aria-labelledby="notis-rubrik"
      data-testid="notis-panel"
    >
      <h2 id="notis-rubrik" class="rubrik">Nytt sedan senast</h2>
      <!-- Följda organ (#307): bara de visas, utom med Visa allt. Bevakade ärenden står först, oavsett organ. -->
      <Urvalsrad @andrad="uppdateraNytt" />
      <template v-if="panelensNytt?.grupper.length">
        <p v-if="panelensNytt.sedan" class="sedan">Sedan {{ datumTid(panelensNytt.sedan) }}</p>
        <section
          v-for="g in panelensNytt.grupper"
          :key="g.typ"
          class="grupp"
          :aria-labelledby="`notis-${g.typ}`"
          data-testid="notis-grupp"
          :data-typ="g.typ"
        >
          <h3 :id="`notis-${g.typ}`">
            {{ RUBRIK[g.typ] }} <span class="antal tal" data-testid="notis-gruppantal">{{ g.antal }}</span>
          </h3>
          <ul>
            <li v-for="(p, i) in g.poster" :key="i">
              <span v-if="forled(p)" class="forled">{{ forled(p) }} · </span>
              <RouterLink v-if="p.till" :to="p.till">{{ p.text }}</RouterLink>
              <a v-else-if="p.url" :href="p.url" rel="noopener">{{ p.text }}</a>
              <template v-else>{{ p.text }}</template>
            </li>
          </ul>
        </section>
      </template>
      <p v-else class="inget" data-testid="notis-inget">
        {{ panelensNytt?.sedan ? `Inget nytt sedan ${datumTid(panelensNytt.sedan)}.` : 'Inget nytt.' }}
      </p>
      <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
      <div class="fot">
        <RouterLink to="/nytt" class="lank" data-testid="visa-allt-nytt" @click="stang(false)">Visa allt nytt</RouterLink>
        <button
          v-if="panelensNytt?.grupper.length"
          type="button"
          class="knapp"
          :disabled="rensar"
          data-testid="notis-rensa"
          @click="rensa"
        >
          Rensa alla
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.notis {
  position: relative;
  flex-shrink: 0;
}
/* Samma form som temaknappen bredvid. */
.notisknapp {
  position: relative;
  display: inline-grid;
  place-items: center;
  width: 36px;
  height: 36px;
  padding: 0;
  border: 1px solid currentColor;
  border-radius: var(--radius);
  background: none;
  color: var(--sidhuvud-ink);
  cursor: pointer;
}
.notisknapp:hover,
.notisknapp[aria-expanded='true'] {
  background: rgba(255, 255, 255, 0.12);
}
.notisknapp:focus-visible {
  outline: 2px solid var(--sidhuvud-ink);
  outline-offset: 2px;
}
/* Smal skärm: målstorlek 44 × 44 px på pekskärm (#261). */
@media (max-width: 900px) {
  .notisknapp {
    width: 44px;
    height: 44px;
  }
}
/* Siffran: vit etikett med sidhuvudets blå text. Den bär aldrig betydelsen ensam (aria-label har antalet). */
.siffra {
  position: absolute;
  top: -7px;
  right: -7px;
  min-width: 18px;
  height: 18px;
  padding: 0 4px;
  border-radius: 9px;
  background: var(--sidhuvud-ink);
  color: var(--sidhuvud);
  font-size: 11px;
  font-weight: 600;
  line-height: 18px;
  text-align: center;
}
/* Ett flytande lager med ytans färger, som statuspanelen (design.md, Sidhuvudet). */
.panel {
  --ink: var(--ink-yta);
  --ink-muted: var(--ink-muted-yta);
  --accent: var(--accent-yta);
  position: absolute;
  z-index: 30;
  top: calc(100% + 8px);
  right: 0;
  width: min(380px, calc(100vw - 32px));
  max-height: min(70vh, 640px);
  overflow-y: auto;
  padding: 12px 16px;
  background: var(--surface-raised);
  color: var(--ink);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: var(--shadow-float);
  font-size: 13px;
}
.rubrik {
  font-size: 15px;
}
.sedan,
.inget {
  margin: 2px 0 8px;
  color: var(--ink-muted);
  font-size: 12px;
}
.inget {
  font-size: 13px;
}
.grupp {
  padding: 8px 0;
  border-top: 1px solid var(--line);
}
.grupp h3 {
  font-size: 13px;
  margin-bottom: 2px;
}
.antal {
  display: inline-block;
  min-width: 20px;
  margin-left: 4px;
  padding: 0 6px;
  border-radius: 4px;
  background: var(--accent-wash);
  color: var(--ink);
  font-size: 12px;
  text-align: center;
}
ul {
  margin: 0;
  padding: 0;
  list-style: none;
}
li {
  padding: 2px 0;
}
.forled {
  color: var(--ink-muted);
}
a {
  color: var(--accent);
}
.fot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
}
.knapp {
  font: inherit;
  font-size: 13px;
  padding: 4px 12px;
  border-radius: var(--radius);
  border: 1px solid var(--line-strong);
  background: var(--surface-raised);
  color: var(--ink);
  cursor: pointer;
}
.knapp:disabled {
  opacity: 0.6;
}
.fel {
  margin: 4px 0 0;
  color: var(--status-critical);
}
</style>
