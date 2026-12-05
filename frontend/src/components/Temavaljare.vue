<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

/*
 * Byter mellan ljust och mörkt läge. Utan eget val följer sidan systemets inställning.
 * Valet sparas i webbläsaren och sätts som data-theme på <html> (se tokens.css).
 * index.html sätter samma attribut innan sidan ritas, så att den inte blinkar till.
 */
type Tema = 'ljust' | 'morkt'
const NYCKEL = 'kommunkollen-tema'

const systemMorkt = window.matchMedia('(prefers-color-scheme: dark)')
const sparat = ref<Tema | null>(lasSparat())
const systemetArMorkt = ref(systemMorkt.matches)

const tema = computed<Tema>(() => sparat.value ?? (systemetArMorkt.value ? 'morkt' : 'ljust'))

function lasSparat(): Tema | null {
  try {
    const v = localStorage.getItem(NYCKEL)
    return v === 'ljust' || v === 'morkt' ? v : null
  } catch {
    return null
  }
}

function satt(nytt: Tema) {
  sparat.value = nytt
  document.documentElement.dataset.theme = nytt === 'morkt' ? 'dark' : 'light'
  try {
    localStorage.setItem(NYCKEL, nytt)
  } catch {
    // Valet gäller då bara tills sidan laddas om.
  }
}

const etikett = computed(() => (tema.value === 'morkt' ? 'Byt till ljust läge' : 'Byt till mörkt läge'))

function vaxla() {
  satt(tema.value === 'morkt' ? 'ljust' : 'morkt')
}

function systemetAndrades(e: MediaQueryListEvent) {
  systemetArMorkt.value = e.matches
}

onMounted(() => systemMorkt.addEventListener('change', systemetAndrades))
onBeforeUnmount(() => systemMorkt.removeEventListener('change', systemetAndrades))
</script>

<template>
  <!-- Bara en ikon (#251): månen byter till mörkt läge, solen till ljust. Namnet står i aria-label och tooltip. -->
  <button
    type="button"
    class="temaknapp"
    data-testid="temavaljare"
    :data-tema="tema"
    :aria-label="etikett"
    :title="etikett"
    @click="vaxla"
  >
    <svg v-if="tema === 'morkt'" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true" focusable="false">
      <circle cx="10" cy="10" r="3.75" fill="none" stroke="currentColor" stroke-width="1.75" />
      <path
        d="M10 1.5v2.25M10 16.25v2.25M1.5 10h2.25M16.25 10h2.25M4 4l1.6 1.6M14.4 14.4L16 16M4 16l1.6-1.6M14.4 5.6L16 4"
        stroke="currentColor"
        stroke-width="1.75"
        stroke-linecap="round"
      />
    </svg>
    <svg v-else viewBox="0 0 20 20" width="18" height="18" aria-hidden="true" focusable="false">
      <path
        d="M16.5 12.2A7 7 0 0 1 7.8 3.5a7 7 0 1 0 8.7 8.7z"
        fill="none"
        stroke="currentColor"
        stroke-width="1.75"
        stroke-linejoin="round"
      />
    </svg>
  </button>
</template>

<style scoped>
.temaknapp {
  display: inline-grid;
  place-items: center;
  width: 36px;
  height: 36px;
  padding: 0;
  border: 1px solid currentColor;
  border-radius: var(--radius);
  background: none;
  color: inherit;
  cursor: pointer;
  flex-shrink: 0;
}
.temaknapp:hover {
  background: rgba(255, 255, 255, 0.12);
}
.temaknapp:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 2px;
}
/* Smal skärm: målstorlek 44 × 44 px på pekskärm (#261). */
@media (max-width: 900px) {
  .temaknapp {
    width: 44px;
    height: 44px;
  }
}
</style>
