<script setup lang="ts">
// Partiernas budgetförslag (#48) mot gemensamma planförutsättningar (#58): förslagen för ett budgetår
// bredvid varandra, med ram och förändring per nämnd, skattesats, resultat och beräknat resultat.
// Budgetåret speglas i URL:en (design.md, Filter). Varje siffra länkar till sidan i originalet.
// Partier står i alfabetisk ordning (design.md). Varje nämnd kan öppnas och visar då förslagens åtgärder
// för ramen, uppdelade i besparingar och satsningar, med belopp, sidlänk och hur stor del av förändringen
// de förklarar (#57). Anger ett förslag inga åtgärder för nämnden står det, och är åtgärderna inte avlästa
// står det också.
// Varje förslag länkar till behandlingen i fullmäktige där det ställdes, med partiets yrkande och
// voteringarna, och summeringarna med samma frågor för alla förslag visas märkta Analys (#48).
// Ett förslag eller planförutsättningar som ändrats efter publicering märks så, med datum och motivering, och
// läsaren kan öppna den förra versionen (#76).
// Ett budgetår kan ha flera budgetbehandlingar (#247). Sidan visar som standard den med den gällande årsplanen, och
// filtret Budgetbehandling (bara när de är fler än en) väljer en annan och speglas i URL:en (`behandling=`, tom för
// årsmappen). Varje budgetbehandling jämförs mot sin egen årsplan. En tidigare årsplan märks "Tidigare årsplan" med
// länk till den som ersatte den, och den nyare budgetbehandlingen visar "Ändringar mot tidigare årsplan".
// Investeringarna per nämnd står under resultatet, med förändringen mot planförutsättningens investeringsbudget, och
// "Investeringarna är inte avlästa" när redaktionen inte har läst av dem (#266). Två förslag jämförs för sig på en
// egen sida med delbar adress, som nås härifrån.
import { computed, inject, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  EjInloggad,
  hamtaBudget,
  hamtaBudgetar,
  jamforLank,
  type Budgetatgard,
  type Budgetforslag,
  type Budgetjamforelse,
  type Differens,
  type Kalla,
  type Plantabell,
} from '../../api'
import { datum, tal, talforandring } from '../../format'
import Partimarkering from '../../components/Partimarkering.vue'

const route = useRoute()
const router = useRouter()
const utloggad = inject<() => void>('utloggad', () => {})

const ar = ref<{ budgetar: number; forslag: number; antagen: boolean }[]>([])
const j = ref<Budgetjamforelse | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

const valtAr = computed<number | null>({
  get: () => (typeof route.query.ar === 'string' ? Number(route.query.ar) : (ar.value[0]?.budgetar ?? null)),
  set: (v) => router.replace({ query: { ...route.query, ar: v ? String(v) : undefined, behandling: undefined } }),
})
// Budgetbehandlingen i URL:en. Saknas den visas den med den gällande årsplanen.
const valdBehandling = computed<string | undefined>({
  get: () => (typeof route.query.behandling === 'string' ? route.query.behandling : undefined),
  set: (v) => router.replace({ query: { ...route.query, behandling: v } }),
})

