<script setup lang="ts">
// Inloggningssidan när läsningen är öppen, för redaktionen. Kräver läsningen inloggning visas OppenStartsida.vue.
import type { Inloggningsmetod } from '../api'
import Inloggningsval from '../components/Inloggningsval.vue'

defineProps<{ metod: Inloggningsmetod }>()
const emit = defineEmits<{ inloggad: []; avbryt: [] }>()
</script>

<template>
  <div class="sida">
    <section class="ruta">
      <div class="ordmarke">
        <span class="namn">Kommunkollen</span>
        <span class="ort">Härnösand</span>
      </div>
      <p class="text">
        Allt innehåll går att läsa utan inloggning. Inloggning behövs bara för redaktörer och utgivare.
      </p>

      <Inloggningsval :metod="metod" @inloggad="emit('inloggad')" />

      <button class="knapp" type="button" @click="emit('avbryt')">
        Fortsätt utan att logga in
      </button>
    </section>
  </div>
</template>

<style scoped>
.sida {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 16px;
}
.ruta {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 32px;
  width: 100%;
  max-width: 400px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.ordmarke {
  display: flex;
  flex-direction: column;
  margin-bottom: 8px;
}
.namn {
  font-weight: 600;
  font-size: 24px;
}
.ort {
  color: var(--ink-secondary);
}
.text {
  color: var(--ink-secondary);
  margin: 0;
}
.knapp {
  display: block;
  text-align: center;
  padding: 10px 16px;
  border-radius: var(--radius);
  border: 1px solid var(--line-strong);
  background: var(--surface-raised);
  color: var(--ink);
  font: inherit;
  text-decoration: none;
  cursor: pointer;
}
.knapp:hover {
  background: var(--accent-wash);
}
</style>
