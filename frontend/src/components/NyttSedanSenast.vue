<script setup lang="ts">
// Nytt sedan senast (#239): notisrutan överst i innehållet för den som är inloggad. Den visar det som är nytt
// sedan föregående inloggning, eller sedan kontot senast klickade "Rensa alla", grupperat per typ med antal och
// länkar. Inget nytt ger ingen ruta. Läsmarkeringen sparas i databasen per konto, inget sparas i webbläsaren.
import { nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { hamtaNytt, rensaNytt, type Nytt, type Nyttpost, type Nyttyp } from '../api'
import { datum, datumTid } from '../format'

const RUBRIK: Record<Nyttyp, string> = {
  protokoll: 'Sammanträden med nytt protokoll',
  kallelser: 'Nya kallelser',
  beslut: 'Nya beslut',
  voteringar: 'Nya voteringar',
  nyheter: 'Nyheter från kommunen',
  publicerat: 'Publicerat av redaktionen',
  forslag: 'Nya förslag som väntar i redaktionen',
  lagvarningar: 'Nya lagvarningar',
}

const nytt = ref<Nytt | null>(null)
const rensar = ref(false)
const rensat = ref(false)
const fel = ref('')
// Bekräftelsen efter "Rensa alla" står kvar tills man byter sida.
const route = useRoute()
watch(
  () => route.path,
  () => (rensat.value = false),
)

onMounted(async () => {
  try {
    nytt.value = await hamtaNytt()
  } catch {
    // Rutan är ett tillägg. Går den inte att hämta visas den inte, och sidan fungerar som vanligt.
    nytt.value = null
  }
})

async function rensa() {
  rensar.value = true
  fel.value = ''
  try {
    await rensaNytt()
    nytt.value = null
    rensat.value = true
    // Knappen försvinner med rutan, så fokus flyttas till innehållet.
    await nextTick()
    document.getElementById('innehall')?.focus()
  } catch {
    fel.value = 'Det gick inte att rensa. Försök igen.'
  } finally {
    rensar.value = false
  }
}

function forled(p: Nyttpost): string {
  return [p.organ?.namn, p.datum ? datum(p.datum) : null].filter(Boolean).join(' ')
}
</script>

<template>
  <section
    v-if="nytt && nytt.grupper.length"
    class="nytt"
    aria-labelledby="nytt-rubrik"
    data-testid="nytt-sedan-senast"
  >
    <div class="huvud">
      <div>
        <h2 id="nytt-rubrik">Nytt sedan senast</h2>
        <p v-if="nytt.sedan" class="sedan">Sedan {{ datumTid(nytt.sedan) }}</p>
      </div>
      <button type="button" class="knapp" :disabled="rensar" data-testid="rensa-nytt" @click="rensa">
        Rensa alla
      </button>
    </div>
    <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
    <div class="grupper">
      <section
        v-for="g in nytt.grupper"
        :key="g.typ"
        class="grupp"
        :aria-labelledby="`nytt-${g.typ}`"
        data-testid="nytt-grupp"
        :data-typ="g.typ"
      >
        <h3 :id="`nytt-${g.typ}`">
          {{ RUBRIK[g.typ] }} <span class="antal tal" data-testid="nytt-antal">{{ g.antal }}</span>
        </h3>
        <ul>
          <li v-for="(p, i) in g.poster" :key="i">
            <span v-if="forled(p)" class="forled">{{ forled(p) }} · </span>
            <RouterLink v-if="p.till" :to="p.till">{{ p.text }}</RouterLink>
            <a v-else-if="p.url" :href="p.url" rel="noopener">{{ p.text }}</a>
            <template v-else>{{ p.text }}</template>
          </li>
        </ul>
        <p v-if="g.antal > g.poster.length" class="fler">och {{ g.antal - g.poster.length }} till</p>
      </section>
    </div>
  </section>
  <p v-else-if="rensat" class="rensat" role="status" data-testid="nytt-rensat">
    Rensat. Det som kommer efter nu visas här nästa gång.
  </p>
</template>

<style scoped>
.nytt {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px;
  margin-bottom: 24px;
}
.huvud {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 12px;
}
.sedan {
  margin: 0;
  font-size: 12px;
  color: var(--ink-muted);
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
.grupper {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px 24px;
}
.grupp h3 {
  font-size: 13px;
  margin-bottom: 4px;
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
  font-size: 13px;
}
li {
  padding: 2px 0;
}
.forled {
  color: var(--ink-secondary);
}
.fler,
.rensat {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.rensat {
  margin: 0 0 16px;
}
.fel {
  color: var(--status-critical);
  font-size: 13px;
}
</style>
