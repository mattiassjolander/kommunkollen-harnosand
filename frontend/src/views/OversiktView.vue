<script setup lang="ts">
import { computed, inject, onMounted, ref } from 'vue'
import {
  EjInloggad,
  hamtaEkonomi,
  hamtaKalender,
  hamtaNyheter,
  hamtaStatus,
  type GlobalStatus,
  type Kalender,
  type Kalenderhandelse,
  type Nyhetslista,
  type Nyckeltalsgrupp,
  varianter,
} from '../api'
import { datumTid, filstorlek } from '../format'
import Apprutan from '../components/Apprutan.vue'
import Nyhetslistan from '../components/Nyhetslista.vue'
import Statkort from '../components/Statkort.vue'
import StatusMarkering from '../components/StatusMarkering.vue'
import Urvalsrad from '../components/Urvalsrad.vue'
import { dagOchManad, handlingsdokument, installt, klockslag, langtDatum, tidstext } from '../kalender'
import { noteraUrval, visaAllt } from '../lasarval'
import { organfarg } from '../organ'

// Urvalet på översikten: de nyckeltal i kravspec 3.1 som säger mest om läget, ett per område.
// Alla finns också i ekonomivyn med hela tidsserien.
const URVAL = [
  'scb:ResultKnN:120', // Årets resultat
  'kolada:N03102', // Resultat som andel av skatt och statsbidrag
  'scb:ResultKnN:040', // Skatteintäkter
  'kolada:N03100', // Nettokostnadsandel
  'kolada:N03132', // Nettoinvesteringar
  'kolada:N03046', // Långfristiga skulder
  'scb:BalansKnN:065', // Likvida medel
  'kolada:N03106', // Soliditet
]

// Katalogen över plattformens huvudområden (#263), i den beslutade ordningen. Sök finns i sidhuvudet, och
// Detaljplaner, Sammansättning, Statistik, Topplistor, Voteringar och Avvikelser nås via menyn.
const KATALOG = [
  {
    till: '/politik',
    namn: 'Sammanträden',
    text: 'Protokoll, beslut och voteringar från fullmäktige, styrelsen och nämnderna.',
  },
  { till: '/politik/kommande', namn: 'Kommande ärenden', text: 'Det som ska behandlas på nästa sammanträde.' },
  {
    till: '/politik/kalender',
    namn: 'Kalender',
    text: 'Alla sammanträden i fullmäktige, styrelsen och nämnderna, och prenumeration i din egen kalender.',
  },
  { till: '/politik/ledamoter', namn: 'Ledamöter', text: 'Förtroendevalda, deras uppdrag och hur de röstat.' },
  { till: '/politik/budget', namn: 'Budgetförslag', text: 'Partiernas budgetförslag sida vid sida.' },
  {
    till: '/politik/styrande-dokument',
    namn: 'Styrande dokument',
    text: 'Reglementen, delegationsordningar och policyer.',
  },
  {
    till: '/ekonomi',
    namn: 'Ekonomi',
    text: 'Nyckeltal över tid, budget och utfall, skatteunderlag och ekonomiska flöden.',
  },
  {
    till: '/rankningar',
    namn: 'Kommunen i jämförelse',
    text: 'Hur Härnösand står sig mot andra kommuner i rankningar och undersökningar.',
  },
]

const grupper = ref<Nyckeltalsgrupp[]>([])
const status = ref<GlobalStatus | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)
// Nyheter från kommunen (#238): de fem senaste. De hämtas och visas för sig, så att ett fel i nyckeltalen inte
// döljer nyheterna och tvärtom (#276).
const nyheter = ref<Nyhetslista | null>(null)
const nyhetsfel = ref(false)
const utloggad = inject<() => void>('utloggad', () => {})
// Kommande sammanträden (#307): de närmaste ur kalendern. Följer den inloggade några organ visas bara deras, med
// raden "Visar" överst. Hämtas för sig, som nyheterna.
const KOMMANDE = 5
const kalender = ref<Kalender | null>(null)
const kalenderfel = ref(false)
function hamtaKommande() {
  hamtaKalender(visaAllt.value)
    .then((k) => {
      kalender.value = k
      noteraUrval(k.urval)
    })
    .catch(() => (kalenderfel.value = true))
}
const kommande = computed(() => {
  const k = kalender.value
  return k ? k.handelser.filter((h) => h.datum >= k.idag && h.status !== 'borttaget').slice(0, KOMMANDE) : []
})

