<script setup lang="ts">
// Datainsamlingens status i sidhuvudet (#251): en kort rad, och en panel med detaljerna när man klickar.
// Panelen stängs med Esc (fokus går tillbaka till knappen), vid klick utanför och när man byter sida.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { hamtaStatus, type GlobalStatus } from '../api'
import { datumTid, kortDatumTid } from '../format'
import { oppenPanel } from '../sidhuvudpanel'
import StatusMarkering from './StatusMarkering.vue'

const status = ref<GlobalStatus | null>(null)
const fel = ref(false)
const oppen = ref(false)
const rot = ref<HTMLElement | null>(null)
const knapp = ref<HTMLButtonElement | null>(null)
const route = useRoute()

type Lage = 'lyckad' | 'delvis_fel' | 'aldrig'
const kort = computed<{ lage: Lage; text: string }>(() => {
  const s = status.value
  if (!s) return { lage: 'aldrig', text: fel.value ? 'Status saknas' : 'Hämtar status' }
  if (!s.senaste_korning) return { lage: 'aldrig', text: 'Ingen insamling än' }
  if (!s.fullstandigt_uppdaterad) return { lage: 'delvis_fel', text: 'Delvis inaktuell' }
  return { lage: 'lyckad', text: `Uppdaterad ${kortDatumTid(s.senaste_korning.avslutad ?? s.senaste_korning.startad)}` }
})

function vaxla() {
  oppen.value = !oppen.value
}
// Bara en panel i sidhuvudet är öppen åt gången (#258).
watch(oppen, (o) => {
  if (o) oppenPanel.value = 'status'
  else if (oppenPanel.value === 'status') oppenPanel.value = null
})
watch(oppenPanel, (p) => {
  if (p !== 'status') stang(false)
})
function stang(aterstall: boolean) {
  if (!oppen.value) return
  oppen.value = false
  if (aterstall) void nextTick(() => knapp.value?.focus())
}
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

onMounted(async () => {
  document.addEventListener('keydown', tangent)
  document.addEventListener('pointerdown', klick)
  try {
    status.value = await hamtaStatus()
  } catch {
    fel.value = true
  }
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', tangent)
  document.removeEventListener('pointerdown', klick)
})
</script>

<template>
  <div ref="rot" class="indikator" data-testid="statusindikator" :data-lage="kort.lage">
    <button
      ref="knapp"
      type="button"
      class="knapp"
      aria-controls="statusindikator-panel"
      :aria-expanded="oppen"
      data-testid="statusknapp"
      @click="vaxla"
    >
      <span class="dold">Datainsamlingens status: </span>
      <span class="ikon" :class="kort.lage" aria-hidden="true">{{
        kort.lage === 'lyckad' ? '✓' : kort.lage === 'delvis_fel' ? '!' : '–'
      }}</span>
      <span class="statustext">{{ kort.text }}</span>
    </button>
    <div
      v-show="oppen"
      id="statusindikator-panel"
      class="panel"
      role="region"
      aria-label="Datainsamlingens status"
      data-testid="statusindikator-panel"
    >
      <template v-if="status">
        <template v-if="status.senaste_korning">
          <StatusMarkering
            :status="status.fullstandigt_uppdaterad ? 'lyckad' : 'delvis_fel'"
            :text="status.fullstandigt_uppdaterad ? 'Fullständigt uppdaterad' : 'Delvis inaktuell'"
          />
          <dl>
            <div>
              <dt>Senaste insamling</dt>
              <dd>{{ datumTid(status.senaste_korning.avslutad) }}</dd>
            </div>
            <div>
              <dt>Senast lyckad</dt>
              <dd>
                {{ status.senaste_lyckade_korning ? datumTid(status.senaste_lyckade_korning.avslutad) : 'ingen än' }}
              </dd>
            </div>
            <div v-if="status.nasta_korning" data-testid="nasta-korning">
              <dt>Nästa insamling</dt>
              <dd>{{ datumTid(status.nasta_korning) }}</dd>
            </div>
            <div data-testid="statusindikator-kallor">
              <dt>Datakällor</dt>
              <dd>{{ status.kallor_utan_fel }} av {{ status.kallor_kontrollerade }} utan fel</dd>
            </div>
          </dl>
        </template>
        <template v-else>
          <StatusMarkering status="aldrig" text="Ingen insamling har körts än" />
          <dl v-if="status.nasta_korning">
            <div data-testid="nasta-korning">
              <dt>Nästa insamling</dt>
              <dd>{{ datumTid(status.nasta_korning) }}</dd>
            </div>
          </dl>
        </template>
        <RouterLink to="/datakallor" class="lank">Visa datakällor</RouterLink>
      </template>
      <p v-else-if="fel">Uppdateringsstatus kunde inte hämtas.</p>
    </div>
  </div>
</template>

<style scoped>
.indikator {
  position: relative;
  font-size: 13px;
}
.knapp {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  padding: 4px 8px;
  border: 1px solid transparent;
  border-radius: var(--radius);
  background: none;
  color: var(--sidhuvud-ink);
  font: inherit;
  white-space: nowrap;
  cursor: pointer;
}
.knapp:hover,
.knapp[aria-expanded='true'] {
  border-color: var(--sidhuvud-ink);
}
.knapp:focus-visible {
  outline: 2px solid var(--sidhuvud-ink);
  outline-offset: 2px;
}
/* Samma markering som StatusMarkering: färg, ikon och text (design.md). */
.ikon {
  display: inline-grid;
  place-items: center;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  font-size: 11px;
  font-weight: 600;
  line-height: 1;
  color: #ffffff;
}
.ikon.lyckad {
  background: var(--status-good);
}
.ikon.delvis_fel {
  background: var(--status-warning);
  color: #0b0b0b;
}
.ikon.aldrig {
  border: 1px solid var(--sidhuvud-ink);
}
.dold {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
/* Ett flytande lager med ytans färger, inte sidhuvudets vita (design.md, Layout). */
.panel {
  --ink: var(--ink-yta);
  --ink-muted: var(--ink-muted-yta);
  --accent: var(--accent-yta);
  position: absolute;
  z-index: 30;
  top: calc(100% + 8px);
  right: 0;
  width: max-content;
  max-width: min(340px, calc(100vw - 32px));
  padding: 12px 16px;
  background: var(--surface-raised);
  color: var(--ink);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: var(--shadow-float);
}
.panel p {
  margin: 0;
}
dl {
  margin: 8px 0 12px;
  display: grid;
  gap: 4px;
}
dl > div {
  display: grid;
  grid-template-columns: 9.5em 1fr;
  gap: 8px;
}
dt {
  color: var(--ink-muted);
}
dd {
  margin: 0;
  font-variant-numeric: tabular-nums;
}
.lank {
  color: var(--accent);
}
/* Smal skärm: bara ikonen syns, med samma panel. Texten finns kvar för skärmläsare. */
@media (max-width: 900px) {
  .statustext {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
    white-space: nowrap;
  }
  /* Målstorlek 44 × 44 px på pekskärm (#261). */
  .knapp {
    width: 44px;
    height: 44px;
    padding: 0;
    justify-content: center;
  }
}
</style>
