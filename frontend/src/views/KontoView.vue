<script setup lang="ts">
// Mitt konto (#306): det som sparas om den inloggades konto, och läsaren tar bort sitt läsarkonto. Då raderas kontot
// och allt som hör till det direkt (backend/app/konton.py, ta_bort_mitt_konto). Redaktionens konton tas bort av
// utgivaren på sidan Redaktionen. Ändras det som sparas ska IntegritetView.vue ändras samtidigt.
import { inject, nextTick, onMounted, ref, watch, type Ref } from 'vue'
import { EjInloggad, hamtaMittKonto, taBortMittKonto, type Jag, type MittKonto } from '../api'
import { datum } from '../format'

const ROLLER: Record<string, string> = { lasare: 'läsare', redaktor: 'redaktör', utgivare: 'utgivare' }

const jag = inject<Ref<Jag | null>>('jag', ref(null))
const utloggad = inject<() => void>('utloggad', () => {})
const oppenLasning = inject<Ref<boolean>>('oppenLasning', ref(false))

const konto = ref<MittKonto | null>(null)
const laddar = ref(true)
const fel = ref('')
const bekraftar = ref(false)
const tarBort = ref(false)
const borttaget = ref(false)
const bekraftaKnapp = ref<HTMLButtonElement | null>(null)
const taBortKnapp = ref<HTMLButtonElement | null>(null)

async function hamta() {
  laddar.value = true
  fel.value = ''
  try {
    konto.value = await hamtaMittKonto()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = 'Kontot kunde inte hämtas.'
  } finally {
    laddar.value = false
  }
}

async function fraga() {
  bekraftar.value = true
  fel.value = ''
  await nextTick()
  bekraftaKnapp.value?.focus()
}

async function avbryt() {
  bekraftar.value = false
  await nextTick()
  taBortKnapp.value?.focus()
}

async function taBort() {
  tarBort.value = true
  fel.value = ''
  try {
    await taBortMittKonto()
    borttaget.value = true
    konto.value = null
    // Kräver läsningen inloggning visas inloggningssidan, och den visar beskedet.
    if (!oppenLasning.value) history.replaceState(null, '', `${window.location.pathname}?konto=borttaget`)
    jag.value = null
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : 'Kontot kunde inte tas bort. Försök igen.'
  } finally {
    tarBort.value = false
  }
}

onMounted(() => {
  if (jag.value) void hamta()
})
watch(jag, (j) => {
  if (j) void hamta()
})
</script>

