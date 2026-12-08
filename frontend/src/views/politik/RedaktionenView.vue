<script setup lang="ts">
// Redaktionen (#270): utgivaren lägger till, ändrar och tar bort konton, med roller och jävsuppgifterna som står på
// Om-sidan. Ändringar gäller direkt, utan granskning, och sparas i historiken med namn och utan e-postadress.
// Ingen ändrar sina egna roller eller tar bort sig själv, och den sista utgivaren finns kvar (backend/app/konton.py).
import { computed, inject, onMounted, ref, type Ref } from 'vue'
import {
  andraKonto,
  EjBehorig,
  EjInloggad,
  hamtaKonton,
  laggTillKonto,
  taBortKonto,
  type Jag,
  type Konto,
  type Kontolista,
  type Kontoroll,
  type Kontouppgifter,
} from '../../api'
import { tabelldatum } from '../../format'
import { redaktionsroll } from '../../redaktionsuppgifter'

const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const behorig = computed(() => !!jag.value?.roller.includes('utgivare'))

const lista = ref<Kontolista | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

const HANDELSER = {
  tillagd: 'Tillagd',
  andrad: 'Ändrad',
  borttagen: 'Borttagen',
}

async function ladda() {
  try {
    lista.value = await hamtaKonton()
    fel.value = null
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value =
      e instanceof EjBehorig ? 'Redaktionen visas bara för utgivare.' : e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}

onMounted(() => (behorig.value ? ladda() : void (laddar.value = false)))

const arRedaktion = (roller: readonly string[]) => roller.includes('redaktor') || roller.includes('utgivare')
const saknarJav = (k: Konto) =>
  arRedaktion(k.roller) && (!k.namn || !k.partimedlemskap || !k.politiska_uppdrag || !k.anstallning_i_kommunen)
const egen = (k: Konto) => k.epost === jag.value?.epost

// Formuläret: ett nytt konto (id null) eller ett som ändras.
const redigerar = ref<number | null | undefined>(undefined)
const tomt = (): Kontouppgifter => ({
  epost: '',
  namn: '',
  roller: ['lasare'],
  partimedlemskap: '',
  politiska_uppdrag: '',
  anstallning_i_kommunen: '',
  ansvarig_utgivare: false,
})
const form = ref<Kontouppgifter>(tomt())
const sparar = ref(false)
const formfel = ref<string | null>(null)
const formEgen = computed(() => redigerar.value != null && form.value.epost === jag.value?.epost)
const formRedaktion = computed(() => arRedaktion(form.value.roller))

function oppna(k?: Konto) {
  formfel.value = null
  redigerar.value = k ? k.id : null
  form.value = k
    ? {
        epost: k.epost,
        namn: k.namn ?? '',
        roller: [...k.roller],
        partimedlemskap: k.partimedlemskap ?? '',
        politiska_uppdrag: k.politiska_uppdrag ?? '',
        anstallning_i_kommunen: k.anstallning_i_kommunen ?? '',
        ansvarig_utgivare: k.ansvarig_utgivare,
      }
    : tomt()
}

function stang() {
  redigerar.value = undefined
}

function vaxlaRoll(roll: Kontoroll, pa: boolean) {
  const roller = new Set(form.value.roller)
  if (pa) roller.add(roll)
  else roller.delete(roll)
  form.value.roller = (['lasare', 'redaktor', 'utgivare'] as Kontoroll[]).filter((r) => r === 'lasare' || roller.has(r))
  if (!formRedaktion.value) form.value.ansvarig_utgivare = false
}

async function spara() {
  formfel.value = null
  sparar.value = true
  try {
    if (redigerar.value == null) await laggTillKonto(form.value)
    else await andraKonto(redigerar.value, form.value)
    stang()
    await ladda()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    formfel.value = e instanceof Error ? e.message : String(e)
  } finally {
    sparar.value = false
  }
}

// Borttagning bekräftas i raden, med en knapp till.
const tarBort = ref<number | null>(null)
const tabortfel = ref<string | null>(null)
async function taBort(k: Konto) {
  tabortfel.value = null
  try {
    await taBortKonto(k.id)
    tarBort.value = null
    await ladda()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    tabortfel.value = e instanceof Error ? e.message : String(e)
  }
}
</script>

<template>
  <header class="vyhuvud">
    <h1>Redaktionen</h1>
    <p class="ingress">
      Vilka som får logga in, med vilka roller, och jävsdeklarationen för redaktörer och utgivare på
      <RouterLink to="/om#om-jav">Om-sidan</RouterLink>. En ändring gäller direkt, utan granskning, och sparas i
      historiken. Bara utgivare ser sidan, och e-postadresserna visas bara här.
    </p>
  </header>

  <p v-if="!behorig" class="saknas" data-testid="ej-behorig">Redaktionen visas bara för utgivare.</p>
  <p v-else-if="laddar" class="saknas">Hämtar kontona …</p>
  <p v-else-if="fel" class="saknas fel" role="alert">{{ fel }}</p>
  <template v-else-if="lista">
    <section class="kort" aria-labelledby="rubrik-konton">
      <div class="rubrikrad">
        <h2 id="rubrik-konton">Konton</h2>
        <button
          v-if="redigerar !== null"
          type="button"
          class="knapp primar"
          data-testid="lagg-till-konto"
          @click="oppna()"
        >
          Lägg till konto
        </button>
      </div>
      <p class="forklaring">
        Redaktörer och utgivare står på Om-sidan med namn, roll, partimedlemskap, politiska uppdrag och anställning i
        kommunen. Läsare står inte där. Du kan inte ändra dina egna roller eller ta bort dig själv, och den sista
        utgivaren kan inte tas bort.
      </p>
      <p v-if="lista.lasarkonton_dolda" class="forklaring" data-testid="antal-lasarkonton">
        Det finns <strong class="siffror">{{ lista.antal_lasarkonton }}</strong>
        {{ lista.antal_lasarkonton === 1 ? 'läsarkonto' : 'läsarkonton' }}. Läsarnas e-postadresser och val visas inte
        här. Ge en läsare rollen redaktör genom att lägga till ett konto med läsarens e-postadress.
      </p>

      <form
        v-if="redigerar !== undefined"
        class="formular"
        data-testid="kontoformular"
        :aria-labelledby="'rubrik-formular'"
        @submit.prevent="spara"
      >
        <h3 id="rubrik-formular">
          {{ redigerar === null ? 'Lägg till konto' : `Ändra ${form.namn || 'kontot'}` }}
        </h3>
        <div class="rad">
          <label>
            Namn
            <input v-model="form.namn" type="text" required autocomplete="off" data-testid="falt-namn" />
          </label>
          <label>
            E-postadress (Google-konto)
            <input
              v-model="form.epost"
              type="email"
              required
              autocomplete="off"
              :disabled="formEgen"
              data-testid="falt-epost"
            />
          </label>
        </div>
        <fieldset class="roller" :disabled="formEgen">
          <legend>Roller</legend>
          <label class="val"><input type="checkbox" checked disabled /> Läsare</label>
          <label class="val">
            <input
              type="checkbox"
              :checked="form.roller.includes('redaktor')"
              data-testid="roll-redaktor"
              @change="vaxlaRoll('redaktor', ($event.target as HTMLInputElement).checked)"
            />
            Redaktör
          </label>
          <label class="val">
            <input
              type="checkbox"
              :checked="form.roller.includes('utgivare')"
              data-testid="roll-utgivare"
              @change="vaxlaRoll('utgivare', ($event.target as HTMLInputElement).checked)"
            />
            Utgivare
          </label>
        </fieldset>
        <p v-if="formEgen" class="hjalp" data-testid="egna-roller">
          Det här är ditt eget konto. En annan utgivare ändrar dina roller och din e-postadress.
        </p>

        <template v-if="formRedaktion">
          <p class="hjalp">Alla fälten krävs. Skriv Inga när svaret är inga.</p>
          <label>
            Partimedlemskap
            <select v-model="form.partimedlemskap" required data-testid="falt-parti">
              <option value="" disabled>Välj</option>
              <option v-for="p in lista.partier" :key="p" :value="p">
                {{ p }}
              </option>
            </select>
          </label>
          <label>
            Politiska uppdrag
            <textarea v-model="form.politiska_uppdrag" rows="2" required data-testid="falt-uppdrag" />
          </label>
          <label>
            Anställning eller uppdrag i kommunen
            <input v-model="form.anstallning_i_kommunen" type="text" required data-testid="falt-anstallning" />
          </label>
          <label class="val">
            <input v-model="form.ansvarig_utgivare" type="checkbox" data-testid="falt-ansvarig" />
            Ansvarig utgivare. Markeringen kan bara sitta på en person och flyttas hit från den som har den.
          </label>
        </template>

        <p v-if="formfel" class="fel" role="alert" data-testid="formfel">
          {{ formfel }}
        </p>
        <div class="knappar">
          <button type="submit" class="knapp primar" :disabled="sparar" data-testid="spara-konto">
            {{ sparar ? 'Sparar …' : 'Spara' }}
          </button>
          <button type="button" class="knapp" @click="stang">Avbryt</button>
        </div>
      </form>

      <p v-if="tabortfel" class="fel" role="alert" data-testid="tabortfel">
        {{ tabortfel }}
      </p>
      <p v-if="!lista.konton.length" class="saknas">Det finns inga konton.</p>
      <div v-else class="tabellram">
        <table class="tabell" data-testid="konton">
          <thead>
            <tr>
              <th scope="col">Namn</th>
              <th scope="col">E-postadress</th>
              <th scope="col">Roll</th>
              <th scope="col">Senaste inloggning</th>
              <th scope="col">Senast aktiv</th>
              <th scope="col"><span class="dold">Åtgärder</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="k in lista.konton" :key="k.id" data-testid="konto" :data-epost="k.epost">
              <th scope="row">
                {{ k.namn ?? 'Namn saknas' }}
                <span v-if="egen(k)" class="etikett">Du</span>
                <span v-if="saknarJav(k)" class="etikett saknas-etikett" data-testid="saknar-jav">
                  Jävsuppgifter saknas
                </span>
              </th>
              <td class="epost">{{ k.epost }}</td>
              <td data-testid="roll">{{ redaktionsroll(k) }}</td>
              <td class="siffror" data-testid="senaste-inloggning">
                {{ tabelldatum(k.senaste_inloggning) }}
              </td>
              <td class="siffror" data-testid="senast-aktiv">
                {{ tabelldatum(k.senast_aktiv) }}
              </td>
              <td class="atgarder">
                <template v-if="tarBort === k.id">
                  <button type="button" class="knapp fara" data-testid="bekrafta-ta-bort" @click="taBort(k)">
                    Ta bort {{ k.namn ?? 'kontot' }}
                  </button>
                  <button type="button" class="knapp" @click="tarBort = null">Avbryt</button>
                </template>
                <template v-else>
                  <button
                    type="button"
                    class="knapp"
                    data-testid="andra-konto"
                    :aria-label="`Ändra ${k.namn ?? 'kontot'}`"
                    @click="oppna(k)"
                  >
                    Ändra
                  </button>
                  <button
                    v-if="!egen(k)"
                    type="button"
                    class="knapp"
                    data-testid="ta-bort-konto"
                    :aria-label="`Ta bort ${k.namn ?? 'kontot'}`"
                    @click="((tarBort = k.id), (tabortfel = null))"
                  >
                    Ta bort
                  </button>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="kort" aria-labelledby="rubrik-historik">
      <h2 id="rubrik-historik">Historik</h2>
      <p class="forklaring">Varje ändring av ett konto, med vem som gjorde den och när. E-postadresser sparas inte.</p>
      <p v-if="!lista.historik.length" class="saknas">Inga ändringar ännu.</p>
      <ol v-else class="historik" data-testid="historik">
        <li v-for="(h, i) in lista.historik" :key="i" data-testid="historikpost">
          <span class="siffror tid">{{ tabelldatum(h.tid) }}</span>
          <strong>{{ HANDELSER[h.handelse] }}:</strong>
          {{ h.namn ?? 'namn saknas' }}, av {{ h.utford_av }}
          <ul v-if="h.andringar.length">
            <li v-for="(a, j) in h.andringar" :key="j">{{ a }}</li>
          </ul>
        </li>
      </ol>
    </section>
  </template>
</template>

<style scoped>
.vyhuvud {
  margin-bottom: 24px;
}
.ingress {
  color: var(--ink-secondary);
  margin: 0;
  max-width: 70ch;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
}
.rubrikrad {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.rubrikrad h2 {
  margin: 0;
}
.saknas {
  color: var(--ink-secondary);
}
.fel {
  margin: 0 0 12px;
  color: var(--status-critical);
}
.forklaring,
.hjalp {
  margin: 0 0 12px;
  font-size: 13px;
  color: var(--ink-secondary);
  max-width: 70ch;
}
.formular {
  display: grid;
  gap: 12px;
  max-width: 640px;
  margin: 0 0 24px;
  padding: 16px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
}
.formular h3 {
  margin: 0;
  font-size: 15px;
}
.rad {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.rad label {
  flex: 1 1 220px;
}
label {
  display: grid;
  gap: 4px;
  font-size: 13px;
  color: var(--ink-secondary);
}
label.val {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--ink);
}
input[type='text'],
input[type='email'],
select,
textarea {
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 6px 8px;
  min-height: 32px;
}
input:disabled {
  color: var(--ink-secondary);
  background: var(--page);
}
input[type='checkbox'] {
  width: 18px;
  height: 18px;
  margin: 0;
  accent-color: var(--accent);
}
.roller {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  border: 0;
  margin: 0;
  padding: 0;
}
.roller legend {
  font-size: 13px;
  color: var(--ink-secondary);
  padding: 0;
  margin-bottom: 4px;
  width: 100%;
}
.knappar,
.atgarder {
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
.knapp.primar {
  border-color: var(--accent);
  background: var(--accent);
  color: var(--surface);
}
.knapp.fara {
  border-color: var(--status-critical);
  color: var(--status-critical);
}
.knapp:disabled {
  cursor: progress;
  opacity: 0.7;
}
.tabellram {
  overflow-x: auto;
}
.tabell {
  border-collapse: collapse;
  font-size: 13px;
  width: 100%;
}
.tabell th,
.tabell td {
  padding: 8px 16px 8px 0;
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
}
.tabell thead th {
  color: var(--ink-secondary);
  font-weight: 600;
  white-space: nowrap;
}
.tabell tbody th {
  font-weight: 600;
}
.epost {
  overflow-wrap: anywhere;
}
.etikett {
  display: inline-block;
  margin-left: 6px;
  padding: 0 6px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-mark);
  font-size: 12px;
  font-weight: 400;
  color: var(--ink-secondary);
}
.saknas-etikett {
  border: 2px dashed var(--status-warning);
  color: var(--ink);
}
.siffror {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.dold {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
.historik {
  list-style: none;
  margin: 0;
  padding: 0;
  font-size: 13px;
}
.historik > li {
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
}
.historik .tid {
  color: var(--ink-secondary);
  margin-right: 8px;
}
.historik ul {
  margin: 4px 0 0;
  padding-left: 20px;
  color: var(--ink-secondary);
}
</style>