// Länkarna till ärenden och handlingar (#331). Namnen har organ och datum, så att de går att skilja åt i en
// skärmläsare, och klockslaget när organet har flera sammanträden samma dag.
function lanknamn(text: string, h: Kalenderhandelse): string {
  const flera = kommande.value.some((x) => x.id !== h.id && x.organ.id === h.organ.id && x.datum === h.datum)
  const tid = flera && h.starttid ? ` kl. ${klockslag(h.starttid).replace(':', '.')}` : ''
  return `${text}, ${h.organ.namn} ${dagOchManad(h.datum)} ${h.datum.slice(0, 4)}${tid}`
}
const rader = computed(() =>
  kommande.value.map((h) => {
    const dokument = handlingsdokument(h)
    // Sidan finns när föredragningslistan är läst. Är bara kungörelsen läst har den ärendena men inga handlingar.
    const arenden = h.kallelsens_punkter && !installt(h) ? (h.handlingar_lasta ? 'Ärenden och handlingar' : 'Ärendena') : null
    return {
      h,
      arenden: arenden && { text: arenden, namn: lanknamn(arenden, h) },
      dokument: dokument.map((d) => {
        const text = `Hela dokumentet (PDF${d.storlek ? `, ${filstorlek(d.storlek)}` : ''})`
        return { url: d.url, text, namn: lanknamn(text, h) + (dokument.length > 1 ? `, ${d.titel}` : '') }
      }),
    }
  }),
)