async function ladda() {
  if (!valtAr.value) return
  laddar.value = true
  fel.value = null
  try {
    j.value = await hamtaBudget(valtAr.value, valdBehandling.value)
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
onMounted(async () => {
  try {
    ar.value = await hamtaBudgetar()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  }
  if (!ar.value.length) laddar.value = false
  await ladda()
})
watch([valtAr, valdBehandling], ladda)
const behandlingar = computed(() => j.value?.budgetbehandlingar ?? [])
const flera = computed(() => behandlingar.value.length > 1)
const visad = computed(() => behandlingar.value.find((x) => x.budgetbehandling === j.value?.budgetbehandling) ?? null)
// Valet visar den visade budgetbehandlingen också när URL:en saknar den.
const valtVarde = computed<string>({
  get: () => j.value?.budgetbehandling ?? '',
  set: (v) => (valdBehandling.value = v),
})
const behandlingslankTill = (bb: string) => ({ path: '/politik/budget', query: { ar: String(valtAr.value), behandling: bb } })
const andr = computed(() => j.value?.andringar ?? null)
const partiplus = (p: string[]) => p.join('+')

const forslag = computed(() => j.value?.forslag ?? [])
const andrade = computed(() => forslag.value.filter((f) => f.andring))
// Partierna bakom ett återkallat förslag, för notisen: "L", "L och M", "S, C och KD".
const partitext = (p: string[]) => (p.length > 1 ? `${p.slice(0, -1).join(', ')} och ${p[p.length - 1]}` : (p[0] ?? ''))
const plan = computed(() => j.value?.planforutsattningar ?? null)
const antagen = computed(() => forslag.value.find((f) => f.id === j.value?.antagen) ?? null)
// Länk till sidan i originalet. Ett Word-dokument har inga fasta sidor, så där blir siffran ingen länk.
const lank = (f: Budgetforslag, s?: number) =>
  s ? { href: `${f.original}#page=${s}`, target: '_blank', rel: 'noopener', title: `Sidan ${s}` } : {}
const kallank = (k: Kalla) => `/api/budgetforslag/${k.forslag}/original#page=${k.sida}`

const planram = (o: string) => plan.value?.tabeller.namnder.find((p) => p.post === o) ?? null
const ram = (f: Budgetforslag, o: string) => f.uppgifter.ramar.find((r) => r.organ === o) ?? null
const berakning = (f: Budgetforslag, o: string) => f.berakning?.ramar.find((r) => r.organ === o) ?? null
const diffRam = (f: Budgetforslag, o: string): Differens | null => f.differens?.ramar.find((d) => d.organ === o) ?? null

// Öppnade nämnder, som visar åtgärderna per förslag.
const oppna = ref(new Set<string>())
function vaxla(o: string) {
  const ny = new Set(oppna.value)
  if (ny.has(o)) ny.delete(o)
  else ny.add(o)
  oppna.value = ny
}
const allaOppna = computed(() => !!j.value?.organ.length && j.value.organ.every((o) => oppna.value.has(o)))
function vaxlaAlla() {
  oppna.value = allaOppna.value ? new Set() : new Set(j.value?.organ ?? [])
}
// Åtgärderna uppdelade efter beloppets tecken. En åtgärd utan belopp står för sig.
function grupper(f: Budgetforslag, o: string): { rubrik: string; atgarder: Budgetatgard[] }[] {
  const a = ram(f, o)?.atgarder ?? []
  return [
    { rubrik: 'Besparingar', atgarder: a.filter((x) => x.mnkr !== undefined && x.mnkr < 0) },
    { rubrik: 'Satsningar', atgarder: a.filter((x) => x.mnkr !== undefined && x.mnkr > 0) },
    { rubrik: 'Utan belopp', atgarder: a.filter((x) => !x.mnkr) },
  ].filter((g) => g.atgarder.length)
}
// Varför en nämnd saknar åtgärder i förslaget. En ändrad ram utan åtgärder står i täckningen.
function atgardsstatus(f: Budgetforslag, o: string): string | null {
  const r = ram(f, o)
  if (!r) return 'Tar inte upp nämnden'
  if (r.atgarder?.length || berakning(f, o)?.atgarder.saknas) return null
  return r.atgarder ? 'Inga besparingar eller satsningar anges' : 'Åtgärderna är inte avlästa'
}
// "åtgärder för −3,0 av −3,0 mnkr", eller att förslaget ändrar ramen utan att ange några.
function tackningstext(f: Budgetforslag, o: string): string | null {
  const b = berakning(f, o)
  if (!b) return null
  const t = b.atgarder
  if (t.saknas) return 'Inga åtgärder anges'
  if (!t.antal) return null
  if (t.mnkr === null) return t.antal === 1 ? '1 åtgärd utan belopp' : `${t.antal} åtgärder utan belopp`
  return b.forandring !== null
    ? `åtgärder för ${talforandring(t.mnkr, 'mnkr').replace(/ mnkr$/, '')} av ${talforandring(b.forandring, 'mnkr')}`
    : `åtgärder för ${talforandring(t.mnkr, 'mnkr')}`
}
const harBehandling = computed(() => forslag.value.some((f) => f.behandling))
const behandlingslank = (f: Budgetforslag) =>
  f.behandling?.sammantrade_id ? `/politik/sammantraden/${f.behandling.sammantrade_id}/paragraf/${f.behandling.paragraf}` : null
const forslagsstallare = (f: Budgetforslag) => {
  const p = f.behandling?.yrkanden[0]?.personer[0]
  return p ? `${p.namn} (${p.parti ?? 'parti anges inte'})` : null
}
const roster = (l: { ja: number; nej: number; avstar: number }) => `${l.ja} ja, ${l.nej} nej, ${l.avstar} avstår`
const summerade = computed(() => forslag.value.filter((f) => f.summering))
const svar = (f: Budgetforslag, id: string) => f.summering?.find((x) => x.id === id) ?? null
const sidlankar = (f: Budgetforslag, sidor?: number[]) => (sidor ?? []).map((s) => ({ sida: s, ...lank(f, s) }))
const difftext = (d: Differens) =>
  d.procent === null ? talforandring(d.mnkr, 'mnkr') : `${talforandring(d.mnkr, 'mnkr')} (${talforandring(d.procent, '%')})`

const tvadecimaler = new Intl.NumberFormat('sv-SE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const skattesats = (v: number) => `${tvadecimaler.format(v)} %`
const ore = (v: number) => (v === 0 ? 'oförändrad' : `${v > 0 ? '+' : '−'}${Math.abs(v)} öre`)

// Investeringarna per nämnd: planförutsättningarnas nämnder först, sedan de som bara står i förslagen.
const investeringsorgan = computed(() => [
  ...new Set([
    ...(plan.value?.tabeller.investeringar.filter((p) => p.post !== 'Totalt').map((p) => p.post) ?? []),
    ...forslag.value.flatMap((f) => f.berakning?.investeringar.namnder.map((n) => n.organ) ?? []),
  ]),
])
const planinvestering = (o: string) => plan.value?.tabeller.investeringar.find((p) => p.post === o) ?? null
const planinvesteringar = computed(() =>
  plan.value ? plan.value.tabeller.investeringar.filter((p) => p.post !== 'Totalt').reduce((t, p) => t + p.mnkr, 0) : null,
)
const investering = (f: Budgetforslag, o: string) => f.berakning?.investeringar.namnder.find((n) => n.organ === o) ?? null
const investeringspost = (f: Budgetforslag, o: string) => f.uppgifter.investeringar?.namnder.find((n) => n.organ === o) ?? null
// Jämförelsen av två förslag, med de två första förslagen förvalda.
const tvaLank = computed(() =>
  j.value ? jamforLank(j.value.budgetar, forslag.value[0]?.nyckel, forslag.value[1]?.nyckel) : '/politik/budget',
)

const planresultat = computed(() => plan.value?.tabeller.resultatbudget.find((p) => p.post === 'Årets resultat')?.mnkr ?? null)

const TABELLER: { nyckel: Plantabell; rubrik: string }[] = [
  { nyckel: 'resultatbudget', rubrik: 'Resultatbudget' },
  { nyckel: 'investeringar', rubrik: 'Investeringsbudget per nämnd' },
  { nyckel: 'balansbudget', rubrik: 'Balansbudget' },
  { nyckel: 'kassaflode', rubrik: 'Förenklad kassaflödesanalys' },
]
</script>

<template>
  <header class="vyhuvud">
    <h1>Budgetförslag</h1>
    <p class="ingress">
      Partiernas budgetförslag till kommunfullmäktige för budgetåret. Alla förslag utgår från samma planförutsättningar:
      förslaget anger sin ram per nämnd, en ändrad skattesats och sitt budgeterade resultat, och förändringen och det
      beräknade resultatet räknas fram. Siffrorna är de som står i förslagen, med länk till sidan i originalet.
    </p>
  </header>

  <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
  <p v-else-if="!laddar && !ar.length" class="saknas" data-testid="inga-budgetar">Inga budgetförslag är publicerade än.</p>
  <template v-else>
    <div class="filter" role="group" aria-label="Filter">
      <label>
        Budgetår
        <select v-model.number="valtAr" data-testid="filter-budgetar">
          <option v-for="a in ar" :key="a.budgetar" :value="a.budgetar">{{ a.budgetar }}</option>
        </select>
      </label>
      <label v-if="flera">
        Budgetbehandling
        <select v-model="valtVarde" data-testid="filter-budgetbehandling">
          <option v-for="b in behandlingar" :key="b.budgetbehandling" :value="b.budgetbehandling">
            {{ b.namn }}{{ b.gallande ? ' (gällande årsplan)' : '' }}
          </option>
        </select>
      </label>
    </div>

    <p v-if="laddar && !j">Hämtar budgetförslag…</p>
    <template v-else-if="j">
      <section class="kort" aria-labelledby="jamforelse-rubrik">
        <h2 id="jamforelse-rubrik">Budgetförslag {{ j.budgetar }}<template v-if="flera && visad">, {{ visad.namn }}</template></h2>
        <p v-if="flera" class="forklaring" data-testid="budgetbehandlingar">
          Budgeten för {{ j.budgetar }} har behandlats i fullmäktige
          {{ behandlingar.length === 2 ? 'två' : behandlingar.length }} gånger. Varje behandling jämförs för sig, med
          förslagen mot den behandlingens årsplan.
          <template v-if="j.arvda_planforutsattningar">Behandlingen har inga egna planförutsättningar, så budgetårets används.</template>
        </p>
        <p v-if="antagen?.ersattes_av" class="notis" data-testid="tidigare-arsplan">
          {{ antagen.titel }} är en tidigare årsplan. Ersattes av
          <RouterLink :to="behandlingslankTill(antagen.ersattes_av.budgetbehandling)">{{ antagen.ersattes_av.titel }} ({{ partiplus(antagen.ersattes_av.partier) }})</RouterLink><template
            v-if="antagen.ersattes_av.behandling">, antagen i {{ antagen.ersattes_av.behandling.organ }} {{ datum(antagen.ersattes_av.behandling.datum) }}</template>.
        </p>
        <p v-if="plan" class="forklaring">
          Under varje ram står förändringen mot planförutsättningarna. Det beräknade resultatet är planförutsättningarnas
          resultat minus förslagets förändringar av ramarna, justerat för en ändrad skattesats. Skiljer det sig från
          förslagets eget resultat saknar förslaget finansiering för skillnaden, eller redovisar den inte.
          <template v-if="antagen">Skillnaden mot den antagna budgeten står sist i varje ruta.</template>
        </p>
        <p v-else-if="j.aterkallat.planforutsattningar" class="notis" data-testid="aterkallat-planforutsattningar">
          Planförutsättningarna för {{ j.budgetar }} är tillbakadragna för rättning. Förslagens ramar visas därför utan
          förändring och utan beräknat resultat.
        </p>
        <p v-else class="forklaring" data-testid="utan-planforutsattningar">
          Planförutsättningarna för {{ j.budgetar }} finns inte här, så förslagens ramar visas utan förändring och utan
          beräknat resultat.
        </p>
        <p class="forklaring">
          Öppna en nämnd för att se förslagens besparingar och satsningar för ramen, med belopp och sida i originalet.
          <button type="button" class="vaxla" data-testid="visa-alla-atgarder" :aria-pressed="allaOppna" @click="vaxlaAlla">
            {{ allaOppna ? 'Dölj alla åtgärder' : 'Visa alla åtgärder' }}
          </button>
        </p>

        <p v-if="forslag.length > 1" class="forklaring">
          <RouterLink :to="tvaLank" data-testid="jamfor-tva">Jämför två förslag</RouterLink>, med skillnaden mellan dem och
          var och ett mot planförutsättningarna.
        </p>

        <p v-for="a in j.aterkallat.forslag" :key="a.nyckel" class="notis" data-testid="aterkallat-forslag" :data-nyckel="a.nyckel">
          {{ a.typ === 'tillagg' ? 'Tilläggsförslaget' : 'Förslaget' }} från {{ partitext(a.partier) }} är tillbakadraget för rättning.
        </p>

        <div class="rulla">
          <table class="tabell" data-testid="budgetjamforelse">
            <thead>
              <tr>
                <th scope="col">Mnkr</th>
                <th v-if="plan" scope="col" class="forslag plan" data-testid="plankolumn">
                  <span class="titel">Planförutsättningar</span>
                </th>
                <th v-for="f in j.forslag" :key="f.id" scope="col" class="forslag" :data-nyckel="f.nyckel">
                  <span class="partier">
                    <Partimarkering v-for="p in f.partier" :key="p" :parti="p" />
                  </span>
                  <RouterLink :to="`/politik/budget/${j.budgetar}/${f.nyckel}`" class="titel lank" data-testid="forslagslank">{{ f.titel }}</RouterLink>
                  <span v-if="f.antagen" class="antagen" data-testid="antagen">Antagen budget</span>
                  <span v-if="f.ersattes_av" class="andrad" data-testid="tidigare-arsplan-etikett">Tidigare årsplan</span>
                  <span v-if="f.typ === 'tillagg'" class="antagen">Tilläggsbudget</span>
                  <span v-if="f.andring" class="andrad" data-testid="andrad-efter-publicering">Ändrad efter publicering</span>
                  <a :href="f.original" class="original" rel="noopener" target="_blank">Originalet</a>
                </th>
              </tr>
            </thead>
            <tbody>
              <template v-for="o in j.organ" :key="o">
              <tr :data-organ="o">
                <th scope="row">
                  <button
                    type="button"
                    class="vaxla"
                    :aria-expanded="oppna.has(o)"
                    :aria-controls="`atgarder-${o}`"
                    data-testid="visa-atgarder"
                    @click="vaxla(o)"
                  >
                    <span aria-hidden="true">{{ oppna.has(o) ? '▾' : '▸' }}</span> {{ o }}
                  </button>
                </th>
                <td v-if="plan" class="num plan">{{ planram(o) ? tal(planram(o)!.mnkr, 'mnkr') : '–' }}</td>
                <td v-for="f in j.forslag" :key="f.id" class="num">
                  <template v-if="ram(f, o)">
                    <component :is="ram(f, o)!.sida ? 'a' : 'span'" v-bind="lank(f, ram(f, o)!.sida)">{{ tal(ram(f, o)!.mnkr, 'mnkr') }}</component>
                    <span v-if="berakning(f, o)?.forandring != null" class="diff" data-testid="forandring">{{ talforandring(berakning(f, o)!.forandring, 'mnkr') }}</span>
                    <span v-if="diffRam(f, o)" class="diff" data-testid="differens">mot antagen {{ difftext(diffRam(f, o)!) }}</span>
                  </template>
                  <span v-else class="saknas">{{ plan ? 'Oförändrad' : 'Anges inte' }}</span>
                </td>
              </tr>
              <tr v-if="oppna.has(o)" :id="`atgarder-${o}`" class="atgarder" :data-atgarder="o">
                <th scope="row" class="atgardsrubrik">Besparingar och satsningar</th>
                <td v-if="plan" class="plan" />
                <td v-for="f in j.forslag" :key="f.id" data-testid="atgarder">
                  <template v-for="g in grupper(f, o)" :key="g.rubrik">
                    <span class="atgardsgrupp" data-testid="atgardsgrupp">{{ g.rubrik }}</span>
                    <ul class="atgardslista">
                      <li v-for="(a, i) in g.atgarder" :key="i">
                        <span class="atgardstext">{{ a.text }}</span>
                        <span v-if="a.mnkr !== undefined" class="atgardsbelopp">{{ talforandring(a.mnkr, 'mnkr') }}</span>
                        <a v-if="a.sida" v-bind="lank(f, a.sida)" class="sidlank">s. {{ a.sida }}</a>
                      </li>
                    </ul>
                  </template>
                  <span v-if="atgardsstatus(f, o)" class="saknas" data-testid="atgardsstatus">{{ atgardsstatus(f, o) }}</span>
                  <span
                    v-if="tackningstext(f, o)"
                    :class="berakning(f, o)?.atgarder.saknas ? 'saknas' : 'diff'"
                    data-testid="tackning"
                  >{{ tackningstext(f, o) }}</span>
                </td>
              </tr>
              </template>
              <tr v-if="plan" data-rad="forandring" class="summa">
                <th scope="row">Förändring av ramarna</th>
                <td class="num plan" />
                <td v-for="f in j.forslag" :key="f.id" class="num">{{ talforandring(f.berakning?.forandring ?? null, 'mnkr') }}</td>
              </tr>
              <tr data-rad="skattesats">
                <th scope="row">Skattesats</th>
                <td v-if="plan" class="num plan">{{ skattesats(plan.skattesats.procent) }}</td>
                <td v-for="f in j.forslag" :key="f.id" class="num">
                  <template v-if="f.berakning?.skattesats.procent != null">
                    <component :is="f.uppgifter.skattesats.sida ? 'a' : 'span'" v-bind="lank(f, f.uppgifter.skattesats.sida)">{{ skattesats(f.berakning.skattesats.procent) }}</component>
                    <span v-if="f.berakning.skattesats.ore !== null" class="diff">{{ ore(f.berakning.skattesats.ore) }}</span>
                    <span v-if="f.berakning.skattejustering" class="diff">skatteintäkter {{ talforandring(f.berakning.skattejustering, 'mnkr') }}</span>
                  </template>
                  <span v-else-if="f.berakning?.skattesats.ore" class="diff">{{ ore(f.berakning.skattesats.ore) }}</span>
                  <span v-else class="saknas">Anges inte</span>
                </td>
              </tr>
              <tr data-rad="resultat">
                <th scope="row">Budgeterat resultat</th>
                <td v-if="plan" class="num plan">{{ tal(planresultat, 'mnkr') }}</td>
                <td v-for="f in j.forslag" :key="f.id" class="num">
                  <template v-if="f.berakning?.resultat">
                    <component :is="f.uppgifter.resultat?.sida ? 'a' : 'span'" v-bind="lank(f, f.uppgifter.resultat?.sida)">
                      <template v-if="f.berakning.resultat.mnkr !== null">{{ tal(f.berakning.resultat.mnkr, 'mnkr') }}</template>
                      <template v-else>{{ tal(f.berakning.resultat.procent, '%') }}</template>
                    </component>
                    <span v-if="f.berakning.resultat.mnkr !== null" class="diff">{{ tal(f.berakning.resultat.procent, '%') }} av skatter och bidrag</span>
                  </template>
                  <span v-else class="saknas">Anges inte</span>
                </td>
              </tr>
              <template v-if="plan">
                <tr data-rad="beraknat">
                  <th scope="row">Beräknat resultat</th>
                  <td class="num plan">{{ tal(planresultat, 'mnkr') }}</td>
                  <td v-for="f in j.forslag" :key="f.id" class="num">{{ tal(f.berakning?.beraknat ?? null, 'mnkr') }}</td>
                </tr>
                <tr data-rad="differens" class="summa">
                  <th scope="row">Differens</th>
                  <td class="num plan" />
                  <td v-for="f in j.forslag" :key="f.id" class="num" data-testid="resultatdifferens">
                    <template v-if="f.berakning?.differens != null">{{ talforandring(f.berakning.differens, 'mnkr') }}</template>
                    <span v-else class="saknas">–</span>
                  </td>
                </tr>
              </template>
              <tr class="avsnitt" data-rad="investeringar-rubrik">
                <th scope="row">Investeringar</th>
                <td v-if="plan" class="plan" />
                <td v-for="f in j.forslag" :key="f.id" />
              </tr>
              <tr v-for="o in investeringsorgan" :key="`inv-${o}`" :data-investering="o">
                <th scope="row" class="investeringsnamnd">{{ o }}</th>
                <td v-if="plan" class="num plan">{{ planinvestering(o) ? tal(planinvestering(o)!.mnkr, 'mnkr') : '–' }}</td>
                <td v-for="f in j.forslag" :key="f.id" class="num" data-testid="investering">
                  <template v-if="f.berakning?.investeringar.avlast">
                    <template v-if="investering(f, o)?.anges">
                      <component :is="investeringspost(f, o)?.sida ? 'a' : 'span'" v-bind="lank(f, investeringspost(f, o)?.sida)">{{ tal(investering(f, o)!.mnkr, 'mnkr') }}</component>
                      <span v-if="investering(f, o)!.forandring !== null" class="diff" data-testid="forandring">{{ talforandring(investering(f, o)!.forandring, 'mnkr') }}</span>
                      <span v-if="investering(f, o)!.projekt.antal" class="diff">{{ investering(f, o)!.projekt.antal === 1 ? '1 projekt' : `${investering(f, o)!.projekt.antal} projekt` }}</span>
                    </template>
                    <span v-else-if="investering(f, o)" class="saknas">Oförändrad</span>
                    <span v-else class="saknas">Anges inte</span>
                  </template>
                  <span v-else class="saknas">Inte avlästa</span>
                </td>
              </tr>
              <tr data-rad="investeringar" class="summa">
                <th scope="row">Investeringar totalt</th>
                <td v-if="plan" class="num plan">{{ tal(planinvesteringar, 'mnkr') }}</td>
                <td v-for="f in j.forslag" :key="f.id" class="num" data-testid="investeringar-totalt">
                  <template v-if="f.berakning?.investeringar.avlast">
                    {{ tal(f.berakning.investeringar.mnkr, 'mnkr') }}
                    <span v-if="f.berakning.investeringar.forandring !== null" class="diff">{{ talforandring(f.berakning.investeringar.forandring, 'mnkr') }}</span>
                  </template>
                  <span v-else class="saknas">Investeringarna är inte avlästa</span>
                </td>
              </tr>
              <tr v-if="harBehandling" data-rad="behandling" class="summa">
                <th scope="row">Behandling</th>
                <td v-if="plan" class="plan" />
                <td v-for="f in j.forslag" :key="f.id" class="behandling" data-testid="behandling">
                  <template v-if="f.behandling">
                    <RouterLink v-if="behandlingslank(f)" :to="behandlingslank(f)!">
                      {{ f.behandling.organ }} {{ f.behandling.datum }} § {{ f.behandling.paragraf }}
                    </RouterLink>
                    <template v-else>{{ f.behandling.organ }} {{ f.behandling.datum }} § {{ f.behandling.paragraf }}</template>
                    <template v-if="f.behandling.hittad">
                      <span v-if="forslagsstallare(f)" class="diff" data-testid="yrkande">
                        Yrkande: {{ forslagsstallare(f) }}<template v-if="f.behandling.yrkanden.length > 1">, med fler</template>
                        <span class="automatisk" title="Yrkandet är kopplat till förslaget efter förslagsställarens parti">⚙ Automatisk koppling</span>
                      </span>
                      <span v-else class="saknas">Inget yrkande från förslagets partier hittades</span>
                      <template v-if="f.behandling.voteringar.length">
                        <span v-for="v in f.behandling.voteringar" :key="v.nummer" class="diff" data-testid="votering">
                          Votering {{ v.nummer }}<template v-if="v.sida">: {{ v.sida }}-förslag</template>, {{ roster(v.lista) }}
                        </span>
                      </template>
                      <span v-else class="diff" data-testid="ingen-votering">Ingen votering i protokollet</span>
                    </template>
                    <span v-else class="saknas">Protokollet finns inte här än</span>
                  </template>
                  <span v-else class="saknas">Anges inte</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <ul v-if="andrade.length" class="andringar" data-testid="andringar">
          <li v-for="f in andrade" :key="f.id" :data-nyckel="f.nyckel">
            <strong>{{ f.titel }} ({{ f.partier.join(', ') }})</strong> ändrades efter publicering
            {{ datum(f.andring!.publicerad) }}: {{ f.andring!.motivering }}
            <RouterLink :to="`/politik/budget/tidigare/forslag/${f.andring!.tidigare}`" data-testid="forra-versionen">Förra versionen</RouterLink>
          </li>
        </ul>
        <ul v-if="j.forslag.some((f) => f.anmarkning)" class="anmarkningar">
          <li v-for="f in j.forslag.filter((f) => f.anmarkning)" :key="f.id">
            <strong>{{ f.titel }}:</strong> {{ f.anmarkning }}
          </li>
        </ul>
        <p class="kallrad">
          Ramarna är nämndernas nettokostnad eller tilldelade skattemedel, som förslaget redovisar dem. En nämnd som
          förslaget inte tar upp räknas som oförändrad. Resultatet i mnkr är procenten av förslagets skatteintäkter och
          generella bidrag. Öppna en nämnd för att se förslagens åtgärder och satsningar, återgivna nära originalets
          text med sidan där de står. Investeringarna är de som förslaget anger, mot planförutsättningarnas
          investeringsbudget. Deras effekter på resultat, avskrivningar, räntor och upplåning räknas inte fram.
        </p>
      </section>

      <section v-if="andr" class="kort" aria-labelledby="andringar-rubrik" data-testid="andringar-mot-tidigare">
        <h2 id="andringar-rubrik">Ändringar mot tidigare årsplan</h2>
        <p class="forklaring">
          {{ andr.gallande.titel }} ({{ partiplus(andr.gallande.partier) }}) ersatte {{ andr.tidigare.titel }}
          ({{ partiplus(andr.tidigare.partier) }}). Siffrorna är årsplanernas egna, och skillnaden är gällande minus tidigare.
          En nämnd som en av årsplanerna inte anger har ingen skillnad.
        </p>
        <div class="rulla">
          <table class="tabell" data-testid="andringstabell">
            <thead>
              <tr>
                <th scope="col">Mnkr</th>
                <th scope="col" class="num">Tidigare årsplan</th>
                <th scope="col" class="num">Gällande årsplan</th>
                <th scope="col" class="num">Skillnad</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in andr.ramar" :key="r.organ" :data-organ="r.organ">
                <th scope="row">{{ r.organ }}</th>
                <td class="num"><template v-if="r.tidigare !== null">{{ tal(r.tidigare, 'mnkr') }}</template><span v-else class="saknas">Anges inte</span></td>
                <td class="num"><template v-if="r.gallande !== null">{{ tal(r.gallande, 'mnkr') }}</template><span v-else class="saknas">Anges inte</span></td>
                <td class="num" data-testid="skillnad">{{ r.differens !== null ? talforandring(r.differens, 'mnkr') : '–' }}</td>
              </tr>
              <tr data-rad="skattesats" class="summa">
                <th scope="row">Skattesats</th>
                <td class="num"><template v-if="andr.skattesats.tidigare !== null">{{ skattesats(andr.skattesats.tidigare) }}</template><span v-else class="saknas">Anges inte</span></td>
                <td class="num"><template v-if="andr.skattesats.gallande !== null">{{ skattesats(andr.skattesats.gallande) }}</template><span v-else class="saknas">Anges inte</span></td>
                <td class="num"><template v-if="andr.skattesats.differens_ore !== null">{{ ore(andr.skattesats.differens_ore) }}</template><template v-else>–</template></td>
              </tr>
              <tr data-rad="resultat">
                <th scope="row">Budgeterat resultat</th>
                <td class="num">
                  <template v-if="andr.resultat.tidigare !== null">{{ tal(andr.resultat.tidigare, 'mnkr') }}</template>
                  <span v-else class="saknas">Anges inte</span>
                  <span v-if="andr.resultat.tidigare_procent !== null" class="diff">{{ tal(andr.resultat.tidigare_procent, '%') }} av skatter och bidrag</span>
                </td>
                <td class="num">
                  <template v-if="andr.resultat.gallande !== null">{{ tal(andr.resultat.gallande, 'mnkr') }}</template>
                  <span v-else class="saknas">Anges inte</span>
                  <span v-if="andr.resultat.gallande_procent !== null" class="diff">{{ tal(andr.resultat.gallande_procent, '%') }} av skatter och bidrag</span>
                </td>
                <td class="num">{{ andr.resultat.differens !== null ? talforandring(andr.resultat.differens, 'mnkr') : '–' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="kallrad">
          Källa: {{ andr.tidigare.titel }} och {{ andr.gallande.titel }}. Resultatet i mnkr är procenten av årsplanens
          skatteintäkter och generella bidrag.
          <RouterLink :to="behandlingslankTill(andr.tidigare.budgetbehandling)" data-testid="till-tidigare-arsplan">Den tidigare behandlingen</RouterLink>
        </p>
      </section>

      <section v-if="summerade.length" class="kort analys" aria-labelledby="summering-rubrik" data-testid="summering">
        <h2 id="summering-rubrik">Summering av förslagen <span class="analysetikett">Analys</span></h2>
        <p class="forklaring">
          Varje förslag är summerat med samma frågor. Svaren återger vad förslaget säger, med sidan där det står, och
          värderar det inte. Summeringen är redaktionens sammanfattning och ingen uppgift ur förslaget.
          <template v-if="summerade.length < forslag.length">
            Förslag utan summering: {{ forslag.filter((f) => !f.summering).map((f) => f.titel).join(', ') }}.
          </template>
        </p>
        <div class="rulla">
          <table class="tabell summeringstabell">
            <thead>
              <tr>
                <th scope="col">Fråga</th>
                <th v-for="f in summerade" :key="f.id" scope="col" :data-nyckel="f.nyckel">
                  <span class="partier vanster"><Partimarkering v-for="p in f.partier" :key="p" :parti="p" /></span>
                  <span class="titel">{{ f.titel }}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="q in j.mall" :key="q.id" :data-fraga="q.id">
                <th scope="row" class="fraga">{{ q.fraga }}</th>
                <td v-for="f in summerade" :key="f.id">
                  <span v-if="svar(f, q.id)?.anges_inte" class="saknas">Förslaget tar inte upp frågan</span>
                  <template v-else>
                    {{ svar(f, q.id)?.text }}
                    <span class="sidor">
                      <a v-for="l in sidlankar(f, svar(f, q.id)?.sidor)" :key="l.sida" v-bind="l">s. {{ l.sida }}</a>
                    </span>
                  </template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section v-if="plan" class="kort" aria-labelledby="plan-rubrik" data-testid="planforutsattningar">
        <h2 id="plan-rubrik">Planförutsättningar {{ j.budgetar }}<template v-if="flera && visad && !j.arvda_planforutsattningar">, {{ visad.namn }}</template></h2>
        <p v-if="plan.andring" class="notis" data-testid="plan-andrad">
          <span class="andrad">Ändrade efter publicering</span> {{ datum(plan.andring.publicerad) }}: {{ plan.andring.motivering }}
          <RouterLink :to="`/politik/budget/tidigare/planforutsattningar/${plan.andring.tidigare}`" data-testid="forra-versionen">Förra versionen</RouterLink>
        </p>
        <p class="forklaring">
          Kommunens gemensamma utgångspunkt för budgetåret, före politiska prioriteringar. Den gäller alla förslag.
          Förslagens investeringar per nämnd står i jämförelsen ovan. Ett partis egna ändringar av upplåning, balans
          eller kassaflöde står som anmärkning till förslaget.
        </p>
        <div class="plantabeller">
          <table v-for="t in TABELLER" :key="t.nyckel" class="tabell plantabell" :data-tabell="t.nyckel">
            <caption>{{ t.rubrik }}, mnkr</caption>
            <tbody>
              <tr v-for="p in plan.tabeller[t.nyckel]" :key="p.post">
                <th scope="row">{{ p.post }}</th>
                <td class="num">{{ tal(p.mnkr, 'mnkr') }}</td>
                <td class="kalla">
                  <template v-for="(k, i) in p.kallor" :key="i"><template v-if="i">, </template><a v-if="k.forslag" :href="kallank(k)" target="_blank" rel="noopener">{{ k.text }}</a><template v-else>{{ k.text }}</template></template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="kallrad">Källa: förslagen och sidan där siffran står. Skattesats {{ skattesats(plan.skattesats.procent) }}.</p>
      </section>

      <section class="kort" aria-labelledby="skr-rubrik" data-testid="skr-jamforelse">
        <h2 id="skr-rubrik">Jämfört med SKR:s prognoser</h2>
        <p v-if="j.skr.saknas" class="forklaring" data-testid="skr-saknas">{{ j.skr.saknas }}</p>
        <template v-else>
          <p class="forklaring">
            Planförutsättningarnas skatteintäkter och generella bidrag och utjämning bredvid summa intäkter inklusive
            avräkning och fastighetsavgift för {{ j.budgetar }} i varje skatteunderlagsprognos från SKR. Differensen är
            SKR:s summa minus planförutsättningarnas.
          </p>
          <p class="referens" data-testid="skr-plan">
            Planförutsättningar {{ j.budgetar }}: <strong>{{ tal(j.skr.planforutsattningar_mnkr, 'mnkr') }}</strong>
          </p>
          <div class="rulla">
            <table class="tabell" data-testid="skr-tabell">
              <thead>
                <tr>
                  <th scope="col">Cirkulär</th>
                  <th scope="col" class="num">SKR {{ j.budgetar }}</th>
                  <th scope="col" class="num">Differens</th>
                  <th scope="col" class="num">Differens, %</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="p in j.skr.prognoser" :key="p.cirkular" :data-cirkular="p.cirkular">
                  <th scope="row">
                    <a :href="p.url" target="_blank" rel="noopener">{{ p.cirkular }}</a>, {{ datum(p.publicerad) }}
                  </th>
                  <td class="num">{{ tal(p.mnkr, 'mnkr') }}</td>
                  <td class="num">{{ talforandring(p.differens?.mnkr ?? null, 'mnkr') }}</td>
                  <td class="num">{{ talforandring(p.differens?.procent ?? null, '%') }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="forklaring" data-testid="skr-forklaring">
            Kommunen och SKR avgränsar de generella statsbidragen olika. Kommunen kan räkna in bidrag som SKR:s underlag
            inte innehåller, och tvärtom. En differens behöver därför inte vara ett fel i planförutsättningarna.
          </p>
        </template>
        <p class="kallrad">
          Källa: SKR, skatteunderlagsprognoser, omräknade för Härnösand.
          <RouterLink to="/ekonomi/skatteunderlag">Alla prognoser</RouterLink>
        </p>
      </section>
    </template>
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
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 16px;
}
.filter label {
  display: grid;
  gap: 4px;
  font-size: 13px;
  color: var(--ink-secondary);
}
.filter select {
  font: inherit;
  font-size: 14px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 6px 8px;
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
.andrad {
  display: inline-block;
  font-size: 12px;
  color: var(--ink-secondary);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
}
.andringar {
  font-size: 13px;
  color: var(--ink-secondary);
  padding-left: 18px;
}
.notis {
  font-size: 13px;
  max-width: 70ch;
  margin: 0 0 12px;
  padding: 6px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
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
  padding: 8px;
  border-bottom: 1px solid var(--line);
  vertical-align: top;
}
.tabell thead th {
  font-weight: 600;
  min-width: 130px;
}
.tabell tbody th {
  white-space: nowrap;
  font-weight: 600;
}
.tabell .num {
  text-align: right;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.forslag {
  text-align: right !important;
}
.forslag > span,
.forslag > a {
  display: block;
}
/* Målstorlek (#264): länkarna i förslagets huvud är 24 px höga. */
.forslag > a {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  min-height: 24px;
}
.partier {
  display: flex !important;
  gap: 8px;
  justify-content: flex-end;
  flex-wrap: wrap;
}
.titel {
  font-weight: 400;
  color: var(--ink-secondary);
  white-space: normal;
}
.titel.lank {
  color: var(--accent);
}
.antagen {
  font-size: 12px;
  font-weight: 400;
  color: var(--ink-secondary);
}
.original {
  font-size: 12px;
  font-weight: 400;
}
.diff {
  display: block;
  font-size: 12px;
  color: var(--ink-secondary);
}
.behandling {
  white-space: nowrap;
}
.automatisk {
  display: block;
  font-size: 11px;
  color: var(--ink-muted);
}
.analys {
  border-style: dashed;
  border-color: var(--line-strong);
}
.analysetikett {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-secondary);
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
  margin-left: 6px;
}
.summeringstabell td {
  min-width: 220px;
  max-width: 360px;
  white-space: normal;
}
.summeringstabell .fraga {
  white-space: normal !important;
  min-width: 180px;
  max-width: 240px;
}
.vanster {
  justify-content: flex-start !important;
}
.sidor {
  display: block;
  margin-top: 2px;
}
.sidor a {
  font-size: 12px;
  margin-right: 6px;
}
.vaxla {
  font: inherit;
  font-weight: 600;
  color: var(--accent);
  background: none;
  border: 0;
  padding: 0;
  cursor: pointer;
  text-align: left;
}
.atgarder td,
.atgarder th {
  font-size: 12px;
}
.atgardsrubrik {
  font-weight: 400 !important;
  color: var(--ink-secondary);
}
.atgardsgrupp {
  display: block;
  font-weight: 600;
  color: var(--ink-secondary);
  margin-bottom: 2px;
}
.atgardslista {
  list-style: none;
  margin: 0 0 4px;
  padding: 0;
  display: grid;
  gap: 6px;
  min-width: 180px;
  max-width: 280px;
}
.atgardstext {
  display: block;
  white-space: normal;
}
.atgardsbelopp {
  font-variant-numeric: tabular-nums;
  margin-right: 6px;
}
.sidlank {
  font-size: 12px;
}
.saknas {
  color: var(--ink-muted);
  font-style: italic;
}
.anmarkningar {
  font-size: 13px;
  color: var(--ink-secondary);
  margin: 12px 0 0;
  padding-left: 18px;
}
.plan {
  color: var(--ink-secondary);
}
.avsnitt th {
  border-top: 1px solid var(--line-strong);
  color: var(--ink-secondary);
}
.investeringsnamnd {
  font-weight: 400 !important;
}
.summa th,
.summa td {
  border-top: 1px solid var(--line-strong);
}
.plantabeller {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 16px 32px;
}
.plantabell caption {
  text-align: left;
  font-weight: 600;
  padding: 4px 0;
}
.plantabell tbody th {
  white-space: normal;
  font-weight: 400;
}
.kalla {
  font-size: 12px;
  color: var(--ink-muted);
  white-space: nowrap;
}
.referens {
  font-size: 13px;
  margin: 0 0 8px;
}
.kallrad {
  font-size: 12px;
  color: var(--ink-muted);
  margin: 8px 0 0;
}
.fel {
  color: var(--status-critical);
}
a {
  color: var(--accent);
}
</style>
