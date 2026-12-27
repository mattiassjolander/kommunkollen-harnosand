<script setup lang="ts">
// Rutan överst på Översikten som berättar att Kommunkollen går att lägga på hemskärmen (#375). Bara på mobil, bara för
// inloggade och aldrig i den installerade appen. Stängs den kommer den inte tillbaka på enheten (app-i-mobilen.ts).
import { inject, ref, type Ref } from 'vue'
import type { Jag } from '../api'
import { stangApprutan, useAppruta } from '../app-i-mobilen'

const jag = inject<Ref<Jag | null>>('jag', ref(null))
const visas = useAppruta()

function stang() {
  stangApprutan()
  // Knappen försvinner med rutan, så fokus flyttas till innehållet.
  document.getElementById('innehall')?.focus({ preventScroll: true })
}
</script>

<template>
  <section v-if="jag && visas" class="appruta" aria-labelledby="appruta-rubrik" data-testid="appruta">
    <div class="text">
      <h2 id="appruta-rubrik">Kommunkollen som app</h2>
      <p>Lägg Kommunkollen på hemskärmen och öppna det som en app.</p>
      <RouterLink to="/konto#konto-app" class="lank">Så gör du</RouterLink>
    </div>
    <button type="button" class="stang" aria-label="Stäng rutan om appen" data-testid="stang-apprutan" @click="stang">
      <span aria-hidden="true">✕</span>
    </button>
  </section>
</template>

<style scoped>
.appruta {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  /* Bilden under har -16 px marginal uppåt, så avståndet till den är 16 px. */
  margin-bottom: 32px;
  padding: 4px 4px 4px 16px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-left: 3px solid var(--accent);
  border-radius: var(--radius);
}
.text {
  flex: 1;
  min-width: 0;
  padding-top: 8px;
}
h2 {
  font-size: 15px;
}
p {
  margin: 4px 0 0;
  color: var(--ink-secondary);
}
.lank {
  display: inline-flex;
  align-items: center;
  min-width: 44px;
  min-height: 44px;
}
.stang {
  flex-shrink: 0;
  width: 44px;
  height: 44px;
  border: 0;
  border-radius: var(--radius);
  background: none;
  color: var(--ink);
  font: inherit;
  cursor: pointer;
}
</style>
