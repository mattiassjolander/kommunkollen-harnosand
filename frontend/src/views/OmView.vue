<script setup lang="ts">
// Om Kommunkollen (#197): vem som står bakom, varför sidan finns och hur den arbetar. Avsnitten står i den ordning
// som issuen beslutade. Ansvarig utgivare, kontakt och finansiering kommer ur redaktionsuppgifter.ts och syns som
// platshållare tills en människa har fyllt i dem. Jävsdeklarationen läses från API:t (#270): utgivaren hanterar
// redaktörerna och utgivarna på sidan Redaktionen, och en uppgift som inte är ifylld syns som platshållare.
import { computed, onMounted, ref } from 'vue'
import { hamtaRedaktionen, type Redaktionsmedlem } from '../api'
import Redaktionsuppgift from '../components/Redaktionsuppgift.vue'
import Tolkningsmarkering from '../components/Tolkningsmarkering.vue'
import { arPlatshallare, platshallare, redaktionsroll, REDAKTIONSUPPGIFTER as u } from '../redaktionsuppgifter'

const REPO = 'https://github.com/mattiassjolander/kommunkollen-harnosand'
const epostIfylld = computed(() => !arPlatshallare(u.epost))

const redaktion = ref<Redaktionsmedlem[] | null>(null)
const javfel = ref(false)
onMounted(async () => {
  try {
    redaktion.value = await hamtaRedaktionen()
  } catch {
    javfel.value = true
  }
})

const PLATSHALLARE = {
  namn: platshallare('namn'),
  partimedlemskap: platshallare('partimedlemskap'),
  politiska_uppdrag: platshallare('politiska uppdrag'),
  anstallning_i_kommunen: platshallare('anställning eller uppdrag i kommunen'),
}

/** "Redaktionen består av förtroendevalda politiker" stämmer bara om alla har ett parti och ett politiskt uppdrag. */
const inga = (v: string | null) => !v || /^inga?$/i.test(v.trim())
const allaPolitiker = computed(
  () =>
    !!redaktion.value?.length &&
    redaktion.value.every((m) => m.partimedlemskap && m.partimedlemskap !== 'Inget parti' && !inga(m.politiska_uppdrag)),
)
</script>