onMounted(async () => {
  hamtaNyheter(5)
    .then((n) => (nyheter.value = n))
    .catch(() => (nyhetsfel.value = true))
  hamtaKommande()
  try {
    const [ekonomi, s] = await Promise.all([hamtaEkonomi(), hamtaStatus()])
    grupper.value = ekonomi.grupper
    status.value = s
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
})

const kort = computed(() =>
  URVAL.flatMap((id) => {
    const grupp = grupper.value.find((g) => g.nyckeltal.flatMap(varianter).some((n) => n.id === id))
    const nyckeltal = grupp?.nyckeltal.flatMap(varianter).find((n) => n.id === id)
    return grupp && nyckeltal ? [{ nyckeltal, lank: `/ekonomi#${grupp.id}` }] : []
  }),
)
const medFel = computed(() => (status.value ? status.value.kallor_kontrollerade - status.value.kallor_utan_fel : 0))
</script>

<template>
  <Apprutan />
  <figure class="platsbild">
    <img
      src="/platsvarumarke/kvall-i-harnosand.jpg"
      alt="Härnösand en vinterkväll, med upplysta hus och en bro som speglas i isen"
    />
    <figcaption>Foto: Härnösands platsvarumärke</figcaption>
  </figure>
  <header class="vyhuvud">
    <h1>Översikt</h1>
    <p class="ingress">
      Insyn i hur kommunpolitiken i Härnösand bedrivs: sammanträden, beslut, budget och ekonomi, hämtat ur kommunens
      egna och offentliga källor.
    </p>
  </header>

  <Urvalsrad @andrad="hamtaKommande" />

  <section class="sektion" aria-labelledby="kommande-rubrik" data-testid="oversikt-kommande">
    <h2 id="kommande-rubrik">Kommande sammanträden</h2>
    <p v-if="kalenderfel" class="kort fel">Kunde inte hämta sammanträdena.</p>
    <p v-else-if="!kalender">Hämtar sammanträden…</p>
    <div v-else class="kort">
      <p v-if="!kommande.length" class="ingress">Inga kommande sammanträden är planerade.</p>
      <ul v-else class="kommande">
        <li v-for="{ h, arenden, dokument } in rader" :key="h.id" data-testid="oversikt-sammantrade" :data-organ="h.organ.id">
          <strong class="organnamn" :style="{ '--organ': organfarg(h.organ.id) }">{{ h.organ.namn }}</strong>
          <RouterLink :to="{ path: '/politik/kalender', query: { vy: 'lista', sammantrade: String(h.id) } }">
            {{ langtDatum(h.datum) }}
          </RouterLink>
          <span class="tid">{{ h.status === 'installt' ? 'Inställt' : tidstext(h) }}</span>
          <span v-if="arenden || dokument.length" class="handlingar" data-testid="oversikt-handlingar">
            <RouterLink
              v-if="arenden"
              :to="`/politik/sammantraden/${h.id}`"
              :aria-label="arenden.namn"
              data-testid="oversikt-arenden"
              >{{ arenden.text }}</RouterLink
            >
            <!-- Kommunens dokument, som i kalendern: ingen kopia, och inget laddas förrän läsaren klickar. -->
            <a
              v-for="d in dokument"
              :key="d.url"
              :href="d.url"
              rel="noopener"
              class="dokument"
              :aria-label="d.namn"
              data-testid="oversikt-dokument"
              >{{ d.text }}</a
            >
          </span>
        </li>
      </ul>
      <RouterLink to="/politik/kalender" class="lank nyheter-lank">Hela kalendern</RouterLink>
    </div>
  </section>

  <section class="sektion" aria-labelledby="nyheter-rubrik" data-testid="oversikt-nyheter">
    <h2 id="nyheter-rubrik">Nyheter från kommunen</h2>
    <p v-if="nyhetsfel" class="kort fel">Kunde inte hämta nyheterna.</p>
    <p v-else-if="!nyheter">Hämtar nyheter…</p>
    <p v-else-if="!nyheter.nyheter.length" class="ingress">Inga nyheter har hämtats än.</p>
    <div v-else class="kort">
      <Nyhetslistan :nyheter="nyheter.nyheter" :grans="140" />
      <RouterLink to="/politik/nyheter" class="lank nyheter-lank">Alla nyheter från kommunen</RouterLink>
    </div>
  </section>

  <nav class="sektion" aria-labelledby="katalog-rubrik" data-testid="katalog">
    <h2 id="katalog-rubrik">Hitta i Kommunkollen</h2>
    <ul class="katalog">
      <li v-for="o in KATALOG" :key="o.till">
        <RouterLink :to="o.till" class="kort omrade">
          <span class="omradesnamn">{{ o.namn }} ›</span>
          <span class="omradestext">{{ o.text }}</span>
        </RouterLink>
      </li>
    </ul>
  </nav>

  <p v-if="laddar">Hämtar uppgifter…</p>
  <p v-else-if="fel" class="kort fel">Kunde inte hämta nyckeltalen: {{ fel }}</p>

  <template v-else>
    <section aria-labelledby="nyckeltal-rubrik" class="sektion">
      <h2 id="nyckeltal-rubrik">Nyckeltal</h2>
      <p class="ingress nyckeltal-ingress">
        Senaste värdet för de viktigaste nyckeltalen och förändringen mot året före, i löpande priser.
      </p>
      <div class="statrutnat">
        <Statkort v-for="k in kort" :key="k.nyckeltal.id" :nyckeltal="k.nyckeltal" :lank="k.lank" />
      </div>
      <RouterLink to="/ekonomi/floden" class="lank floden-lank">Se hur pengarna fördelas i Ekonomiska flöden</RouterLink>
    </section>

    <section v-if="status" class="kort statuspanel" aria-labelledby="status-rubrik" data-testid="statuspanel">
      <h2 id="status-rubrik">Datainsamling</h2>
      <template v-if="status.senaste_korning">
        <StatusMarkering
          :status="status.fullstandigt_uppdaterad ? 'lyckad' : 'delvis_fel'"
          :text="status.fullstandigt_uppdaterad ? 'Fullständigt uppdaterad' : 'Delvis inaktuell'"
        />
        <dl>
          <dt>Senaste insamling</dt>
          <dd data-testid="senaste-insamling">{{ datumTid(status.senaste_korning.avslutad) }}</dd>
          <dt>Senast lyckad</dt>
          <dd>
            {{ status.senaste_lyckade_korning ? datumTid(status.senaste_lyckade_korning.avslutad) : 'Ingen än' }}
          </dd>
          <dt>Nästa insamling</dt>
          <dd data-testid="nasta-insamling">
            {{ status.nasta_korning ? datumTid(status.nasta_korning) : 'Schemat är avstängt' }}
          </dd>
          <dt>Datakällor</dt>
          <dd data-testid="kallstatus">
            {{ status.kallor_utan_fel }} av {{ status.kallor_kontrollerade }} kontrollerade utan fel{{
              medFel ? `, ${medFel} med fel` : ''
            }}
          </dd>
        </dl>
      </template>
      <template v-else>
        <StatusMarkering status="aldrig" text="Ingen insamling har körts än" />
        <dl v-if="status.nasta_korning">
          <dt>Nästa insamling</dt>
          <dd data-testid="nasta-insamling">{{ datumTid(status.nasta_korning) }}</dd>
        </dl>
      </template>
      <RouterLink to="/datakallor" class="lank">Status per datakälla</RouterLink>
    </section>
  </template>
</template>

<style scoped>
/* Bild ur platsvarumärket, kant i kant med innehållsytan (design.md, Platsvarumärket). */
.platsbild {
  position: relative;
  margin: -32px -48px 24px;
  height: 200px;
  overflow: hidden;
}
.platsbild img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  /* Husen och speglingarna i isen ligger strax ovanför mitten av bilden. */
  object-position: 50% 40%;
  display: block;
}
/* Smal skärm: samma 16 px som sidmarginalen och innehållets överkant, så att bilden inte gör sidan bredare
   eller lägger sig över sökrutan (#261). */
