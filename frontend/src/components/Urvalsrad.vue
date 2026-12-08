<script setup lang="ts">
// Raden "Visar: Kommunstyrelsen, Skolnämnden · Visa allt" (#307) överst på Översikten, i Nytt sedan senast, i
// kalendern och i notispanelen, när den inloggade följer några organ. Visa allt gäller bara för stunden och ändrar
// inte valet på sidan Mitt konto. Utan följda organ visas ingen rad.
import { computed, onMounted } from 'vue'
import { foljda, hamtaOrganlista, organnamn, visaAllt } from '../lasarval'

const emit = defineEmits<{ andrad: [] }>()

const namn = computed(() => foljda.value.map(organnamn).join(', '))

function vaxla() {
  visaAllt.value = !visaAllt.value
  emit('andrad')
}

onMounted(() => void hamtaOrganlista())
</script>

<template>
  <p v-if="foljda.length" class="urvalsrad" data-testid="urvalsrad">
    <template v-if="visaAllt">
      <span data-testid="urval">Visar: alla organ</span> ·
      <button type="button" class="lanknapp" data-testid="visa-mina" @click="vaxla">Visa bara {{ namn }}</button>
    </template>
    <template v-else>
      <span data-testid="urval">Visar: {{ namn }}</span> ·
      <button type="button" class="lanknapp" data-testid="visa-allt" @click="vaxla">Visa allt</button>
    </template>
    <span class="andra">
      · <RouterLink to="/konto#folj-namnder">Ändra på Mitt konto</RouterLink>
    </span>
  </p>
</template>

<style scoped>
.urvalsrad {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 6px;
  margin: 0 0 16px;
  padding: 6px 12px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-left: 3px solid var(--accent);
  border-radius: var(--radius);
  color: var(--ink);
  font-size: 13px;
}
/* En knapp som ser ut som en länk. Klickytan är minst 24 px hög (WCAG 2.5.8). */
.lanknapp {
  font: inherit;
  min-height: 24px;
  padding: 0 2px;
  border: 0;
  background: none;
  color: var(--accent);
  text-decoration: underline;
  cursor: pointer;
}
.lanknapp:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.andra a {
  display: inline-block;
  min-height: 24px;
  line-height: 24px;
}
</style>
