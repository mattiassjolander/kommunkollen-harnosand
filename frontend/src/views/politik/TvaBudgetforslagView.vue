<script setup lang="ts">
// Jämförelse av två budgetförslag för samma budgetår (#266), med delbar adress: /politik/budget/2027/jamfor?a=C&b=SD.
// Planförutsättningarna står först, sedan förslag A och B med belopp och förändring mot planförutsättningen, för
// ramar och investeringar per nämnd, skattesats och resultat. Den sista kolumnen är skillnaden B − A, ett tillägg
// till jämförelsen mot planförutsättningarna. Förslagen kan komma från olika budgetbehandlingar (nycklar som
// `november/M+S`). Varje förslag mäts mot sin egen behandlings planförutsättningar, och skiljer de sig visas båda och
// notisen "Förslagen utgår från olika planförutsättningar". Investeringar som inte är avlästa visas så, och inga
// effekter av investeringarna på resultat eller upplåning räknas fram.
//
// Ovanför tabellen står två diagram (#283), ramförändringen och investeringarna per nämnd mot planförutsättningarna,
// med en stapel för A och en för B. Under tabellen står Åtgärder per nämnd med A och B i två kolumner. Åtgärderna
// paras inte ihop: de återges var för sig som förslagen skriver dem.
import { computed, inject, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { EjInloggad, hamtaTvaForslag, type Budgetforslag, type Planforutsattningar, type Tvaforslag } from '../../api'
import { tal, talforandring } from '../../format'
import { laddaNer } from '../../analys'
import Partimarkering from '../../components/Partimarkering.vue'
import Tvaseriediagram, { type Seriepunkt, type Tvaserierad } from '../../components/Tvaseriediagram.vue'
import { atgardsgrupper, atgardsstatus, tackningSaknas, tackningstext } from '../../budgetatgarder'

const route = useRoute()
const router = useRouter()
const utloggad = inject<() => void>('utloggad', () => {})

const ar = computed(() => Number(route.params.ar))
const valA = computed(() => (typeof route.query.a === 'string' ? route.query.a : ''))
const valB = computed(() => (typeof route.query.b === 'string' ? route.query.b : ''))
const j = ref<Tvaforslag | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)
const saknasAr = ref(false)

