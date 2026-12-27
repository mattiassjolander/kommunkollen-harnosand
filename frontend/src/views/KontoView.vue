<script setup lang="ts">
// Mitt konto (#306): det som sparas om den inloggades konto, och läsaren tar bort sitt läsarkonto. Då raderas kontot
// och allt som hör till det direkt (backend/app/konton.py, ta_bort_mitt_konto). Redaktionens konton tas bort av
// utgivaren på sidan Redaktionen. Ändras det som sparas ska IntegritetView.vue ändras samtidigt.
//
// Följ nämnder och bevaka ärenden (#307): läsaren väljer organ, och Översikten, Nytt sedan senast, kalendern och
// notisikonen visar då bara dem. Bevakade ärenden listas med en länk och Sluta bevaka. Partier och politiker kan inte
// bevakas. Valen hör till kontot och raderas med det.
//
// Notisikonen (#308): läsaren väljer vilka grupper i Nytt sedan senast som räknas som nytt. Allt är påslaget som
// standard. Avstängda grupper räknas inte i notisikonen och syns inte i panelen, men står under en hopfälld rad i
// vyn /nytt. Notiser till enheten (#376) är en egen sak, i Enhetsnotiser.vue.
import { computed, inject, nextTick, onMounted, ref, watch, type Ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  EjInloggad,
  hamtaLasarval,
  hamtaMittKonto,
  slutaBevaka,
  sparaFoljdaOrgan,
  sparaNotisinstallningar,
  taBortMittKonto,
  type Bevakning,
  type Jag,
  type MittKonto,
  type Notisval,
} from '../api'
import Appinstruktion from '../components/Appinstruktion.vue'
import Enhetsnotiser from '../components/Enhetsnotiser.vue'
import { glomEnheten } from '../enhetsnotiser'
import { datum } from '../format'
import { foljda, hamtaOrganlista, organlista, visaAllt } from '../lasarval'
import { NOTISVAL, uppdateraNytt } from '../nytt'

const ROLLER: Record<string, string> = { lasare: 'läsare', redaktor: 'redaktör', utgivare: 'utgivare' }

const router = useRouter()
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

// Följ nämnder och bevakade ärenden (#307).
const valda = ref<string[]>([])
const sparadeOrgan = ref<string[]>([]) // valda har också det som är ikryssat men inte sparat
const sparar = ref(false)
const sparat = ref('')
const valfel = ref('')
const bevakningar = ref<Bevakning[]>([])
const bevakningsbesked = ref('')
const bevakningsrubrik = ref<HTMLElement | null>(null)

// Notiser (#308). Kryssrutorna visar de påslagna valen, och API:t sparar de avstängda.
const pa = ref<Notisval[]>([])
const spararNotiser = ref(false)
const notiserSparade = ref('')
const notisfel = ref('')
const notisval = computed(() =>
  NOTISVAL.filter((n) => !n.redaktion || konto.value?.roller.some((r) => r === 'redaktor' || r === 'utgivare')),
)

async function hamta() {
  laddar.value = true
  fel.value = ''
  try {
    const [k, val] = await Promise.all([hamtaMittKonto(), hamtaLasarval(), hamtaOrganlista()])
    konto.value = k
    valda.value = val.organ
    sparadeOrgan.value = val.organ
    bevakningar.value = val.bevakningar
    pa.value = NOTISVAL.map((n) => n.val).filter((v) => !val.avstangda.includes(v))
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = 'Kontot kunde inte hämtas.'
  } finally {
    laddar.value = false
  }
}

async function sparaOrgan() {
  sparar.value = true
  sparat.value = ''
  valfel.value = ''
  try {
    const { organ } = await sparaFoljdaOrgan(valda.value)
    valda.value = organ
    sparadeOrgan.value = organ
    foljda.value = organ
    visaAllt.value = false
    sparat.value = organ.length ? 'Sparat. Du följer nu de valda organen.' : 'Sparat. Du ser alla organ.'
    void uppdateraNytt()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    valfel.value = 'Valet kunde inte sparas. Försök igen.'
  } finally {
    sparar.value = false
  }
}

