<script setup lang="ts">
// Länkar till tidningsartiklar (#238): utkast → granskad → publicerad (ADR-0002). En redaktör lägger till länken på
// ett sammanträde eller en behandling. En utgivare som inte är samma person granskar och publicerar den, och kan
// kassera ett utkast eller en granskad länk och återkalla en publicerad. Redaktören kan ta bort sitt eget utkast.
import { computed, inject, onMounted, ref, type Ref } from 'vue'
import {
  Andrad,
  aterkallaArtikellank,
  EjInloggad,
  granskaArtikellank,
  hamtaArtikellankar,
  kasseraArtikellank,
  publiceraArtikellank,
  taBortArtikellank,
  type Artikellanksrad,
  type Artikellankstatus,
  type Jag,
} from '../../api'
import { datum } from '../../format'
import Kasseringsformular from '../../components/Kasseringsformular.vue'

const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const roller = computed(() => jag.value?.roller ?? [])
const behorig = computed(() => roller.value.includes('redaktor') || roller.value.includes('utgivare'))
const arUtgivare = computed(() => roller.value.includes('utgivare'))

const alla = ref<Artikellanksrad[]>([])
const laddar = ref(true)
const fel = ref<string | null>(null)
// Felet från ett steg, i kortet som det gäller.
const stegfel = ref<{ id: number; text: string } | null>(null)
const arbetar = ref<number | null>(null)
const andras = ref<{ id: number; lage: 'kassera' | 'aterkalla' } | null>(null)
const motivering = ref('')

const STATUS: { status: Artikellankstatus; titel: string; text: string }[] = [
  { status: 'utkast', titel: 'Utkast', text: 'Väntar på att en utgivare granskar dem.' },
  { status: 'granskad', titel: 'Granskade', text: 'Väntar på att en utgivare publicerar dem.' },
  { status: 'publicerad', titel: 'Publicerade', text: 'Visas för läsarna på sammanträdet, behandlingen och ärendet.' },
  { status: 'aterkallad', titel: 'Återkallade och kasserade', text: 'Visas inte för läsarna.' },
]

