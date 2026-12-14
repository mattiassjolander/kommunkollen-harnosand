// Begreppsförklaringar (#236): svåra ord i ekonomi, politik och planering, förklarade på klarspråk med källa.
// Förklaringarna granskas i PR:en. Det finns inget redaktionsflöde för dem.
//
// Första förekomsten av ett begrepp i en vy får en prickad understrykning, och förklaringen visas vid hover,
// tangentbordsfokus och tryck (components/Begrepp.vue). Sidan /begrepp listar alla i bokstavsordning.

export interface Kalla {
  namn: string
  url?: string
}

export type Kategori = 'Ekonomi' | 'Politik och beslut' | 'Planering'

export interface Begrepp {
  /** Ankaret på /begrepp, t.ex. `soliditet`. */
  id: string
  /** Begreppet som det står i listan, med liten begynnelsebokstav. */
  ord: string
  kategori: Kategori
  /** En eller två meningar på klarspråk. */
  forklaring: string
  kalla: Kalla
  /**
   * Ordformerna som märks i en text, utan hänsyn till versaler. Bara hela ord märks, så sammansättningar som
   * "nettokostnadsandel" behöver stå här för att märkas. Ett ord med flera betydelser utelämnas, som
   * "granskning", som också är revisionens granskning.
   */
  former: string[]
}

const KOMMUNALLAGEN: Kalla = { namn: 'Kommunallagen (2017:725)' }
const LKBR: Kalla = { namn: 'Lag (2018:597) om kommunal bokföring och redovisning' }
const PBL: Kalla = { namn: 'Plan- och bygglagen (2010:900)' }
const SKR: Kalla = { namn: 'SKR', url: 'https://skr.se' }
const KOLADA: Kalla = { namn: 'Kolada', url: 'https://www.kolada.se' }

const kalla = (namn: string, avsnitt: Kalla): Kalla => ({ ...avsnitt, namn: `${avsnitt.namn}, ${namn}` })

