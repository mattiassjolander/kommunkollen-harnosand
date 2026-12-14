<script setup lang="ts">
// Redaktörens formulär för att koppla behandlingen till ett annat ärende för hand (#347), när ingen regel hittar att
// två behandlingar hör ihop. Redaktören söker upp den andra behandlingen, väljer den och anger varför de hör till
// samma ärende. Kopplingen är bekräftad direkt och kan ändras under Redaktion › Kopplingar.
import { nextTick, onMounted, ref } from 'vue'
import {
  EjInloggad, hamtaOrgan, kopplaForHand, sokBehandlingar, type Behandling, type Koppling, type Organ, type Soktraff,
} from '../api'
import { sammantradesdatum } from '../format'

const VISADE = 20

const props = defineProps<{ behandling: Behandling }>()
const emit = defineEmits<{ utloggad: []; kopplad: [] }>()

const organ = ref<Organ[]>([])
const q = ref('')
const valtOrgan = ref('')
const datum = ref('')
const soker = ref(false)
const antal = ref<number | null>(null)
const traffar = ref<Soktraff[]>([])
const vald = ref('')
const motivering = ref('')
const sparar = ref(false)
const fel = ref<string | null>(null)
const klar = ref<Koppling | null>(null)
const trafflista = ref<HTMLElement | null>(null)
const besked = ref<HTMLElement | null>(null)

onMounted(async () => {
  // Utan organlistan går det ändå att söka på rubrik och datum.
  organ.value = await hamtaOrgan().catch(() => [])
})

const nyckel = (t: Soktraff) => `${t.sammantrade.id}/${t.paragraf}`
const egen = () => `${props.behandling.sammantrade.id}/${props.behandling.paragraf}`

function felet(e: unknown) {
  if (e instanceof EjInloggad) return emit('utloggad')
  fel.value = e instanceof Error ? e.message : String(e)
}

async function sok() {
  fel.value = null
  klar.value = null
  if (q.value.trim().length < 2 && !datum.value) {
    fel.value = 'Skriv minst två tecken ur rubriken eller diarienumret, eller ange ett datum.'
    return
  }
  soker.value = true
  vald.value = ''
  try {
    const svar = await sokBehandlingar(q.value, valtOrgan.value || undefined, undefined, datum.value || undefined)
    const andra = svar.traffar.filter((t) => nyckel(t) !== egen())
    antal.value = svar.antal - (svar.traffar.length - andra.length)
    traffar.value = andra.slice(0, VISADE)
  } catch (e) {
    felet(e)
  } finally {
    soker.value = false
  }
}

async function koppla() {
  fel.value = null
  if (!vald.value) {
    fel.value = 'Välj behandlingen som hör till samma ärende.'
    trafflista.value?.querySelector('input')?.focus()
    return
  }
  if (!motivering.value.trim()) {
    fel.value = 'Skriv varför behandlingarna hör till samma ärende.'
    return
  }
  const [sammantrade_id, paragraf] = vald.value.split('/').map(Number)
  sparar.value = true
  try {
    klar.value = await kopplaForHand(
      { sammantrade_id: props.behandling.sammantrade.id, paragraf: props.behandling.paragraf },
      { sammantrade_id, paragraf },
      motivering.value,
    )
    traffar.value = []
    antal.value = null
    vald.value = ''
    motivering.value = ''
    emit('kopplad')
    // Formuläret försvinner, så fokus flyttas till beskedet.
    await nextTick()
    besked.value?.focus()
  } catch (e) {
    felet(e)
  } finally {
    sparar.value = false
  }
}
</script>

