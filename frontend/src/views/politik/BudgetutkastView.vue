<script setup lang="ts">
// Budgetförslag och planförutsättningar som utkast (#48, #58): redaktören rättar förslagens siffror mot
// originalet, och en utgivare som inte läst in eller ändrat uppgifterna granskar och publicerar dem
// (kravspec 18, ADR-0002). Planförutsättningarna rättas i Excelfilen och läses in på nytt.
// Varje ram kan ha åtgärder och satsningar med belopp och sida (#57), som granskas med förslaget.
// Redaktören anger behandlingen där förslaget ställdes och skriver summeringen med samma frågor för alla
// förslag (#48). Summeringen märks Analys.
// Redaktören läser av investeringarna per nämnd, med investeringsprojekt, och kryssar i Avläst när förslaget inte
// ändrar planförutsättningens investeringar (#266). Utgivaren ser dem med belopp, sidlänk och täckning.
// En utgivare kan återkalla publicerade planförutsättningar och förslag direkt, med motivering, när de innehåller
// fel (#76). Läsaren ser då en notis i stället, tills en rättad version har publicerats.
// En publicerad eller återkallad version ändras genom en ny version: ett utkast med samma uppgifter och en
// motivering, som rättas här (även planförutsättningarna) och publiceras som vanligt (#76, del 2).
// En utgivare kan kassera ett utkast eller en granskad inläsning som inte ska publiceras, till exempel fel fil (#206,
// #208).
// Den har aldrig publicerats, så läsaren ser ingen notis. Den visas under Återkallade och kasserade.
// Har uppgiften ändrats sedan den hämtades nekas steget, och den nya versionen visas (#330). Den som sparar i ett
// formulär har sina ändringar kvar, ser den sparade versionen ovanför och väljer själv vilken som gäller.
import { computed, inject, onMounted, reactive, ref, type Ref } from 'vue'
import Uppfoljningsutkast from '../../components/Uppfoljningsutkast.vue'
import Kasseringsformular from '../../components/Kasseringsformular.vue'
import {
  Andrad,
  EjInloggad,
  andraBudgetforslag,
  aterkallaBudgetforslag,
  aterkallaPlanforutsattningar,
  andraPlanforutsattningar,
  nyVersionAvBudgetforslag,
  nyVersionAvPlanforutsattningar,
  type Planuppgifterin,
  granskaBudgetforslag,
  granskaPlanforutsattningar,
  hamtaBudgetutkast,
  hamtaPlanutkast,
  kasseraBudgetforslag,
  kasseraPlanforutsattningar,
  publiceraBudgetforslag,
  publiceraPlanforutsattningar,
  type Budgetuppgifterin,
  type Summeringssvar,
  type Budgetutkast,
  type Jag,
  type Kalla,
  type Plantabell,
  type Planutkast,
  type Versionerad,
} from '../../api'
import { datumTid } from '../../format'
import Partimarkering from '../../components/Partimarkering.vue'

const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const arRedaktor = computed(() => jag.value?.roller.includes('redaktor') ?? false)
const arUtgivare = computed(() => jag.value?.roller.includes('utgivare') ?? false)

const lista = ref<Budgetutkast[]>([])
const planer = ref<Planutkast[]>([])
const laddar = ref(true)
const fel = ref<string | null>(null)
const oppen = ref<number | null>(null)
const meddelande = reactive<Record<string, string>>({})
// Kort med ett anrop som pågår. Knapparna är avstängda så att ett andra klick inte skickar anropet igen, och
// statusraden säger vad som pågår. En publicering kan ta en stund, eftersom förslagets text läggs in i sökindexet.
const pagar = reactive<Record<string, boolean>>({})
// Publicerade och återkallade, för att återkalla och för att se varför något återkallades.
const publPlaner = ref<Planutkast[]>([])
const publForslag = ref<Budgetutkast[]>([])
const aterPlaner = ref<Planutkast[]>([])
const aterForslag = ref<Budgetutkast[]>([])
const aterkallas = ref<string | null>(null)
const aterkallelse = ref('')
const versioneras = ref<string | null>(null)
// Den väntande inläsningen som kasseras: `p` (planförutsättningar) eller `f` (förslag) och id.
const kasseras = ref<string | null>(null)
const versionsmotivering = ref('')
// Planförutsättningarna som rättas i gränssnittet.
const oppenPlan = ref<number | null>(null)
interface Planfalt {
  post: string
  mnkr: string
  kalla: string
}
const planform = ref<{ procent: string; kalla: string; tabeller: Record<Plantabell, Planfalt[]> } | null>(null)

interface Formular {
  titel: string
  partier: string
  antagen: boolean
  anmarkning: string
  skatt: { ore: string; sida: string }
  resultat: { procent: string; sida: string }
  // `avlast`: åtgärderna är avlästa. Utan åtgärder betyder det att förslaget inte anger några.
  ramar: { organ: string; mnkr: string; forandring: string; sida: string; avlast: boolean; atgarder: Atgardsfalt[] }[]
  behandling: { organ: string; datum: string; paragraf: string }
  summering: Record<string, Svarsfalt>
  // `avlast`: investeringarna är avlästa. Utan nämnder betyder det att förslaget inte ändrar dem (#266).
  investeringar: {
    avlast: boolean
    totalt: { mnkr: string; sida: string }
    namnder: { organ: string; mnkr: string; forandring: string; sida: string; projekt: Atgardsfalt[] }[]
  }
}
interface Svarsfalt {
  text: string
  sidor: string
  anges_inte: boolean
}
interface Atgardsfalt {
  text: string
  mnkr: string
  sida: string
}
const form = ref<Formular | null>(null)
// Versionen som formuläret bygger på: markören när det öppnades. `krock` är kortet där någon annan har sparat sedan dess.
const formversion = ref('')
const planversion = ref('')
const krock = ref<string | null>(null)

async function hamtaAlla() {
  const [utkast, granskade, pu, pg, bp, pp, ba, pa] = await Promise.all([
    hamtaBudgetutkast('utkast'),
    hamtaBudgetutkast('granskad'),
    hamtaPlanutkast('utkast'),
    hamtaPlanutkast('granskad'),
    hamtaBudgetutkast('publicerad'),
    hamtaPlanutkast('publicerad'),
    hamtaBudgetutkast('aterkallad'),
    hamtaPlanutkast('aterkallad'),
  ])
  publForslag.value = bp
  publPlaner.value = pp
  aterForslag.value = ba
  aterPlaner.value = pa
  lista.value = [...utkast, ...granskade].sort((a, b) => b.budgetar - a.budgetar || a.nyckel.localeCompare(b.nyckel))
  planer.value = [...pu, ...pg].sort((a, b) => b.budgetar - a.budgetar)
}