export const BEGREPP: Begrepp[] = [
  // Ekonomi
  {
    id: 'likviditet',
    ord: 'likviditet',
    kategori: 'Ekonomi',
    forklaring:
      'Kommunens förmåga att betala sina kortfristiga skulder i tid. Den mäts ofta som kassalikviditet: kassa, bank och kortfristiga fordringar i procent av de kortfristiga skulderna.',
    kalla: KOLADA,
    former: ['likviditet', 'likviditeten', 'kassalikviditet', 'kassalikviditeten'],
  },
  {
    id: 'soliditet',
    ord: 'soliditet',
    kategori: 'Ekonomi',
    forklaring:
      'Hur stor del av kommunens tillgångar som är betalda med egna pengar, alltså eget kapital i procent av tillgångarna. Utan pensionsförpliktelser räknas bara det som står i balansräkningen.',
    kalla: KOLADA,
    former: ['soliditet', 'soliditeten', 'soliditet exklusive pensionsförpliktelser', 'soliditet utan pensionsförpliktelser'],
  },
  {
    id: 'soliditet-inklusive-pensionsforpliktelser',
    ord: 'soliditet inklusive pensionsförpliktelser',
    kategori: 'Ekonomi',
    forklaring:
      'Soliditeten när också pensionerna som de anställda tjänat in före 1998 räknas som skuld. De står inte i balansräkningen utan som en ansvarsförbindelse, och soliditeten blir därför lägre.',
    kalla: KOLADA,
    former: [
      'soliditet inklusive pensionsförpliktelser',
      'soliditet inkl. pensionsförpliktelser',
      'soliditet med pensionsförpliktelser',
    ],
  },
  {
    id: 'balanskrav',
    ord: 'balanskrav',
    kategori: 'Ekonomi',
    forklaring:
      'Lagens krav på att kommunens intäkter ska vara större än kostnaderna varje år. Ett negativt resultat ska vägas upp med motsvarande positiva resultat inom tre år.',
    kalla: kalla('11 kap.', KOMMUNALLAGEN),
    former: ['balanskrav', 'balanskravet', 'balanskravsresultat', 'balanskravsresultatet'],
  },
  {
    id: 'arets-resultat',
    ord: 'årets resultat',
    kategori: 'Ekonomi',
    forklaring:
      'Skillnaden mellan kommunens intäkter och kostnader under året, så som den står i resultaträkningen. Ett positivt resultat ökar det egna kapitalet, och ett negativt minskar det.',
    kalla: LKBR,
    former: ['årets resultat'],
  },
  {
    id: 'resultatutjamningsreserv',
    ord: 'resultatutjämningsreserv',
    kategori: 'Ekonomi',
    forklaring:
      'En del av det egna kapitalet där kommunen kan reservera pengar från år med goda resultat och använda dem för att täcka ett negativt resultat när skatteintäkterna minskar i en lågkonjunktur. Förkortas RUR.',
    kalla: kalla('11 kap.', KOMMUNALLAGEN),
    former: ['resultatutjämningsreserv', 'resultatutjämningsreserven', 'RUR'],
  },
  {
    id: 'nettokostnad',
    ord: 'nettokostnad',
    kategori: 'Ekonomi',
    forklaring:
      'Verksamhetens kostnader minus de intäkter verksamheten själv får in, till exempel avgifter och riktade statsbidrag. Det är den del som betalas med skatt och generella statsbidrag.',
    kalla: KOLADA,
    former: ['nettokostnad', 'nettokostnaden', 'nettokostnader', 'nettokostnaderna'],
  },
  {
    id: 'skatteintakter-och-generella-statsbidrag',
    ord: 'skatteintäkter och generella statsbidrag',
    kategori: 'Ekonomi',
    forklaring:
      'Kommunens viktigaste inkomster: kommunalskatten och statsbidragen som kommunen får använda fritt. Riktade statsbidrag är däremot bundna till ett visst ändamål.',
    kalla: SKR,
    former: [
      'skatteintäkter och generella statsbidrag',
      'skatt och generella statsbidrag',
      'skatt & generella statsbidrag',
      'skatteintäkter',
      'skatteintäkterna',
      'generella statsbidrag',
    ],
  },
  {
    id: 'kommunalekonomisk-utjamning',
    ord: 'kommunalekonomisk utjämning',
    kategori: 'Ekonomi',
    forklaring:
      'Ett system som omfördelar pengar mellan kommunerna, så att de kan ge invånarna likvärdig service oavsett skattekraft och kostnadsläge. Det består bland annat av inkomstutjämning och kostnadsutjämning.',
    kalla: { namn: 'Lag (2004:773) om kommunalekonomisk utjämning' },
    former: ['kommunalekonomisk utjämning', 'kommunalekonomiska utjämningen', 'utjämningssystemet'],
  },
  {
    id: 'skattesats',
    ord: 'skattesats',
    kategori: 'Ekonomi',
    forklaring:
      'Hur många kronor i kommunalskatt invånarna betalar för varje hundralapp av sin beskattningsbara inkomst. Kommunfullmäktige beslutar om skattesatsen tillsammans med budgeten.',
    kalla: kalla('5 kap.', KOMMUNALLAGEN),
    former: ['skattesats', 'skattesatsen', 'kommunalskatt', 'kommunalskatten'],
  },
  {
    id: 'investeringar',
    ord: 'investeringar',
    kategori: 'Ekonomi',
    forklaring:
      'Köp av sådant som ska användas i många år, till exempel byggnader, gator och maskiner. Kostnaden fördelas över åren som avskrivningar. Nettoinvesteringar är investeringarna minus bidrag och försäljningar.',
    kalla: KOLADA,
    former: ['investering', 'investeringen', 'investeringar', 'investeringarna', 'nettoinvesteringar', 'nettoinvesteringarna'],
  },
  {
    id: 'sjalvfinansieringsgrad',
    ord: 'självfinansieringsgrad',
    kategori: 'Ekonomi',
    forklaring:
      'Hur stor del av investeringarna som kommunen betalar med pengar från den egna verksamheten. Vid 100 procent behöver kommunen inte låna eller sälja något för att betala investeringarna.',
    kalla: KOLADA,
    former: ['självfinansieringsgrad', 'självfinansieringsgraden'],
  },
  {
    id: 'avskrivningar',
    ord: 'avskrivningar',
    kategori: 'Ekonomi',
    forklaring:
      'Den årliga kostnaden för att en investering används och minskar i värde. Kostnaden för till exempel en skola fördelas på de år skolan används.',
    kalla: LKBR,
    former: ['avskrivning', 'avskrivningen', 'avskrivningar', 'avskrivningarna'],
  },
  {
    id: 'pensionsskuld',
    ord: 'pensionsskuld',
    kategori: 'Ekonomi',
    forklaring:
      'Det kommunen ska betala i pension för det de anställda har tjänat in. Pensioner som tjänats in från 1998 står som skuld i balansräkningen, och äldre pensioner redovisas som en ansvarsförbindelse.',
    kalla: LKBR,
    former: [
      'pensionsskuld',
      'pensionsskulden',
      'pensionsförpliktelse',
      'pensionsförpliktelser',
      'pensionsförpliktelserna',
    ],
  },
  {
    id: 'ansvarsforbindelse',
    ord: 'ansvarsförbindelse',
    kategori: 'Ekonomi',
    forklaring:
      'Ett åtagande som kan bli en kostnad längre fram men som inte står som skuld i balansräkningen, till exempel borgen för kommunens bolag och pensioner intjänade före 1998. Det redovisas i en not i årsredovisningen.',
    kalla: LKBR,
    former: ['ansvarsförbindelse', 'ansvarsförbindelsen', 'ansvarsförbindelser', 'ansvarsförbindelserna'],
  },
  {
    id: 'budget',
    ord: 'budget',
    kategori: 'Ekonomi',
    forklaring:
      'Planen för årets intäkter och kostnader, med en ram för varje nämnd. Kommunfullmäktige beslutar om budgeten före årets början.',
    kalla: kalla('11 kap.', KOMMUNALLAGEN),
    former: ['budget', 'budgeten', 'budgetar', 'budgetarna'],
  },
  {
    id: 'utfall',
    ord: 'utfall',
    kategori: 'Ekonomi',
    forklaring: 'Det som faktiskt blev: årets intäkter och kostnader så som de redovisas i bokslutet och årsredovisningen.',
    kalla: SKR,
    former: ['utfall', 'utfallet'],
  },
  {
    id: 'prognos',
    ord: 'prognos',
    kategori: 'Ekonomi',
    forklaring:
      'En bedömning under året av hur intäkter, kostnader och resultat blir när året är slut, till exempel i delårsrapporten.',
    kalla: SKR,
    former: ['prognos', 'prognosen', 'prognoser', 'delårsprognos', 'delårsprognosen', 'helårsprognos', 'helårsprognosen'],
  },
  {
    id: 'budgetavvikelse',
    ord: 'budgetavvikelse',
    kategori: 'Ekonomi',
    forklaring:
      'Skillnaden mellan budget och utfall eller prognos. För en nämnd är den budgeten minus nettokostnaden, så ett negativt tal betyder att nämnden har kostat mer än budgeten.',
    kalla: SKR,
    former: ['budgetavvikelse', 'budgetavvikelsen', 'budgetavvikelser', 'avvikelse mot budget', 'avvikelse mot budgeten'],
  },

  // Politik och beslut
  {
    id: 'kommunfullmaktige',
    ord: 'kommunfullmäktige',
    kategori: 'Politik och beslut',
    forklaring:
      'Kommunens högsta beslutande organ, som invånarna väljer i allmänna val vart fjärde år. Fullmäktige beslutar om budget, skatt, mål och andra frågor av större vikt.',
    kalla: kalla('5 kap.', KOMMUNALLAGEN),
    former: ['kommunfullmäktige', 'kommunfullmäktiges', 'fullmäktige', 'fullmäktiges'],
  },
  {
    id: 'kommunstyrelse',
    ord: 'kommunstyrelse',
    kategori: 'Politik och beslut',
    forklaring:
      'Kommunens ledande politiska organ, som väljs av fullmäktige. Styrelsen bereder ärenden till fullmäktige, leder och samordnar kommunens verksamhet och har uppsikt över nämnderna.',
    kalla: kalla('6 kap.', KOMMUNALLAGEN),
    former: ['kommunstyrelse', 'kommunstyrelsen', 'kommunstyrelsens'],
  },
  {
    id: 'namnd',
    ord: 'nämnd',
    kategori: 'Politik och beslut',
    forklaring:
      'Ett politiskt organ som fullmäktige tillsätter för att ansvara för ett område, till exempel skolan eller socialtjänsten. Fullmäktige väljer ledamöterna.',
    kalla: kalla('6 kap.', KOMMUNALLAGEN),
    former: ['nämnd', 'nämnden', 'nämndens', 'nämnder', 'nämnderna', 'nämndernas'],
  },
  {
    id: 'presidium',
    ord: 'presidium',
    kategori: 'Politik och beslut',
    forklaring:
      'Ordföranden och vice ordförandena i ett organ. Presidiet planerar sammanträdena och kan få fatta vissa beslut på delegation.',
    kalla: KOMMUNALLAGEN,
    former: ['presidium', 'presidiet', 'presidiets', 'presidier'],
  },
  {
    id: 'ledamot',
    ord: 'ledamot',
    kategori: 'Politik och beslut',
    forklaring:
      'En förtroendevald som är vald att delta i ett organs beslut, med rätt att lägga fram förslag och rösta. Ledamöterna i fullmäktige väljs i allmänna val.',
    kalla: KOMMUNALLAGEN,
    former: ['ledamot', 'ledamoten', 'ledamots', 'ledamöter', 'ledamöterna', 'ledamöternas'],
  },
  {
    id: 'ersattare',
    ord: 'ersättare',
    kategori: 'Politik och beslut',
    forklaring:
      'En förtroendevald som går in i stället för en ledamot som inte kan vara med. En ersättare som inte tjänstgör får vara med på sammanträdet men inte delta i besluten.',
    kalla: KOMMUNALLAGEN,
    former: ['ersättare', 'ersättaren', 'ersättarna', 'ersättarnas'],
  },
  {
    id: 'tjanstgorande-ersattare',
    ord: 'tjänstgörande ersättare',
    kategori: 'Politik och beslut',
    forklaring:
      'En ersättare som går in för en frånvarande ledamot vid ett sammanträde och då har samma rätt som ledamoten att lägga fram förslag och rösta.',
    kalla: KOMMUNALLAGEN,
    former: ['tjänstgörande ersättare', 'tjänstgörande ersättaren', 'tjänstgörande ersättarna'],
  },
  {
    id: 'motion',
    ord: 'motion',
    kategori: 'Politik och beslut',
    forklaring:
      'Ett förslag som en eller flera ledamöter i fullmäktige lämnar in. Motionen bereds och besvaras sedan med ett beslut i fullmäktige, i regel inom ett år.',
    kalla: kalla('5 kap.', KOMMUNALLAGEN),
    former: ['motion', 'motionen', 'motionens', 'motioner', 'motionerna'],
  },
  {
    id: 'medborgarforslag',
    ord: 'medborgarförslag',
    kategori: 'Politik och beslut',
    forklaring:
      'Ett förslag från en invånare till kommunen. I Härnösand lämnas medborgarförslag som e-förslag och besvaras av en nämnd eller kommunstyrelsen.',
    kalla: kalla('8 kap.', KOMMUNALLAGEN),
    former: ['medborgarförslag', 'medborgarförslaget', 'medborgarförslagen', 'e-förslag', 'e-förslaget'],
  },
  {
    id: 'interpellation',
    ord: 'interpellation',
    kategori: 'Politik och beslut',
    forklaring:
      'En skriftlig fråga från en ledamot i fullmäktige till ett kommunalråd eller en ordförande i en nämnd. Den besvaras i fullmäktige och kan följas av en debatt.',
    kalla: kalla('5 kap.', KOMMUNALLAGEN),
    former: ['interpellation', 'interpellationen', 'interpellationer', 'interpellationerna'],
  },
  {
    id: 'enkel-fraga',
    ord: 'enkel fråga',
    kategori: 'Politik och beslut',
    forklaring:
      'En kort fråga från en ledamot i fullmäktige till ett kommunalråd eller en ordförande i en nämnd. Den besvaras i fullmäktige, kort och utan debatt.',
    kalla: kalla('5 kap.', KOMMUNALLAGEN),
    former: ['enkel fråga', 'enkla frågan', 'enkla frågor', 'enkla frågorna'],
  },
  {
    id: 'yrkande',
    ord: 'yrkande',
    kategori: 'Politik och beslut',
    forklaring:
      'Ett förslag till beslut som en ledamot lägger fram på ett sammanträde, till exempel att bifalla, ändra eller avslå ett förslag.',
    kalla: KOMMUNALLAGEN,
    former: ['yrkande', 'yrkandet', 'yrkanden', 'yrkandena'],
  },
  {
    id: 'votering',
    ord: 'votering',
    kategori: 'Politik och beslut',
    forklaring:
      'En omröstning där varje ledamots röst, ja, nej eller avstår, räknas och skrivs in i protokollet. Votering begärs när någon vill att rösterna räknas i stället för att ordföranden avgör vilket förslag som fått flest röster.',
    kalla: kalla('5 kap.', KOMMUNALLAGEN),
    former: ['votering', 'voteringen', 'voteringar', 'voteringarna'],
  },
  {
    id: 'reservation',
    ord: 'reservation',
    kategori: 'Politik och beslut',
    forklaring:
      'En ledamots anmälan i protokollet om att hon eller han inte står bakom beslutet. Den som reserverar sig tar inte ansvar för beslutet och kan lämna en skriftlig motivering.',
    kalla: KOMMUNALLAGEN,
    former: ['reservation', 'reservationen', 'reservationer', 'reservationerna'],
  },
  {
    id: 'protokollsanteckning',
    ord: 'protokollsanteckning',
    kategori: 'Politik och beslut',
    forklaring:
      'En kort anteckning i protokollet där en ledamot förklarar sin syn på ett beslut. Den är inte en reservation och påverkar inte ansvaret för beslutet.',
    kalla: SKR,
    former: ['protokollsanteckning', 'protokollsanteckningen', 'protokollsanteckningar', 'protokollsanteckningarna'],
  },
  {
    id: 'aterremiss',
    ord: 'återremiss',
    kategori: 'Politik och beslut',
    forklaring:
      'Ett beslut att skicka tillbaka ett ärende för mer beredning i stället för att avgöra det. I fullmäktige räcker det att en tredjedel av de närvarande ledamöterna vill det.',
    kalla: kalla('5 kap.', KOMMUNALLAGEN),
    former: ['återremiss', 'återremissen', 'återremittera', 'återremitteras', 'återremitterades', 'återremitterad', 'återremitterat', 'remitteras åter'],
  },
  {
    id: 'bordlaggning',
    ord: 'bordläggning',
    kategori: 'Politik och beslut',
    forklaring: 'Ett beslut att skjuta upp ett ärende till ett senare sammanträde.',
    kalla: KOMMUNALLAGEN,
    former: ['bordläggning', 'bordläggningen', 'bordlägga', 'bordläggs', 'bordlades', 'bordlagd', 'bordlagt'],
  },
  {
    id: 'beredning',
    ord: 'beredning',
    kategori: 'Politik och beslut',
    forklaring:
      'Arbetet med att ta fram underlag inför ett beslut, med utredning, tjänsteskrivelse och förslag till beslut. Det görs av förvaltningen och av ett utskott eller kommunstyrelsen.',
    kalla: kalla('5 kap.', KOMMUNALLAGEN),
    former: ['beredning', 'beredningen', 'bereds', 'bereddes'],
  },
  {
    id: 'justering',
    ord: 'justering',
    kategori: 'Politik och beslut',
    forklaring:
      'När ordföranden och en eller två utsedda ledamöter, justerarna, läser igenom protokollet och skriver under det. Efter justeringen anslås protokollet, och då börjar tiden för att överklaga besluten.',
    kalla: kalla('8 kap. och 13 kap.', KOMMUNALLAGEN),
    former: ['justering', 'justeringen', 'justerare', 'justerarna', 'justeras', 'justerat', 'justerade'],
  },
  {
    id: 'direktjustering',
    ord: 'direktjustering',
    kategori: 'Politik och beslut',
    forklaring:
      'Justering av en eller några paragrafer direkt på sammanträdet, så att beslutet kan börja gälla innan hela protokollet är justerat.',
    kalla: kalla('5 kap.', KOMMUNALLAGEN),
    former: [
      'direktjustering',
      'direktjusteringen',
      'direktjusteras',
      'direktjusterad',
      'direktjusterades',
      'omedelbar justering',
      'omedelbart justerad',
      'omedelbart justerat',
    ],
  },
  {
    id: 'jav',
    ord: 'jäv',
    kategori: 'Politik och beslut',
    forklaring:
      'När en förtroendevald eller en tjänsteperson har ett personligt intresse i ett ärende, till exempel för att en nära släkting berörs. Den som är jävig får inte delta när ärendet handläggs eller beslutas.',
    kalla: kalla('5 kap. och 6 kap.', KOMMUNALLAGEN),
    former: ['jäv', 'jävet', 'jävig', 'jäviga', 'jävigt'],
  },
  {
    id: 'delegationsbeslut',
    ord: 'delegationsbeslut',
    kategori: 'Politik och beslut',
    forklaring:
      'Ett beslut som en tjänsteperson, ett utskott eller en ledamot fattar i en nämnds ställe, enligt nämndens delegationsordning. Besluten anmäls sedan till nämnden.',
    kalla: kalla('6 kap. och 7 kap.', KOMMUNALLAGEN),
    former: ['delegationsbeslut', 'delegationsbeslutet', 'delegationsbesluten'],
  },
  {
    id: 'revision',
    ord: 'revision',
    kategori: 'Politik och beslut',
    forklaring:
      'Den oberoende granskningen av kommunens verksamhet och räkenskaper. Revisorerna väljs av fullmäktige och prövar om verksamheten sköts på ett ändamålsenligt och ekonomiskt sätt och om räkenskaperna är rättvisande.',
    kalla: kalla('12 kap.', KOMMUNALLAGEN),
    former: ['revision', 'revisionen', 'revisionens', 'kommunrevisionen', 'revisorer', 'revisorerna'],
  },
  {
    id: 'ansvarsfrihet',
    ord: 'ansvarsfrihet',
    kategori: 'Politik och beslut',
    forklaring:
      'Fullmäktiges beslut om att en nämnd och dess ledamöter har skött sitt uppdrag under året. Beslutet fattas varje år efter revisorernas granskning.',
    kalla: kalla('5 kap.', KOMMUNALLAGEN),
    former: ['ansvarsfrihet', 'ansvarsfriheten', 'ansvarsprövning', 'ansvarsprövningen'],
  },

  // Planering
  {
    id: 'detaljplan',
    ord: 'detaljplan',
    kategori: 'Planering',
    forklaring:
      'En juridiskt bindande plan för hur mark och vatten får användas och bebyggas i ett visst område. Kommunen antar den, och den styr vilka bygglov som kan ges.',
    kalla: kalla('4 kap.', PBL),
    former: ['detaljplan', 'detaljplanen', 'detaljplaner', 'detaljplanerna'],
  },
  {
    id: 'planprogram',
    ord: 'planprogram',
    kategori: 'Planering',
    forklaring:
      'Ett dokument som kommunen kan ta fram innan arbetet med en detaljplan börjar, med mål och utgångspunkter för ett större område.',
    kalla: kalla('5 kap.', PBL),
    former: ['planprogram', 'planprogrammet'],
  },
  {
    id: 'samrad',
    ord: 'samråd',
    kategori: 'Planering',
    forklaring:
      'Det första skedet när en plan tas fram. Kommunen visar förslaget för myndigheter, grannar och andra som berörs, och de kan lämna synpunkter.',
    kalla: kalla('5 kap.', PBL),
    former: ['samråd', 'samrådet', 'samrådsskede', 'samrådsskedet'],
  },
  {
    id: 'granskning-planering',
    ord: 'granskning (planering)',
    kategori: 'Planering',
    forklaring:
      'Skedet efter samrådet, när det bearbetade planförslaget visas igen. Den som vill kunna överklaga planen måste ha lämnat skriftliga synpunkter senast under granskningen.',
    kalla: kalla('5 kap. och 13 kap.', PBL),
    former: ['granskningsskede', 'granskningsskedet', 'granskningstid', 'granskningstiden'],
  },
  {
    id: 'laga-kraft',
    ord: 'laga kraft',
    kategori: 'Planering',
    forklaring:
      'Ett beslut vinner laga kraft när tiden för att överklaga har gått ut utan att någon har överklagat, eller när ett överklagande är slutligt avgjort. Därefter kan beslutet inte längre ändras genom ett överklagande.',
    kalla: kalla('13 kap.', PBL),
    former: ['laga kraft', 'lagakraftvunnen', 'lagakraftvunna'],
  },
  // Skedena för detaljplaner (#237).
  {
    id: 'antagande-planering',
    ord: 'antagande (planering)',
    kategori: 'Planering',
    forklaring:
      'Skedet när kommunen beslutar att anta planen, oftast i kommunfullmäktige eller en nämnd. Beslutet kan överklagas under tre veckor efter att det har tillkännagetts.',
    kalla: kalla('5 kap. och 13 kap.', PBL),
    former: ['antagandeskede', 'antagandeskedet', 'antagandehandling', 'antagandehandlingar', 'antagandehandlingarna'],
  },
  {
    id: 'overklagande',
    ord: 'överklagande',
    kategori: 'Planering',
    forklaring:
      'En begäran om att en högre instans ska pröva ett beslut. Ett beslut att anta en detaljplan överklagas till mark- och miljödomstolen, och planen vinner inte laga kraft förrän överklagandet är avgjort.',
    kalla: kalla('13 kap.', PBL),
    former: ['överklagande', 'överklagandet', 'överklagad', 'överklagat'],
  },
]