<template>
  <div class="formular" data-testid="kopplingsformular">
    <form class="sok" role="search" aria-label="Sök en behandling att koppla till" @submit.prevent="sok">
      <label class="brett">
        Rubrik eller diarienummer
        <input v-model="q" type="text" data-testid="koppla-sok" />
      </label>
      <label>
        Organ
        <select v-model="valtOrgan" data-testid="koppla-organ">
          <option value="">Alla</option>
          <option v-for="o in organ" :key="o.id" :value="o.id">{{ o.namn }}</option>
        </select>
      </label>
      <label>
        Datum
        <input v-model="datum" type="date" data-testid="koppla-datum" />
      </label>
      <button type="submit" class="knapp" :disabled="soker" data-testid="koppla-sokknapp">Sök</button>
    </form>

    <p class="antal" role="status" data-testid="koppla-antal">
      <template v-if="soker">Söker…</template>
      <template v-else-if="antal === 0">Ingen behandling hittades.</template>
      <template v-else-if="antal !== null">
        {{ antal }} {{ antal === 1 ? 'behandling' : 'behandlingar' }}<template v-if="antal > traffar.length"
          >. De {{ traffar.length }} senaste visas. Ange organ eller datum för att hitta äldre.</template>
      </template>
    </p>

    <form v-if="traffar.length" class="val" data-testid="koppla-val" @submit.prevent="koppla">
      <fieldset ref="trafflista">
        <legend>Behandlingen som hör till samma ärende</legend>
        <label v-for="t in traffar" :key="nyckel(t)" class="traff" data-testid="koppla-traff">
          <input v-model="vald" type="radio" name="koppla-till" :value="nyckel(t)" />
          <span>
            <span class="rubrik">§ {{ t.paragraf }} {{ t.rubrik }}</span>
            <span class="var">
              {{ t.sammantrade.organ.namn }}, {{ sammantradesdatum(t.sammantrade.datum) }}<template
                v-if="t.diarienummer.length"> · {{ t.diarienummer.join(', ') }}</template>
            </span>
          </span>
        </label>
      </fieldset>
      <label>
        Motivering (krävs)
        <textarea
          v-model="motivering"
          rows="2"
          required
          placeholder="Varför behandlingarna hör till samma ärende"
          data-testid="koppla-motivering"
        />
      </label>
      <div>
        <button type="submit" class="knapp primar" :disabled="sparar" data-testid="koppla-spara">Koppla ihop</button>
      </div>
    </form>

    <p v-if="fel" class="fel" role="alert" data-testid="koppla-fel">{{ fel }}</p>
    <p v-if="klar" ref="besked" class="klart" role="status" tabindex="-1" data-testid="koppla-klar">
      Behandlingarna är kopplade till samma ärende.
      <RouterLink :to="{ path: '/redaktion/kopplingar', query: { status: 'bekraftad', koppling: String(klar.id) } }">
        Visa eller ändra kopplingen
      </RouterLink>
    </p>
  </div>
</template>

<style scoped>
.formular {
  display: grid;
  gap: 12px;
  max-width: 640px;
  margin-top: 12px;
}
.sok {
  display: flex;
  flex-wrap: wrap;
  align-items: end;
  gap: 12px;
}
.sok .brett {
  flex: 1 1 100%;
}
.val {
  display: grid;
  gap: 12px;
}
label {
  display: grid;
  gap: 4px;
  font-size: 13px;
  color: var(--ink-secondary);
  min-width: 0;
}
input[type='text'],
input[type='date'],
select,
textarea {
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 6px 8px;
  width: 100%;
  box-sizing: border-box;
}
input[type='text'],
input[type='date'],
select,
.sok .knapp {
  height: 36px;
}
fieldset {
  border: none;
  margin: 0;
  padding: 0;
  min-width: 0;
  display: grid;
}
legend {
  padding: 0;
  margin-bottom: 4px;
  font-size: 13px;
  font-weight: 600;
}
.traff {
  display: flex;
  gap: 8px;
  align-items: baseline;
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
  cursor: pointer;
}
.traff input {
  flex: none;
}
.traff .rubrik {
  display: block;
  color: var(--ink);
  font-size: 14px;
  overflow-wrap: anywhere;
}
.traff .var {
  display: block;
}
.antal {
  margin: 0;
  font-size: 13px;
  color: var(--ink-secondary);
}
.antal:empty {
  display: none;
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
.klart,
.fel {
  margin: 0;
  font-size: 13px;
}
.klart a {
  color: var(--accent);
}
.fel {
  color: var(--status-critical);
}
</style>