<template>
  <section class="kontovy" aria-labelledby="konto-rubrik" data-testid="mitt-konto">
    <h1 id="konto-rubrik">Mitt konto</h1>
    <p v-if="borttaget" class="klart" role="status" data-testid="konto-borttaget">
      Ditt konto är borttaget, och allt som hörde till det.
    </p>
    <p v-else-if="!jag" data-testid="konto-kraver-inloggning">Sidan kräver inloggning.</p>
    <template v-else>
      <p v-if="laddar && !konto" class="ingress">Hämtar …</p>
      <template v-else-if="konto">
        <section class="kort" aria-labelledby="konto-sparas">
          <h2 id="konto-sparas">Det här sparar vi om ditt konto</h2>
          <dl class="uppgifter" data-testid="kontouppgifter">
            <dt>Namn</dt>
            <dd>{{ konto.namn ?? 'Inget namn från Google' }}</dd>
            <dt>E-postadress</dt>
            <dd class="epost">{{ konto.epost }}</dd>
            <dt>Roll</dt>
            <dd>{{ konto.roller.map((r) => ROLLER[r] ?? r).join(', ') }}</dd>
            <dt>Kontot skapades</dt>
            <dd>{{ konto.skapad ? datum(konto.skapad) : 'Sparas inte för testkonton' }}</dd>
            <dt>Senaste inloggning</dt>
            <dd>
              {{
                konto.senast_inloggad
                  ? datum(konto.senast_inloggad)
                  : konto.skapad
                    ? 'Sparas från nästa inloggning'
                    : 'Sparas inte för testkonton'
              }}
            </dd>
          </dl>
          <p>
            Vi sparar också en läsmarkering när du rensar <RouterLink to="/nytt">Nytt sedan senast</RouterLink>, och
            när du senast använde plattformen. Inget annat sparas om kontot. Läs mer i
            <RouterLink to="/integritet#ip-lasarkonton">integritetspolicyn</RouterLink>.
          </p>
        </section>

        <section v-if="konto.lasarkonto" class="kort" aria-labelledby="konto-ta-bort">
          <h2 id="konto-ta-bort">Ta bort mitt konto</h2>
          <ul>
            <li>Kontot och allt som hör till det raderas direkt, också läsmarkeringen. Det går inte att ångra.</li>
            <li>
              Inloggningsloggen behåller sina rader om dina inloggningar, med namnet från Google och en pseudonym kod
              men utan din e-postadress. Raderna tas bort efter 3 månader.
            </li>
            <li>Loggar du in igen får du ett nytt, tomt konto.</li>
            <li>Om du inte loggar in på 12 månader tas kontot bort automatiskt.</li>
          </ul>
          <div v-if="bekraftar" class="bekrafta" data-testid="bekrafta-ta-bort-konto">
            <p id="konto-fraga"><strong>Vill du ta bort ditt konto?</strong> Du loggas ut direkt.</p>
            <div class="knappar">
              <button
                ref="bekraftaKnapp"
                type="button"
                class="knapp fara"
                aria-describedby="konto-fraga"
                :disabled="tarBort"
                data-testid="ja-ta-bort-konto"
                @click="taBort"
              >
                Ja, ta bort mitt konto
              </button>
              <button type="button" class="knapp" :disabled="tarBort" @click="avbryt">Avbryt</button>
            </div>
          </div>
          <button
            v-else
            ref="taBortKnapp"
            type="button"
            class="knapp fara"
            data-testid="ta-bort-mitt-konto"
            @click="fraga"
          >
            Ta bort mitt konto
          </button>
        </section>
        <section v-else class="kort" aria-labelledby="konto-redaktion">
          <h2 id="konto-redaktion">Ta bort kontot</h2>
          <p data-testid="konto-redaktionen">
            Ditt konto hör till redaktionen. Det tas bort av en utgivare på sidan Redaktionen.
          </p>
        </section>
      </template>
      <p v-if="fel" class="fel" role="alert" data-testid="konto-fel">{{ fel }}</p>
    </template>
  </section>
</template>

<style scoped>
.ingress,
.klart {
  color: var(--ink-secondary);
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
  max-width: 880px;
}
.kort h2 {
  margin-top: 0;
}
.kort p,
.kort li {
  max-width: 72ch;
  line-height: 1.55;
}
.kort ul {
  padding-left: 20px;
}
.kort li + li {
  margin-top: 6px;
}
.uppgifter {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 8px 16px;
  margin: 16px 0;
}
.uppgifter dt {
  color: var(--ink-secondary);
}
.uppgifter dd {
  margin: 0;
}
.epost {
  overflow-wrap: anywhere;
}
.bekrafta p {
  margin-bottom: 12px;
}
.knappar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.knapp {
  font: inherit;
  font-size: 13px;
  min-height: 32px;
  padding: 6px 14px;
  border-radius: var(--radius);
  border: 1px solid var(--line-strong);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.knapp.fara {
  border-color: var(--status-critical);
  color: var(--status-critical);
}
.knapp:disabled {
  cursor: progress;
  opacity: 0.7;
}
.fel {
  color: var(--status-critical);
  font-size: 13px;
}
@media (max-width: 600px) {
  .kort {
    padding: 16px;
  }
  .uppgifter {
    grid-template-columns: 1fr;
    gap: 4px;
  }
  .uppgifter dd {
    margin-bottom: 8px;
  }
}
</style>
