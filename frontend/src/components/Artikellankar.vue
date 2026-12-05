<script setup lang="ts">
// Länkar till tidningsartiklar (#238) på ett sammanträde, en behandling eller ett ärende. Läsaren ser de publicerade.
// En redaktör kan lägga till en länk på sammanträdet eller behandlingen. Den sparas som utkast, och en utgivare som
// inte är samma person granskar och publicerar den under Redaktion › Tidningsartiklar (ADR-0002).
import { computed, inject, ref, type Ref } from 'vue'
import { EjInloggad, skapaArtikellank, type Artikellank, type Jag, type Sammantradesartikel } from '../api'
import { datum } from '../format'

const props = withDefaults(
  defineProps<{
    /** På sammanträdet har varje länk paragraferna den gäller (#273). */
    lankar: (Artikellank & Partial<Pick<Sammantradesartikel, 'behandlingar'>>)[]
    /** Sammanträdet en ny länk läggs på. Utan det kan inga länkar läggas till här (ärendet). */
    sammantradeId?: number
    /** Behandlingen en ny länk läggs på, eller null för hela sammanträdet. */
    paragraf?: number | null
    /** Visa vilken behandling länken gäller (på ärendet). */
    visaBehandling?: boolean
  }>(),
  { sammantradeId: undefined, paragraf: null, visaBehandling: false },
)

const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const arRedaktor = computed(() => jag.value?.roller.includes('redaktor') ?? false)
const kanLaggaTill = computed(() => arRedaktor.value && props.sammantradeId !== undefined)

const oppen = ref(false)
const url = ref('')
const titel = ref('')
const kalla = ref('Tidningen Ångermanland')
const artikeldatum = ref('')
const arbetar = ref(false)
const fel = ref<string | null>(null)
const sparad = ref(false)
const idag = new Date().toLocaleDateString('sv-SE')

async function spara() {
  if (props.sammantradeId === undefined) return
  arbetar.value = true
  fel.value = null
  try {
    await skapaArtikellank({
      sammantrade_id: props.sammantradeId,
      paragraf: props.paragraf,
      url: url.value.trim(),
      titel: titel.value,
      kalla: kalla.value,
      datum: artikeldatum.value,
    })
    sparad.value = true
    oppen.value = false
    url.value = ''
    titel.value = ''
    artikeldatum.value = ''
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    arbetar.value = false
  }
}

function behandlingslank(l: Artikellank): string {
  const s = `/politik/sammantraden/${l.sammantrade.id}`
  return l.paragraf === null ? s : `${s}/paragraf/${l.paragraf}`
}
</script>

<template>
  <section
    v-if="lankar.length || kanLaggaTill"
    id="tidningsartiklar"
    class="kort"
    aria-labelledby="artikel-rubrik"
    data-testid="artikellankar"
  >
    <h2 id="artikel-rubrik">Tidningsartiklar</h2>
    <template v-if="lankar.length">
      <p class="anteckning">
        Länkar till artiklar som redaktionen har lagt till. Artiklarna finns hos tidningarna och kan ligga bakom
        betalvägg.
      </p>
      <ul class="lista">
        <li v-for="l in lankar" :key="l.id" data-testid="artikellank">
          <a :href="l.url" target="_blank" rel="noopener noreferrer">{{ l.titel }}</a>
          <span class="meta">
            {{ l.kalla }} · {{ datum(l.datum) }}<template v-if="visaBehandling">
              ·
              <RouterLink :to="behandlingslank(l)">
                {{ l.sammantrade.organ.namn }} {{ l.sammantrade.datum
                }}<template v-if="l.paragraf !== null"> § {{ l.paragraf }}</template>
              </RouterLink>
            </template>
          </span>
          <span v-if="l.behandlingar?.length" class="meta" data-testid="artikelns-behandlingar">
            Om
            <template v-for="(b, i) in l.behandlingar" :key="b.paragraf"
              ><template v-if="i">, </template
              ><RouterLink :to="`/politik/sammantraden/${l.sammantrade.id}/paragraf/${b.paragraf}`"
                >{{ b.rubrik ? `§ ${b.paragraf} ${b.rubrik}` : `§ ${b.paragraf}` }}</RouterLink
              ></template
            >
          </span>
        </li>
      </ul>
    </template>
    <p v-else class="anteckning">Inga länkar till tidningsartiklar är publicerade här.</p>

    <template v-if="kanLaggaTill">
      <p v-if="sparad" class="anteckning" role="status" data-testid="artikellank-sparad">
        Länken är sparad som utkast. Den visas när en utgivare har granskat och publicerat den under
        <RouterLink to="/redaktion/tidningsartiklar">Tidningsartiklar</RouterLink>.
      </p>
      <button
        v-if="!oppen"
        type="button"
        class="knapp"
        data-testid="lagg-till-artikellank"
        @click="(oppen = true), (sparad = false)"
      >
        Lägg till en tidningsartikel
      </button>
      <form v-else class="formular" data-testid="artikellank-formular" @submit.prevent="spara">
        <label>
          Artikelns adress
          <input v-model="url" type="url" required placeholder="https://" data-testid="artikel-url" />
        </label>
        <label>
          Titel
          <input v-model="titel" type="text" required maxlength="300" data-testid="artikel-titel" />
        </label>
        <div class="rad">
          <label>
            Källa
            <input v-model="kalla" type="text" required maxlength="100" data-testid="artikel-kalla" />
          </label>
          <label>
            Datum
            <input v-model="artikeldatum" type="date" required :max="idag" data-testid="artikel-datum" />
          </label>
        </div>
        <p class="anteckning">
          Länken sparas som utkast och visas för läsarna när en annan person med rollen utgivare har granskat och
          publicerat den.
        </p>
        <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
        <div class="knappar">
          <button type="submit" class="knapp primar" :disabled="arbetar" data-testid="spara-artikellank">
            Spara som utkast
          </button>
          <button type="button" class="knapp" @click="oppen = false">Avbryt</button>
        </div>
      </form>
    </template>
  </section>
</template>

<style scoped>
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 20px 24px;
  margin-bottom: 16px;
}
.kort h2 {
  margin-bottom: 8px;
}
.anteckning {
  font-size: 12px;
  color: var(--ink-secondary);
  margin: 0 0 12px;
}
.lista {
  list-style: none;
  margin: 0 0 12px;
  padding: 0;
  display: grid;
  gap: 8px;
}
.meta {
  display: block;
  font-size: 12px;
  color: var(--ink-secondary);
}
.formular {
  display: grid;
  gap: 10px;
  max-width: 640px;
}
.formular label {
  display: grid;
  gap: 4px;
  font-size: 13px;
  color: var(--ink-secondary);
}
.formular input {
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 6px 8px;
}
.rad {
  display: grid;
  grid-template-columns: 2fr 1fr;
  gap: 12px;
}
.knappar {
  display: flex;
  gap: 8px;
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
.fel {
  color: var(--status-critical);
  margin: 0;
}
</style>
