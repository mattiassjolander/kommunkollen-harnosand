<script setup lang="ts">
// Filter på märkning (#162): en lista med märkningarna, med antal när de är kända. Etiketten och listan följer
// filterraden den står i (#174), så klassen heter inte .filter och listan ärver teckenstorleken.
// Valet Har tidningsartiklar (#273) är inte en märkning ur protokollet. Det står i en egen grupp, "Tillagt av
// redaktionen", och har värdet `tidningsartiklar` i URL:en.
import { computed } from 'vue'
import { MARKNINGAR, TIDNINGSARTIKLAR, type Markningsid } from '../api'

const props = defineProps<{
  modelValue: string
  /** Antal per märkning. Utan antal visas alla märkningar som går att välja. */
  antal?: Partial<Record<Markningsid, number>>
  /** Ta med märkningarna som bara finns på ärenden. */
  arenden?: boolean
  /** Antal med tidningsartiklar. Utan det finns inte valet Har tidningsartiklar. */
  tidningsartiklar?: number
}>()
const emit = defineEmits<{ 'update:modelValue': [string] }>()

const val = computed(() =>
  MARKNINGAR.filter((m) => (props.arenden || !m.arende) && (!props.antal || props.antal[m.id] || props.modelValue === m.id)),
)
const visaTidningsartiklar = computed(
  () => props.tidningsartiklar !== undefined && (props.tidningsartiklar > 0 || props.modelValue === TIDNINGSARTIKLAR),
)
</script>

<template>
  <label class="markningsfilter">
    Märkning
    <select
      :value="modelValue"
      data-testid="markningsfilter"
      @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)"
    >
      <option value="">Alla</option>
      <option v-for="m in val" :key="m.id" :value="m.id">
        {{ m.namn }}<template v-if="antal"> ({{ antal[m.id] ?? 0 }})</template>
      </option>
      <optgroup v-if="visaTidningsartiklar" label="Tillagt av redaktionen">
        <option :value="TIDNINGSARTIKLAR">Har tidningsartiklar ({{ tidningsartiklar }})</option>
      </optgroup>
    </select>
  </label>
</template>

<style scoped>
.markningsfilter {
  display: grid;
  gap: 4px;
  font-size: 13px;
  color: var(--ink-secondary);
}
select {
  font: inherit;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 4px 8px;
}
</style>
