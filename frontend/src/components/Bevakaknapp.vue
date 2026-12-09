<script setup lang="ts">
// Bevaka ärendet (#307): knappen på ärendets sida och i rutan Ärende på paragrafens sida. Nytt i ärendet visas då
// i gruppen Bevakade ärenden i Nytt sedan senast. Bara för den som är inloggad. Ett ärende utan diarienummer kan
// inte bevakas.
import { inject, ref } from 'vue'
import { bevakaArende, EjInloggad, slutaBevakaArende } from '../api'
import { uppdateraNytt } from '../nytt'

const props = defineProps<{ arendeId: number; kanBevakas: boolean }>()
const bevakas = defineModel<boolean>('bevakas', { required: true })
const utloggad = inject<() => void>('utloggad', () => {})

const bevakar = ref(false)
const besked = ref('')
const fel = ref('')

async function vaxla() {
  bevakar.value = true
  fel.value = ''
  try {
    const ny = !bevakas.value
    if (ny) await bevakaArende(props.arendeId)
    else await slutaBevakaArende(props.arendeId)
    // Modellen ändras först när föräldern har ritat om, så beskedet följer det nya värdet.
    bevakas.value = ny
    besked.value = ny
      ? 'Du bevakar ärendet. Nytt i ärendet visas i Nytt sedan senast.'
      : 'Du bevakar inte längre ärendet.'
    void uppdateraNytt()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : 'Det gick inte. Försök igen.'
  } finally {
    bevakar.value = false
  }
}
</script>

<template>
  <div class="bevakning" data-testid="arende-bevakning">
    <button
      v-if="kanBevakas"
      type="button"
      class="knapp"
      :class="{ aktiv: bevakas }"
      :disabled="bevakar"
      data-testid="bevaka-arendet"
      @click="vaxla"
    >
      {{ bevakas ? 'Sluta bevaka' : 'Bevaka ärendet' }}
    </button>
    <p v-else class="ingress">Ärendet har inget diarienummer och kan inte bevakas.</p>
    <p class="besked" role="status" data-testid="bevakningsbesked">
      <template v-if="besked">
        {{ besked }} Dina bevakningar finns på <RouterLink to="/konto">Mitt konto</RouterLink>.
      </template>
    </p>
    <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
  </div>
</template>

<style scoped>
.bevakning {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  margin: 12px 0;
}
.ingress {
  margin: 0;
  color: var(--ink-secondary);
}
.besked {
  margin: 0;
  font-size: 13px;
  color: var(--ink-secondary);
}
.knapp {
  font: inherit;
  font-size: 13px;
  min-height: 32px;
  padding: 6px 14px;
  border-radius: var(--radius);
  border: 1px solid var(--accent);
  background: var(--surface);
  color: var(--accent);
  cursor: pointer;
}
.knapp.aktiv {
  border-color: var(--line-strong);
  color: var(--ink);
}
.knapp:disabled {
  cursor: progress;
  opacity: 0.7;
}
.fel {
  color: var(--status-critical);
  font-size: 13px;
}
</style>
