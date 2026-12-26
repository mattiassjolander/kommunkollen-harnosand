<script setup lang="ts">
// Tillgänglighetsredogörelse (#199), uppställd efter Diggs mall. Bristerna är de som axe och genomgången med
// tangentbordet faktiskt hittade, inte gissningar. Uppdatera BEDOMNINGSDATUM och listorna när sidan bedöms på nytt.
// Kontrollerna finns i frontend/e2e/tillganglighet.spec.ts.
import { computed } from 'vue'
import Redaktionsuppgift from '../components/Redaktionsuppgift.vue'
import { datum } from '../format'
import { arPlatshallare, REDAKTIONSUPPGIFTER as u } from '../redaktionsuppgifter'

const BEDOMNINGSDATUM = '2026-12-01'
const epostIfylld = computed(() => !arPlatshallare(u.epost))
</script>

<template>
  <h1>Tillgänglighetsredogörelse</h1>
  <p class="ingress">
    Kommunkollen ska kunna användas av så många som möjligt. Här beskriver vi hur webbplatsen uppfyller kraven på
    tillgänglighet, vilka brister vi känner till och hur du kan rapportera brister till oss.
  </p>

  <section class="kort" aria-labelledby="tg-frivillig">
    <h2 id="tg-frivillig">En frivillig redogörelse</h2>
    <p data-testid="frivillig">
      Lagen om tillgänglighet till digital offentlig service gäller offentlig sektor. Kommunkollen är inte en del av
      Härnösands kommun eller någon annan myndighet, så lagen gäller inte webbplatsen. Redogörelsen är frivillig. Vi
      följer ändå Myndigheten för digital förvaltnings (Diggs) mall, eftersom läsarna ska kunna lita på det vi skriver
      om webbplatsen och kontrollera det.
    </p>
  </section>

  <section class="kort" aria-labelledby="tg-hur">
    <h2 id="tg-hur">Hur tillgänglig är webbplatsen?</h2>
    <p>
      Målet är att webbplatsen uppfyller standarden WCAG 2.1 på nivå AA, som lagen om tillgänglighet till digital
      offentlig service och den europeiska standarden EN 301 549 hänvisar till. Vi bedömer att den är delvis förenlig med
      standarden. De automatiska kontrollerna hittar inga fel på de sidor som kontrolleras, men webbplatsen har inte
      testats med skärmläsare, och några brister är kända. De står nedan.
    </p>
  </section>

  <section class="kort" aria-labelledby="tg-brister">
    <h2 id="tg-brister">Kända brister</h2>
    <ul data-testid="kanda-brister">
      <li>
        <strong>Värden i diagram nås bara med mus.</strong> I linje- och stapeldiagrammen visas det exakta värdet för
        en punkt när man pekar på den med musen, men inte med tangentbordet. Samma värden finns i en tabell bredvid
        diagrammet, under "Visa som tabell" eller valet Tabell.
      </li>
      <li>
        <strong>Inloggade vyer är inte kontrollerade.</strong> Redaktionens vyer för granskning och registrering ingår
        inte i de automatiska kontrollerna. De används bara av redaktionen.
      </li>
    </ul>

    <h3>Brister som har rättats</h3>
    <p>Vid bedömningen {{ datum(BEDOMNINGSDATUM) }} hittades och rättades följande:</p>
    <ul data-testid="rattade-brister">
      <li>
        Grå text, till exempel källrader, metadata och underrubriker i navigeringen, hade för låg kontrast i både
        ljust och mörkt läge.
      </li>
      <li>Sökrutans text i sidhuvudet hade för låg kontrast.</li>
      <li>Röd varningstext hade för låg kontrast i mörkt läge.</li>
      <li>Tabeller som är bredare än sidan gick inte att rulla i sidled med tangentbordet.</li>
      <li>Länkarna i diagrammet över ekonomiska flöden hade ett namn som inte stämde med texten som syns.</li>
      <li>Det fanns ingen länk för att hoppa förbi navigeringen till sidans innehåll.</li>
    </ul>
  </section>

  <section class="kort" aria-labelledby="tg-omfattas">
    <h2 id="tg-omfattas">Innehåll som inte omfattas</h2>
    <p>
      Kommunkollen länkar till Härnösands kommuns egna handlingar, som protokoll, budgetdokument och styrande dokument,
      och visar kopior av dem. Handlingarna är oftast PDF-filer som kommunen har tagit fram. Kommunkollen kan inte
      ändra dem, och de ingår inte i bedömningen. Det som plattformen har hämtat ur handlingarna, som beslut,
      voteringar och närvaro, visas som vanlig text och tabeller på webbplatsen.
    </p>
  </section>

  <section class="kort" aria-labelledby="tg-test">
    <h2 id="tg-test">Hur vi testat webbplatsen</h2>
    <ul>
      <li>
        <strong>Automatiskt med axe.</strong> Verktyget axe kontrollerar huvudvyerna mot WCAG 2.2 nivå AA, i både
        ljust och mörkt läge. Det är ett högre mål än WCAG 2.1 och tar bland annat med målstorleken: knappar, chips och
        andra klickbara mål är minst 24 × 24 pixlar eller har lika stort avstånd till nästa mål. Kontrollerna körs vid varje ändring av webbplatsen, och en ändring som ger ett fel
        kan inte publiceras. Huvudvyerna är startsidan före inloggningen, Översikt, Sammanträden, ett sammanträde, en paragraf, Sök, Ledamöter,
        Ekonomi, Kalender och sidorna under Om Kommunkollen, och dessutom Kommande ärenden, Statistik,
        Skatteunderlagsprognos och Ekonomiska flöden. Översikt kontrolleras också med vart och ett av högtidstemana,
        och Kalender i alla sina vyer och med detaljpanelen öppen, på dator och mobil. Målstorleken kontrolleras också i
        mobilbredd (390 pixlar) på Översikt, Sammanträden, ett sammanträde, en paragraf, Kalender och Nyheter.
      </li>
      <li>
        <strong>Manuellt med tangentbord.</strong> Vi har gått igenom sidorna med bara tangentbordet och kontrollerat
        att allt går att nå och att det syns var fokus är.
      </li>
      <li>
        <strong>Med skärmläsare.</strong> Webbplatsen har ännu inte testats med skärmläsare. Det kan därför
        finnas brister som vi inte känner till. Använder du skärmläsare och något inte fungerar får du gärna berätta det
        för oss, se Rapportera brister längre ned. Redogörelsen uppdateras när ett test är gjort.
      </li>
    </ul>
    <p>
      Senaste bedömning: <time :datetime="BEDOMNINGSDATUM" data-testid="bedomningsdatum">{{ datum(BEDOMNINGSDATUM) }}</time>
    </p>
  </section>

  <section class="kort" aria-labelledby="tg-rapportera">
    <h2 id="tg-rapportera">Rapportera brister</h2>
    <p>
      Om du hittar något på webbplatsen som du inte kan använda, eller som du tycker borde fungera bättre, vill vi
      gärna veta det. Skriv vad du försökte göra, på vilken sida och med vilket hjälpmedel om du använde något.
    </p>
    <p>
      E-post till redaktionen:
      <a v-if="epostIfylld" :href="`mailto:${u.epost}`">{{ u.epost }}</a>
      <Redaktionsuppgift v-else :varde="u.epost" />
    </p>
    <p>
      Eftersom lagen inte gäller Kommunkollen kan Digg inte pröva klagomål på webbplatsen. Vi svarar på det som kommer
      in, men lovar ingen tid för rättningar.
    </p>
  </section>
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
.kort h3 {
  margin: 20px 0 8px;
  font-size: 15px;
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
</style>