async function ladda() {
  try {
    alla.value = await hamtaArtikellankar()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
onMounted(() => (behorig.value ? ladda() : (laddar.value = false)))

// Har uppgiften ändrats sedan den hämtades visas den nya versionen, och knappen gäller därefter den (#330).
async function steg(l: Artikellanksrad, gor: (l: Artikellanksrad) => Promise<unknown>) {
  arbetar.value = l.id
  stegfel.value = null
  try {
    await gor(l)
    andras.value = null
    motivering.value = ''
    await ladda()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    if (e instanceof Andrad) await ladda()
    stegfel.value = { id: l.id, text: e instanceof Error ? e.message : String(e) }
  } finally {
    arbetar.value = null
  }
}

const egen = (l: Artikellanksrad) => l.redaktor === jag.value?.epost
function lank(l: Artikellanksrad): string {
  const s = `/politik/sammantraden/${l.sammantrade.id}`
  return l.paragraf === null ? s : `${s}/paragraf/${l.paragraf}`
}
</script>

<template>
  <header class="vyhuvud">
    <h1>Tidningsartiklar</h1>
    <p class="ingress">
      Länkar till tidningsartiklar om sammanträden och behandlingar. Tidningarna samlas inte in automatiskt. En
      redaktör lägger till länken på sammanträdet eller behandlingen, och en utgivare som inte är samma person
      granskar och publicerar den.
    </p>
  </header>

  <p v-if="!behorig" class="saknas">Länkarna visas bara för redaktörer och utgivare.</p>
  <p v-else-if="laddar">Hämtar länkar…</p>
  <template v-else>
    <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
    <section v-for="g in STATUS" :key="g.status" :aria-labelledby="`rubrik-${g.status}`" class="grupp">
      <h2 :id="`rubrik-${g.status}`">
        {{ g.titel }} <span class="antal">({{ alla.filter((l) => l.status === g.status).length }})</span>
      </h2>
      <p class="anteckning">{{ g.text }}</p>
      <ul class="lista" :data-testid="`artikellankar-${g.status}`">
        <li
          v-for="l in alla.filter((x) => x.status === g.status)"
          :key="l.id"
          class="kort"
          data-testid="artikellank-rad"
          :data-id="l.id"
        >
          <p class="var">
            <RouterLink :to="lank(l)">
              {{ l.sammantrade.organ.namn }} {{ l.sammantrade.datum
              }}<template v-if="l.paragraf !== null"> § {{ l.paragraf }} {{ l.rubrik }}</template
              ><template v-else>, hela sammanträdet</template>
            </RouterLink>
          </p>
          <dl class="falt">
            <dt>Artikel</dt>
            <dd><a :href="l.url" target="_blank" rel="noopener noreferrer">{{ l.titel }}</a></dd>
            <dt>Källa</dt>
            <dd>{{ l.kalla }}</dd>
            <dt>Datum</dt>
            <dd>{{ datum(l.datum) }}</dd>
            <dt>Adress</dt>
            <dd class="adress">{{ l.url }}</dd>
            <template v-if="l.aterkallad">
              <dt>{{ l.publicerad ? 'Återkallad' : 'Kasserad' }}</dt>
              <dd data-testid="aterkallelse">{{ l.aterkallelse }} ({{ l.aterkallad_av }} {{ datum(l.aterkallad) }})</dd>
            </template>
          </dl>
          <p class="anteckning">
            Tillagd av {{ l.redaktor }} {{ datum(l.skapad) }}<template v-if="l.granskad_av">
              · granskad av {{ l.granskad_av }}</template
            ><template v-if="l.publicerad_av"> · publicerad av {{ l.publicerad_av }}</template>
          </p>
          <p v-if="stegfel?.id === l.id" class="fel" role="alert" data-testid="stegfel">{{ stegfel.text }}</p>
          <div class="knappar">
            <template v-if="arUtgivare && !egen(l)">
              <button
                v-if="l.status === 'utkast'"
                type="button"
                class="knapp primar"
                :disabled="arbetar === l.id"
                data-testid="granska"
                @click="steg(l, granskaArtikellank)"
              >
                Markera som granskad
              </button>
              <button
                v-if="l.status === 'granskad'"
                type="button"
                class="knapp primar"
                :disabled="arbetar === l.id"
                data-testid="publicera"
                @click="steg(l, publiceraArtikellank)"
              >
                Publicera
              </button>
            </template>
            <p v-else-if="egen(l) && ['utkast', 'granskad'].includes(l.status)" class="anteckning" data-testid="egen">
              Din egen länk. En annan utgivare godkänner den.
            </p>
            <button
              v-if="arUtgivare && ['utkast', 'granskad'].includes(l.status) && andras?.id !== l.id"
              type="button"
              class="knapp"
              data-testid="kassera"
              @click="andras = { id: l.id, lage: 'kassera' }"
            >
              Kassera
            </button>
            <button
              v-if="arUtgivare && l.status === 'publicerad' && andras?.id !== l.id"
              type="button"
              class="knapp"
              data-testid="aterkalla"
              @click="andras = { id: l.id, lage: 'aterkalla' }"
            >
              Återkalla
            </button>
            <button
              v-if="egen(l) && l.status === 'utkast'"
              type="button"
              class="knapp"
              :disabled="arbetar === l.id"
              data-testid="ta-bort"
              @click="steg(l, (x) => taBortArtikellank(x.id))"
            >
              Ta bort utkastet
            </button>
          </div>
          <Kasseringsformular
            v-if="andras?.id === l.id && andras.lage === 'kassera'"
            uppgiften="länken"
            :arbetar="arbetar === l.id"
            @kassera="(m) => steg(l, (x) => kasseraArtikellank(x, m))"
            @avbryt="andras = null"
          />
          <form
            v-if="andras?.id === l.id && andras.lage === 'aterkalla'"
            class="aterkalla"
            data-testid="aterkalla-formular"
            @submit.prevent="steg(l, (x) => aterkallaArtikellank(x, motivering))"
          >
            <label>
              Varför länken återkallas
              <textarea v-model="motivering" rows="2" required data-testid="aterkalla-motivering" />
            </label>
            <div class="knappar">
              <button type="submit" class="knapp primar" :disabled="arbetar === l.id" data-testid="spara-aterkallelse">
                Återkalla länken
              </button>
              <button type="button" class="knapp" @click="andras = null">Avbryt</button>
            </div>
          </form>
        </li>
      </ul>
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
.grupp {
  margin-bottom: 32px;
}
.grupp h2 {
  margin-bottom: 4px;
}
.antal {
  color: var(--ink-muted);
  font-weight: 400;
}
.lista {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
  display: grid;
  gap: 12px;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px 20px;
}
.var {
  margin: 0 0 8px;
  font-weight: 600;
}
.falt {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 4px 16px;
  margin: 0 0 8px;
  font-size: 13px;
}
.falt dt {
  color: var(--ink-muted);
}
.falt dd {
  margin: 0;
}
.adress {
  word-break: break-all;
  color: var(--ink-secondary);
}
.anteckning {
  font-size: 12px;
  color: var(--ink-secondary);
  margin: 0 0 8px;
}
.saknas {
  color: var(--ink-muted);
}
.knappar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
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
.aterkalla {
  display: grid;
  gap: 10px;
  max-width: 640px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}
.aterkalla label {
  display: grid;
  gap: 4px;
  font-size: 13px;
  color: var(--ink-secondary);
}
.aterkalla textarea {
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 6px 8px;
}
.fel {
  color: var(--status-critical);
}
</style>