async function ladda(visaLaddar = true) {
  if (visaLaddar) laddar.value = true
  fel.value = null
  try {
    await hamtaAlla()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
onMounted(() => ladda())

const s = (v: number | undefined | null) => (v === undefined || v === null ? '' : String(v))

// Uppgiften har ändrats sedan den hämtades: den nya versionen hämtas, och knapparna gäller därefter den. Ett öppet
// formulär rörs inte. Ger beskedet som visas i kortet.
async function visaNy(e: Andrad): Promise<string> {
  const [forslag, plan] = [lista.value.find((x) => x.id === oppen.value), planer.value.find((x) => x.id === oppenPlan.value)]
  try {
    await hamtaAlla()
  } catch (f) {
    if (f instanceof EjInloggad) utloggad()
    return `${e.message} Den nya versionen kunde inte hämtas.`
  }
  // Det som rättas står kvar i listan även om någon annan hann publicera eller kassera det, så att inget skrivet försvinner.
  if (forslag && !lista.value.some((x) => x.id === forslag.id)) lista.value.push(forslag)
  if (plan && !planer.value.some((x) => x.id === plan.id)) planer.value.push(plan)
  return e.message
}

function oppna(f: Budgetutkast) {
  oppen.value = f.id
  formversion.value = f.versionsmarkor
  if (krock.value === `f${f.id}`) krock.value = null
  const u = f.uppgifter
  form.value = {
    titel: f.titel,
    partier: f.partier.join(', '),
    antagen: f.antagen,
    anmarkning: f.anmarkning,
    skatt: { ore: s(u.skattesats.ore), sida: s(u.skattesats.sida) },
    resultat: { procent: s(u.resultat?.procent), sida: s(u.resultat?.sida) },
    ramar: u.ramar.map((r) => ({
      organ: r.organ,
      mnkr: s(r.mnkr),
      forandring: '',
      sida: s(r.sida),
      avlast: r.atgarder !== undefined,
      atgarder: (r.atgarder ?? []).map((a) => ({ text: a.text, mnkr: s(a.mnkr), sida: s(a.sida) })),
    })),
    behandling: { organ: u.behandling?.organ ?? 'KF', datum: u.behandling?.datum ?? '', paragraf: s(u.behandling?.paragraf) },
    investeringar: {
      avlast: u.investeringar !== undefined,
      totalt: { mnkr: s(u.investeringar?.totalt?.mnkr), sida: s(u.investeringar?.totalt?.sida) },
      namnder: (u.investeringar?.namnder ?? []).map((n) => ({
        organ: n.organ,
        mnkr: s(n.mnkr),
        forandring: '',
        sida: s(n.sida),
        projekt: (n.projekt ?? []).map((x) => ({ text: x.text, mnkr: s(x.mnkr), sida: s(x.sida) })),
      })),
    },
    summering: Object.fromEntries(
      f.mall.map((q) => {
        const v = u.summering?.[q.id]
        return [q.id, v && 'anges_inte' in v
          ? { text: '', sidor: '', anges_inte: true }
          : { text: v?.text ?? '', sidor: (v?.sidor ?? []).join(', '), anges_inte: false }]
      }),
    ),
  }
}

// Tal skrivs med komma eller punkt. Tomma fält skickas inte.
const tal = (v: string) => (v.trim() === '' ? undefined : Number(v.replace(/\s/g, '').replace(',', '.').replace('−', '-')))
function uppgifter(f: Formular, u: Budgetutkast['uppgifter']): Budgetuppgifterin {
  // Ett år utan planförutsättningar har skattesatsen i procent; den ändras inte här.
  const skatt = u.skattesats.procent !== undefined && !f.skatt.ore.trim()
    ? { procent: u.skattesats.procent, sida: tal(f.skatt.sida) }
    : { ore: tal(f.skatt.ore) ?? 0, sida: tal(f.skatt.sida) }
  return {
    skattesats: skatt,
    resultat: f.resultat.procent.trim() ? { procent: tal(f.resultat.procent)!, sida: tal(f.resultat.sida) } : null,
    ramar: f.ramar.map((r) => {
      const atgarder = r.atgarder.map((a) => ({ text: a.text, mnkr: tal(a.mnkr), sida: tal(a.sida) }))
      const ram = r.mnkr.trim()
        ? { organ: r.organ, mnkr: tal(r.mnkr), sida: tal(r.sida) }
        : { organ: r.organ, forandring: tal(r.forandring), sida: tal(r.sida) }
      return atgarder.length || r.avlast ? { ...ram, atgarder } : ram
    }),
    // Investeringarna skickas när de är avlästa eller har en nämnd. Projektlistan skickas när den har något.
    ...(f.investeringar.avlast || f.investeringar.namnder.length
      ? {
          investeringar: {
            namnder: f.investeringar.namnder.map((n) => ({
              organ: n.organ,
              ...(n.mnkr.trim() ? { mnkr: tal(n.mnkr) } : { forandring: tal(n.forandring) }),
              sida: tal(n.sida),
              ...(n.projekt.length ? { projekt: n.projekt.map((x) => ({ text: x.text, mnkr: tal(x.mnkr), sida: tal(x.sida) })) } : {}),
            })),
            ...(f.investeringar.totalt.mnkr.trim()
              ? { totalt: { mnkr: tal(f.investeringar.totalt.mnkr), sida: tal(f.investeringar.totalt.sida) } }
              : {}),
          },
        }
      : {}),
    // Behandlingen skickas när datum eller paragraf är ifyllt, summeringen när något svar är ifyllt.
    ...(f.behandling.datum.trim() || f.behandling.paragraf.trim()
      ? { behandling: { organ: f.behandling.organ.trim() || 'KF', datum: f.behandling.datum.trim(), paragraf: tal(f.behandling.paragraf) } }
      : {}),
    ...(Object.values(f.summering).some((v) => v.anges_inte || v.text.trim())
      ? { summering: Object.fromEntries(Object.entries(f.summering).map(([id, v]): [string, Summeringssvar] => [id, v.anges_inte
          ? { anges_inte: true }
          : { text: v.text, sidor: v.sidor.split(/[,\s]+/).filter(Boolean).map(Number) }])) }
      : {}),
  }
}

async function steg<T extends { id: number; status: string }>(
  nyckel: string,
  lst: Ref<T[]>,
  id: number,
  gor: () => Promise<T>,
  klart: string,
  arbetar: string,
  vidAndrad?: () => void,
) {
  if (pagar[nyckel]) return false
  pagar[nyckel] = true
  meddelande[nyckel] = arbetar
  try {
    const ny = await gor()
    if (ny.status === 'publicerad') lst.value = lst.value.filter((x) => x.id !== id)
    else lst.value = lst.value.map((x) => (x.id === id ? ny : x))
    meddelande[nyckel] = klart
    if (krock.value === nyckel) krock.value = null
    if (ny.status !== 'utkast') oppen.value = null
    return true
  } catch (e) {
    if (e instanceof EjInloggad) {
      utloggad()
      return false
    }
    if (e instanceof Andrad) {
      meddelande[nyckel] = await visaNy(e)
      vidAndrad?.()
      return false
    }
    meddelande[nyckel] = e instanceof Error ? e.message : String(e)
    return false
  } finally {
    delete pagar[nyckel]
  }
}
// Någon annan har sparat medan formuläret var öppet. Den sparade versionen visas ovanför formuläret, och ett nytt Spara
// gäller den. Kunde den inte hämtas bygger formuläret fortfarande på den gamla, och nästa Spara nekas igen.
function visaKrock(nyckel: string, version: Ref<string>, sparad: Versionerad | undefined) {
  if (!sparad || sparad.versionsmarkor === version.value) return
  krock.value = nyckel
  version.value = sparad.versionsmarkor
}
const spara = (f: Budgetutkast) =>
  steg(
    `f${f.id}`,
    lista,
    f.id,
    () =>
      andraBudgetforslag(f.id, formversion.value, {
        titel: form.value!.titel,
        partier: form.value!.partier.split(/[,\s+]+/).filter(Boolean),
        antagen: form.value!.antagen,
        anmarkning: form.value!.anmarkning,
        uppgifter: uppgifter(form.value!, f.uppgifter),
      }).then((ny) => {
        formversion.value = ny.versionsmarkor
        return ny
      }),
    'Sparat som utkast.',
    'Sparar …',
    () => visaKrock(`f${f.id}`, formversion, lista.value.find((x) => x.id === f.id)),
  )
const granska = (f: Budgetutkast) => steg(`f${f.id}`, lista, f.id, () => granskaBudgetforslag(f), 'Granskat.', 'Granskar …')
const PUBLICERAR = 'Publicerar … Det kan ta en stund.'
// Efter en publicering hämtas listorna igen, eftersom den förra publicerade versionen nu är ersatt.
const publicera = async (f: Budgetutkast) => {
  const klar = await steg(`f${f.id}`, lista, f.id, () => publiceraBudgetforslag(f), 'Publicerat.', PUBLICERAR)
  if (klar) await ladda(false)
}
const granskaPlan = (p: Planutkast) => steg(`p${p.id}`, planer, p.id, () => granskaPlanforutsattningar(p), 'Granskat.', 'Granskar …')
const publiceraPlan = async (p: Planutkast) => {
  const klar = await steg(`p${p.id}`, planer, p.id, () => publiceraPlanforutsattningar(p), 'Publicerat.', PUBLICERAR)
  if (klar) await ladda(false)
}
async function aterkalla(slag: 'p' | 'f', u: Versionerad) {
  const id = u.id
  const nyckel = `${slag}${id}`
  meddelande[nyckel] = ''
  try {
    if (slag === 'p') {
      const ny = await aterkallaPlanforutsattningar(u, aterkallelse.value)
      publPlaner.value = publPlaner.value.filter((x) => x.id !== id)
      aterPlaner.value = [ny, ...aterPlaner.value]
    } else {
      const ny = await aterkallaBudgetforslag(u, aterkallelse.value)
      publForslag.value = publForslag.value.filter((x) => x.id !== id)
      aterForslag.value = [ny, ...aterForslag.value]
    }
    aterkallas.value = null
    aterkallelse.value = ''
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    if (e instanceof Andrad) meddelande[nyckel] = await visaNy(e)
    else meddelande[nyckel] = e instanceof Error ? e.message : String(e)
  }
}
async function nyVersion(slag: 'p' | 'f', id: number) {
  const nyckel = `${slag}${id}`
  meddelande[nyckel] = ''
  try {
    const ny = slag === 'p'
      ? await nyVersionAvPlanforutsattningar(id, versionsmotivering.value)
      : await nyVersionAvBudgetforslag(id, versionsmotivering.value)
    versioneras.value = null
    versionsmotivering.value = ''
    await ladda()
    // Utkastet öppnas för rättning.
    if (arRedaktor.value) {
      if (slag === 'p') oppnaPlan(planer.value.find((x) => x.id === ny.id)!)
      else oppna(lista.value.find((x) => x.id === ny.id)!)
    }
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    meddelande[nyckel] = e instanceof Error ? e.message : String(e)
  }
}
async function kassera(slag: 'p' | 'f', u: Versionerad, motivering: string) {
  const id = u.id
  const nyckel = `${slag}${id}`
  meddelande[nyckel] = ''
  try {
    if (slag === 'p') await kasseraPlanforutsattningar(u, motivering)
    else await kasseraBudgetforslag(u, motivering)
    kasseras.value = null
    if (slag === 'p' && oppenPlan.value === id) oppenPlan.value = null
    if (slag === 'f' && oppen.value === id) oppen.value = null
    await ladda(false)
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    if (e instanceof Andrad) meddelande[nyckel] = await visaNy(e)
    else meddelande[nyckel] = e instanceof Error ? e.message : String(e)
  }
}
function borjaVersion(nyckel: string) {
  versioneras.value = nyckel
  versionsmotivering.value = ''
}
function oppnaPlan(p: Planutkast) {
  oppenPlan.value = p.id
  planversion.value = p.versionsmarkor
  if (krock.value === `p${p.id}`) krock.value = null
  planform.value = {
    procent: s(p.skattesats.procent),
    kalla: p.skattesats.kalla,
    tabeller: Object.fromEntries(
      TABELLER.map((t) => [t.nyckel, (p.tabeller[t.nyckel] ?? []).map((x) => ({ post: x.post, mnkr: s(x.mnkr), kalla: x.kalla }))]),
    ) as Record<Plantabell, Planfalt[]>,
  }
}
function planuppgifter(): Planuppgifterin {
  const f = planform.value!
  return {
    skattesats: { procent: tal(f.procent) as number, kalla: f.kalla },
    tabeller: Object.fromEntries(
      TABELLER.map((t) => [t.nyckel, f.tabeller[t.nyckel].map((x) => ({ post: x.post, mnkr: tal(x.mnkr) as number, kalla: x.kalla }))]),
    ) as Planuppgifterin['tabeller'],
  }
}
async function sparaPlan(p: Planutkast) {
  const klar = await steg(
    `p${p.id}`,
    planer,
    p.id,
    () => andraPlanforutsattningar(p.id, planversion.value, planuppgifter()),
    'Sparat som utkast.',
    'Sparar …',
    () => visaKrock(`p${p.id}`, planversion, planer.value.find((x) => x.id === p.id)),
  )
  if (klar) oppenPlan.value = null
}
function borjaAterkalla(nyckel: string) {
  aterkallas.value = nyckel
  aterkallelse.value = ''
}
const forslagsnamn = (f: Budgetutkast) => `${f.titel} (${f.partier.join(', ')})`
// Planförutsättningarna och förslagen i en lista. `data` är förslagets nyckel, tom för planförutsättningarna.
const rad = (slag: 'p' | 'f', x: Planutkast | Budgetutkast) => ({
  nyckel: `${slag}${x.id}`,
  slag,
  id: x.id,
  namn: slag === 'p' ? `Planförutsättningar ${x.budgetar}` : `${x.budgetar} ${forslagsnamn(x as Budgetutkast)}`,
  budgetar: x.budgetar,
  data: slag === 'f' ? (x as Budgetutkast).nyckel : '',
  a: x,
})
const publicerade = computed(() => [...publPlaner.value.map((p) => rad('p', p)), ...publForslag.value.map((f) => rad('f', f))])
const aterkallade = computed(() => [...aterPlaner.value.map((p) => rad('p', p)), ...aterForslag.value.map((f) => rad('f', f))])

const andrat = (f: Budgetutkast) => JSON.stringify(f.uppgifter) !== JSON.stringify(f.inlast)
const egen = (f: { redaktorer: string[] }) => !!jag.value && f.redaktorer.includes(jag.value.epost)

// Granskningsvyn: siffrorna som de står i uppgifterna, utan avrundning, med sidan i originalet.
const exakt = new Intl.NumberFormat('sv-SE', { maximumFractionDigits: 3 })
const med = new Intl.NumberFormat('sv-SE', { maximumFractionDigits: 3, signDisplay: 'exceptZero' })
const nr = (v: number) => exakt.format(v)
const fr = (v: number) => (v === 0 ? '±0' : med.format(v))
const sidlank = (f: Budgetutkast, sida?: number) => (sida ? `${f.original}#page=${sida}` : null)
const forandring = (f: Budgetutkast, organ: string) => f.berakning?.ramar.find((r) => r.organ === organ)?.forandring ?? null
const tackning = (f: Budgetutkast, organ: string) => f.berakning?.ramar.find((r) => r.organ === organ)?.atgarder ?? null
const investering = (f: Budgetutkast, organ: string) => f.berakning?.investeringar.namnder.find((n) => n.organ === organ) ?? null
const kallank = (k: Kalla) => `/api/budgetforslag/${k.forslag}/original#page=${k.sida}`

const TABELLER: { nyckel: Plantabell; rubrik: string }[] = [
  { nyckel: 'resultatbudget', rubrik: 'Resultatbudget' },
  { nyckel: 'namnder', rubrik: 'Nämnder' },
  { nyckel: 'investeringar', rubrik: 'Investeringar' },
  { nyckel: 'balansbudget', rubrik: 'Balansbudget' },
  { nyckel: 'kassaflode', rubrik: 'Kassaflöde' },
]
const kontroller = (p: Planutkast, t: Plantabell) => p.kontroller.filter((k) => k.tabell === t)
</script>

<template>
  <header class="vyhuvud">
    <h1>Budgetutkast</h1>
    <p class="ingress">
      Planförutsättningar och budgetförslag som lästs in och väntar på publicering. Kontrollera varje siffra mot sidan i
      originalet. En utgivare som inte läst in eller ändrat uppgifterna granskar och publicerar dem. En utgivare kan
      återkalla det som är publicerat när det innehåller fel.
    </p>
  </header>

  <p v-if="fel" class="fel" role="alert">{{ fel }}</p>
  <p v-else-if="laddar">Hämtar utkast…</p>
  <template v-else>
    <p v-if="!lista.length && !planer.length" class="saknas" data-testid="inga-utkast">Inga budgetförslag väntar på publicering.</p>
    <section v-if="planer.length" aria-labelledby="planer-rubrik">
      <h2 id="planer-rubrik" class="sektion">Planförutsättningar</h2>
      <ul class="lista">
        <li v-for="p in planer" :key="p.id" class="kort" data-testid="planutkast" :data-budgetar="p.budgetar">
          <div class="huvud">
            <strong>Planförutsättningar {{ p.budgetar }}<template v-if="p.budgetbehandling">, budgetbehandling {{ p.budgetbehandling }}</template></strong>
            <span class="etikett" :data-status="p.status">{{ p.status === 'utkast' ? 'Utkast' : 'Granskad' }}</span>
            <span class="meta-inline"><template v-if="p.budgetbehandling">{{ p.budgetar }}/{{ p.budgetbehandling }}/</template>{{ p.filnamn }}, flik {{ p.budgetar }}</span>
          </div>
          <p class="meta">
            Läst in eller ändrat av {{ p.redaktorer.join(', ') }}, senast {{ datumTid(p.andrad) }}.
            <template v-if="p.granskad_av">Granskat av {{ p.granskad_av }}.</template>
            Rätta här, eller i Excelfilen och läs in den igen.
          </p>
          <p v-if="p.andring" class="meta" data-testid="utkast-andring">Ny version av den publicerade: {{ p.andring.motivering }}</p>
          <p class="meta">
            <strong>Skattesats:</strong> {{ nr(p.skattesats.procent) }} % ({{ p.skattesats.kalla }})
          </p>
          <div v-if="oppenPlan !== p.id || krock === `p${p.id}`" class="plantabeller">
            <table v-for="t in TABELLER" :key="t.nyckel" class="ramtabell" :data-tabell="t.nyckel">
              <caption>{{ t.rubrik }}, mnkr</caption>
              <tbody>
                <tr v-for="x in p.tabeller[t.nyckel]" :key="x.post">
                  <th scope="row">{{ x.post }}</th>
                  <td class="num">{{ nr(x.mnkr) }}</td>
                  <td class="kalla">
                    <template v-for="(k, i) in x.kallor" :key="i"><template v-if="i">, </template><a v-if="k.forslag" :href="kallank(k)" target="_blank" rel="noopener">{{ k.text }}</a><template v-else>{{ k.text }}</template></template>
                  </td>
                </tr>
                <tr v-for="k in kontroller(p, t.nyckel)" :key="`k-${k.post}`" class="kontroll" data-testid="kontroll">
                  <th scope="row">Kontroll: {{ k.post }}</th>
                  <td class="num" :data-avviker="k.differens ? 'ja' : undefined">
                    <template v-if="k.procent !== undefined">{{ nr(k.procent) }} %</template>
                    <template v-else>{{ fr(k.differens!) }}</template>
                  </td>
                  <td class="kalla">
                    <template v-if="k.procent === undefined">summa {{ nr(k.summa!) }}, angivet {{ nr(k.angivet!) }}</template>
                    <template v-else>uträknat</template>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="meta">Kontroll är det angivna beloppet minus summan av posterna. ±0 betyder att tabellen går ihop.</p>
          <form v-if="oppenPlan === p.id && planform" class="formular" data-testid="planformular" @submit.prevent="sparaPlan(p)">
            <div v-if="krock === `p${p.id}`" class="krock" data-testid="krock">
              <p>
                Dina ändringar finns kvar i formuläret. Den sparade versionen visas ovanför. Sparar du nu ersätter dina
                uppgifter den.
              </p>
              <button type="button" :disabled="pagar[`p${p.id}`]" data-testid="borja-om" @click="oppnaPlan(p)">Släng mina ändringar och utgå från den sparade</button>
            </div>
            <div class="falt">
              <label>Skattesats, % <input v-model="planform.procent" inputmode="decimal" class="kort-falt" /></label>
              <label>Källa <input v-model="planform.kalla" /></label>
            </div>
            <table v-for="t in TABELLER" :key="t.nyckel" class="redigera" :data-tabell="t.nyckel">
              <caption>{{ t.rubrik }}, mnkr</caption>
              <thead><tr><th>Post</th><th>Mnkr</th><th>Källa</th><th /></tr></thead>
              <tbody>
                <tr v-for="(x, i) in planform.tabeller[t.nyckel]" :key="i" :data-post="x.post">
                  <td><input v-model="x.post" aria-label="Post" /></td>
                  <td><input v-model="x.mnkr" inputmode="decimal" class="kort-falt" aria-label="Mnkr" /></td>
                  <td><input v-model="x.kalla" aria-label="Källa" placeholder="L s. 8" /></td>
                  <td><button type="button" @click="planform.tabeller[t.nyckel].splice(i, 1)">Ta bort</button></td>
                </tr>
              </tbody>
              <tfoot>
                <tr><td colspan="4"><button type="button" @click="planform.tabeller[t.nyckel].push({ post: '', mnkr: '', kalla: '' })">Lägg till post</button></td></tr>
              </tfoot>
            </table>
            <div class="knappar">
              <button type="submit" class="primar" :disabled="pagar[`p${p.id}`]" data-testid="spara-plan">Spara</button>
              <button type="button" @click="oppenPlan = null">Avbryt</button>
            </div>
          </form>
          <div class="knappar">
            <button v-if="arRedaktor && oppenPlan !== p.id" type="button" :disabled="pagar[`p${p.id}`]" data-testid="ratta-plan" @click="oppnaPlan(p)">Rätta</button>
            <button v-if="arUtgivare && p.status === 'utkast'" type="button" :disabled="egen(p) || pagar[`p${p.id}`]" :title="egen(p) ? 'Du har läst in planförutsättningarna' : ''" data-testid="granska" @click="granskaPlan(p)">Granska</button>
            <button v-if="arUtgivare && p.status === 'granskad'" type="button" :disabled="egen(p) || pagar[`p${p.id}`]" data-testid="publicera" @click="publiceraPlan(p)">Publicera</button>
            <button v-if="arUtgivare && kasseras !== `p${p.id}`" type="button" :disabled="pagar[`p${p.id}`]" data-testid="kassera" @click="kasseras = `p${p.id}`">Kassera</button>
            <span v-if="meddelande[`p${p.id}`]" class="meddelande" role="status" :aria-busy="pagar[`p${p.id}`] ? 'true' : undefined" :data-arbetar="pagar[`p${p.id}`] ? '' : undefined">{{ meddelande[`p${p.id}`] }}</span>
          </div>
          <Kasseringsformular
            v-if="kasseras === `p${p.id}`"
            uppgiften="planförutsättningarna"
            @kassera="(m) => kassera('p', p, m)"
            @avbryt="kasseras = null"
          />
        </li>
      </ul>
    </section>

    <Uppfoljningsutkast />

    <section v-if="lista.length" aria-labelledby="forslag-rubrik">
      <h2 id="forslag-rubrik" class="sektion">Budgetförslag</h2>
      <ul class="lista">
        <li v-for="f in lista" :key="f.id" class="kort" data-testid="budgetutkast" :data-nyckel="f.nyckel">
          <div class="huvud">
            <strong>{{ f.budgetar }}</strong>
            <span v-if="f.budgetbehandling" class="etikett" data-testid="budgetbehandling">Budgetbehandling {{ f.budgetbehandling }}</span>
            <span class="partier"><Partimarkering v-for="p in f.partier" :key="p" :parti="p" /></span>
            <span>{{ f.titel }}</span>
            <span v-if="f.antagen" class="etikett">Antagen budget</span>
            <span class="etikett" :data-status="f.status">{{ f.status === 'utkast' ? 'Utkast' : 'Granskad' }}</span>
            <a :href="f.original" target="_blank" rel="noopener">{{ f.filnamn }}</a>
          </div>
          <p class="meta">
            Läst in eller ändrat av {{ f.redaktorer.join(', ') }}, senast {{ datumTid(f.andrad) }}.
            <template v-if="f.granskad_av">Granskat av {{ f.granskad_av }}.</template>
            <template v-if="andrat(f)"> Ändrat sedan inläsningen.</template>
          </p>
          <p v-if="f.anmarkning" class="meta">{{ f.anmarkning }}</p>
          <p v-if="f.andring" class="meta" data-testid="utkast-andring">Ny version av den publicerade: {{ f.andring.motivering }}</p>

          <div v-if="oppen !== f.id || krock === `f${f.id}`" class="uppgifter" data-testid="uppgifter">
            <p>
              <strong>Skattesats:</strong>
              <template v-if="f.uppgifter.skattesats.procent !== undefined"> {{ nr(f.uppgifter.skattesats.procent) }} %</template>
              <template v-else-if="f.uppgifter.skattesats.ore"> {{ fr(f.uppgifter.skattesats.ore) }} öre</template>
              <template v-else> oförändrad</template>
              <a v-if="sidlank(f, f.uppgifter.skattesats.sida)" :href="sidlank(f, f.uppgifter.skattesats.sida)!" target="_blank" rel="noopener" class="sida">s. {{ f.uppgifter.skattesats.sida }}</a>
            </p>
            <p>
              <strong>Budgeterat resultat:</strong>
              <template v-if="f.uppgifter.resultat">
                {{ nr(f.uppgifter.resultat.procent) }} %
                <template v-if="f.berakning?.resultat?.mnkr != null">({{ nr(f.berakning.resultat.mnkr) }} mnkr)</template>
                <a v-if="sidlank(f, f.uppgifter.resultat.sida)" :href="sidlank(f, f.uppgifter.resultat.sida)!" target="_blank" rel="noopener" class="sida">s. {{ f.uppgifter.resultat.sida }}</a>
              </template>
              <span v-else class="saknas"> anges inte</span>
            </p>
            <p v-if="f.berakning?.planforutsattningar" data-testid="beraknat">
              <strong>Beräknat resultat:</strong> {{ nr(f.berakning.beraknat!) }} mnkr
              <template v-if="f.berakning.differens !== null">· differens {{ fr(f.berakning.differens) }} mnkr</template>
            </p>
            <p v-else class="saknas">Planförutsättningar för {{ f.budgetar }} saknas, så ingen förändring räknas.</p>
            <table v-if="f.uppgifter.ramar.length" class="ramtabell">
              <caption>Ramar per nämnd {{ f.budgetar }}, mnkr (förändring mot planförutsättningarna inom parentes), med åtgärder</caption>
              <tbody>
                <template v-for="r in f.uppgifter.ramar" :key="r.organ">
                  <tr>
                    <th scope="row">{{ r.organ }}</th>
                    <td class="num">
                      {{ nr(r.mnkr) }}<template v-if="forandring(f, r.organ) !== null"> ({{ fr(forandring(f, r.organ)!) }})</template>
                      <a v-if="sidlank(f, r.sida)" :href="sidlank(f, r.sida)!" target="_blank" rel="noopener" class="sida">s. {{ r.sida }}</a>
                    </td>
                    <td class="kalla" data-testid="tackning">
                      <template v-if="tackning(f, r.organ)?.saknas">Inga åtgärder anges</template>
                      <template v-else-if="tackning(f, r.organ)?.mnkr != null">åtgärder för {{ fr(tackning(f, r.organ)!.mnkr!) }} mnkr</template>
                      <template v-else-if="r.atgarder === undefined">Åtgärderna är inte avlästa</template>
                      <template v-else-if="!r.atgarder.length">Inga besparingar eller satsningar anges</template>
                    </td>
                  </tr>
                  <tr v-for="(a, i) in r.atgarder ?? []" :key="`${r.organ}-${i}`" class="atgard" data-testid="atgard">
                    <td colspan="2">{{ a.text }}</td>
                    <td class="num">
                      <template v-if="a.mnkr !== undefined">{{ fr(a.mnkr) }}</template>
                      <a v-if="sidlank(f, a.sida)" :href="sidlank(f, a.sida)!" target="_blank" rel="noopener" class="sida">s. {{ a.sida }}</a>
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
            <p v-else><strong>Ramar:</strong> <span class="saknas">anges inte</span></p>
            <table v-if="f.uppgifter.investeringar" class="ramtabell" data-testid="investeringar">
              <caption>Investeringar per nämnd {{ f.budgetar }}, mnkr (förändring mot planförutsättningarna inom parentes), med projekt</caption>
              <tbody>
                <template v-for="n in f.uppgifter.investeringar.namnder" :key="n.organ">
                  <tr>
                    <th scope="row">{{ n.organ }}</th>
                    <td class="num">
                      {{ nr(n.mnkr) }}<template v-if="investering(f, n.organ)?.forandring != null"> ({{ fr(investering(f, n.organ)!.forandring!) }})</template>
                      <a v-if="sidlank(f, n.sida)" :href="sidlank(f, n.sida)!" target="_blank" rel="noopener" class="sida">s. {{ n.sida }}</a>
                    </td>
                    <td class="kalla" data-testid="projekttackning">
                      <template v-if="investering(f, n.organ)?.projekt.mnkr != null">projekt för {{ fr(investering(f, n.organ)!.projekt.mnkr!) }} mnkr</template>
                      <template v-else-if="investering(f, n.organ)?.projekt.antal">projekt utan belopp</template>
                      <template v-else>inga projekt anges</template>
                    </td>
                  </tr>
                  <tr v-for="(x, i) in n.projekt ?? []" :key="`${n.organ}-${i}`" class="atgard" data-testid="investeringsprojekt">
                    <td colspan="2">{{ x.text }}</td>
                    <td class="num">
                      <template v-if="x.mnkr !== undefined">{{ fr(x.mnkr) }}</template>
                      <a v-if="sidlank(f, x.sida)" :href="sidlank(f, x.sida)!" target="_blank" rel="noopener" class="sida">s. {{ x.sida }}</a>
                    </td>
                  </tr>
                </template>
                <tr v-if="!f.uppgifter.investeringar.namnder.length">
                  <td colspan="3" class="saknas">Förslaget ändrar inte planförutsättningarnas investeringar</td>
                </tr>
                <tr data-testid="investeringar-totalt">
                  <th scope="row">Totalt</th>
                  <td class="num">
                    {{ f.berakning?.investeringar.mnkr != null ? nr(f.berakning.investeringar.mnkr) : '–' }}<template v-if="f.berakning?.investeringar.forandring != null"> ({{ fr(f.berakning.investeringar.forandring) }})</template>
                  </td>
                  <td class="kalla">
                    <template v-if="f.uppgifter.investeringar.totalt">
                      förslaget anger {{ nr(f.uppgifter.investeringar.totalt.mnkr) }}
                      <a v-if="sidlank(f, f.uppgifter.investeringar.totalt.sida)" :href="sidlank(f, f.uppgifter.investeringar.totalt.sida)!" target="_blank" rel="noopener" class="sida">s. {{ f.uppgifter.investeringar.totalt.sida }}</a>
                      <span v-if="f.berakning?.investeringar.avvikelse" :data-avviker="'ja'"> · avviker {{ fr(f.berakning.investeringar.avvikelse) }}</span>
                    </template>
                  </td>
                </tr>
              </tbody>
            </table>
            <p v-else data-testid="investeringar"><strong>Investeringar:</strong> <span class="saknas">Investeringarna är inte avlästa</span></p>
            <p data-testid="behandling">
              <strong>Behandling:</strong>
              <template v-if="f.behandling">
                <RouterLink v-if="f.behandling.sammantrade_id" :to="`/politik/sammantraden/${f.behandling.sammantrade_id}/paragraf/${f.behandling.paragraf}`">
                  {{ f.behandling.organ }} {{ f.behandling.datum }} § {{ f.behandling.paragraf }}<template v-if="f.behandling.rubrik">, {{ f.behandling.rubrik }}</template>
                </RouterLink>
                <template v-else>{{ f.behandling.organ }} {{ f.behandling.datum }} § {{ f.behandling.paragraf }} <span class="saknas">(finns inte i plattformen)</span></template>
                <template v-if="f.behandling.yrkanden.length"> · yrkande: {{ f.behandling.yrkanden[0].text }}</template>
              </template>
              <span v-else class="saknas"> anges inte</span>
            </p>
            <div v-if="f.summering" class="summering" data-testid="summering">
              <p><strong>Summering</strong> <span class="analysetikett">Analys</span></p>
              <dl>
                <template v-for="q in f.summering" :key="q.id">
                  <dt>{{ q.fraga }}</dt>
                  <dd>
                    <span v-if="q.anges_inte" class="saknas">Förslaget tar inte upp frågan</span>
                    <template v-else>
                      {{ q.text }}
                      <template v-for="sd in q.sidor ?? []" :key="sd"><a :href="sidlank(f, sd)!" target="_blank" rel="noopener" class="sida">s. {{ sd }}</a></template>
                    </template>
                  </dd>
                </template>
              </dl>
            </div>
            <p v-else><strong>Summering:</strong> <span class="saknas">saknas</span></p>
          </div>

          <div class="knappar">
            <button v-if="arRedaktor && oppen !== f.id" type="button" :disabled="pagar[`f${f.id}`]" @click="oppna(f)">Rätta</button>
            <button v-if="arUtgivare && f.status === 'utkast'" type="button" :disabled="egen(f) || pagar[`f${f.id}`]" :title="egen(f) ? 'Du har läst in eller ändrat förslaget' : ''" data-testid="granska" @click="granska(f)">Granska</button>
            <button v-if="arUtgivare && f.status === 'granskad'" type="button" :disabled="egen(f) || pagar[`f${f.id}`]" data-testid="publicera" @click="publicera(f)">Publicera</button>
            <button v-if="arUtgivare && kasseras !== `f${f.id}`" type="button" :disabled="pagar[`f${f.id}`]" data-testid="kassera" @click="kasseras = `f${f.id}`">Kassera</button>
            <span v-if="meddelande[`f${f.id}`]" class="meddelande" role="status" :aria-busy="pagar[`f${f.id}`] ? 'true' : undefined" :data-arbetar="pagar[`f${f.id}`] ? '' : undefined">{{ meddelande[`f${f.id}`] }}</span>
          </div>
          <Kasseringsformular
            v-if="kasseras === `f${f.id}`"
            uppgiften="förslaget"
            @kassera="(m) => kassera('f', f, m)"
            @avbryt="kasseras = null"
          />

          <form v-if="oppen === f.id && form" class="formular" @submit.prevent="spara(f)">
            <div v-if="krock === `f${f.id}`" class="krock" data-testid="krock">
              <p>
                Dina ändringar finns kvar i formuläret. Den sparade versionen visas ovanför. Sparar du nu ersätter dina
                uppgifter den.
              </p>
              <button type="button" :disabled="pagar[`f${f.id}`]" data-testid="borja-om" @click="oppna(f)">Släng mina ändringar och utgå från den sparade</button>
            </div>
            <div class="falt">
              <label>Titel <input v-model="form.titel" /></label>
              <label>Partier <input v-model="form.partier" placeholder="S, MP, KD" /></label>
              <label class="kryss"><input v-model="form.antagen" type="checkbox" /> Antagen budget</label>
            </div>
            <div class="falt">
              <label>Skattesatsens förändring, öre <input v-model="form.skatt.ore" inputmode="numeric" placeholder="0" /></label>
              <label>Sida <input v-model="form.skatt.sida" inputmode="numeric" class="kort-falt" /></label>
              <label>Budgeterat resultat, % av skatter och bidrag <input v-model="form.resultat.procent" inputmode="decimal" /></label>
              <label>Sida <input v-model="form.resultat.sida" inputmode="numeric" class="kort-falt" /></label>
            </div>

            <table class="redigera">
              <caption>
                Ramar per nämnd {{ f.budgetar }}. Ange mnkr, eller lämna tomt och ange förändringen mot planförutsättningarna.
                Åtgärderna skrivs nära originalets text, med beloppet om förslaget anger det. Kryssa i Avläst när
                förslaget inte anger några åtgärder för nämnden.
              </caption>
              <thead><tr><th>Nämnd</th><th>Mnkr</th><th>Förändring, mnkr</th><th>Sida</th><th /></tr></thead>
              <tbody>
                <template v-for="(r, i) in form.ramar" :key="i">
                  <tr :data-ram="r.organ">
                    <td><input v-model="r.organ" aria-label="Nämnd" /></td>
                    <td><input v-model="r.mnkr" inputmode="decimal" aria-label="Ram, mnkr" /></td>
                    <td><input v-model="r.forandring" inputmode="decimal" :disabled="!!r.mnkr.trim()" aria-label="Ramens förändring, mnkr" /></td>
                    <td><input v-model="r.sida" class="kort-falt" aria-label="Sida" /></td>
                    <td>
                      <label class="kryss"><input v-model="r.avlast" type="checkbox" :disabled="r.atgarder.length > 0" data-testid="avlast" /> Avläst</label>
                      <button type="button" @click="form.ramar.splice(i, 1)">Ta bort</button>
                      <button type="button" data-testid="lagg-till-atgard" @click="r.atgarder.push({ text: '', mnkr: '', sida: '' })">Lägg till åtgärd</button>
                    </td>
                  </tr>
                  <tr v-for="(a, k) in r.atgarder" :key="`${i}-${k}`" class="atgard" data-testid="atgardsfalt" :data-ram-atgard="r.organ">
                    <td><textarea v-model="a.text" rows="2" aria-label="Åtgärd" placeholder="Åtgärd, nära originalets text" /></td>
                    <td><input v-model="a.mnkr" inputmode="decimal" aria-label="Åtgärdens belopp, mnkr" placeholder="mnkr" /></td>
                    <td />
                    <td><input v-model="a.sida" class="kort-falt" aria-label="Åtgärdens sida" /></td>
                    <td><button type="button" @click="r.atgarder.splice(k, 1)">Ta bort åtgärd</button></td>
                  </tr>
                </template>
              </tbody>
            </table>
            <button type="button" @click="form.ramar.push({ organ: '', mnkr: '', forandring: '', sida: '', avlast: false, atgarder: [] })">Lägg till ram</button>

            <table class="redigera" data-testid="investeringsformular">
              <caption>
                Investeringar per nämnd {{ f.budgetar }}. Ange mnkr, eller lämna tomt och ange förändringen mot
                planförutsättningarnas investeringsbudget. Nämnderna heter som i planförutsättningarna. Investeringsprojekten
                skrivs nära originalets text, med beloppet (negativt för en minskning). Kryssa i Avläst när förslaget inte
                ändrar investeringarna.
              </caption>
              <thead><tr><th>Nämnd</th><th>Mnkr</th><th>Förändring, mnkr</th><th>Sida</th><th /></tr></thead>
              <tbody>
                <template v-for="(n, i) in form.investeringar.namnder" :key="i">
                  <tr :data-investering="n.organ">
                    <td><input v-model="n.organ" aria-label="Nämnd" /></td>
                    <td><input v-model="n.mnkr" inputmode="decimal" aria-label="Investeringar, mnkr" /></td>
                    <td><input v-model="n.forandring" inputmode="decimal" :disabled="!!n.mnkr.trim()" aria-label="Investeringarnas förändring, mnkr" /></td>
                    <td><input v-model="n.sida" class="kort-falt" aria-label="Sida" /></td>
                    <td>
                      <button type="button" @click="form.investeringar.namnder.splice(i, 1)">Ta bort</button>
                      <button type="button" data-testid="lagg-till-projekt" @click="n.projekt.push({ text: '', mnkr: '', sida: '' })">Lägg till projekt</button>
                    </td>
                  </tr>
                  <tr v-for="(x, k) in n.projekt" :key="`${i}-${k}`" class="atgard" data-testid="projektfalt" :data-investering-projekt="n.organ">
                    <td><textarea v-model="x.text" rows="2" aria-label="Investeringsprojekt" placeholder="Projekt, nära originalets text" /></td>
                    <td><input v-model="x.mnkr" inputmode="decimal" aria-label="Projektets belopp, mnkr" placeholder="mnkr" /></td>
                    <td />
                    <td><input v-model="x.sida" class="kort-falt" aria-label="Projektets sida" /></td>
                    <td><button type="button" @click="n.projekt.splice(k, 1)">Ta bort projekt</button></td>
                  </tr>
                </template>
              </tbody>
            </table>
            <div class="falt">
              <button type="button" data-testid="lagg-till-investering" @click="form.investeringar.namnder.push({ organ: '', mnkr: '', forandring: '', sida: '', projekt: [] })">Lägg till investering</button>
              <label class="kryss"><input v-model="form.investeringar.avlast" type="checkbox" :disabled="form.investeringar.namnder.length > 0" data-testid="investeringar-avlasta" /> Investeringarna är avlästa</label>
              <label>Förslagets totalsumma, mnkr <input v-model="form.investeringar.totalt.mnkr" inputmode="decimal" class="kort-falt" data-testid="investeringar-totalt-falt" /></label>
              <label>Sida <input v-model="form.investeringar.totalt.sida" inputmode="numeric" class="kort-falt" aria-label="Totalsummans sida" /></label>
            </div>

            <fieldset class="grupp">
              <legend>Behandling där förslaget ställdes</legend>
              <div class="falt">
                <label>Organ <input v-model="form.behandling.organ" class="kort-falt" /></label>
                <label>Datum <input v-model="form.behandling.datum" placeholder="ÅÅÅÅ-MM-DD" data-testid="behandling-datum" /></label>
                <label>Paragraf <input v-model="form.behandling.paragraf" inputmode="numeric" class="kort-falt" data-testid="behandling-paragraf" /></label>
              </div>
            </fieldset>

            <fieldset class="grupp analysfalt">
              <legend>Summering <span class="analysetikett">Analys</span></legend>
              <p class="meta">
                Samma frågor för alla förslag. Återge vad förslaget säger, nära texten och utan värdering, med sidorna där
                det står. Fyll i alla frågor, eller ingen.
              </p>
              <div v-for="q in f.mall" :key="q.id" class="svar" :data-fraga="q.id">
                <label class="bred">{{ q.fraga }}
                  <textarea v-model="form.summering[q.id].text" rows="2" :disabled="form.summering[q.id].anges_inte" />
                </label>
                <div class="falt">
                  <label>Sidor <input v-model="form.summering[q.id].sidor" placeholder="1, 2" :disabled="form.summering[q.id].anges_inte" /></label>
                  <label class="kryss"><input v-model="form.summering[q.id].anges_inte" type="checkbox" /> Förslaget tar inte upp frågan</label>
                </div>
              </div>
            </fieldset>

            <label class="bred">Anmärkning <textarea v-model="form.anmarkning" rows="2" /></label>
            <div class="knappar">
              <button type="submit" class="primar" :disabled="pagar[`f${f.id}`]" data-testid="spara">Spara</button>
              <button type="button" @click="oppen = null">Avbryt</button>
            </div>
          </form>
        </li>
      </ul>
    </section>

    <section v-if="publPlaner.length || publForslag.length" aria-labelledby="publicerade-rubrik">
      <h2 id="publicerade-rubrik" class="sektion">Publicerade</h2>
      <p class="meta">
        Det läsaren ser nu. Innehåller en uppgift fel kan en utgivare återkalla den, med en motivering. Läsaren ser då en
        notis om att den är tillbakadragen för rättning, tills en rättad version har publicerats. En ny version visas för
        läsaren märkt Ändrad efter publicering, när den har publicerats.
      </p>
      <ul class="lista">
        <li
          v-for="x in publicerade"
          :key="x.nyckel"
          class="kort"
          data-testid="publicerad"
          :data-slag="x.slag === 'p' ? 'planforutsattningar' : 'forslag'"
          :data-budgetar="x.budgetar"
          :data-nyckel="x.data || undefined"
        >
          <div class="huvud">
            <strong>{{ x.namn }}</strong>
            <span class="etikett" data-status="publicerad">Publicerad</span>
            <span class="meta-inline">{{ datumTid(x.a.publicerad) }}</span>
          </div>
          <div class="knappar">
            <button v-if="aterkallas !== x.nyckel && versioneras !== x.nyckel" type="button" data-testid="ny-version" @click="borjaVersion(x.nyckel)">Ny version</button>
            <button v-if="arUtgivare && aterkallas !== x.nyckel && versioneras !== x.nyckel" type="button" data-testid="aterkalla" @click="borjaAterkalla(x.nyckel)">Återkalla</button>
            <span v-if="meddelande[x.nyckel]" class="meddelande" role="status">{{ meddelande[x.nyckel] }}</span>
          </div>
          <form v-if="versioneras === x.nyckel" class="formular" data-testid="ny-version-formular" @submit.prevent="nyVersion(x.slag, x.id)">
            <label class="bred">
              Varför ändras uppgiften? Läsaren ser motiveringen vid markeringen Ändrad efter publicering.
              <textarea v-model="versionsmotivering" rows="2" required data-testid="ny-version-motivering" />
            </label>
            <div class="knappar">
              <button type="submit" class="primar" :disabled="!versionsmotivering.trim()" data-testid="spara-ny-version">Skapa utkast</button>
              <button type="button" @click="versioneras = null">Avbryt</button>
            </div>
          </form>
          <form v-if="aterkallas === x.nyckel" class="formular" data-testid="aterkalla-formular" @submit.prevent="aterkalla(x.slag, x.a)">
            <label class="bred">
              Varför återkallas uppgiften? Ange gärna vem som påpekade felet och när.
              <textarea v-model="aterkallelse" rows="2" required data-testid="aterkalla-motivering" />
            </label>
            <div class="knappar">
              <button type="submit" class="primar" :disabled="!aterkallelse.trim()" data-testid="spara-aterkallelse">Återkalla</button>
              <button type="button" @click="aterkallas = null">Avbryt</button>
            </div>
          </form>
        </li>
      </ul>
    </section>

    <section v-if="aterPlaner.length || aterForslag.length" aria-labelledby="aterkallade-rubrik">
      <h2 id="aterkallade-rubrik" class="sektion">Återkallade och kasserade</h2>
      <p class="meta">
        Återkallade är tillbakadragna för rättning. De visas igen först när en rättad version har publicerats. Skapa en ny
        version och rätta den, eller läs in en rättad fil. Kasserade publicerades aldrig. Nästa inläsning av filen skapar
        ett nytt utkast.
      </p>
      <ul class="lista">
        <li
          v-for="x in aterkallade"
          :key="x.nyckel"
          class="kort"
          data-testid="aterkallad"
          :data-budgetar="x.budgetar"
          :data-nyckel="x.data || undefined"
          :data-kasserad="x.a.publicerad ? undefined : ''"
        >
          <div class="huvud">
            <strong>{{ x.namn }}</strong>
            <span class="etikett" data-status="aterkallad">{{ x.a.publicerad ? 'Återkallad' : 'Kasserad' }}</span>
            <span class="meta-inline">av {{ x.a.aterkallad_av }}, {{ datumTid(x.a.aterkallad) }}</span>
          </div>
          <p class="meta" data-testid="aterkallelse">{{ x.a.aterkallelse }}</p>
          <div class="knappar">
            <button v-if="x.a.publicerad && versioneras !== x.nyckel" type="button" data-testid="ny-version" @click="borjaVersion(x.nyckel)">Ny version</button>
            <span v-if="meddelande[x.nyckel]" class="meddelande" role="status">{{ meddelande[x.nyckel] }}</span>
          </div>
          <form v-if="versioneras === x.nyckel" class="formular" data-testid="ny-version-formular" @submit.prevent="nyVersion(x.slag, x.id)">
            <label class="bred">
              Vad rättas? Läsaren ser motiveringen vid markeringen Ändrad efter publicering.
              <textarea v-model="versionsmotivering" rows="2" required data-testid="ny-version-motivering" />
            </label>
            <div class="knappar">
              <button type="submit" class="primar" :disabled="!versionsmotivering.trim()" data-testid="spara-ny-version">Skapa utkast</button>
              <button type="button" @click="versioneras = null">Avbryt</button>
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
.lista {
  list-style: none;
  padding: 0;
  margin: 0;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px 24px;
  margin-bottom: 12px;
}
.huvud {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  align-items: baseline;
}
.krock {
  border-left: 2px solid var(--line-strong);
  padding-left: 12px;
  margin-bottom: 12px;
  font-size: 13px;
}
.krock p {
  margin: 0 0 8px;
  max-width: 70ch;
}
.partier {
  display: inline-flex;
  gap: 8px;
}
.etikett {
  font-size: 12px;
  color: var(--ink-secondary);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
}
.meta {
  font-size: 13px;
  color: var(--ink-secondary);
  margin: 6px 0 0;
}
.knappar {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-top: 10px;
  flex-wrap: wrap;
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
button:disabled {
  color: var(--ink-muted);
  cursor: not-allowed;
}
.primar {
  background: var(--accent);
  border-color: var(--accent);
  color: #fff;
}
.meddelande {
  font-size: 13px;
  color: var(--ink-secondary);
}
.formular {
  margin-top: 12px;
  border-top: 1px solid var(--line);
  padding-top: 12px;
  display: grid;
  gap: 10px;
  justify-items: start;
}
.falt {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}
label {
  display: grid;
  gap: 4px;
  font-size: 13px;
  color: var(--ink-secondary);
}
.kryss {
  display: flex;
  align-items: center;
  gap: 6px;
}
/* Målstorlek (#264): kryssrutan står bredvid knappar och är 24 × 24 px. */
.kryss input[type="checkbox"] {
  width: 24px;
  height: 24px;
  margin: 0;
}
.bred,
.bred textarea {
  width: 100%;
}
input,
textarea {
  font: inherit;
  font-size: 13px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 4px 6px;
}
input.kort-falt {
  width: 5em;
}
.redigera {
  border-collapse: collapse;
  font-size: 13px;
}
.redigera caption {
  text-align: left;
  font-weight: 600;
  padding: 4px 0;
}
.redigera th {
  text-align: left;
  font-weight: 600;
  color: var(--ink-secondary);
  padding: 2px 4px;
}
.redigera td {
  padding: 2px 4px;
}
.uppgifter {
  margin-top: 10px;
  font-size: 13px;
  overflow-x: auto;
}
.uppgifter p {
  margin: 4px 0;
}
.sida {
  font-size: 12px;
  margin-left: 4px;
}
.ramtabell {
  border-collapse: collapse;
  margin-top: 6px;
}
.ramtabell caption {
  text-align: left;
  font-weight: 600;
  padding: 4px 0;
}
.ramtabell th,
.ramtabell td {
  padding: 3px 10px 3px 0;
  border-bottom: 1px solid var(--line);
  text-align: left;
  font-weight: normal;
}
.ramtabell thead th {
  font-weight: 600;
  color: var(--ink-secondary);
}
.ramtabell .num {
  text-align: right;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.grupp {
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 8px 12px;
  width: 100%;
  display: grid;
  gap: 8px;
}
.grupp legend {
  font-size: 13px;
  font-weight: 600;
  padding: 0 4px;
}
.analysfalt {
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
}
.svar {
  display: grid;
  gap: 4px;
}
.summering {
  margin-top: 8px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius);
  padding: 4px 12px;
}
.summering dt {
  font-weight: 600;
  margin-top: 6px;
}
.summering dd {
  margin: 0;
}
.atgard td {
  color: var(--ink-secondary);
  padding-left: 16px;
}
.atgard textarea {
  width: 100%;
  min-width: 24em;
}
.sektion {
  font-size: 15px;
  margin: 0 0 8px;
}
.meta-inline {
  font-size: 13px;
  color: var(--ink-secondary);
}
.plantabeller {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 8px 32px;
  margin-top: 8px;
  font-size: 13px;
}
.kalla {
  font-size: 12px;
  color: var(--ink-muted);
}
.kontroll th,
.kontroll td {
  color: var(--ink-secondary);
}
[data-avviker] {
  color: var(--status-critical);
}
.saknas {
  color: var(--ink-muted);
  font-style: italic;
}
.fel {
  color: var(--status-critical);
}
a {
  color: var(--accent);
}
</style>