@media (max-width: 900px) {
  .platsbild {
    margin: -16px -16px 16px;
    height: 120px;
  }
}
.platsbild figcaption {
  position: absolute;
  right: 12px;
  bottom: 6px;
  color: #ffffff;
  font-size: 12px;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.7);
}
.vyhuvud {
  margin-bottom: 24px;
}
.vyhuvud h1 {
  color: var(--accent);
}
.ingress {
  color: var(--ink-secondary);
  margin: 0;
  max-width: 70ch;
}
.sektion {
  margin-bottom: 32px;
}
.sektion h2,
.statuspanel h2 {
  margin-bottom: 16px;
}
.statrutnat {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
}
.nyckeltal-ingress {
  margin-bottom: 16px;
}
.floden-lank {
  display: inline-block;
  margin-top: 16px;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 20px 24px;
}
.statuspanel dl {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 6px 16px;
  margin: 16px 0;
  font-size: 13px;
}
.statuspanel dt {
  color: var(--ink-muted);
}
.statuspanel dd {
  margin: 0;
}
.lank {
  font-size: 13px;
}
.nyheter-lank {
  display: inline-block;
  margin-top: 12px;
}
/* Katalogen (#263): 4×2 på dator, två kolumner på mellanbredd och en på smal skärm. Hela kortet är klickytan. */
.katalog {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}
@media (max-width: 1200px) {
  .katalog {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 600px) {
  .katalog {
    grid-template-columns: 1fr;
  }
}
.katalog li {
  display: flex;
}
.omrade {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-height: 44px;
  text-decoration: none;
  color: var(--ink);
}
.omrade:hover {
  border-color: var(--accent);
  background: var(--accent-wash);
}
.omrade:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}
.omradesnamn {
  font-weight: 600;
  color: var(--accent);
}
.omradestext {
  font-size: 13px;
  color: var(--ink-secondary);
}
.fel {
  color: var(--status-critical);
}
/* Kommande sammanträden: organets färg står bredvid namnet, aldrig ensam (design.md, Organfärger). */
.kommande {
  list-style: none;
  margin: 0;
  padding: 0;
}
.kommande li {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 12px;
  padding: 6px 0;
}
.kommande li + li {
  border-top: 1px solid var(--line);
}
.organnamn {
  border-left: 4px solid var(--organ);
  padding-left: 8px;
  min-width: 11em;
}
.kommande a {
  display: inline-block;
  min-height: 24px;
}
.tid {
  color: var(--ink-secondary);
  font-size: 13px;
}
/* Ärenden och handlingar (#331): till höger på raden, på mobil på en egen rad under datumet. */
.handlingar {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: flex-end;
  gap: 4px 12px;
  margin-left: auto;
}
.handlingar .dokument {
  font-size: 13px;
}
@media (max-width: 640px) {
  .handlingar {
    flex-basis: 100%;
    justify-content: flex-start;
    margin-left: 0;
  }
}
/* Felmeddelandena står i en ruta: röd text på sidans grå bakgrund når inte kontrastkravet 4,5:1. */
.kort.fel {
  margin: 0;
}
</style>
