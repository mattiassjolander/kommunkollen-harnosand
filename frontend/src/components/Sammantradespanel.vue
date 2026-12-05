<script setup lang="ts">
// Detaljpanelen för ett sammanträde i kalendern (#269): en popover bredvid sammanträdet på dator och ett blad
// nerifrån på mobil. Panelen är en dialog: fokus flyttas in när den öppnas och stannar i den, Esc, stängknappen
// och ett klick utanför stänger den, och vyn lämnar då tillbaka fokus till sammanträdet.
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import type { Kalenderhandelse } from '../api'
import Sammantradesdetaljer from './Sammantradesdetaljer.vue'

const props = defineProps<{ h: Kalenderhandelse; idag: string; ankare: HTMLElement | null; mobil: boolean }>()
const emit = defineEmits<{ stang: [] }>()

const panel = ref<HTMLElement | null>(null)
const lage = ref<{ top: string; left: string } | null>(null)
const BREDD = 340
const MARGINAL = 8

function placera() {
  if (props.mobil || !props.ankare || !panel.value || !props.ankare.isConnected) {
    lage.value = null
    return
  }
  const a = props.ankare.getBoundingClientRect()
  const hojd = panel.value.offsetHeight
  let left = a.right + MARGINAL
  if (left + BREDD > window.innerWidth - MARGINAL) left = a.left - BREDD - MARGINAL
  left = Math.max(MARGINAL, Math.min(left, window.innerWidth - BREDD - MARGINAL))
  const top = Math.max(MARGINAL, Math.min(a.top, window.innerHeight - hojd - MARGINAL))
  lage.value = { top: `${top}px`, left: `${left}px` }
}

function tangent(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.preventDefault()
    emit('stang')
    return
  }
  if (e.key !== 'Tab' || !panel.value) return
  const fokuserbara = [...panel.value.querySelectorAll<HTMLElement>('a[href], button:not([disabled])')]
  if (!fokuserbara.length) return
  const [forsta, sista] = [fokuserbara[0], fokuserbara.at(-1)!]
  if (e.shiftKey && (document.activeElement === forsta || document.activeElement === panel.value)) {
    e.preventDefault()
    sista.focus()
  } else if (!e.shiftKey && document.activeElement === sista) {
    e.preventDefault()
    forsta.focus()
  }
}

onMounted(async () => {
  await nextTick()
  placera()
  panel.value?.focus()
  window.addEventListener('resize', placera)
  window.addEventListener('scroll', placera, true)
})
onUnmounted(() => {
  window.removeEventListener('resize', placera)
  window.removeEventListener('scroll', placera, true)
})
watch(
  () => [props.h.id, props.ankare, props.mobil],
  async () => {
    await nextTick()
    placera()
    panel.value?.focus()
  },
)
</script>

<template>
  <div class="bakgrund" :class="{ mobil }" data-testid="panelbakgrund" @click="emit('stang')" />
  <div
    ref="panel"
    class="panel"
    :class="{ mobil, flytande: !mobil, placerad: !!lage }"
    :style="lage ?? undefined"
    role="dialog"
    aria-modal="true"
    aria-labelledby="panel-rubrik"
    tabindex="-1"
    data-testid="detaljpanel"
    :data-id="h.id"
    @keydown="tangent"
  >
    <button type="button" class="stang" aria-label="Stäng" data-testid="stang-panel" @click="emit('stang')">×</button>
    <Sammantradesdetaljer :h="h" :idag="idag" rubrik-id="panel-rubrik" />
  </div>
</template>

<style scoped>
.bakgrund {
  position: fixed;
  inset: 0;
  z-index: 40;
}
.bakgrund.mobil {
  background: rgb(0 0 0 / 0.35);
}
.panel {
  position: fixed;
  z-index: 41;
  background: var(--surface-raised);
  color: var(--ink);
  border: 1px solid var(--line-strong);
  box-shadow: 0 6px 24px rgb(0 0 0 / 0.18);
  padding: 16px 16px 14px;
  overflow: auto;
}
.panel:focus {
  outline: none;
}
.panel:focus-visible {
  outline: 2px solid var(--accent);
}
.flytande {
  width: 340px;
  max-height: calc(100vh - 16px);
  border-radius: var(--radius);
  /* Utan ankare, till exempel när sammanträdet inte syns i vyn: mitt i fönstret. */
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
}
.placerad {
  transform: none;
}
.mobil {
  left: 0;
  right: 0;
  bottom: 0;
  max-height: 80vh;
  border-radius: var(--radius) var(--radius) 0 0;
  padding-bottom: calc(16px + env(safe-area-inset-bottom));
}
.stang {
  float: right;
  font: inherit;
  font-size: 20px;
  line-height: 1;
  width: 32px;
  height: 32px;
  margin: -8px -8px 0 8px;
  border: none;
  border-radius: var(--radius);
  background: none;
  color: var(--ink-secondary);
  cursor: pointer;
}
.stang:hover {
  background: var(--accent-wash);
  color: var(--ink);
}
</style>