<template>
  <h1>Om Kommunkollen</h1>
  <p class="ingress">
    Kommunkollen visar vad som har beslutats i Härnösands kommun och hur kommunen går ekonomiskt. Här står vem som står
    bakom sidan, varför den finns och hur den arbetar.
  </p>

  <div class="avsnitt" data-testid="om-avsnitt">
    <section class="kort" aria-labelledby="om-vem">
      <h2 id="om-vem">Vem står bakom</h2>
      <dl class="uppgifter">
        <dt>Ansvarig utgivare</dt>
        <dd><Redaktionsuppgift :varde="u.ansvarigUtgivare" /></dd>
        <dt>Driver plattformen</dt>
        <dd>
          <Redaktionsuppgift :varde="u.organisation" /> och {{ u.uppdrag }}.
          <a :href="u.webbplats.url">Mer om {{ u.ansvarigUtgivare }} på {{ u.webbplats.namn }}</a>
        </dd>
      </dl>
      <p>
        Den ansvariga utgivaren bär enligt yttrandefrihetsgrundlagen det juridiska ansvaret för det som publiceras.
        Redaktionen består av redaktörer, som registrerar och rättar uppgifter, och utgivare, som godkänner dem för
        publicering. Vilka som ingår står under Jävsdeklaration.
      </p>
    </section>

    <section class="kort" aria-labelledby="om-syfte">
      <h2 id="om-syfte">Syfte</h2>
      <p>
        Kommunkollen ska öka insynen i hur kommunpolitiken i Härnösand bedrivs, så att de politiska besluten blir
        transparenta. Uppgifterna hämtas från kommunen och andra öppna källor, tolkas och görs sökbara. Sidan
        presenterar vad som har beslutats, med sammanträden, ärenden, voteringar och ledamöter, och visar kommunens ekonomi och hur kommunen står sig i
        rankningar och jämförelser. Plattformen tar inte politisk ställning. Den beskriver vad underlaget visar, inte vad
        läsaren ska tycka.
      </p>
    </section>

    <section class="kort" aria-labelledby="om-oberoende">
      <h2 id="om-oberoende">Oberoende</h2>
      <p data-testid="redovisad-partitillhorighet">
        <template v-if="allaPolitiker">Redaktionen består av förtroendevalda politiker. Deras</template>
        <template v-else>Redaktionens</template>
        partimedlemskap och politiska uppdrag redovisas öppet i <a href="#om-jav">jävsdeklarationen</a>. Kommunkollen
        är inte en kanal för något parti och inte för Härnösands kommun.
      </p>
      <p data-testid="samma-metod">
        Samma metod gäller för alla partier. Uppgifterna kommer ur kommunens allmänna handlingar och varje uppgift
        länkar till sin källa. Partier står alltid i samma form och ordning, och inga värderande formuleringar görs
        utöver det som är belagt i källorna. Koden är öppen, så vem som helst kan kontrollera hur sidan hämtar och
        räknar.
      </p>
      <p>Redaktionen välkomnar redaktörer från andra partier och från den som inte tillhör något parti.</p>
    </section>

    <section class="kort" aria-labelledby="om-jav">
      <h2 id="om-jav">Jävsdeklaration</h2>
      <p>
        Varje person i redaktionen redovisar partimedlemskap, politiska uppdrag och anställning eller uppdrag i
        Härnösands kommun. Uppgiften står med även när svaret är "inga".
      </p>
      <p v-if="javfel" class="saknas" role="alert">Jävsdeklarationen kunde inte hämtas. Försök igen senare.</p>
      <p v-else-if="!redaktion" class="saknas">Hämtar jävsdeklarationen …</p>
      <p v-else-if="!redaktion.length" class="saknas" data-testid="javsdeklaration-tom">
        Redaktionen har inga redaktörer eller utgivare just nu.
      </p>
      <div v-else class="tabellram">
        <table class="tabell" data-testid="javsdeklaration">
          <thead>
            <tr>
              <th scope="col">Namn</th>
              <th scope="col">Roll</th>
              <th scope="col">Partimedlemskap</th>
              <th scope="col">Politiska uppdrag</th>
              <th scope="col">Anställning eller uppdrag i kommunen</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(m, i) in redaktion" :key="i" data-testid="redaktionsmedlem">
              <th scope="row"><Redaktionsuppgift :varde="m.namn ?? PLATSHALLARE.namn" /></th>
              <td data-testid="roll">{{ redaktionsroll(m) }}</td>
              <td><Redaktionsuppgift :varde="m.partimedlemskap ?? PLATSHALLARE.partimedlemskap" /></td>
              <td><Redaktionsuppgift :varde="m.politiska_uppdrag ?? PLATSHALLARE.politiska_uppdrag" /></td>
              <td><Redaktionsuppgift :varde="m.anstallning_i_kommunen ?? PLATSHALLARE.anstallning_i_kommunen" /></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="kort" aria-labelledby="om-finansiering">
      <h2 id="om-finansiering">Finansiering</h2>
      <dl class="uppgifter">
        <dt>Betalas av</dt>
        <dd><Redaktionsuppgift :varde="u.finansiering.betalare" /></dd>
        <dt>Drift</dt>
        <dd><Redaktionsuppgift :varde="u.finansiering.driftkostnad" /></dd>
        <dt>AI</dt>
        <dd><Redaktionsuppgift :varde="u.finansiering.aiKostnad" /></dd>
      </dl>
      <p>Sidan har inga annonser och får inga bidrag från partier eller från Härnösands kommun.</p>
    </section>

    <section class="kort" aria-labelledby="om-metod">
      <h2 id="om-metod">Metod</h2>
      <ul>
        <li>
          Uppgifterna hämtas ur kommunens protokoll och handlingar och ur öppna källor som Kolada och SCB. De tolkas
          efter fasta regler, och ingenting gissas. En uppgift som saknas visas som saknad.
        </li>
        <li>
          Varje uppgift har en källa och en granskningsstatus. Vilka källor som används och när de senast hämtades står
          under <RouterLink to="/datakallor">Datakällor</RouterLink>.
        </li>
        <li>
          Det redaktionen registrerar går från utkast till granskad till publicerad. Ingen godkänner sitt eget arbete.
        </li>
      </ul>
    </section>

    <section class="kort" aria-labelledby="om-ai">
      <h2 id="om-ai">AI-användning</h2>
      <p>
        AI används för att föreslå, till exempel sammanfattningar av budgetförslag och motstridigheter i styrande
        dokument. En människa i redaktionen bekräftar förslaget. Inget som AI har tagit fram publiceras utan granskning,
        och det märks alltid med Analys.
      </p>
    </section>

    <section class="kort" aria-labelledby="om-las">
      <h2 id="om-las">Så läser du sidan</h2>
      <p>Markeringarna visar hur säker en uppgift är.</p>
      <dl class="markeringar" data-testid="markeringar">
        <dt><Tolkningsmarkering /></dt>
        <dd>
          Uppgiften är läst ur protokollet efter fasta regler, men ingen i redaktionen har jämfört den med protokollet.
          Kontrollera mot protokollet om uppgiften är viktig för dig.
        </dd>
        <dt><Tolkningsmarkering granskad="ÅÅÅÅ-MM-DD" /></dt>
        <dd>Redaktionen har jämfört tolkningen med protokollet det datumet och inte hittat några fel.</dd>
        <dt>
          <span class="exempel felaktigheter"><span aria-hidden="true">!</span> Innehåller felaktigheter</span>
        </dt>
        <dd>
          Protokollet innehåller fel som redaktionen har rättat, till exempel en siffra som inte stämmer. Markeringen
          beskriver vad som står i protokollet, inte vem som gjort fel.
        </dd>
        <dt><span class="exempel analys">Analys</span></dt>
        <dd>
          Ett resultat av analys, ofta med hjälp av AI, och inte en uppgift direkt ur källan. Det har en streckad ram och
          ser aldrig ut som fakta.
        </dd>
      </dl>
    </section>

    <section class="kort" aria-labelledby="om-rattelser">
      <h2 id="om-rattelser">Rättelsepolicy</h2>
      <ul>
        <li>Fel som anmäls till redaktionen kontrolleras mot källan.</li>
        <li>
          Ett bekräftat fel rättas i det vanliga flödet, från utkast till publicerad. Ingen godkänner sin egen rättelse.
        </li>
        <li>
          Alla publicerade rättelser visas öppet med datum och med vad tolkningen sa. Policyn lovar ingen tid för när
          ett fel är rättat.
        </li>
      </ul>
      <p>
        <RouterLink to="/politik/avvikelser" data-testid="publicerade-rattelser">Se de publicerade rättelserna</RouterLink>
      </p>
    </section>

    <section class="kort" aria-labelledby="om-kontakt">
      <h2 id="om-kontakt">Kontakt</h2>
      <p>
        Anmäl fel och ställ frågor till redaktionen:
        <a v-if="epostIfylld" :href="`mailto:${u.epost}`">{{ u.epost }}</a>
        <Redaktionsuppgift v-else :varde="u.epost" />
      </p>
    </section>

    <section class="kort" aria-labelledby="om-licens">
      <h2 id="om-licens">Öppen källkod och licens</h2>
      <ul>
        <li>
          Källkoden är öppen och finns på <a :href="REPO" data-testid="repo">GitHub</a>. Den får användas enligt
          <a :href="`${REPO}/blob/main/LICENSE`">GNU Affero General Public License 3.0</a> (AGPL-3.0).
        </li>
        <li>
          Plattformens egna sammanställningar, analyser och texter är fria att använda utan villkor, enligt
          <a href="https://creativecommons.org/publicdomain/zero/1.0/deed.sv">CC0 1.0</a>. Det betyder att du kan
          kopiera, ändra och sprida dem, även kommersiellt, utan att fråga och utan att ange källan.
        </li>
        <li>
          Kommunens handlingar, till exempel protokoll, är allmänna handlingar och omfattas inte av licensen. Det gäller
          också uppgifter från andra källor, som Kolada och SCB, som följer källans egna villkor, och platsvarumärket
          Härnösand Höga Kusten.
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.ingress {
  color: var(--ink-secondary);
  max-width: 72ch;
  margin-bottom: 24px;
}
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
.saknas {
  color: var(--ink-secondary);
}
.kort p,
.kort li {
  max-width: 72ch;
  line-height: 1.55;
}
.kort p:last-child,
.kort ul:last-child {
  margin-bottom: 0;
}
.kort ul {
  padding-left: 20px;
}
.kort li + li {
  margin-top: 6px;
}
.uppgifter {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 8px 16px;
  margin: 16px 0;
}
.uppgifter dt {
  color: var(--ink-secondary);
}
.uppgifter dd {
  margin: 0;
}
.tabellram {
  overflow-x: auto;
}
.tabell {
  border-collapse: collapse;
  font-size: 13px;
  width: 100%;
}
.tabell th,
.tabell td {
  text-align: left;
  vertical-align: top;
  padding: 8px 12px 8px 0;
  border-bottom: 1px solid var(--line);
}
.tabell thead th {
  color: var(--ink-secondary);
  font-weight: 600;
}
.tabell tbody th {
  font-weight: 400;
}
.markeringar {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 12px 16px;
  align-items: baseline;
  margin: 0;
}
.markeringar dd {
  margin: 0;
  max-width: 64ch;
  line-height: 1.55;
}
.exempel {
  display: inline-flex;
  gap: 4px;
  align-items: baseline;
  font-size: 12px;
  color: var(--ink-secondary);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
  white-space: nowrap;
}
.felaktigheter span {
  color: var(--status-warning);
  font-weight: 700;
}
.analys {
  font-weight: 600;
  border-style: dashed;
}
@media (max-width: 600px) {
  .kort {
    padding: 16px;
  }
  .uppgifter,
  .markeringar {
    grid-template-columns: 1fr;
    gap: 4px;
  }
  .uppgifter dd,
  .markeringar dd {
    margin-bottom: 8px;
  }
}
</style>