async function sparaNotiser() {
  spararNotiser.value = true
  notiserSparade.value = ''
  notisfel.value = ''
  try {
    // Val som inte visas, som redaktionens grupper för en läsare, sparas som påslagna.
    const avstangda = notisval.value.map((n) => n.val).filter((v) => !pa.value.includes(v))
    const svar = await sparaNotisinstallningar(avstangda)
    pa.value = NOTISVAL.map((n) => n.val).filter((v) => !svar.avstangda.includes(v))
    notiserSparade.value = svar.avstangda.length
      ? 'Sparat. Det du har stängt av räknas inte i notisikonen.'
      : 'Sparat. Allt räknas som nytt.'
    void uppdateraNytt()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    notisfel.value = 'Inställningarna kunde inte sparas. Försök igen.'
  } finally {
    spararNotiser.value = false
  }
}

async function sluta(b: Bevakning) {
  valfel.value = ''
  try {
    await slutaBevaka(b.nycklar)
    bevakningar.value = bevakningar.value.filter((x) => x !== b)
    bevakningsbesked.value = `Du bevakar inte längre ${b.arende?.rubrik ?? b.diarienummer.join(', ')}.`
    void uppdateraNytt()
    // Knappen försvinner med raden, så fokus går till rubriken.
    await nextTick()
    bevakningsrubrik.value?.focus()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    valfel.value = 'Bevakningen kunde inte tas bort. Försök igen.'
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
    await glomEnheten()
    borttaget.value = true
    konto.value = null
    jag.value = null
    // Kräver läsningen inloggning visas den öppna startsidan, och den visar beskedet.
    if (!oppenLasning.value) await router.replace({ path: '/', query: { konto: 'borttaget' } })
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
            Vi sparar också en läsmarkering när du rensar <RouterLink to="/nytt">Nytt sedan senast</RouterLink>, när
            du senast använde plattformen, nämnderna du följer, ärendena du bevakar, dina notisinställningar och
            enheterna där du har slagit på notiser. Inget annat sparas om kontot. Redaktionen ser inte dina val. Läs mer i
            <RouterLink to="/integritet#ip-lasarkonton">integritetspolicyn</RouterLink>.
          </p>
        </section>

        <section id="folj-namnder" class="kort" aria-labelledby="konto-folj" data-testid="folj-namnder">
          <h2 id="konto-folj" tabindex="-1">Följ nämnder</h2>
          <p>
            Välj de organ som du vill följa. Översikten, Nytt sedan senast, kalendern och notisikonen visar då bara
            dem, med raden "Visar" överst och en knapp för att visa allt för stunden. Väljer du inget visas allt.
            Nyheter från kommunen och bevakade ärenden visas alltid.
          </p>
          <form @submit.prevent="sparaOrgan">
            <fieldset class="organval">
              <legend>Organ som du följer</legend>
              <label v-for="o in organlista" :key="o.id" class="val" :data-organ="o.id">
                <input v-model="valda" type="checkbox" :value="o.id" data-testid="folj-organ" />
                {{ o.namn }}
              </label>
            </fieldset>
            <button type="submit" class="knapp" :disabled="sparar" data-testid="spara-organ">Spara</button>
            <p v-if="sparat" class="klart" role="status" data-testid="organ-sparat">{{ sparat }}</p>
          </form>
        </section>

        <section class="kort" aria-labelledby="konto-bevakade" data-testid="bevakade-arenden">
          <h2 id="konto-bevakade" ref="bevakningsrubrik" tabindex="-1">Bevakade ärenden</h2>
          <p>
            Du bevakar ett ärende med knappen Bevaka ärendet på ärendets sida, eller i rutan Ärende på en paragrafs sida
            under <RouterLink to="/politik">Sammanträden</RouterLink>. Nya behandlingar, beslut och kallelser i ärendet
            visas då i gruppen Bevakade ärenden i Nytt sedan senast, oavsett vilka organ du följer. Partier och
            politiker går inte att bevaka.
          </p>
          <p v-if="bevakningsbesked" class="klart" role="status" data-testid="bevakning-borttagen">
            {{ bevakningsbesked }}
          </p>
          <ul v-if="bevakningar.length" class="bevakningar">
            <li
              v-for="b in bevakningar"
              :key="b.nycklar.map((n) => `${n.serie}:${n.diarienummer}`).join(' ')"
              data-testid="bevakning"
            >
              <span class="bevakning">
                <RouterLink v-if="b.arende" :to="`/politik/arenden/${b.arende.id}`">
                  {{ b.arende.rubrik ?? `Ärende ${b.arende.id}` }}
                </RouterLink>
                <span v-else>Inget ärende hittades</span>
                <span class="dnr">Dnr {{ b.diarienummer.join(', ') }}</span>
              </span>
              <button
                type="button"
                class="knapp"
                :aria-label="`Sluta bevaka ${b.arende?.rubrik ?? b.diarienummer.join(', ')}`"
                data-testid="sluta-bevaka"
                @click="sluta(b)"
              >
                Sluta bevaka
              </button>
            </li>
          </ul>
          <p v-else data-testid="inga-bevakningar">Du bevakar inga ärenden.</p>
          <p v-if="valfel" class="fel" role="alert">{{ valfel }}</p>
        </section>

        <section id="notiser" class="kort" aria-labelledby="konto-notiser" data-testid="notisinstallningar">
          <h2 id="konto-notiser">Notisikonen</h2>
          <p>
            Välj vad som räknas som nytt i notisikonen och i Nytt sedan senast. Det du stänger av räknas inte i
            notisikonen och visas inte i panelen. I <RouterLink to="/nytt">Nytt sedan senast</RouterLink> står det
            under raden Dolt enligt dina inställningar. Valen här gäller bara webbplatsen, inte notiserna till enheten.
            Vi skickar ingen e-post.
          </p>
          <form @submit.prevent="sparaNotiser">
            <fieldset class="organval notisval">
              <legend>Räknas som nytt</legend>
              <label v-for="n in notisval" :key="n.val" class="val" :data-val="n.val">
                <input v-model="pa" type="checkbox" :value="n.val" data-testid="notisval" />
                {{ n.namn }}
              </label>
            </fieldset>
            <button type="submit" class="knapp" :disabled="spararNotiser" data-testid="spara-notiser">Spara</button>
            <p v-if="notiserSparade" class="klart" role="status" data-testid="notiser-sparade">{{ notiserSparade }}</p>
            <p v-if="notisfel" class="fel" role="alert">{{ notisfel }}</p>
          </form>
        </section>

        <Enhetsnotiser :foljer="sparadeOrgan" :bevakar="bevakningar.length" />

        <Appinstruktion />

        <section v-if="konto.lasarkonto" class="kort" aria-labelledby="konto-ta-bort">
          <h2 id="konto-ta-bort">Ta bort mitt konto</h2>
          <ul>
            <li>
              Kontot och allt som hör till det raderas direkt, också läsmarkeringen, nämnderna du följer, ärendena du
              bevakar, dina notisinställningar och enheterna med notiser. Det går inte att ångra.
            </li>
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
.organval {
  border: 0;
  margin: 0 0 16px;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
}
.notisval {
  flex-direction: column;
  gap: 0;
}
.organval legend {
  padding: 0;
  margin-bottom: 8px;
  font-weight: 600;
}
/* Hela etiketten är klickytan, minst 24 px hög (WCAG 2.5.8). */
.val {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 32px;
  cursor: pointer;
}
.val input {
  width: 18px;
  height: 18px;
  margin: 0;
  accent-color: var(--accent);
}
.kort .bevakningar {
  list-style: none;
  padding: 0;
  margin: 16px 0 0;
}
.bevakningar li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  padding: 10px 0;
  border-top: 1px solid var(--line);
}
.bevakningar li + li {
  margin-top: 0;
}
.bevakning {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.dnr {
  color: var(--ink-secondary);
  font-size: 13px;
}
#konto-folj:focus,
#konto-bevakade:focus {
  outline: none;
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
