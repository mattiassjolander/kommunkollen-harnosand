<script setup lang="ts">
// Notiser till enheten på Mitt konto: påminnelsen kl. 17.00 dagen före sammanträden (#376), och nya kallelser och bevakade
// ärenden kl. 08.00 (#377). Valen av sorter gäller alla kontots enheter. Bara påminnelsen är vald från början.
// Avstängt tills läsaren trycker på knappen, och då ställer webbläsaren sin fråga. Avsnittet visas inte när servern
// saknar nycklar, utom när kontot har enheter kvar att stänga av.
import { computed, inject, nextTick, onMounted, ref } from 'vue'
import { EjInloggad, sparaEnhetsnotiser, type Enheter, type Enhetsnotis } from '../api'
import { hamtaLage, slaPa, stangAv, stangAvAlla, stod } from '../enhetsnotiser'

const props = defineProps<{ foljer: string[]; bevakar: number }>()
const utloggad = inject<() => void>('utloggad', () => {})

const lage = ref<Enheter | null>(null)
const arbetar = ref(false)
const besked = ref('')
const fel = ref('')
const rubrik = ref<HTMLElement | null>(null)
const stodet = stod()
const SORTER: { val: Enhetsnotis; namn: string; hjalp: string }[] = [
  {
    val: 'paminnelse',
    namn: 'Påminnelse dagen före',
    hjalp:
      'Kl. 17.00 dagen före sammanträden i organ som du följer. Ändras sammanträdet därefter får du en rättelse kl. 08.00 på mötesdagen.',
  },
  { val: 'kallelser', namn: 'Nya kallelser', hjalp: 'Kl. 08.00, i organ som du följer.' },
  {
    val: 'bevakade',
    namn: 'Bevakade ärenden',
    hjalp: 'Kl. 08.00, när det finns något nytt i ett ärende som du bevakar. Notisen säger inte vilket ärende det är.',
  },
]
const valda = ref<Enhetsnotis[]>([])
const valbesked = ref('')
const valfel = ref('')
/** Utan följda organ kommer bara notiser om bevakade ärenden, och bara om läsaren bevakar något. */
const kommerNagot = computed(() => {
  const val = lage.value?.val ?? []
  return (
    (props.foljer.length > 0 && (val.includes('paminnelse') || val.includes('kallelser'))) ||
    (props.bevakar > 0 && val.includes('bevakade'))
  )
})
const visas = computed(() => !!lage.value && (!!lage.value.publik_nyckel || lage.value.antal > 0))
const antalstext = computed(() => {
  const n = lage.value?.antal ?? 0
  if (!n) return 'Ingen enhet har notiser.'
  return n === 1 ? '1 enhet har notiser.' : `${n} enheter har notiser.`
})

onMounted(async () => {
  try {
    lage.value = await hamtaLage()
    valda.value = lage.value.val
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    // Resten av sidan fungerar utan avsnittet.
  }
})

async function sparaVal() {
  arbetar.value = true
  besked.value = fel.value = valbesked.value = valfel.value = ''
  try {
    const { val } = await sparaEnhetsnotiser(valda.value)
    valda.value = val
    if (lage.value) lage.value = { ...lage.value, val }
    valbesked.value = 'Sparat. Valen gäller alla dina enheter.'
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    valfel.value = 'Valen kunde inte sparas. Försök igen.'
  } finally {
    arbetar.value = false
  }
}

async function gor(arbete: () => Promise<string>, felbesked: string) {
  arbetar.value = true
  besked.value = fel.value = valbesked.value = valfel.value = ''
  try {
    besked.value = await arbete()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = felbesked
  } finally {
    arbetar.value = false
  }
  // Knappen byts ut, så fokus går till rubriken.
  await nextTick()
  if (document.activeElement === document.body) rubrik.value?.focus({ preventScroll: true })
}

const pa = () =>
  gor(async () => {
    const svar = await slaPa(lage.value!.publik_nyckel!)
    if (svar === 'inget-svar') return 'Notiserna är inte påslagna, eftersom du inte tillät dem.'
    if (svar === 'blockerad')
      return 'Notiser från Kommunkollen är blockerade på den här enheten. Tillåt dem i webbläsarens eller telefonens inställningar och försök igen.'
    lage.value = svar
    // Det som är ikryssat gäller, också när läsaren inte har tryckt på Spara valen.
    const { val } = await sparaEnhetsnotiser(valda.value)
    lage.value = { ...svar, val }
    valda.value = val
    return 'Notiserna är påslagna på den här enheten.'
  }, 'Notiserna kunde inte slås på. Försök igen.')

const av = () =>
  gor(async () => {
    lage.value = await stangAv()
    return 'Notiserna är avstängda på den här enheten.'
  }, 'Notiserna kunde inte stängas av. Försök igen.')

const avAlla = () =>
  gor(async () => {
    lage.value = await stangAvAlla()
    return 'Notiserna är avstängda på alla enheter.'
  }, 'Notiserna kunde inte stängas av. Försök igen.')
</script>

