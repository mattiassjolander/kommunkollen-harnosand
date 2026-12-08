<script setup lang="ts">
// Vyn Nytt sedan senast (#258): allt som är nytt sedan förra inloggningen eller "Rensa alla", grupperat per typ.
// Den nås från notispanelen i sidhuvudet och finns inte i navigeringen. Varje grupp visar de 10 senaste posterna
// och en knapp som fäller ut resten. Läsmarkeringen sparas i databasen per konto, inget sparas i webbläsaren.
import { inject, nextTick, onMounted, ref, watch, type Ref } from 'vue'
import { EjInloggad, hamtaNytt, type Jag, type Nytt, type Nyttyp } from '../api'
import { datumTid } from '../format'
import { forled, rensaAllt, RUBRIK, uppdateraNytt } from '../nytt'
import { noteraUrval, visaAllt } from '../lasarval'
import Urvalsrad from '../components/Urvalsrad.vue'

const I_GRUPPEN = 10

const jag = inject<Ref<Jag | null>>('jag', ref(null))
const utloggad = inject<() => void>('utloggad', () => {})

const nytt = ref<Nytt | null>(null)
const laddar = ref(true)
const fel = ref('')
const rensar = ref(false)
const rensat = ref(false)
const utfallda = ref(new Set<Nyttyp>())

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
            v-if="nytt.grupper.length"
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
        <section
          v-for="g in nytt.grupper"
          :key="g.typ"
          class="grupp"
          :aria-labelledby="`nyttvy-${g.typ}`"
          data-testid="nytt-vy-grupp"
          :data-typ="g.typ"
        >
          <h2 :id="`nyttvy-${g.typ}`">
            {{ RUBRIK[g.typ] }} <span class="antal tal" data-testid="nytt-vy-antal">{{ g.antal }}</span>
          </h2>
          <ul :id="`nyttvy-lista-${g.typ}`">
            <li v-for="(p, i) in utfallda.has(g.typ) ? g.poster : g.poster.slice(0, I_GRUPPEN)" :key="i">
              <span v-if="forled(p)" class="forled">{{ forled(p) }} · </span>
              <RouterLink v-if="p.till" :to="p.till">{{ p.text }}</RouterLink>
              <a v-else-if="p.url" :href="p.url" rel="noopener">{{ p.text }}</a>
              <template v-else>{{ p.text }}</template>
            </li>
          </ul>
          <button
            v-if="g.poster.length > I_GRUPPEN"
            type="button"
            class="lankknapp"
            :aria-expanded="utfallda.has(g.typ)"
            :aria-controls="`nyttvy-lista-${g.typ}`"
            data-testid="nytt-vy-visa-alla"
            @click="vaxla(g.typ)"
          >
            {{ utfallda.has(g.typ) ? 'Visa färre' : `Visa alla ${g.antal}` }}
          </button>
        </section>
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
.grupp {
  padding: 16px 0;
  border-top: 1px solid var(--line);
}
.grupp h2 {
  font-size: 15px;
  margin-bottom: 6px;
}
.antal {
  display: inline-block;
  min-width: 20px;
  margin-left: 4px;
  padding: 0 6px;
  border-radius: 4px;
  background: var(--accent-wash);
  color: var(--ink);
  font-size: 12px;
  text-align: center;
}
ul {
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 14px;
}
li {
  padding: 3px 0;
}
.forled {
  color: var(--ink-secondary);
}
.lankknapp {
  margin-top: 6px;
  padding: 0;
  border: none;
  background: none;
  color: var(--accent);
  font: inherit;
  font-size: 13px;
  text-decoration: underline;
  cursor: pointer;
}
.fel {
  color: var(--status-critical);
  font-size: 13px;
}
</style>
