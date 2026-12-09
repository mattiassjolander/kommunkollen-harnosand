<script setup lang="ts">
// Budget jämfört med utfall per budgetår (#83, kravspec 3.2). Antagen budget ur årsplanen, reviderad budget och
// utfall ur årsredovisningen och helårsprognos ur delårsrapporten, för årets resultat och per nämnd. Varje siffra
// länkar till sidan i dokumentet. Året står i URL:en (?ar=). Ändringarna av budgeten under året visas med
// beslutet de kommer från, och dokumentens förklaringar till avvikelserna som citat vid nämnden (#134).
// Nyckeltal för året ur Kolada och SCB, och investeringar och finansiering ur dokumenten med kontroll mot SCB (#322).
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  EjInloggad,
  Saknas,
  hamtaUppfoljning,
  hamtaUppfoljningsar,
  kortankare,
  type Arsnyckeltal,
  type Avvikelseorsak,
  type Budgetavvikelse,
  type Budgetbeslut,
  type Finansieringsrad,
  type Sidbelopp,
  type Uppfoljning,
} from '../api'
import { datum, tal } from '../format'
import { laddaNer, skillnad } from '../analys'
import Resultatstaplar, { type Resultatstapel } from '../components/Resultatstaplar.vue'
import Avvikelsediagram, { type Avvikelserad } from '../components/Avvikelsediagram.vue'
import Statkort from '../components/Statkort.vue'

const utloggad = inject<() => void>('utloggad', () => {})
const route = useRoute()
const router = useRouter()
const arlista = ref<number[]>([])
const data = ref<Uppfoljning | null>(null)
const aterkallad = ref(false)
const laddar = ref(true)
const fel = ref<string | null>(null)

const ar = computed<number | null>({
  get: () => (typeof route.query.ar === 'string' ? Number(route.query.ar) : (arlista.value[0] ?? null)),
  set: (v) => router.replace({ query: { ...route.query, ar: v ? String(v) : undefined } }),
})