const PER_FORM = new Map(BEGREPP.flatMap((b) => b.former.map((f) => [f.toLocaleLowerCase('sv'), b] as const)))

const flyr = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

// Längsta formen först, så att "soliditet inklusive pensionsförpliktelser" vinner över "soliditet".
// Bara hela ord: varken bokstav, siffra eller bindestreck får stå direkt före eller efter.
const MONSTER = new RegExp(
  `(?<![\\p{L}\\p{N}-])(?:${[...PER_FORM.keys()]
    .sort((a, b) => b.length - a.length)
    .map(flyr)
    .join('|')})(?![\\p{L}\\p{N}-])`,
  'giu',
)

export interface Textdel {
  text: string
  begrepp?: Begrepp
}

/** Delar en text i vanlig text och begrepp. Texten står kvar som den är, med versaler och allt. */
export function delaText(text: string): Textdel[] {
  const delar: Textdel[] = []
  let forra = 0
  for (const m of text.matchAll(MONSTER)) {
    const start = m.index!
    if (start > forra) delar.push({ text: text.slice(forra, start) })
    delar.push({ text: m[0], begrepp: PER_FORM.get(m[0].toLocaleLowerCase('sv'))! })
    forra = start + m[0].length
  }
  if (forra < text.length) delar.push({ text: text.slice(forra) })
  return delar
}

/** Alla begrepp i svensk bokstavsordning, för sidan /begrepp. */
export function iBokstavsordning(): Begrepp[] {
  return [...BEGREPP].sort((a, b) => a.ord.localeCompare(b.ord, 'sv'))
}
