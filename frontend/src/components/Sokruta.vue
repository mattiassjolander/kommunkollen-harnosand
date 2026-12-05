<script setup lang="ts">
// Sökrutan i sidhuvudet (#142, #251). Den leder till sidan Sök, där träffarna visas, och föreslår sidor medan man
// skriver (#246, Sokfalt). Snabbtangenten / sätter fokus i rutan. På sidan Sök visas den inte, eftersom sidans
// egen ruta har fokus där (App.vue).
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Sokfalt from './Sokfalt.vue'

const ID = 'sokruta-falt'
const router = useRouter()
const text = ref('')

function sok() {
  const q = text.value.trim()
  if (q.length < 2) return
  router.push({ path: '/sok', query: { q } })
}

/** Står fokus i något man skriver i? Då är / ett tecken, inte en snabbtangent. */
function skriver(el: EventTarget | null): boolean {
  if (!(el instanceof HTMLElement)) return false
  if (el.isContentEditable) return true
  if (el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement) return true
  if (el instanceof HTMLInputElement)
    return !['button', 'checkbox', 'radio', 'submit', 'reset', 'range', 'color', 'file'].includes(el.type)
  return false
}

function snabbtangent(e: KeyboardEvent) {
  if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return
  if (skriver(e.target) || skriver(document.activeElement)) return
  const falt = document.getElementById(ID) as HTMLInputElement | null
  if (!falt) return
  e.preventDefault()
  falt.focus()
  falt.select()
}

onMounted(() => document.addEventListener('keydown', snabbtangent))
onBeforeUnmount(() => document.removeEventListener('keydown', snabbtangent))
</script>

<template>
  <form class="sokruta" role="search" aria-label="Sök på plattformen" @submit.prevent="sok">
    <Sokfalt
      :id="ID"
      v-model="text"
      etikett="Sök"
      placeholder="Sök i protokoll, ärenden, ledamöter …"
      testid="sokruta"
      snabbtangent="/"
    />
    <button type="submit" class="skicka" aria-label="Sök" data-testid="sokruta-knapp">
      <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true" focusable="false">
        <circle cx="8.5" cy="8.5" r="5.75" fill="none" stroke="currentColor" stroke-width="2" />
        <path d="M13 13l4.5 4.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
      </svg>
    </button>
    <kbd v-if="!text" class="tangent" aria-hidden="true" title="Tryck / för att söka">/</kbd>
  </form>
</template>

<style scoped>
/* Ett vitt fält mot det blå sidhuvudet, med förstoringsglaset i fältet (design.md, Sidhuvudet). */
.sokruta {
  position: relative;
  display: flex;
  flex: 1 1 320px;
  max-width: 560px;
  min-width: 0;
}
.sokruta :deep(input) {
  flex: 1;
  min-width: 0;
  height: 36px;
  padding: 0 36px 0 38px;
  border: 1px solid var(--sokfalt);
  border-radius: var(--radius);
  background: var(--sokfalt);
  color: var(--sokfalt-ink);
  font: inherit;
  font-size: 14px;
}
.sokruta :deep(input::placeholder) {
  color: var(--sokfalt-ink-muted);
  opacity: 1;
}
.sokruta :deep(input:focus-visible) {
  outline: 2px solid var(--sidhuvud-ink);
  outline-offset: 2px;
}
.skicka {
  position: absolute;
  left: 2px;
  top: 2px;
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  border-radius: var(--radius);
  background: none;
  color: var(--sokfalt-ink-muted);
  cursor: pointer;
}
.skicka:hover {
  color: var(--sokfalt-ink);
}
.skicka:focus-visible {
  outline: 2px solid var(--sokfalt-ink);
  outline-offset: -2px;
}
.tangent {
  position: absolute;
  right: 8px;
  top: 50%;
  transform: translateY(-50%);
  min-width: 20px;
  padding: 0 5px;
  border: 1px solid var(--sokfalt-ink-muted);
  border-radius: 4px;
  color: var(--sokfalt-ink-muted);
  font: inherit;
  font-size: 12px;
  line-height: 18px;
  text-align: center;
  pointer-events: none;
}
.sokruta:focus-within .tangent {
  display: none;
}
/* Smal skärm: fältet är 44 px högt och sökknappen 40 px (#261). Texten är 16 px (tokens.css). */
@media (max-width: 900px) {
  .tangent {
    display: none;
  }
  .sokruta :deep(input) {
    height: 44px;
    padding-left: 44px;
  }
  .skicka {
    width: 40px;
    height: 40px;
  }
}
</style>