async function ladda() {
  if (ar.value === null) return
  laddar.value = true
  fel.value = null
  data.value = null
  aterkallad.value = false
  try {
    const svar = await hamtaUppfoljning(ar.value)
    if ('aterkallad' in svar && svar.aterkallad === true) aterkallad.value = true
    else data.value = svar as Uppfoljning
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    if (!(e instanceof Saknas)) fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}

onMounted(async () => {
  try {
    arlista.value = (await hamtaUppfoljningsar()).map((x) => x.budgetar)
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
    laddar.value = false
    return
  }
  if (ar.value === null) laddar.value = false
  else await ladda()
})
watch(() => route.query.ar, ladda)

const ars = computed(() => data.value?.dokument.arsredovisning ?? null)
const delar = computed(() => data.value?.dokument.delarsrapport ?? null)
const res = computed(() => data.value?.berakning.resultat ?? null)
const namnder = computed(() => data.value?.berakning.namnder ?? [])
const avvikande = computed(() => namnder.value.filter((n) => n.kontroll && !n.kontroll.stammer))
const kontrollerade = computed(
  () => namnder.value.filter((n) => n.kontroll).length + (res.value?.kontroll ? 1 : 0),
)

const mnkr = (v: number | null | undefined) => (v === null || v === undefined ? '–' : tal(v, 'mnkr'))
const med = (a: Budgetavvikelse | null) => (a ? skillnad(a.mnkr, 'mnkr') : '–')
const procent = (a: Budgetavvikelse | null) => (a && a.procent !== null ? skillnad(a.procent, '').replace(/$/, ' %') : '')
const sidlank = (url: string | undefined, b: { sida: number | null } | null) => (url && b?.sida ? `${url}#page=${b.sida}` : url)
const antagenLank = (b: Sidbelopp | null) =>
  data.value?.antagen ? sidlank(data.value.antagen.original, b) : undefined
const behandling = computed(() => data.value?.antagen?.behandling ?? null)

// Diagrammen ovanför tabellerna. Ett värde som saknas ger ingen stapel.
const kalltext = (titel: string | undefined, b: Sidbelopp | null) =>
  [titel ?? 'Källan saknas', b?.sida ? `s. ${b.sida}` : null].filter(Boolean).join(', ')
const resultatstaplar = computed<Resultatstapel[]>(() => {
  const r = res.value
  if (!r) return []
  const s: Resultatstapel[] = []
  if (r.antagen) s.push({ id: 'antagen', titel: 'Antagen budget', varde: r.antagen.mnkr, kalla: kalltext(data.value?.antagen?.titel, r.antagen) })
  if (r.reviderad) s.push({ id: 'reviderad', titel: 'Reviderad budget', varde: r.reviderad.mnkr, kalla: kalltext(ars.value?.titel, r.reviderad) })
  if (r.prognos) s.push({ id: 'prognos', titel: 'Helårsprognos i delårsrapporten', varde: r.prognos.mnkr, kalla: kalltext(delar.value?.titel, r.prognos) })
  if (r.utfall) s.push({ id: 'utfall', titel: 'Utfall', varde: r.utfall.mnkr, kalla: kalltext(ars.value?.titel, r.utfall), markerad: true })
  return s
})
const resultatreferens = computed(() => (res.value?.antagen ? { titel: 'Antagen budget', varde: res.value.antagen.mnkr } : null))

// Avvikelsen i procent av en budget på 0 går inte att räkna, och stapeln skulle bara visa nettokostnaden.
const nollbudget = computed(() => namnder.value.filter((n) => n.reviderad?.mnkr === 0 && n.avvikelse_reviderad))
const avvikelserader = computed<Avvikelserad[]>(() =>
  namnder.value
    .filter((n) => n.avvikelse_reviderad && n.reviderad && n.reviderad.mnkr !== 0)
    .sort((a, b) => b.avvikelse_reviderad!.mnkr - a.avvikelse_reviderad!.mnkr)
    .map((n) => ({
      id: n.organ,
      titel: n.organ,
      varde: n.avvikelse_reviderad!.mnkr,
      procent: n.avvikelse_reviderad!.procent,
      prognos: n.prognosavvikelse?.mnkr ?? null,
      detaljer: [
        n.avvikelse_antagen ? `${med(n.avvikelse_antagen)} mot antagen budget` : 'Ingen antagen budget i årsplanen',
        n.prognosavvikelse ? `${med(n.prognosavvikelse)} enligt prognosen i delårsrapporten` : 'Ingen prognos i delårsrapporten',
      ],
      kalla: [
        kalltext(ars.value?.titel, n.utfall),
        ...(n.prognosavvikelse ? [kalltext(delar.value?.titel, n.prognosavvikelse)] : []),
      ],
    })),
)
// Revideringarna grupperade per beslut, i den ordning de står i filen, och resten som inte är kopplad till beslut.
interface Beslutsgrupp {
  nyckel: string
  beslut: Budgetbeslut
  belopp_sida: number | null
  andringar: { organ: string; mnkr: number }[]
}
const beslutsgrupper = computed<Beslutsgrupp[]>(() => {
  const grupper = new Map<string, Beslutsgrupp>()
  for (const n of namnder.value) {
    for (const r of n.revideringar) {
      const nyckel = `${r.beslut.organ} ${r.beslut.datum} ${r.beslut.paragraf}`
      if (!grupper.has(nyckel)) grupper.set(nyckel, { nyckel, beslut: r.beslut, belopp_sida: r.belopp_sida, andringar: [] })
      grupper.get(nyckel)!.andringar.push({ organ: n.organ, mnkr: r.mnkr })
    }
  }
  return [...grupper.values()].sort((a, b) => a.beslut.datum.localeCompare(b.beslut.datum))
})
const ejKopplade = computed(() => namnder.value.filter((n) => n.ej_kopplat !== null))
const beslutLank = (b: Budgetbeslut) =>
  b.hittad && b.sammantrade_id ? `/politik/sammantraden/${b.sammantrade_id}/paragraf/${b.paragraf}` : null
const orsakskalla = (o: Avvikelseorsak) => (o.dokument === 'arsredovisning' ? ars.value : delar.value)
const kolumner = computed(() => 3 + (delar.value ? 1 : 0) + (ars.value ? 2 : 0))

// Nyckeltal för året (#322): korten visar budgetåret, riket och året före. Utan något värde för året finns inget
// bokslut i Kolada och SCB än, och då visas en mening i stället för korten.
const arstext = computed(() => String(data.value?.budgetar ?? ''))
const nyckeltal = computed(() => data.value?.nyckeltal ?? [])
const harUtfall = computed(() =>
  nyckeltal.value.some((k) => k.nyckeltal.serie?.punkter.some((p) => p.period === arstext.value && p.varde !== null)),
)
const kortlank = (k: Arsnyckeltal) => ({
  path: '/ekonomi',
  query: k.per_invanare ? { enhet: 'inv' } : {},
  hash: `#${kortankare(k.kort)}`,
})
// Källraden: Kolada och SCB med senaste hämtning, som på Ekonomisidan. Det beräknade måttet bygger på dem båda.
const nyckeltalskallor = computed(() => {
  const kallor = new Map<string, { titel: string; url: string; hamtad: string | null }>()
  for (const k of nyckeltal.value) {
    const s = k.nyckeltal.serie
    if (!s || s.matt.datakalla.id === 'kommunkollen') continue
    const senast = s.punkter.map((p) => p.hamtad).sort().pop() ?? null
    const f = kallor.get(s.matt.datakalla.id)
    kallor.set(s.matt.datakalla.id, {
      titel: s.matt.datakalla.titel,
      url: s.matt.datakalla.url,
      hamtad: [f?.hamtad, senast].filter((t): t is string => !!t).sort().pop() ?? null,
    })
  }
  return [...kallor.values()]
})

// Investeringar och finansiering (#322): det som dokumentet anger, med sida. Inget räknas fram.
const finansiering = computed(() => data.value?.berakning.finansiering?.rader ?? null)
const finansieringsfalt = [
  { id: 'budget', titel: 'Budget' },
  { id: 'prognos', titel: 'Prognos (delår)' },
  { id: 'utfall', titel: 'Utfall' },
  { id: 'avvikelse', titel: 'Avvikelse enligt dokumentet' },
] as const
const faltlank = (falt: (typeof finansieringsfalt)[number]['id'], b: Sidbelopp) =>
  sidlank(falt === 'prognos' ? delar.value?.url : ars.value?.url, b)
const finansieringAvviker = computed(() => (finansiering.value ?? []).filter((r) => r.kontroll && !r.kontroll.stammer))
const finansieringKontrollerad = computed(() => (finansiering.value ?? []).some((r) => r.kontroll))
const scbrader = computed(() =>
  (finansiering.value ?? []).filter((r): r is Finansieringsrad & { scb: NonNullable<Finansieringsrad['scb']> } => !!r.scb),
)
const scbpost = (matt: string) => matt.split(':').slice(1).join(', post ')
const scblank = (matt: string) => ({ path: '/ekonomi', hash: `#${kortankare(matt)}` })

const namnlista = (n: string[]) => (n.length < 2 ? n.join('') : `${n.slice(0, -1).join(', ')} och ${n[n.length - 1]}`)

function exportera() {
  const d = data.value
  if (!d) return
  const v = (b: { mnkr: number } | null) => (b ? String(b.mnkr).replace('.', ',') : '')
  const rader = [
    'År;Post;Antagen budget (mnkr);Reviderad budget (mnkr);Prognosavvikelse delår (mnkr);Utfall (mnkr);' +
      'Avvikelse mot reviderad (mnkr);Avvikelse mot antagen (mnkr);Källa',
  ]
  const kallor = [d.antagen?.titel, ars.value?.titel, delar.value?.titel].filter(Boolean).join(', ')
  const r = d.berakning.resultat
  rader.push(
    [d.budgetar, 'Årets resultat', v(r.antagen), v(r.reviderad), v(r.prognosavvikelse), v(r.utfall),
      v(r.avvikelse_reviderad), v(r.avvikelse_antagen), kallor].join(';'),
  )
  for (const n of d.berakning.namnder) {
    rader.push(
      [d.budgetar, n.organ, v(n.antagen), v(n.reviderad), v(n.prognosavvikelse), v(n.utfall),
        v(n.avvikelse_reviderad), v(n.avvikelse_antagen), kallor].join(';'),
    )
  }
  laddaNer(`budget-och-utfall-${d.budgetar}.csv`, rader.join('\n'))
}
</script>

<template>
  <header class="vyhuvud">
    <h1>Budget och utfall</h1>
    <p class="ingress">
      Budgeten som fullmäktige antog, budgeten efter ändringarna under året, helårsprognosen i delårsrapporten och
      utfallet i årsredovisningen, för årets resultat och för varje nämnd. Varje siffra länkar till sidan i
      dokumentet den står i.
    </p>
  </header>

  <div v-if="arlista.length" class="filter">
    <label for="uppfoljning-ar">Budgetår</label>
    <select id="uppfoljning-ar" v-model.number="ar" data-testid="uppfoljning-ar">
      <option v-for="a in arlista" :key="a" :value="a">{{ a }}</option>
    </select>
  </div>

  <p v-if="laddar">Hämtar budget och utfall…</p>
  <p v-else-if="fel" class="fel" role="alert">Kunde inte hämta budget och utfall: {{ fel }}</p>
  <p v-else-if="aterkallad" class="notis" data-testid="uppfoljning-aterkallad">
    Uppgifterna för {{ ar }} är återkallade för rättning och visas igen när en rättad version har publicerats.
  </p>
  <p v-else-if="!data" class="saknas" data-testid="ingen-uppfoljning">
    Uppgift saknas. Ingen jämförelse av budget och utfall är publicerad än.
  </p>
  <template v-else>
    <p v-if="data.andring" class="notis" data-testid="andrad">
      Ändrad efter publicering: {{ data.andring.motivering }}
    </p>

    <section class="kort" aria-labelledby="resultat-rubrik" data-testid="uppfoljning-resultat">
      <h2 id="resultat-rubrik">Årets resultat {{ data.budgetar }}</h2>
      <p class="forklaring">
        Avvikelsen är resultatet minus det budgeterade resultatet. Den reviderade budgeten är budgeten vid årets slut,
        efter fullmäktiges ändringar under året.
      </p>
      <Resultatstaplar
        v-if="resultatstaplar.length"
        :staplar="resultatstaplar"
        :referens="resultatreferens"
        enhet="mnkr"
        :etikett="`Årets resultat ${data.budgetar}`"
        data-testid="resultatdiagram"
      />
      <div class="rulla" tabindex="0" role="region" :aria-label="`Årets resultat ${data.budgetar}, tabell`">
        <table class="tabell">
          <thead>
            <tr>
              <th scope="col">Uppgift</th>
              <th scope="col" class="num">Belopp</th>
              <th scope="col" class="num">Avvikelse</th>
              <th scope="col">Källa</th>
            </tr>
          </thead>
          <tbody>
            <tr data-rad="antagen">
              <th scope="row">Antagen budget</th>
              <td class="num">
                <template v-if="res?.antagen">{{ mnkr(res.antagen.mnkr) }}</template>
                <template v-else>–</template>
              </td>
              <td class="num"></td>
              <td>
                <a v-if="res?.antagen" :href="antagenLank(res.antagen)" target="_blank" rel="noopener">
                  {{ data.antagen?.titel }}<template v-if="res.antagen.sida">, s. {{ res.antagen.sida }}</template>
                </a>
                <span v-if="res?.antagen?.beraknat" class="not">
                  {{ tal(res.antagen.procent, '%') }} av skatter och bidrag, i mnkr räknat ur planförutsättningarna
                </span>
                <span v-else-if="!res?.antagen" class="not">Årsplanen anger inget resultat i mnkr.</span>
              </td>
            </tr>
            <tr data-rad="reviderad">
              <th scope="row">Reviderad budget</th>
              <td class="num">{{ mnkr(res?.reviderad?.mnkr) }}</td>
              <td class="num"></td>
              <td>
                <a v-if="res?.reviderad" :href="sidlank(ars?.url, res.reviderad)" target="_blank" rel="noopener">
                  {{ ars?.titel }}, s. {{ res.reviderad.sida }}
                </a>
              </td>
            </tr>
            <tr v-if="res?.prognos" data-rad="prognos">
              <th scope="row">Helårsprognos i delårsrapporten</th>
              <td class="num">{{ mnkr(res.prognos.mnkr) }}</td>
              <td class="num" data-testid="prognosavvikelse-resultat">
                {{ med(res.prognosavvikelse) }}
              </td>
              <td>
                <a :href="sidlank(delar?.url, res.prognos)" target="_blank" rel="noopener">
                  {{ delar?.titel }}, s. {{ res.prognos.sida }}
                </a>
                <span v-if="res.prognos_budget" class="not">
                  mot budgeterat resultat {{ mnkr(res.prognos_budget.mnkr) }} vid delåret
                </span>
              </td>
            </tr>
            <tr data-rad="utfall" class="summa">
              <th scope="row">Utfall</th>
              <td class="num">{{ mnkr(res?.utfall?.mnkr) }}</td>
              <td class="num" data-testid="avvikelse-resultat">{{ med(res?.avvikelse_reviderad ?? null) }}</td>
              <td>
                <a v-if="res?.utfall" :href="sidlank(ars?.url, res.utfall)" target="_blank" rel="noopener">
                  {{ ars?.titel }}, s. {{ res.utfall.sida }}
                </a>
                <span v-else class="not">Årsredovisningen för {{ data.budgetar }} finns inte än.</span>
                <span v-if="res?.avvikelse_antagen && res.antagen" class="not">
                  mot antagen budget: {{ med(res.avvikelse_antagen) }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="kort" aria-labelledby="nyckeltal-rubrik" data-testid="arets-nyckeltal">
      <h2 id="nyckeltal-rubrik">Nyckeltal för {{ data.budgetar }}</h2>
      <p class="forklaring">
        Utfallet för kommunen som helhet ur Kolada och SCB, med genomsnittet för riket där Kolada har det och värdet
        året före. Varje kort länkar till nyckeltalet på Ekonomisidan, med hela serien och förklaringen.
      </p>
      <p v-if="!harUtfall" class="saknas" data-testid="nyckeltal-saknas">
        Kolada och SCB har inget utfall för {{ data.budgetar }} än.
      </p>
      <template v-else>
        <div class="arskort">
          <Statkort
            v-for="k in nyckeltal"
            :key="k.id"
            :nyckeltal="k.nyckeltal"
            :lank="kortlank(k)"
            :titel="k.titel"
            :forklaring="k.forklaring"
            :ar="arstext"
            riket
          />
        </div>
        <p class="kallrad" data-testid="nyckeltal-kallor">
          Källor:
          <template v-for="(k, i) in nyckeltalskallor" :key="k.titel">
            {{ i ? ' · ' : '' }}<a :href="k.url" target="_blank" rel="noopener">{{ k.titel }}</a>, hämtad
            {{ datum(k.hamtad) }}</template
          >. Låneskulden per invånare är beräknad av Kommunkollen ur SCB:s långfristiga lån och Koladas folkmängd.
        </p>
      </template>
    </section>

    <section class="kort" aria-labelledby="finansiering-rubrik" data-testid="finansiering">
      <h2 id="finansiering-rubrik">Investeringar och finansiering {{ data.budgetar }}</h2>
      <p class="forklaring">
        Budget och utfall ur årsredovisningen och prognos ur delårsrapporten, i mnkr, för kommunen som helhet. Varje
        siffra länkar till sidan i dokumentet. Avvikelsen står som dokumentet anger den, med dokumentets tecken. Det
        som dokumentet inte anger står som anges inte. Utfallet för låneskulden och de likvida medlen kontrolleras mot
        SCB.
      </p>
      <p v-if="!finansiering" class="saknas" data-testid="finansiering-ej-avlast">
        Investeringarna och finansieringen är inte avlästa för {{ data.budgetar }} än.
      </p>
      <template v-else>
        <div class="rulla" tabindex="0" role="region" :aria-label="`Investeringar och finansiering ${data.budgetar}, tabell`">
          <table class="tabell" data-testid="finansieringstabell">
            <caption>
              Investeringar och finansiering {{ data.budgetar }}, mnkr
            </caption>
            <thead>
              <tr>
                <th scope="col">Uppgift</th>
                <th v-for="f in finansieringsfalt" :key="f.id" scope="col" class="num">{{ f.titel }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in finansiering" :key="r.id" :data-rad="r.id">
                <th scope="row">{{ r.titel }}</th>
                <td v-for="f in finansieringsfalt" :key="f.id" class="num" :data-kolumn="f.id">
                  <a v-if="r[f.id]" :href="faltlank(f.id, r[f.id]!)" target="_blank" rel="noopener">{{
                    f.id === 'avvikelse' ? skillnad(r[f.id]!.mnkr, 'mnkr') : mnkr(r[f.id]!.mnkr)
                  }}</a>
                  <span v-else class="angesinte">anges inte</span>
                  <span v-if="f.id === 'avvikelse' && r.kontroll?.tecken" class="procent">{{ r.kontroll.tecken }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="!ars" class="forklaring" data-testid="finansiering-utan-arsredovisning">
          Årsredovisningen för {{ data.budgetar }} finns inte än.
        </p>
        <p v-if="finansieringAvviker.length" class="kontroll avviker" data-testid="finansiering-avviker">
          Avvikelsen som årsredovisningen anger stämmer inte med den räknade för
          <template v-for="(r, i) in finansieringAvviker" :key="r.id">
            {{ i ? ', ' : '' }}{{ r.titel.toLowerCase() }} (anger {{ skillnad(r.kontroll!.angiven, 'mnkr') }} på s.
            {{ r.kontroll!.sida }}, räknat {{ skillnad(r.kontroll!.raknad, 'mnkr') }})
          </template>.
        </p>
        <p v-else-if="finansieringKontrollerad" class="kontroll" data-testid="finansiering-kontroll">
          Kontroll: avvikelserna som årsredovisningen anger stämmer med de räknade, inom avrundningen.
        </p>
        <ul class="scbkontroll" data-testid="scbkontroll">
          <li v-for="r in scbrader" :key="r.id" :data-rad="r.id" :data-stammer="r.scb.stammer ?? undefined" class="kontroll" :class="{ avviker: r.scb.stammer === false }">
            <template v-if="r.scb.mnkr === null">
              SCB har inget värde för {{ r.titel.toLowerCase() }} {{ data.budgetar }} än.
            </template>
            <template v-else-if="!r.utfall">
              {{ r.titel }} enligt SCB:
              <RouterLink :to="scblank(r.scb.matt)">{{ mnkr(r.scb.mnkr) }}</RouterLink>
              ({{ scbpost(r.scb.matt) }}). Årsredovisningen anger inget utfall att jämföra med.
            </template>
            <template v-else-if="r.scb.stammer">
              Kontroll: {{ r.titel.toLowerCase() }} stämmer med SCB,
              <RouterLink :to="scblank(r.scb.matt)">{{ mnkr(r.scb.mnkr) }}</RouterLink> ({{ scbpost(r.scb.matt) }}).
            </template>
            <template v-else>
              {{ r.titel }} skiljer sig från SCB: årsredovisningen anger {{ mnkr(r.utfall.mnkr) }}, SCB
              <RouterLink :to="scblank(r.scb.matt)">{{ mnkr(r.scb.mnkr) }}</RouterLink> ({{ scbpost(r.scb.matt) }}),
              skillnad {{ skillnad(r.scb.differens!, 'mnkr') }}.
              <template v-if="r.id === 'laneskuld'">
                SCB:s post är långfristiga lån i banker och kreditinstitut, utan den del som ska betalas inom ett år.
              </template>
            </template>
          </li>
        </ul>
      </template>
    </section>

    <section class="kort" aria-labelledby="namnder-rubrik" data-testid="uppfoljning-namnder">
      <div class="rubrikrad">
        <h2 id="namnder-rubrik">Nämnderna {{ data.budgetar }}</h2>
        <button type="button" data-testid="uppfoljning-csv" @click="exportera">CSV</button>
      </div>
      <p class="forklaring">
        Belopp är nettokostnader i mnkr. Avvikelsen är budgeten minus nettokostnaden, som i årsredovisningen: plus
        betyder att nettokostnaden blev lägre än budgeten, minus att den blev högre. Den räknas mot den reviderade
        budgeten och, på raden under, mot den antagna. Prognosen är delårsrapportens helårsprognos räknad på samma
        sätt. Procenten är av budgeten. Under en nämnd står dokumentets egen förklaring till avvikelsen, återgiven
        som den står i källan.
      </p>
      <template v-if="avvikelserader.length">
        <Avvikelsediagram
          :rader="avvikelserader"
          enhet="mnkr"
          :etikett="`Avvikelse mot reviderad budget per nämnd ${data.budgetar}`"
          prognosetikett="prognos i delårsrapporten"
          data-testid="avvikelsediagram"
        />
        <p v-if="nollbudget.length" class="forklaring" data-testid="nollbudget">
          {{ namnlista(nollbudget.map((n) => n.organ)) }} visas inte i diagrammet, eftersom den reviderade budgeten
          är 0 mnkr. Siffrorna står i tabellen.
        </p>
      </template>
      <div class="rulla" tabindex="0" role="region" :aria-label="`Nämnderna ${data.budgetar}, tabell`">
        <table class="tabell" data-testid="namndtabell">
          <thead>
            <tr>
              <th scope="col">Nämnd</th>
              <th scope="col" class="num">Antagen budget</th>
              <th scope="col" class="num">Reviderad budget</th>
              <th v-if="delar" scope="col" class="num">Prognos (delår)</th>
              <th v-if="ars" scope="col" class="num">Utfall</th>
              <th v-if="ars" scope="col" class="num">Avvikelse</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="n in namnder" :key="n.organ">
            <tr :data-organ="n.organ">
              <th scope="row">{{ n.organ }}</th>
              <td class="num">
                <a v-if="n.antagen" :href="antagenLank(n.antagen)" target="_blank" rel="noopener">{{ mnkr(n.antagen.mnkr) }}</a>
                <span v-else title="Nämnden finns inte i årsplanen">–</span>
              </td>
              <td class="num">
                <a v-if="n.reviderad" :href="sidlank(ars?.url, n.reviderad)" target="_blank" rel="noopener">{{ mnkr(n.reviderad.mnkr) }}</a>
                <template v-else>–</template>
              </td>
              <td v-if="delar" class="num" data-kolumn="prognos">
                <template v-if="n.prognosavvikelse">
                  <a :href="sidlank(delar.url, n.prognosavvikelse)" target="_blank" rel="noopener">{{ med(n.prognosavvikelse) }}</a>
                  <span class="procent">{{ procent(n.prognosavvikelse) }}</span>
                </template>
                <template v-else>–</template>
              </td>
              <td v-if="ars" class="num">
                <a v-if="n.utfall" :href="sidlank(ars.url, n.utfall)" target="_blank" rel="noopener">{{ mnkr(n.utfall.mnkr) }}</a>
                <template v-else>–</template>
              </td>
              <td v-if="ars" class="num" data-kolumn="avvikelse">
                {{ med(n.avvikelse_reviderad) }} <span class="procent">{{ procent(n.avvikelse_reviderad) }}</span>
                <span v-if="n.avvikelse_antagen" class="procent" data-kolumn="avvikelse-antagen">
                  mot antagen {{ med(n.avvikelse_antagen) }}
                </span>
              </td>
            </tr>
            <tr v-if="n.orsaker.length" class="orsakrad" :data-orsak="n.organ" data-testid="orsaker">
              <td :colspan="kolumner">
                <figure v-for="(o, i) in n.orsaker" :key="i" class="citat">
                  <blockquote>{{ o.text }}</blockquote>
                  <figcaption>
                    <a :href="sidlank(orsakskalla(o)?.url, o)" target="_blank" rel="noopener">{{ orsakskalla(o)?.titel }}, s. {{ o.sida }}</a>
                  </figcaption>
                </figure>
              </td>
            </tr>
            </template>
          </tbody>
        </table>
      </div>
      <p v-if="data.berakning.utan_uppfoljning.length" class="forklaring" data-testid="utan-uppfoljning">
        I årsplanen men inte i uppföljningen:
        <template v-for="(u, i) in data.berakning.utan_uppfoljning" :key="u.organ">
          {{ i ? ', ' : '' }}{{ u.organ }} ({{ mnkr(u.antagen.mnkr) }})</template
        ><span>. Nämnder kan ha lagts samman eller bytt namn under året.</span>
      </p>
      <div v-if="data.berakning.orsaker.length" class="allmanna" data-testid="allmanna-orsaker">
        <p class="forklaring">Om nämnderna i stort:</p>
        <figure v-for="(o, i) in data.berakning.orsaker" :key="i" class="citat">
          <blockquote>{{ o.text }}</blockquote>
          <figcaption>
            <a :href="sidlank(orsakskalla(o)?.url, o)" target="_blank" rel="noopener">{{ orsakskalla(o)?.titel }}, s. {{ o.sida }}</a>
          </figcaption>
        </figure>
      </div>
      <p v-if="avvikande.length" class="kontroll avviker" data-testid="uppfoljning-avviker">
        Avvikelsen som årsredovisningen anger stämmer inte med den räknade för
        <template v-for="(n, i) in avvikande" :key="n.organ">
          {{ i ? ', ' : '' }}{{ n.organ }} (anger {{ mnkr(n.kontroll!.angiven) }} på s. {{ n.kontroll!.sida }}, räknat
          {{ mnkr(n.kontroll!.raknad) }})
        </template>.
      </p>
      <p v-else-if="kontrollerade" class="kontroll" data-testid="uppfoljning-kontroll">
        Kontroll: avvikelserna som årsredovisningen anger stämmer med de räknade, inom avrundningen.
      </p>
    </section>

    <section
      v-if="data.berakning.revideringar_utredda"
      class="kort"
      aria-labelledby="revideringar-rubrik"
      data-testid="revideringar"
    >
      <h2 id="revideringar-rubrik">Ändringar av budgeten under {{ data.budgetar }}</h2>
      <p class="forklaring">
        Den reviderade budgeten är den antagna budgeten med de ändringar som beslutats under året. Varje ändring är
        kopplad till beslutet i protokollet. Det som skiljer mellan antagen och reviderad budget utan att ett beslut
        förklarar det redovisas som ej kopplat till beslut. Plus betyder en högre budget.
      </p>
      <p v-if="!beslutsgrupper.length && !ejKopplade.length" class="saknas" data-testid="inga-revideringar">
        Den reviderade budgeten är densamma som den antagna för varje nämnd, och inga beslut om ändrad budget är
        kopplade till året.
      </p>
      <div v-else class="rulla" tabindex="0" role="region" :aria-label="`Ändringar av budgeten ${data.budgetar}, tabell`">
        <table class="tabell" data-testid="revideringstabell">
          <thead>
            <tr>
              <th scope="col">Beslut</th>
              <th scope="col">Nämnd</th>
              <th scope="col" class="num">Ändring</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="g in beslutsgrupper" :key="g.nyckel">
              <tr v-for="(a, i) in g.andringar" :key="a.organ" :data-beslut="g.nyckel" :data-organ="a.organ">
                <th v-if="i === 0" scope="rowgroup" :rowspan="g.andringar.length">
                  <RouterLink v-if="beslutLank(g.beslut)" :to="beslutLank(g.beslut)!" data-testid="beslut">
                    {{ g.beslut.organ }} {{ datum(g.beslut.datum) }}, § {{ g.beslut.paragraf }}
                  </RouterLink>
                  <template v-else>{{ g.beslut.organ }} {{ datum(g.beslut.datum) }}, § {{ g.beslut.paragraf }}</template>
                  <span v-if="g.beslut.rubrik" class="not">{{ g.beslut.rubrik }}</span>
                  <span v-else-if="!g.beslut.hittad" class="not">Protokollet finns inte i Kommunkollen.</span>
                  <span v-if="g.belopp_sida" class="not" data-testid="belopp-ur-dokument">
                    Beloppen står inte i beslutet. De framgår av
                    <a :href="sidlank(ars?.url, { sida: g.belopp_sida })" target="_blank" rel="noopener">{{ ars?.titel }}, s. {{ g.belopp_sida }}</a>.
                  </span>
                </th>
                <td>{{ a.organ }}</td>
                <td class="num">{{ skillnad(a.mnkr, 'mnkr') }}</td>
              </tr>
            </template>
            <tr v-for="n in ejKopplade" :key="`rest-${n.organ}`" class="ejkopplad" data-rest="ja" :data-organ="n.organ">
              <th scope="row">Ej kopplat till beslut</th>
              <td>{{ n.organ }}</td>
              <td class="num">{{ skillnad(n.ej_kopplat!, 'mnkr') }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <p class="kallrad" data-testid="uppfoljning-kallor">
      Källor:
      <template v-if="data.antagen">
        <a :href="data.antagen.original" target="_blank" rel="noopener">{{ data.antagen.titel }}</a>
        <template v-if="behandling">
          (antagen av {{ behandling.organ }} {{ datum(behandling.datum) }},
          <RouterLink
            v-if="behandling.hittad && behandling.sammantrade_id"
            :to="`/politik/sammantraden/${behandling.sammantrade_id}/paragraf/${behandling.paragraf}`"
            data-testid="behandling"
          >§ {{ behandling.paragraf }}</RouterLink>
          <template v-else>§ {{ behandling.paragraf }}</template>)
        </template>
        ·
        <RouterLink :to="{ path: '/politik/budget', query: { ar: data.budgetar } }">Budgetförslagen {{ data.budgetar }}</RouterLink>
        ·
      </template>
      <template v-if="ars">
        <a :href="ars.url" target="_blank" rel="noopener">{{ ars.titel }}</a>
        <template v-if="ars.kalla"> ({{ ars.kalla }}, visas från Kommunkollen)</template> ·
      </template>
      <template v-if="delar">
        <a :href="delar.url" target="_blank" rel="noopener">{{ delar.titel }}</a>
        <template v-if="delar.kalla"> ({{ delar.kalla }}, visas från Kommunkollen)</template> ·
      </template>
      Avlästa av Kommunkollen och granskade före publicering<template v-if="data.publicerad">, publicerade {{ datum(data.publicerad) }}</template>.
    </p>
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
.filter {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
  font-size: 14px;
}
.filter select {
  font: inherit;
  padding: 4px 8px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink);
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px 24px;
  margin-bottom: 16px;
}
.kort h2 {
  font-size: 15px;
  margin: 0 0 8px;
}
.rubrikrad {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
}
.forklaring {
  font-size: 13px;
  color: var(--ink-secondary);
  max-width: 70ch;
  margin: 0 0 12px;
}
.rulla {
  overflow-x: auto;
}
.tabell {
  border-collapse: collapse;
  width: 100%;
  font-size: 13px;
}
.tabell th,
.tabell td {
  text-align: left;
  padding: 6px 8px;
  border-bottom: 1px solid var(--line);
  vertical-align: top;
}
.tabell tbody th {
  font-weight: 400;
}
.tabell .num {
  text-align: right;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.summa th,
.summa td {
  font-weight: 600;
}
.procent,
.not {
  display: block;
  font-size: 12px;
  font-weight: 400;
  color: var(--ink-muted);
}
.kontroll {
  font-size: 13px;
  color: var(--ink-secondary);
  margin: 12px 0 0;
}
.kontroll.avviker {
  color: var(--ink);
}
.orsakrad td {
  border-bottom: 1px solid var(--line);
  padding-top: 0;
}
.citat {
  margin: 0 0 8px;
  padding-left: 12px;
  border-left: 3px solid var(--line-strong);
  max-width: 80ch;
}
.citat blockquote {
  margin: 0;
  font-size: 13px;
  color: var(--ink-secondary);
}
.citat figcaption {
  font-size: 12px;
  color: var(--ink-muted);
  margin-top: 2px;
}
.citat a,
.revideringar a {
  color: inherit;
}
.arskort {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 240px), 1fr));
  gap: 16px;
}
.tabell caption {
  text-align: left;
  font-size: 13px;
  color: var(--ink-secondary);
  padding: 0 0 8px;
}
.angesinte {
  color: var(--ink-muted);
  font-style: italic;
}
.scbkontroll {
  list-style: none;
  padding: 0;
  margin: 0;
}
.scbkontroll a {
  color: inherit;
}
.allmanna {
  margin-top: 12px;
}
.tabell thead th[scope='rowgroup'],
.tabell tbody th[scope='rowgroup'] {
  font-weight: 400;
}
.kallrad {
  font-size: 12px;
  color: var(--ink-muted);
  margin: 8px 0 24px;
}
.kallrad a,
.tabell a {
  color: inherit;
}
.notis {
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 12px 16px;
}
button {
  font: inherit;
  font-size: 13px;
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.saknas {
  color: var(--ink-muted);
}
.fel {
  color: var(--danger, var(--ink));
}
</style>