<template>
  <section v-if="visas && lage" class="kort" aria-labelledby="konto-enhetsnotiser" data-testid="enhetsnotiser">
    <h2 id="konto-enhetsnotiser" ref="rubrik" tabindex="-1">Notiser till enheten</h2>
    <p>
      Få notiser i mobilen eller datorn, också när Kommunkollen inte är öppet. Texten kan synas på låst skärm.
    </p>
    <form v-if="lage.denna || lage.antal || stodet === 'ja'" @submit.prevent="sparaVal">
      <fieldset class="sorter">
        <legend>Det här vill du få</legend>
        <label v-for="s in SORTER" :key="s.val" class="sort">
          <input
            v-model="valda"
            type="checkbox"
            :value="s.val"
            :aria-describedby="`sort-${s.val}`"
            data-testid="enhetsnotis-sort"
          />
          <span>
            {{ s.namn }}
            <span :id="`sort-${s.val}`" class="hjalp" aria-hidden="true">{{ s.hjalp }}</span>
          </span>
        </label>
      </fieldset>
      <button type="submit" class="knapp" :disabled="arbetar" data-testid="spara-enhetsnotiser">Spara valen</button>
      <p v-if="valbesked" class="klart" role="status" data-testid="enhetsnotiser-sparade">{{ valbesked }}</p>
      <p v-if="valfel" class="fel" role="alert">{{ valfel }}</p>
    </form>
    <template v-if="lage.denna">
      <p data-testid="enhetsnotiser-pa"><strong>Notiserna är på på den här enheten.</strong></p>
      <p v-if="!kommerNagot" data-testid="enhetsnotiser-inget-kommer">
        Med dina val kommer inga notiser. <a href="#konto-folj">Följ ett organ</a> eller
        <a href="#konto-bevakade">bevaka ett ärende</a>, och välj ovan vad du vill få.
      </p>
      <button type="button" class="knapp" :disabled="arbetar" data-testid="stang-av-notiser" @click="av">
        Stäng av på den här enheten
      </button>
    </template>
    <template v-else-if="lage.publik_nyckel">
      <p v-if="stodet === 'installera-forst'" data-testid="enhetsnotiser-iphone">
        På iPhone och iPad fungerar notiser bara i appen på hemskärmen. Gör först stegen under
        <a href="#konto-app">Kommunkollen som app</a>, och slå sedan på notiserna i appen.
      </p>
      <p v-else-if="stodet === 'nej'" data-testid="enhetsnotiser-stods-inte">
        Den här webbläsaren kan inte ta emot notiser.
      </p>
      <p v-else-if="!props.foljer.length && !props.bevakar" data-testid="enhetsnotiser-valj-organ">
        <a href="#konto-folj">Följ först minst ett organ</a> eller <a href="#konto-bevakade">bevaka ett ärende</a>. Sedan
        kan du slå på notiserna här.
      </p>
      <template v-else>
        <p>
          När du slår på notiserna samtycker du till att vi sparar enhetens notisadress och skickar det du har valt. Notiserna går krypterade via
          webbläsarens tillverkare, som kan finnas utanför EU. Du kan stänga av dem när du vill. Läs mer i
          <RouterLink to="/integritet#ip-enhetsnotiser">integritetspolicyn</RouterLink>.
        </p>
        <button type="button" class="knapp fylld" :disabled="arbetar" data-testid="sla-pa-notiser" @click="pa">
          Slå på notiser på den här enheten
        </button>
      </template>
    </template>
    <p v-if="besked" class="klart" role="status" data-testid="enhetsnotiser-besked">{{ besked }}</p>
    <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
    <div class="alla">
      <p data-testid="enhetsnotiser-antal">{{ antalstext }}</p>
      <button
        v-if="lage.antal"
        type="button"
        class="knapp"
        :disabled="arbetar"
        data-testid="stang-av-alla-notiser"
        @click="avAlla"
      >
        Stäng av på alla enheter
      </button>
    </div>
  </section>
</template>

<style scoped>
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
#konto-enhetsnotiser:focus {
  outline: none;
}
p {
  max-width: 72ch;
  line-height: 1.55;
}
.sorter {
  border: 0;
  margin: 0 0 12px;
  padding: 0;
}
.sorter legend {
  padding: 0;
  margin-bottom: 4px;
  font-weight: 600;
}
.sort {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  min-height: 44px;
  padding: 6px 0;
  max-width: 72ch;
  line-height: 1.55;
  cursor: pointer;
}
.sort input {
  flex: none;
  width: 18px;
  height: 18px;
  margin: 3px 0 0;
  accent-color: var(--accent);
}
.hjalp {
  display: block;
  color: var(--ink-secondary);
  font-size: 13px;
}
form {
  margin-bottom: 20px;
}
.alla {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}
.alla p {
  margin: 0;
}
.klart {
  color: var(--ink-secondary);
}
.fel {
  color: var(--status-critical);
  font-size: 13px;
}
.knapp {
  font: inherit;
  min-height: 44px;
  padding: 10px 16px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.knapp.fylld {
  font-weight: 600;
  border-color: var(--accent);
  background: var(--accent);
  color: var(--surface);
}
.knapp:disabled {
  cursor: progress;
  opacity: 0.7;
}
@media (max-width: 600px) {
  .kort {
    padding: 16px;
  }
}
</style>
