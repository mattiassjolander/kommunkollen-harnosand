<script setup lang="ts">
// Vyn Nytt sedan senast (#258): allt som är nytt sedan förra inloggningen eller "Rensa alla", grupperat per typ.
// Den nås från notispanelen i sidhuvudet och finns inte i navigeringen. Varje grupp visar de 10 senaste posterna
// och en knapp som fäller ut resten. Läsmarkeringen sparas i databasen per konto, inget sparas i webbläsaren.
//
// Grupper som läsaren har stängt av på sidan Mitt konto (#308) står under en hopfälld rad, "Dolt enligt dina
// inställningar (N)", så att inget försvinner utan att det märks. N är antalet poster i dem.
import { computed, inject, nextTick, onMounted, ref, watch, type Ref } from 'vue'
import { EjInloggad, hamtaNytt, type Jag, type Nytt, type Nyttyp } from '../api'
import { datumTid } from '../format'
import { rensaAllt, uppdateraNytt } from '../nytt'
import { noteraUrval, visaAllt } from '../lasarval'
import Nyttgrupp from '../components/Nyttgrupp.vue'
import Urvalsrad from '../components/Urvalsrad.vue'

const jag = inject<Ref<Jag | null>>('jag', ref(null))
const utloggad = inject<() => void>('utloggad', () => {})

const nytt = ref<Nytt | null>(null)
const laddar = ref(true)
const fel = ref('')
const rensar = ref(false)
const rensat = ref(false)
const utfallda = ref(new Set<Nyttyp>())
const visaDolda = ref(false)
const antalDolda = computed(() => (nytt.value?.dolda ?? []).reduce((s, g) => s + g.antal, 0))

async function hamta() {
  laddar.value = true
  fel.value = ''
  try {
    nytt.value = await hamtaNytt(undefined, visaAllt.value)
    noteraUrval(nytt.value.organ)
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = 'Det nya kunde inte hämtas.'
  } finally {
    laddar.value = false
  }
}

function vaxla(typ: Nyttyp) {
  const s = new Set(utfallda.value)
  if (s.has(typ)) s.delete(typ)
  else s.add(typ)
  utfallda.value = s
}

async function rensa() {
  rensar.value = true
  fel.value = ''
  try {
    await rensaAllt()
    await hamta()
    utfallda.value = new Set()
    visaDolda.value = false
    rensat.value = true
    // Knappen försvinner med grupperna, så fokus går till notisikonen i sidhuvudet.
    await nextTick()
    document.querySelector<HTMLElement>('[data-testid="notisknapp"]')?.focus()
  } catch {
    fel.value = 'Det gick inte att rensa. Försök igen.'
  } finally {
    rensar.value = false
  }
}

onMounted(() => {
  if (jag.value) void hamta()
})
watch(jag, (j) => {
  if (j) void hamta()
})
// Visa allt (#307) gäller också notispanelen, så att siffran stämmer med vyn.
function urvalAndrat() {
  void hamta()
  void uppdateraNytt()
}
</script>

<template>
  <section class="nyttvy" aria-labelledby="nyttvy-rubrik" data-testid="nytt-vy">
    <h1 id="nyttvy-rubrik">Nytt sedan senast</h1>
    <p v-if="!jag" data-testid="nytt-kraver-inloggning">Sidan kräver inloggning. Logga in för att se vad som är nytt.</p>
    <template v-else>
      <p v-if="laddar && !nytt" class="ingress">Hämtar …</p>
      <template v-else-if="nytt">
        <Urvalsrad @andrad="urvalAndrat" />
        <div class="huvud">
          <p class="ingress">
            {{ nytt.sedan ? `Sedan ${datumTid(nytt.sedan)}` : 'Det som är nytt sedan förra inloggningen.' }}
          </p>
          <button
            v-if="nytt.grupper.length || nytt.dolda.length"
            type="button"
            class="knapp"
            :disabled="rensar"
            data-testid="nytt-vy-rensa"
            @click="rensa"
          >
            Rensa alla
          </button>
        </div>
        <p v-if="rensat" class="rensat" role="status" data-testid="nytt-rensat">
          Rensat. Det som kommer efter nu visas här nästa gång.
        </p>
        <p v-else-if="!nytt.grupper.length" class="inget" data-testid="nytt-vy-inget">
          {{ nytt.sedan ? `Inget nytt sedan ${datumTid(nytt.sedan)}.` : 'Inget nytt.' }}
        </p>
        <Nyttgrupp
          v-for="g in nytt.grupper"
          :key="g.typ"
          :grupp="g"
          :utfalld="utfallda.has(g.typ)"
          @vaxla="vaxla(g.typ)"
        />
        <div v-if="nytt.dolda.length" class="dolt" data-testid="nytt-vy-dolt">
          <h2 class="doltrad">
            <button
              type="button"
              class="doltknapp"
              :aria-expanded="visaDolda"
              aria-controls="nyttvy-dolda"
              data-testid="nytt-vy-visa-dolt"
              @click="visaDolda = !visaDolda"
            >
              <span class="pil" aria-hidden="true">{{ visaDolda ? '▾' : '▸' }}</span>
              Dolt enligt dina inställningar ({{ antalDolda }})
            </button>
          </h2>
          <div v-show="visaDolda" id="nyttvy-dolda">
            <p class="ingress">
              Det här har du stängt av på <RouterLink to="/konto#notiser">Mitt konto</RouterLink>. Det räknas inte i
              notisikonen.
            </p>
            <Nyttgrupp
              v-for="g in nytt.dolda"
              :key="g.typ"
              :grupp="g"
              :utfalld="utfallda.has(g.typ)"
              :niva="3"
              @vaxla="vaxla(g.typ)"
            />
          </div>
        </div>
      </template>
      <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
    </template>
  </section>
</template>

<style scoped>
.huvud {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 8px;
}
.ingress,
.inget,
.rensat {
  margin: 0;
  color: var(--ink-muted);
  font-size: 13px;
}
.inget,
.rensat {
  margin: 8px 0 0;
}
.knapp {
  flex-shrink: 0;
  font: inherit;
  font-size: 13px;
  padding: 6px 14px;
  border-radius: var(--radius);
  border: 1px solid var(--line-strong);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.knapp:disabled {
  opacity: 0.6;
}
.dolt {
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
.doltrad {
  margin: 0;
  font-size: 15px;
}
/* Hela raden är klickytan, minst 24 px hög (WCAG 2.5.8). */
.doltknapp {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  padding: 0;
  border: none;
  background: none;
  color: var(--ink-secondary);
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}
.doltknapp:hover {
  color: var(--ink);
}
.pil {
  display: inline-block;
  width: 1em;
}
#nyttvy-dolda .ingress {
  margin-top: 4px;
}
.fel {
  color: var(--status-critical);
  font-size: 13px;
}
</style>
