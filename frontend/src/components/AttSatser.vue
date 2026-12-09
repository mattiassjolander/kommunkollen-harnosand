<script setup lang="ts">
import { computed } from 'vue'
import type { OlastTabell as Olast } from '../api'
import { lopandeDelar, textdelar } from '../tabelltext'
import Beslutstabell from './Beslutstabell.vue'
import OlastTabell from './OlastTabell.vue'

/**
 * En text med inledning och att-satser, som ett yrkande (#284) eller ett beslut (#296). Från `listaFran` att-satser
 * står inledningen över en punktlista med satserna. Annars är texten löptext, med inledningen och satserna i följd.
 * Satserna står som i protokollet, och API:t har redan fogat ihop radbrytningarna inuti dem.
 *
 * En tabell i texten (#321), rader med tabbtecken, visas som en tabell där den står. En tabell som inte kunde läsas ut
 * får en reservruta under texten, med en länk till sidan i dokumentet.
 */
const props = withDefaults(defineProps<{
  inledning: string | null
  attSatser: string[]
  /** Hur många att-satser som ger en punktlista: en för yrkandena, två för besluten. */
  listaFran?: number
  /** Etiketten för skärmläsare på tabellens ram, t.ex. "Tabell i beslutet § 186". */
  tabelletikett?: string
  olastaTabeller?: Olast[]
  /** Dokumentet som reservrutan länkar till. */
  dokument?: 'protokollet' | 'kallelsen'
}>(), { listaFran: 1, tabelletikett: 'Tabell i beslutet', olastaTabeller: () => [], dokument: 'protokollet' })

const lista = computed(() => props.attSatser.length >= props.listaFran)
const lopande = computed(() => lopandeDelar([props.inledning, ...props.attSatser]))
const inledningen = computed(() => textdelar(props.inledning))
const satserna = computed(() => props.attSatser.map((a) => textdelar(a)))
const antalTabeller = computed(() =>
  [props.inledning, ...props.attSatser].reduce((n, t) => n + textdelar(t).filter((d) => d.typ === 'tabell').length, 0),
)
// Flera tabeller i samma text får var sin etikett, så att ramarna går att skilja åt.
function etikett(nummer: number): string {
  return antalTabeller.value > 1 ? `${props.tabelletikett}, ${nummer} av ${antalTabeller.value}` : props.tabelletikett
}
// Tabellens nummer i texten: tabellerna räknas i inledningen och sedan i satserna.
function nummer(sats: number, del: number): number {
  const fore = [props.inledning, ...props.attSatser.slice(0, sats)]
  const iTexten = fore.reduce((n, t) => n + textdelar(t).filter((d) => d.typ === 'tabell').length, 0)
  const delar = sats < 0 ? inledningen.value : satserna.value[sats]
  const iSatsen = delar.slice(0, del).filter((d) => d.typ === 'tabell').length
  return (sats < 0 ? 0 : iTexten) + iSatsen + 1
}
function lopandeNummer(del: number): number {
  return lopande.value.slice(0, del).filter((d) => d.typ === 'tabell').length + 1
}
</script>

<template>
  <div class="att-satstext">
    <template v-if="lista">
      <template v-for="(d, k) in inledningen" :key="`i${k}`">
        <p v-if="d.typ === 'text'" data-testid="inledning">{{ d.text }}</p>
        <Beslutstabell v-else :rader="d.rader" :etikett="etikett(nummer(-1, k))" />
      </template>
      <ul class="att-satser" data-testid="att-satser">
        <li v-for="(delar, s) in satserna" :key="s" data-testid="att-sats">
          <template v-for="(d, k) in delar" :key="k">
            <template v-if="d.typ === 'text'">{{ d.text }}</template>
            <Beslutstabell v-else :rader="d.rader" :etikett="etikett(nummer(s, k))" />
          </template>
        </li>
      </ul>
    </template>
    <template v-else>
      <template v-for="(d, k) in lopande" :key="k">
        <p v-if="d.typ === 'text'" data-testid="lopande">{{ d.text }}</p>
        <Beslutstabell v-else :rader="d.rader" :etikett="etikett(lopandeNummer(k))" />
      </template>
    </template>
    <OlastTabell v-for="t in olastaTabeller" :key="t.sida" :tabell="t" :dokument="dokument" />
  </div>
</template>

<style scoped>
p {
  margin: 0;
  max-width: 80ch;
}
.att-satser {
  margin: 4px 0 0;
  padding-left: 1.5em;
  max-width: 80ch;
  list-style: disc;
}
.att-satser li + li {
  margin-top: 4px;
}
</style>
