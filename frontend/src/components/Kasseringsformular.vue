<script setup lang="ts">
// Att kassera en väntande uppgift (#202, #204–#208): en utgivare tar bort ett utkast eller en granskad uppgift som
// inte ska publiceras, till exempel en dubblett, med motivering. Uppgiften blir återkallad och finns kvar som
// historik. Formuläret är detsamma för alla uppgiftstyper. Vyn anropar API:t med motiveringen och visar felen.
import { ref } from 'vue'

const props = withDefaults(
  defineProps<{ uppgiften: string; arbetar?: boolean; historik?: string }>(),
  { arbetar: false, historik: 'Återkallade och kasserade' },
)
const emit = defineEmits<{ kassera: [motivering: string]; avbryt: [] }>()
const motivering = ref('')
const versal = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)
</script>

<template>
  <form class="kassering" data-testid="kassera-formular" @submit.prevent="emit('kassera', motivering)">
    <label>
      Varför {{ props.uppgiften }} kasseras
      <textarea v-model="motivering" rows="2" required data-testid="kassera-motivering" />
    </label>
    <p class="hjalp">
      {{ versal(props.uppgiften) }} publiceras inte. Det kasserade finns kvar under {{ props.historik }}, med
      motiveringen.
    </p>
    <div class="knappar">
      <button type="submit" class="knapp primar" :disabled="props.arbetar" data-testid="spara-kassering">
        Kassera {{ props.uppgiften }}
      </button>
      <button type="button" class="knapp" @click="emit('avbryt')">Avbryt</button>
    </div>
  </form>
</template>

<style scoped>
.kassering {
  display: grid;
  gap: 10px;
  max-width: 640px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}
label {
  display: grid;
  gap: 4px;
  font-size: 13px;
  color: var(--ink-secondary);
}
textarea {
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 6px 8px;
}
.hjalp {
  margin: 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.knappar {
  display: flex;
  gap: 8px;
}
.knapp {
  font: inherit;
  font-size: 13px;
  padding: 6px 14px;
  border-radius: var(--radius);
  border: 1px solid var(--line-strong);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.knapp.primar {
  border-color: var(--accent);
  background: var(--accent);
  color: var(--surface);
}
.knapp:disabled {
  opacity: 0.6;
}
</style>