async function ladda() {
  laddar.value = true
  fel.value = null
  saknasAr.value = false
  try {
    j.value = await hamtaTvaForslag(ar.value, valA.value || undefined, valB.value || undefined)
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    if (e instanceof Error && e.message === 'API-fel 404') saknasAr.value = true
    else fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
watch([ar, valA, valB], ladda, { immediate: true })

// Valen speglas i adressen, så att jämförelsen går att dela.
function valj(slag: 'a' | 'b', nyckel: string) {
  router.replace({ query: { ...route.query, [slag]: nyckel || undefined } })
}
function byt() {
  router.replace({ query: { ...route.query, a: valB.value || undefined, b: valA.value || undefined } })
}

const flera = computed(() => (j.value?.budgetbehandlingar.length ?? 0) > 1)
const grupper = computed(() => {
  const alt = j.value?.alternativ ?? []
  return [...new Set(alt.map((x) => x.budgetbehandling))].map((bb) => ({
    bb,
    namn: alt.find((x) => x.budgetbehandling === bb)?.namn ?? bb,
    forslag: alt.filter((x) => x.budgetbehandling === bb),
  }))
})
const etikett = (x: { titel: string; partier: string[]; antagen: boolean }) =>
  `${x.antagen ? 'Antagen budget: ' : ''}${x.titel} (${x.partier.join('+')})`

const a = computed(() => j.value?.a ?? null)
const b = computed(() => j.value?.b ?? null)
const pa = computed(() => j.value?.planforutsattningar.a ?? null)
const pb = computed(() => j.value?.planforutsattningar.b ?? null)
const olika = computed(() => !!j.value?.olika_planforutsattningar)
// En plankolumn, eller två när förslagen utgår från olika planförutsättningar.
const plankolumner = computed<{ id: string; plan: Planforutsattningar; rubrik: string }[]>(() => {
  const ut: { id: string; plan: Planforutsattningar; rubrik: string }[] = []
  if (pa.value) ut.push({ id: 'a', plan: pa.value, rubrik: olika.value ? `Planförutsättningar för A (${a.value?.namn ?? ''})` : 'Planförutsättningar' })
  if (pb.value && (olika.value || !pa.value))
    ut.push({ id: 'b', plan: pb.value, rubrik: olika.value ? `Planförutsättningar för B (${b.value?.namn ?? ''})` : 'Planförutsättningar' })
  return ut
})
const s = computed(() => j.value?.skillnad ?? null)

const post = (p: Planforutsattningar, tabell: 'namnder' | 'investeringar', o: string) =>
  p.tabeller[tabell].find((x) => x.post === o)?.mnkr ?? null
const summa = (p: Planforutsattningar, tabell: 'namnder' | 'investeringar') =>
  p.tabeller[tabell].filter((x) => x.post !== 'Totalt').reduce((t, x) => t + x.mnkr, 0)
const planresultat = (p: Planforutsattningar) => p.tabeller.resultatbudget.find((x) => x.post === 'Årets resultat')?.mnkr ?? null
const planFor = (slag: 'a' | 'b') => (slag === 'a' ? pa.value : pb.value)

const lank = (f: Budgetforslag, sida?: number) =>
  sida ? { href: `${f.original}#page=${sida}`, target: '_blank', rel: 'noopener', title: `Sidan ${sida}` } : {}
const ram = (f: Budgetforslag, o: string) => f.uppgifter.ramar.find((r) => r.organ === o) ?? null
const ramberakning = (f: Budgetforslag, o: string) => f.berakning?.ramar.find((r) => r.organ === o) ?? null
// Ramarna totalt: förslagets ram, och planförutsättningens för en nämnd som förslaget inte tar upp.
function ramarTotalt(f: Budgetforslag, p: Planforutsattningar | null): number | null {
  if (!p) return f.uppgifter.ramar.reduce((t, r) => t + r.mnkr, 0)
  const varden = new Map(p.tabeller.namnder.filter((x) => x.post !== 'Totalt').map((x) => [x.post, x.mnkr]))
  for (const r of f.uppgifter.ramar) varden.set(r.organ, r.mnkr)
  return [...varden.values()].reduce((t, v) => t + v, 0)
}
const inv = (f: Budgetforslag) => f.berakning?.investeringar ?? null
const invNamnd = (f: Budgetforslag, o: string) => inv(f)?.namnder.find((n) => n.organ === o) ?? null
const invPost = (f: Budgetforslag, o: string) => f.uppgifter.investeringar?.namnder.find((n) => n.organ === o) ?? null

const tvadecimaler = new Intl.NumberFormat('sv-SE', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const skattesats = (v: number) => `${tvadecimaler.format(v)} %`
const ore = (v: number) => (v === 0 ? 'oförändrad' : `${v > 0 ? '+' : '−'}${Math.abs(v)} öre`)
const diff = (v: number | null | undefined) => (v === null || v === undefined ? '–' : talforandring(v, 'mnkr'))
const valda = computed(() => [
  { slag: 'a' as const, f: a.value },
  { slag: 'b' as const, f: b.value },
])
const allaLank = computed(() => `/politik/budget?ar=${ar.value}`)

// Diagrammen (#283): samma texter som tabellen där ett förslag saknar uppgiften, och ingen stapel.
function rampunkt(f: Budgetforslag, slag: 'a' | 'b', o: string): Seriepunkt {
  if (!ram(f, o)) return { forandring: null, saknas: planFor(slag) ? 'Oförändrad' : 'Anges inte' }
  const v = ramberakning(f, o)?.forandring ?? null
  return v === null ? { forandring: null, saknas: 'Anges inte' } : { forandring: v }
}
function investeringspunkt(f: Budgetforslag, o: string): Seriepunkt {
  if (!inv(f)?.avlast) return { forandring: null, saknas: 'Inte avlästa' }
  const n = invNamnd(f, o)
  if (!n) return { forandring: null, saknas: 'Anges inte' }
  if (!n.anges) return { forandring: null, saknas: 'Oförändrad' }
  return n.forandring === null ? { forandring: null, saknas: 'Anges inte' } : { forandring: n.forandring }
}
const namn = computed(() => ({ a: a.value?.titel ?? '', b: b.value?.titel ?? '' }))
const ramdiagram = computed<Tvaserierad[]>(() => {
  const x = a.value
  const y = b.value
  if (!j.value || !x || !y) return []
  return j.value.organ.map((o) => ({ organ: o, a: rampunkt(x, 'a', o), b: rampunkt(y, 'b', o) }))
})
const investeringsdiagram = computed<Tvaserierad[]>(() => {
  const x = a.value
  const y = b.value
  if (!j.value || !x || !y) return []
  return j.value.investeringsorgan.map((o) => ({ organ: o, a: investeringspunkt(x, o), b: investeringspunkt(y, o) }))
})

// Åtgärder per nämnd (#283): nämnderna i tabellens ordning, och efter dem de nämnder som bara har
// investeringsprojekt. Ramförändringen i rubriken har samma texter som diagrammet.
const projekt = (f: Budgetforslag, o: string) => (inv(f)?.avlast ? (invPost(f, o)?.projekt ?? []) : [])
const harProjekt = (o: string) => valda.value.some((v) => !!v.f && projekt(v.f, o).length > 0)
const atgardsnamnder = computed(() => {
  if (!j.value) return []
  const organ = j.value.organ
  const extra = j.value.investeringsorgan.filter((o) => !organ.includes(o) && harProjekt(o))
  return [...organ.map((o) => ({ organ: o, ram: true })), ...extra.map((o) => ({ organ: o, ram: false }))]
})
// CSV-export av diagrammen (#283): en rad per nämnd och förslag, med samma uppgifter som tabellen. Saknas
// förändringen står diagrammets text i kolumnen Uppgift, och beloppen lämnas tomma.
const cell = (v: string | number | null | undefined) =>
  v === null || v === undefined ? '' : typeof v === 'number' ? String(v).replace('.', ',') : /[;"]/.test(v) ? `"${v.replaceAll('"', '""')}"` : v
const filnamn = (del: string) =>
  `kommunkollen-budgetforslag-${ar.value}-jamfor-${(a.value?.nyckel ?? '').replace('/', '-')}-${(b.value?.nyckel ?? '').replace('/', '-')}-${del}.csv`
function exportera(del: 'ramar' | 'investeringar') {
  const rader = [
    `Nämnd;Budgetår;Förslag;Titel;Förändring mnkr;${del === 'ramar' ? 'Ram' : 'Investeringar'} mnkr;Planförutsättningar mnkr;Uppgift`,
  ]
  const diagram = del === 'ramar' ? ramdiagram.value : investeringsdiagram.value
  for (const r of diagram)
    for (const v of valda.value) {
      const f = v.f
      if (!f) continue
      const punkt = r[v.slag]
      const plan = planFor(v.slag)
      const belopp =
        del === 'ramar' ? (ram(f, r.organ)?.mnkr ?? null) : inv(f)?.avlast ? (invNamnd(f, r.organ)?.mnkr ?? null) : null
      const planbelopp = plan ? post(plan, del === 'ramar' ? 'namnder' : 'investeringar', r.organ) : null
      rader.push(
        [r.organ, ar.value, v.slag.toUpperCase(), f.titel, punkt.forandring, belopp, planbelopp, punkt.saknas ?? ''].map(cell).join(';'),
      )
    }
  laddaNer(filnamn(del), rader.join('\r\n') + '\r\n')
}

const ramtext = (f: Budgetforslag, slag: 'a' | 'b', o: string) => {
  const p = rampunkt(f, slag, o)
  return p.forandring !== null ? talforandring(p.forandring, 'mnkr') : (p.saknas ?? 'Anges inte')
}
</script>

<template>
  <header class="vyhuvud">
    <h1>Jämför två budgetförslag</h1>
    <p class="ingress">
      Välj två förslag för budgetåret {{ ar }}. Planförutsättningarna står först, sedan förslagen med belopp och
      förändring mot planförutsättningarna. Den sista kolumnen visar skillnaden mellan förslagen, B − A.
    </p>
  </header>

  <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
  <p v-else-if="laddar && !j">Hämtar budgetförslagen…</p>
  <p v-else-if="saknasAr" class="saknas" data-testid="inga-forslag">
    Det finns inga publicerade budgetförslag för {{ ar }}. <RouterLink to="/politik/budget">Alla budgetförslag</RouterLink>
  </p>
  <template v-else-if="j">
    <div class="filter" role="group" aria-label="Förslag att jämföra">
      <label>
        Förslag A
        <select :value="valA" data-testid="val-a" @change="valj('a', ($event.target as HTMLSelectElement).value)">
          <option value="">Välj förslag</option>
          <template v-if="flera">
            <optgroup v-for="g in grupper" :key="g.bb" :label="g.namn">
              <option v-for="x in g.forslag" :key="x.nyckel" :value="x.nyckel">{{ etikett(x) }}</option>
            </optgroup>
          </template>
          <template v-else>
            <option v-for="x in j.alternativ" :key="x.nyckel" :value="x.nyckel">{{ etikett(x) }}</option>
          </template>
        </select>
      </label>
      <label>
        Förslag B
        <select :value="valB" data-testid="val-b" @change="valj('b', ($event.target as HTMLSelectElement).value)">
          <option value="">Välj förslag</option>
          <template v-if="flera">
            <optgroup v-for="g in grupper" :key="g.bb" :label="g.namn">
              <option v-for="x in g.forslag" :key="x.nyckel" :value="x.nyckel">{{ etikett(x) }}</option>
            </optgroup>
          </template>
          <template v-else>
            <option v-for="x in j.alternativ" :key="x.nyckel" :value="x.nyckel">{{ etikett(x) }}</option>
          </template>
        </select>
      </label>
      <button type="button" class="knapp" data-testid="byt-plats" :disabled="!valA && !valB" @click="byt">Byt plats på A och B</button>
      <RouterLink :to="allaLank" class="alla" data-testid="alla-budgetforslag">Alla budgetförslag {{ ar }}</RouterLink>
    </div>

    <p v-for="n in j.saknas" :key="n" class="notis" data-testid="saknat-forslag">
      Förslaget {{ n }} finns inte bland de publicerade budgetförslagen för {{ ar }}.
    </p>
    <p v-if="olika" class="notis" data-testid="olika-planforutsattningar">
      Förslagen utgår från olika planförutsättningar. Varje förslag visas mot sin egen budgetbehandlings
      planförutsättningar, och skillnaden B − A är skillnaden mellan förslagens egna belopp.
    </p>
    <p v-if="!a || !b" class="forklaring" data-testid="valj-tva">Välj två förslag för att se skillnaden mellan dem.</p>

    <section v-if="a && b" class="kort" aria-labelledby="diagram-rubrik" data-testid="tva-diagram">
      <h2 id="diagram-rubrik">Förändring mot planförutsättningarna {{ ar }}</h2>
      <p class="serieforklaring" data-testid="serieforklaring">
        <span v-for="v in valda" :key="v.slag" class="seriepost" :data-slag="v.slag">
          <span class="serieprov" :class="v.slag" aria-hidden="true" />
          <strong>{{ v.slag.toUpperCase() }}</strong> = {{ v.f?.titel }}
        </span>
      </p>
      <p class="forklaring">
        Varje förslag mäts mot sina egna planförutsättningar. En stapel åt höger är en ökning och åt vänster en
        minskning. Saknar ett förslag uppgiften står det i stället för en stapel.
      </p>
      <h3 id="ramdiagram-rubrik">Ramförändring per nämnd</h3>
      <div data-testid="ramdiagram">
        <Tvaseriediagram
          :rader="ramdiagram"
          :period="String(ar)"
          :namn="namn"
          kalla="Källa: förslagen och planförutsättningarna"
          etikett="Ramförändring mot planförutsättningarna per nämnd, A och B,"
        />
        <div class="fot">
          <button type="button" class="csv" data-testid="csv-ramar" aria-label="CSV, ramförändring per nämnd" @click="exportera('ramar')">CSV</button>
        </div>
      </div>
      <h3 id="investeringsdiagram-rubrik">Investeringar per nämnd</h3>
      <div data-testid="investeringsdiagram">
        <Tvaseriediagram
          :rader="investeringsdiagram"
          :period="String(ar)"
          :namn="namn"
          kalla="Källa: förslagen och planförutsättningarnas investeringsbudget"
          etikett="Investeringarnas förändring mot planförutsättningarna per nämnd, A och B,"
        />
        <div class="fot">
          <button type="button" class="csv" data-testid="csv-investeringar" aria-label="CSV, investeringar per nämnd" @click="exportera('investeringar')">
            CSV
          </button>
        </div>
      </div>
      <p class="kallrad">
        Källa: förslagen och planförutsättningarna. Förändringen är räknad av Kommunkollen. Exakta belopp står i
        tabellen.
      </p>
    </section>

    <section v-if="a || b" class="kort" aria-labelledby="tva-rubrik">
      <h2 id="tva-rubrik">Budgetår {{ ar }}</h2>
      <div class="rulla">
        <table class="tabell" data-testid="tva-forslag">
          <thead>
            <tr>
              <th scope="col">Mnkr</th>
              <th v-for="k in plankolumner" :key="k.id" scope="col" class="forslag plan" data-testid="plankolumn" :data-plan="k.id">
                <span class="titel">{{ k.rubrik }}</span>
              </th>
              <th v-for="v in valda" :key="v.slag" scope="col" class="forslag" :data-slag="v.slag" :data-nyckel="v.f?.nyckel">
                <span class="bokstav">{{ v.slag.toUpperCase() }}</span>
                <template v-if="v.f">
                  <span class="partier"><Partimarkering v-for="p in v.f.partier" :key="p" :parti="p" /></span>
                  <RouterLink :to="`/politik/budget/${ar}/${v.f.nyckel}`" class="titel lank" data-testid="forslagslank">{{ v.f.titel }}</RouterLink>
                  <span v-if="v.f.antagen" class="liten">Antagen budget</span>
                  <span v-if="flera && v.f.namn" class="liten" data-testid="budgetbehandling">{{ v.f.namn }}</span>
                </template>
                <span v-else class="saknas">Inte valt</span>
              </th>
              <th scope="col" class="forslag" data-testid="skillnadskolumn">B − A</th>
            </tr>
          </thead>
          <tbody>
            <tr class="avsnitt"><th :colspan="plankolumner.length + 4" scope="colgroup">Ramar per nämnd</th></tr>
            <tr v-for="o in j.organ" :key="`r-${o}`" :data-organ="o">
              <th scope="row">{{ o }}</th>
              <td v-for="k in plankolumner" :key="k.id" class="num plan">{{ post(k.plan, 'namnder', o) !== null ? tal(post(k.plan, 'namnder', o), 'mnkr') : '–' }}</td>
              <td v-for="v in valda" :key="v.slag" class="num" :data-slag="v.slag">
                <template v-if="v.f && ram(v.f, o)">
                  <component :is="ram(v.f, o)!.sida ? 'a' : 'span'" v-bind="lank(v.f, ram(v.f, o)!.sida)">{{ tal(ram(v.f, o)!.mnkr, 'mnkr') }}</component>
                  <span v-if="ramberakning(v.f, o)?.forandring != null" class="diff" data-testid="forandring">{{ talforandring(ramberakning(v.f, o)!.forandring, 'mnkr') }}</span>
                </template>
                <span v-else-if="v.f" class="saknas">{{ planFor(v.slag) ? 'Oförändrad' : 'Anges inte' }}</span>
              </td>
              <td class="num skillnad" data-testid="skillnad">{{ diff(s?.ramar[o]) }}</td>
            </tr>
            <tr data-rad="ramar-totalt" class="summa">
              <th scope="row">Ramarna totalt</th>
              <td v-for="k in plankolumner" :key="k.id" class="num plan">{{ tal(summa(k.plan, 'namnder'), 'mnkr') }}</td>
              <td v-for="v in valda" :key="v.slag" class="num" :data-slag="v.slag">
                <template v-if="v.f">
                  {{ tal(ramarTotalt(v.f, planFor(v.slag)), 'mnkr') }}
                  <span v-if="v.f.berakning?.forandring != null" class="diff">{{ talforandring(v.f.berakning.forandring, 'mnkr') }}</span>
                </template>
              </td>
              <td class="num skillnad" data-testid="skillnad">{{ diff(s?.ramar_totalt) }}</td>
            </tr>

            <tr class="avsnitt"><th :colspan="plankolumner.length + 4" scope="colgroup">Investeringar per nämnd</th></tr>
            <tr v-for="o in j.investeringsorgan" :key="`i-${o}`" :data-investering="o">
              <th scope="row">{{ o }}</th>
              <td v-for="k in plankolumner" :key="k.id" class="num plan">{{ post(k.plan, 'investeringar', o) !== null ? tal(post(k.plan, 'investeringar', o), 'mnkr') : '–' }}</td>
              <td v-for="v in valda" :key="v.slag" class="num" :data-slag="v.slag">
                <template v-if="v.f && inv(v.f)?.avlast">
                  <template v-if="invNamnd(v.f, o)?.anges">
                    <component :is="invPost(v.f, o)?.sida ? 'a' : 'span'" v-bind="lank(v.f, invPost(v.f, o)?.sida)">{{ tal(invNamnd(v.f, o)!.mnkr, 'mnkr') }}</component>
                    <span v-if="invNamnd(v.f, o)!.forandring !== null" class="diff" data-testid="forandring">{{ talforandring(invNamnd(v.f, o)!.forandring, 'mnkr') }}</span>
                  </template>
                  <span v-else-if="invNamnd(v.f, o)" class="saknas">Oförändrad</span>
                  <span v-else class="saknas">Anges inte</span>
                </template>
                <span v-else-if="v.f" class="saknas" data-testid="inte-avlasta">Inte avlästa</span>
              </td>
              <td class="num skillnad" data-testid="skillnad">{{ diff(s?.investeringar[o]) }}</td>
            </tr>
            <tr data-rad="investeringar-totalt" class="summa">
              <th scope="row">Investeringar totalt</th>
              <td v-for="k in plankolumner" :key="k.id" class="num plan">{{ tal(summa(k.plan, 'investeringar'), 'mnkr') }}</td>
              <td v-for="v in valda" :key="v.slag" class="num" :data-slag="v.slag">
                <template v-if="v.f && inv(v.f)?.avlast">
                  {{ tal(inv(v.f)!.mnkr, 'mnkr') }}
                  <span v-if="inv(v.f)!.forandring !== null" class="diff">{{ talforandring(inv(v.f)!.forandring, 'mnkr') }}</span>
                </template>
                <span v-else-if="v.f" class="saknas">Investeringarna är inte avlästa</span>
              </td>
              <td class="num skillnad" data-testid="skillnad">{{ diff(s?.investeringar_totalt) }}</td>
            </tr>

            <tr class="avsnitt"><th :colspan="plankolumner.length + 4" scope="colgroup">Skatt och resultat</th></tr>
            <tr data-rad="skattesats">
              <th scope="row">Skattesats</th>
              <td v-for="k in plankolumner" :key="k.id" class="num plan">{{ skattesats(k.plan.skattesats.procent) }}</td>
              <td v-for="v in valda" :key="v.slag" class="num" :data-slag="v.slag">
                <template v-if="v.f?.berakning?.skattesats.procent != null">
                  <component :is="v.f.uppgifter.skattesats.sida ? 'a' : 'span'" v-bind="lank(v.f, v.f.uppgifter.skattesats.sida)">{{ skattesats(v.f.berakning.skattesats.procent) }}</component>
                  <span v-if="v.f.berakning.skattesats.ore !== null" class="diff">{{ ore(v.f.berakning.skattesats.ore) }}</span>
                </template>
                <span v-else-if="v.f" class="saknas">Anges inte</span>
              </td>
              <td class="num skillnad" data-testid="skillnad">{{ s?.skattesats_ore != null ? ore(s.skattesats_ore) : '–' }}</td>
            </tr>
            <tr data-rad="resultat">
              <th scope="row">Budgeterat resultat</th>
              <td v-for="k in plankolumner" :key="k.id" class="num plan">{{ tal(planresultat(k.plan), 'mnkr') }}</td>
              <td v-for="v in valda" :key="v.slag" class="num" :data-slag="v.slag">
                <template v-if="v.f?.berakning?.resultat">
                  <component :is="v.f.uppgifter.resultat?.sida ? 'a' : 'span'" v-bind="lank(v.f, v.f.uppgifter.resultat?.sida)">
                    <template v-if="v.f.berakning.resultat.mnkr !== null">{{ tal(v.f.berakning.resultat.mnkr, 'mnkr') }}</template>
                    <template v-else>{{ tal(v.f.berakning.resultat.procent, '%') }}</template>
                  </component>
                  <span v-if="v.f.berakning.resultat.mnkr !== null" class="diff">{{ tal(v.f.berakning.resultat.procent, '%') }} av skatter och bidrag</span>
                </template>
                <span v-else-if="v.f" class="saknas">Anges inte</span>
              </td>
              <td class="num skillnad" data-testid="skillnad">
                {{ diff(s?.resultat) }}
                <span v-if="s?.resultat_procent != null" class="diff">{{ talforandring(s.resultat_procent, '%').replaceAll('%', 'procentenheter') }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <ul v-if="valda.some((v) => v.f?.anmarkning)" class="anmarkningar">
        <template v-for="v in valda" :key="v.slag">
          <li v-if="v.f?.anmarkning"><strong>{{ v.slag.toUpperCase() }}, {{ v.f.titel }}:</strong> {{ v.f.anmarkning }}</li>
        </template>
      </ul>
      <p class="kallrad">
        Källa: förslagen, med länk till sidan i originalet, och planförutsättningarna. Under varje belopp står förändringen
        mot förslagets planförutsättningar. En nämnd som förslaget inte tar upp är oförändrad. Investeringarna är de som
        förslaget anger. Deras effekter på resultat, avskrivningar, räntor och upplåning räknas inte fram. Skillnaden
        B − A är räknad av Kommunkollen.
      </p>
    </section>

    <section v-if="a && b" class="kort" aria-labelledby="atgarder-rubrik" data-testid="tva-atgarder">
      <h2 id="atgarder-rubrik">Åtgärder per nämnd</h2>
      <p class="forklaring">
        Förslagens besparingar och satsningar för varje ram, återgivna var för sig nära originalets text med sidan där
        de står. Kommunkollen parar inte ihop åtgärder i de två förslagen. Nämnderna står i samma ordning som i tabellen.
      </p>
      <template v-for="v in valda" :key="v.slag">
        <p v-if="v.f && !inv(v.f)?.avlast" class="notis" data-testid="investeringar-inte-avlasta" :data-slag="v.slag">
          {{ v.slag.toUpperCase() }}, {{ v.f.titel }}: Investeringarna är inte avlästa.
        </p>
      </template>
      <ul class="namnder">
        <li v-for="n in atgardsnamnder" :key="n.organ" :data-organ="n.organ" data-testid="namndatgarder">
          <h3>
            <span>{{ n.organ }}</span>
            <span v-if="n.ram" class="ramforandringar" data-testid="ramforandringar">
              <span v-for="v in valda" :key="v.slag" class="ramforandring" :data-slag="v.slag">
                <span class="bokstav" :class="v.slag">{{ v.slag.toUpperCase() }}</span>
                {{ ramtext(v.f!, v.slag, n.organ) }}
              </span>
            </span>
          </h3>
          <div v-if="n.ram" class="kolumner">
            <div v-for="v in valda" :key="v.slag" class="kolumn" :data-slag="v.slag" data-testid="atgardskolumn">
              <p class="kolumnrubrik"><span class="bokstav" :class="v.slag">{{ v.slag.toUpperCase() }}</span> {{ v.f!.titel }}</p>
              <template v-for="g in atgardsgrupper(v.f!, n.organ)" :key="g.rubrik">
                <p class="atgardsgrupp" data-testid="atgardsgrupp">{{ g.rubrik }}</p>
                <ul class="atgardslista">
                  <li v-for="(x, i) in g.atgarder" :key="i" data-testid="atgard">
                    <span class="atgardstext">{{ x.text }}</span>
                    <span v-if="x.mnkr !== undefined" class="atgardsbelopp">{{ talforandring(x.mnkr, 'mnkr') }}</span>
                    <a v-if="x.sida" v-bind="lank(v.f!, x.sida)" class="sidlank">s. {{ x.sida }}</a>
                  </li>
                </ul>
              </template>
              <p v-if="atgardsstatus(v.f!, n.organ)" class="saknas" data-testid="atgardsstatus">{{ atgardsstatus(v.f!, n.organ) }}</p>
              <p v-if="tackningstext(v.f!, n.organ)" class="tackning" :class="{ saknas: tackningSaknas(v.f!, n.organ) }" data-testid="tackning">
                {{ tackningstext(v.f!, n.organ) }}
              </p>
            </div>
          </div>
          <template v-if="harProjekt(n.organ)">
            <p class="projektrubrik">Investeringsprojekt</p>
            <div class="kolumner">
              <div v-for="v in valda" :key="v.slag" class="kolumn" :data-slag="v.slag" data-testid="projektkolumn">
                <p class="kolumnrubrik"><span class="bokstav" :class="v.slag">{{ v.slag.toUpperCase() }}</span> {{ v.f!.titel }}</p>
                <ul v-if="projekt(v.f!, n.organ).length" class="atgardslista">
                  <li v-for="(x, i) in projekt(v.f!, n.organ)" :key="i" data-testid="investeringsprojekt">
                    <span class="atgardstext">{{ x.text }}</span>
                    <span v-if="x.mnkr !== undefined" class="atgardsbelopp">{{ talforandring(x.mnkr, 'mnkr') }}</span>
                    <a v-if="x.sida" v-bind="lank(v.f!, x.sida)" class="sidlank">s. {{ x.sida }}</a>
                  </li>
                </ul>
                <p v-else-if="!inv(v.f!)?.avlast" class="saknas">Investeringarna är inte avlästa</p>
                <p v-else class="saknas">Inga investeringsprojekt anges</p>
              </div>
            </div>
          </template>
        </li>
      </ul>
      <p class="kallrad">
        Källa: förslagen, med länk till sidan i originalet. Täckningen är summan av åtgärdernas belopp mot förändringen
        av ramen.
      </p>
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
.filter {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  align-items: flex-end;
  margin-bottom: 16px;
}
/* Valen krymper med skärmen, så att ett förslag med lång titel inte gör sidan bredare än 390 px (#283). */
.filter label {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  max-width: 100%;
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
  max-width: 100%;
}
.knapp {
  font: inherit;
  font-size: 13px;
  padding: 6px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.knapp:disabled {
  color: var(--ink-muted);
  cursor: not-allowed;
}
.alla {
  margin-left: auto;
  font-size: 13px;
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
.avsnitt th {
  font-size: 12px;
  color: var(--ink-secondary);
  background: var(--surface-raised);
}
.forslag {
  text-align: right !important;
}
.forslag > span,
.forslag > a {
  display: block;
}
.bokstav {
  font-size: 12px;
  color: var(--ink-secondary);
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
.liten {
  font-size: 12px;
  font-weight: 400;
  color: var(--ink-secondary);
}
.diff {
  display: block;
  font-size: 12px;
  color: var(--ink-secondary);
}
.plan {
  color: var(--ink-secondary);
}
.skillnad {
  border-left: 1px solid var(--line-strong);
}
.summa th,
.summa td {
  border-top: 1px solid var(--line-strong);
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
.kallrad {
  font-size: 12px;
  color: var(--ink-muted);
  margin: 8px 0 0;
  max-width: 90ch;
}
.kort h3 {
  font-size: 14px;
  margin: 16px 0 6px;
}
/* A och B (#283): accenten för A och mörkgrått för B, aldrig partifärger. Bokstaven står alltid bredvid färgen. */
.serieforklaring {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 24px;
  font-size: 13px;
  margin: 0 0 4px;
}
.seriepost {
  display: block;
}
.serieprov {
  display: inline-block;
  margin-right: 6px;
  width: 12px;
  height: 10px;
  border-radius: 2px;
}
.serieprov.a {
  background: var(--accent);
}
.serieprov.b {
  background: var(--ink-secondary);
}
.bokstav.a {
  color: var(--accent);
  font-weight: 600;
}
.bokstav.b {
  color: var(--ink-secondary);
  font-weight: 600;
}
.namnder {
  list-style: none;
  margin: 0;
  padding: 0;
}
.namnder > li {
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
}
.namnder > li:last-child {
  border-bottom: 0;
}
.namnder h3 {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 4px 16px;
  margin: 0 0 8px;
}
.ramforandringar {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  font-weight: 400;
  font-variant-numeric: tabular-nums;
}
.ramforandring {
  white-space: nowrap;
}
.kolumner {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 24px;
}
@media (max-width: 700px) {
  .kolumner {
    grid-template-columns: minmax(0, 1fr);
  }
}
.kolumn {
  font-size: 13px;
  min-width: 0;
}
.kolumnrubrik {
  margin: 0 0 4px;
  color: var(--ink-secondary);
  font-size: 12px;
}
.atgardsgrupp,
.projektrubrik {
  font-weight: 600;
  color: var(--ink-secondary);
  font-size: 12px;
  margin: 6px 0 2px;
}
.projektrubrik {
  margin-top: 12px;
}
.atgardslista {
  list-style: none;
  margin: 0 0 4px;
  padding: 0;
  display: grid;
  gap: 4px;
}
.atgardsbelopp {
  font-variant-numeric: tabular-nums;
  margin-left: 6px;
  color: var(--ink-secondary);
  white-space: nowrap;
}
/* Målstorlek (#264): sidlänken är minst 24 × 24 px. */
.sidlank {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 24px;
  min-width: 24px;
  margin-left: 6px;
  font-size: 12px;
  white-space: nowrap;
}
.tackning {
  font-size: 12px;
  color: var(--ink-secondary);
  margin: 4px 0 0;
}
.kolumn > p.saknas {
  margin: 4px 0 0;
}
.fot {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}
/* Målstorlek (#264): knappen är minst 24 px hög. */
.csv {
  font: inherit;
  font-size: 12px;
  min-height: 24px;
  padding: 2px 8px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface-raised);
  color: var(--ink-secondary);
  cursor: pointer;
}
.fel {
  color: var(--status-critical);
}
a {
  color: var(--accent);
}
</style>
