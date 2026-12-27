import { createApp } from 'vue'
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import '@fontsource/inter/400.css'
import '@fontsource/inter/600.css'
import './styles/tokens.css'
import App from './App.vue'
import { dokumenttitel, FLYTTADE } from './navigering'
import { laddaOmVidRedaktionsgrans } from './webbanalys'
import { laddaOmGammalApp, startaApp } from './app-i-mobilen'
import DatakallorView from './views/DatakallorView.vue'
import EkonomiView from './views/EkonomiView.vue'
import SkatteunderlagView from './views/SkatteunderlagView.vue'
import UndersokningarView from './views/UndersokningarView.vue'
import RankningarView from './views/RankningarView.vue'
import RankningView from './views/RankningView.vue'
import BegreppView from './views/BegreppView.vue'
import BudgetOchUtfallView from './views/BudgetOchUtfallView.vue'
import FlodenView from './views/FlodenView.vue'
import KommandeView from './views/KommandeView.vue'
import OmView from './views/OmView.vue'
import OversiktView from './views/OversiktView.vue'
import IntegritetView from './views/IntegritetView.vue'
import TillganglighetView from './views/TillganglighetView.vue'
import SokView from './views/SokView.vue'
import NyttView from './views/NyttView.vue'
import KontoView from './views/KontoView.vue'
import ArendeView from './views/politik/ArendeView.vue'
import AvvikelserView from './views/politik/AvvikelserView.vue'
import BudgetforslagView from './views/politik/BudgetforslagView.vue'
import TidigareBudgetView from './views/politik/TidigareBudgetView.vue'
import BudgetforslagetView from './views/politik/BudgetforslagetView.vue'
import BudgetutkastView from './views/politik/BudgetutkastView.vue'
import TvaBudgetforslagView from './views/politik/TvaBudgetforslagView.vue'
import BehandlingView from './views/politik/BehandlingView.vue'
import KopplingarView from './views/politik/KopplingarView.vue'
import NamnvarianterView from './views/politik/NamnvarianterView.vue'
import SammantradesplanerView from './views/politik/SammantradesplanerView.vue'
import KalenderView from './views/KalenderView.vue'
import LedamotView from './views/politik/LedamotView.vue'
import LedamoterView from './views/politik/LedamoterView.vue'
import StyrandeDokumentView from './views/politik/StyrandeDokumentView.vue'
import StyrdokumentView from './views/politik/StyrdokumentView.vue'
import DetaljplanerView from './views/politik/DetaljplanerView.vue'
import DetaljplanView from './views/politik/DetaljplanView.vue'
import RevisionView from './views/politik/RevisionView.vue'
import RevisionsgranskningView from './views/politik/RevisionsgranskningView.vue'
import NyheterView from './views/politik/NyheterView.vue'
import TidningsartiklarView from './views/politik/TidningsartiklarView.vue'
import MotstridigheterView from './views/politik/MotstridigheterView.vue'
import MotstridighetsforslagView from './views/politik/MotstridighetsforslagView.vue'
import ProcesserView from './views/politik/ProcesserView.vue'
import ProcessView from './views/politik/ProcessView.vue'
import RevisionsanalysView from './views/politik/RevisionsanalysView.vue'
import ProcessforslagView from './views/politik/ProcessforslagView.vue'
import PolitikView from './views/politik/PolitikView.vue'
import ProtokollavvikelserView from './views/politik/ProtokollavvikelserView.vue'
import LagvarningarView from './views/politik/LagvarningarView.vue'
import InloggningarView from './views/politik/InloggningarView.vue'
import RedaktionenView from './views/politik/RedaktionenView.vue'
import HjalpView from './views/politik/HjalpView.vue'
import RattelserView from './views/politik/RattelserView.vue'
import PartitillhorighetView from './views/politik/PartitillhorighetView.vue'
import StatistikView from './views/politik/StatistikView.vue'
import TopplistorView from './views/politik/TopplistorView.vue'
import VoteringarView from './views/politik/VoteringarView.vue'
import SammantradeView from './views/politik/SammantradeView.vue'
import SammansattningView from './views/politik/SammansattningView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: OversiktView, meta: { titel: 'Översikt' } },
    { path: '/ekonomi', component: EkonomiView, meta: { titel: 'Nyckeltal' } },
    { path: '/ekonomi/skatteunderlag', component: SkatteunderlagView, meta: { titel: 'Skatteunderlagsprognos' } },
    { path: '/ekonomi/budget-och-utfall', component: BudgetOchUtfallView, meta: { titel: 'Budget och utfall' } },
    { path: '/ekonomi/floden', component: FlodenView, meta: { titel: 'Ekonomiska flöden' } },
    { path: '/undersokningar', component: UndersokningarView, meta: { titel: 'Undersökningar' } },
    { path: '/rankningar', component: RankningarView, meta: { titel: 'Rankningar' } },
    { path: '/rankningar/:id', component: RankningView, meta: { titel: 'Rankning' } },
    // Gruppen Kommunen i jämförelse har ingen egen sida och leder till första undervyn.
    { path: '/jamforelse', redirect: '/rankningar' },
    { path: '/politik', component: PolitikView, meta: { titel: 'Sammanträden' } },
    { path: '/politik/kommande', component: KommandeView, meta: { titel: 'Kommande ärenden' } },
    { path: '/politik/kalender', component: KalenderView, meta: { titel: 'Kalender' } },
    { path: '/politik/nyheter', component: NyheterView, meta: { titel: 'Nyheter från kommunen' } },
    { path: '/politik/sammantraden/:id', component: SammantradeView, meta: { titel: 'Sammanträde' } },
    {
      path: '/politik/sammantraden/:id/paragraf/:paragraf',
      component: BehandlingView,
      meta: { titel: 'Behandling' },
    },
    { path: '/politik/arenden/:id', component: ArendeView, meta: { titel: 'Ärende' } },
    { path: '/redaktion/kopplingar', component: KopplingarView, meta: { titel: 'Kopplingar' } },
    { path: '/redaktion/namnvarianter', component: NamnvarianterView, meta: { titel: 'Namnvarianter' } },
    { path: '/redaktion/sammantradesplaner', component: SammantradesplanerView, meta: { titel: 'Sammanträdesplaner' } },
    { path: '/redaktion/rattelser', component: RattelserView, meta: { titel: 'Rättelser' } },
    { path: '/redaktion/tidningsartiklar', component: TidningsartiklarView, meta: { titel: 'Tidningsartiklar' } },
    { path: '/redaktion/partitillhorighet', component: PartitillhorighetView, meta: { titel: 'Partitillhörighet' } },
    { path: '/politik/statistik', component: StatistikView, meta: { titel: 'Statistik' } },
    { path: '/politik/topplistor', component: TopplistorView, meta: { titel: 'Topplistor' } },
    { path: '/politik/voteringar', component: VoteringarView, meta: { titel: 'Voteringar' } },
    { path: '/politik/avvikelser', component: AvvikelserView, meta: { titel: 'Avvikelser i protokollen' } },
    { path: '/redaktion/att-anmala', component: ProtokollavvikelserView, meta: { titel: 'Att anmäla' } },
    { path: '/redaktion/lagvarningar', component: LagvarningarView, meta: { titel: 'Lagvarningar' } },
    { path: '/redaktion/redaktionen', component: RedaktionenView, meta: { titel: 'Redaktionen' } },
    { path: '/redaktion/inloggningar', component: InloggningarView, meta: { titel: 'Inloggningar' } },
    { path: '/redaktion/hjalp', component: HjalpView, meta: { titel: 'Användarmanual' } },
    { path: '/politik/budget', component: BudgetforslagView, meta: { titel: 'Budgetförslag' } },
    {
      path: '/politik/budget/tidigare/:slag(forslag|planforutsattningar)/:id(\\d+)',
      component: TidigareBudgetView,
      meta: { titel: 'Förra versionen' },
    },
    // Två förslag för budgetåret med delbar adress, t.ex. ?a=C&b=SD (#266). Före förslagets egen sida, som annars tar
    // `jamfor` som nyckel.
    { path: '/politik/budget/:ar(\\d{4})/jamfor', component: TvaBudgetforslagView, meta: { titel: 'Jämför två budgetförslag' } },
    // Nyckeln har undermappen som prefix för en ytterligare budgetbehandling, t.ex. november/M+S (#247).
    { path: '/politik/budget/:ar(\\d{4})/:nyckel(.*)', component: BudgetforslagetView, meta: { titel: 'Budgetförslag' } },
    { path: '/redaktion/budgetutkast', component: BudgetutkastView, meta: { titel: 'Budgetutkast' } },
    { path: '/politik/ledamoter', component: LedamoterView, meta: { titel: 'Ledamöter' } },
    { path: '/politik/ledamoter/:id', component: LedamotView, meta: { titel: 'Ledamot' } },
    { path: '/politik/sammansattning', component: SammansattningView, meta: { titel: 'Sammansättning' } },
    { path: '/politik/styrande-dokument', component: StyrandeDokumentView, meta: { titel: 'Styrande dokument' } },
    { path: '/politik/detaljplaner', component: DetaljplanerView, meta: { titel: 'Detaljplaner' } },
    { path: '/politik/detaljplaner/:id(\\d+)', component: DetaljplanView, meta: { titel: 'Detaljplan' } },
    { path: '/politik/revision', component: RevisionView, meta: { titel: 'Revision' } },
    { path: '/politik/revision/:id(\\d+)', component: RevisionsgranskningView, meta: { titel: 'Granskning' } },
    { path: '/politik/styrande-dokument/:id(\\d+)', component: StyrdokumentView, meta: { titel: 'Styrande dokument' } },
    {
      path: '/politik/styrande-dokument/motstridigheter',
      component: MotstridigheterView,
      meta: { titel: 'Motstridigheter' },
    },
    { path: '/redaktion/motstridigheter', component: MotstridighetsforslagView, meta: { titel: 'Motstridigheter' } },
    { path: '/politik/styrande-dokument/processer', component: ProcesserView, meta: { titel: 'Processer' } },
    {
      path: '/politik/styrande-dokument/processer/:id(\\d+)',
      component: ProcessView,
      meta: { titel: 'Processer' },
    },
    { path: '/redaktion/revision', component: RevisionsanalysView, meta: { titel: 'Revisionen' } },
    { path: '/redaktion/processer', component: ProcessforslagView, meta: { titel: 'Processer' } },
    { path: '/redaktion', redirect: '/redaktion/rattelser' },
    // Vyer som har bytt adress (#146, #160).
    ...Object.entries(FLYTTADE).map(
      ([fran, till]): RouteRecordRaw => ({ path: fran, redirect: (to) => ({ path: till, query: to.query, hash: to.hash }) }),
    ),
    // Om Kommunkollen (#197), Integritet (#198) och Tillgänglighet (#199). Med `oppen` går sidan att läsa utan
    // inloggning också när läsningen kräver den (#367). Det sidan hämtar ur API:t måste då vara öppet där.
    { path: '/om', component: OmView, meta: { titel: 'Om Kommunkollen', oppen: true } },
    { path: '/datakallor', component: DatakallorView, meta: { titel: 'Datakällor' } },
    { path: '/integritet', component: IntegritetView, meta: { titel: 'Integritet', oppen: true } },
    { path: '/tillganglighet', component: TillganglighetView, meta: { titel: 'Tillgänglighet', oppen: true } },
    { path: '/sok', component: SokView, meta: { titel: 'Sök' } },
    { path: '/nytt', component: NyttView, meta: { titel: 'Nytt sedan senast' } },
    // Mitt konto (#306): det som sparas om kontot, och läsaren tar bort sitt läsarkonto. Länken finns i användarrutan.
    { path: '/konto', component: KontoView, meta: { titel: 'Mitt konto' } },
    // Begreppsförklaringar (#236), med en länk från sidfoten.
    { path: '/begrepp', component: BegreppView, meta: { titel: 'Begrepp' } },
  ],
})

laddaOmVidRedaktionsgrans(router)
// Kommunkollen som app i mobilen (#375).
laddaOmGammalApp(router)
startaApp()

router.afterEach((to) => {
  document.title = dokumenttitel(to.path, to.meta.titel as string | undefined)
})

createApp(App).use(router).mount('#app')
