<script setup lang="ts">
// Integritetspolicy (#198). Sidan beskriver vad webbplatsen faktiskt gör, inte vad den borde göra. Ändras något av
// detta ska sidan ändras samtidigt, och SENAST_ANDRAD uppdateras:
// - kakan kommunkollen_session (backend/app/main.py, SessionMiddleware) och nycklarna i localStorage
//   (Temavaljare.vue, hogtidstema.ts och app-i-mobilen.ts). frontend/e2e/integritet.spec.ts kontrollerar att listan stämmer.
// - det som den installerade appen sparar i enheten (#375, public/sw.js): bara sidan om att internet saknas och
//   filerna tema.js och fristaende.css som den behöver. frontend/e2e/app.spec.ts kontrollerar det.
// - serverloggen och lagringstiden (docker-compose.yaml, x-loggning, och log_format i nginx.conf). Sökorden:
//   nginx.conf, UtanSokfragor i backend/app/sokindex.py och frontend/e2e-nginx/sokord-i-loggen.spec.ts.
// - gränserna för inloggningsförsök (nginx.conf) och sökningar (sokindex.Fragegrans), som räknar per IP-adress i minnet.
// - inloggningsloggen (#227) och läsmarkeringen för Nytt sedan senast (#239, #258).
// - kontona, historiken över dem och Senast aktiv (#270, backend/app/konton.py).
// - läsarkontona (#306, LASARKONTON, backend/app/konton.py): vad som sparas, gallringen efter 12 månader och sidan
//   Mitt konto (KontoView.vue), där läsaren tar bort sitt konto.
// - följda organ och bevakade ärenden (#307, backend/app/lasarval.py): vad som sparas och att det raderas med kontot.
// - notisinställningarna (#308, backend/app/lasarval.py): de avstängda grupperna i Nytt sedan senast, som valen ovan.
// - notiserna till enheten (#376, backend/app/enhetsnotiser.py och src/enhetsnotiser.ts): vad som sparas på servern och i
//   webbläsaren, samtycket, när uppgifterna raderas och att notiserna går via webbläsarens tillverkare.
// - besöksstatistiken med Cloudflare Web Analytics (#242, nginx.conf och webbanalys.ts). Sidan säger om den är på,
//   utifrån markeringen som nginx lägger in när WEBBANALYS_TOKEN är satt.
// - personnumren som utelämnas ur kommunens dokument (#360, backend/app/utelamnanden.py).
// Personuppgiftsansvarig är den som driver plattformen (organisation). Den och e-posten kommer ur redaktionsuppgifter.ts.
import { computed } from 'vue'
import Redaktionsuppgift from '../components/Redaktionsuppgift.vue'
import { datum } from '../format'
import { arPlatshallare, REDAKTIONSUPPGIFTER as u } from '../redaktionsuppgifter'
import { webbanalysPa } from '../webbanalys'

const SENAST_ANDRAD = '2026-12-28'
const epostIfylld = computed(() => !arPlatshallare(u.epost))
const statistik = webbanalysPa()

/** Allt som webbplatsen sparar i webbläsaren. */
const LAGRING = [
  {
    namn: 'kommunkollen_session',
    typ: 'Kaka',
    syfte:
      'Håller dig inloggad, som läsare eller i redaktionen. Kakan innehåller namn, e-postadress och roller, ' +
      'signerade så att de inte går att ändra. Medan du loggar in innehåller den en engångskod och adressen till ' +
      'sidan du kommer till efteråt. Den sätts bara när du loggar in.',
    livslangd: '14 dagar efter senaste besöket, eller tills du loggar ut.',
  },
  {
    namn: 'kommunkollen-tema',
    typ: 'Lokal lagring',
    syfte: 'Ljust eller mörkt läge, om du själv har valt det med knappen i sidhuvudet.',
    livslangd: 'Tills du rensar webbläsarens lagring.',
  },
  {
    namn: 'kommunkollen-hogtidsteman',
    typ: 'Lokal lagring',
    syfte: 'Att du har stängt av högtidstemana.',
    livslangd: 'Tills du slår på temana igen eller rensar webbläsarens lagring.',
  },
  {
    namn: 'kommunkollen-appruta',
    typ: 'Lokal lagring',
    syfte: 'Att du har stängt rutan om Kommunkollen som app på Översikten.',
    livslangd: 'Tills du rensar webbläsarens lagring.',
  },
  {
    namn: 'kommunkollen-utan-internet',
    typ: 'Sparade filer, bara om du har installerat appen eller slagit på notiser',
    syfte: 'Sidan som visas när internet saknas, och filerna som ger den dess utseende och väljer ljust eller mörkt läge.',
    livslangd: 'Tills du tar bort appen, stänger av notiserna eller rensar webbläsarens lagring.',
  },
  {
    namn: 'sw.js',
    typ: 'Skript i webbläsaren (service worker), bara om du har installerat appen eller slagit på notiser',
    syfte: 'Visar notiserna, och sidan om att internet saknas. Med notiser sparar webbläsaren också enhetens notisadress.',
    livslangd: 'Tills du tar bort appen, stänger av notiserna eller rensar webbläsarens lagring.',
  },
]
</script>

<template>
  <h1>Integritetspolicy</h1>
  <p class="ingress" data-testid="integritet-ingress">
    Här står vilka personuppgifter Kommunkollen behandlar, varför vi gör det och vilka rättigheter du har. Kort sagt:
    <template v-if="statistik">
      vi räknar besök utan kakor och utan personuppgifter, vi har ingen spårning, och den enda kakan är
      inloggningskakan, som du bara får när du loggar in.
    </template>
    <template v-else>
      vi har ingen besöksstatistik och ingen spårning, och den enda kakan är inloggningskakan, som du bara får när du
      loggar in.
    </template>
  </p>

  <div class="avsnitt" data-testid="integritet-avsnitt">
    <section class="kort" aria-labelledby="ip-ansvarig">
      <h2 id="ip-ansvarig">Personuppgiftsansvarig</h2>
      <dl class="uppgifter">
        <dt>Driver plattformen</dt>
        <dd><Redaktionsuppgift :varde="u.organisation" /></dd>
        <dt>E-post</dt>
        <dd>
          <a v-if="epostIfylld" :href="`mailto:${u.epost}`">{{ u.epost }}</a>
          <Redaktionsuppgift v-else :varde="u.epost" />
        </dd>
      </dl>
      <p>
        Uppgifterna om de förtroendevalda kommer ur allmänna handlingar. När vi samlar dem och publicerar dem här är det
        ändå en egen behandling av personuppgifter. Personuppgiftsansvarig är den som driver plattformen. Den bestämmer
        hur uppgifterna behandlas och svarar för att det sker enligt dataskyddsförordningen (GDPR).
      </p>
    </section>

    <section class="kort" aria-labelledby="ip-uppgifter">
      <h2 id="ip-uppgifter">Vilka uppgifter vi behandlar</h2>
      <h3>Förtroendevalda</h3>
      <p>
        Namn, parti, uppdrag, närvaro, röster och motioner för de förtroendevalda i Härnösands kommun. Uppgifterna kommer
        ur kommunens protokoll, kallelser och andra allmänna handlingar som kommunen publicerar.
      </p>
      <h3>Andra personer i kommunens dokument</h3>
      <p>
        Protokollen och kommunens andra dokument kan också nämna andra personer, till exempel tjänstepersoner och den som
        har ansökt om ett tillstånd. Personnummer tar vi bort ur texterna och sökningen, och då står det [nummer
        utelämnat]. Det gäller också enskilda firmors organisationsnummer, som är ägarens personnummer. Det görs
        automatiskt, så ett felskrivet nummer kan missas. Hör av dig till redaktionen om du hittar ett. Kopiorna av
        kommunens PDF-filer är oförändrade.
      </p>
      <h3>Besökare</h3>
      <p>
        När du besöker webbplatsen skriver servern en logg över anropen. Den innehåller tid, IP-adress, vilken adress som
        efterfrågades, svarskoden, svarets storlek, vilken sida du kom från och vilken webbläsare du använder. Det du
        söker efter skrivs inte i loggen, eftersom vi tar bort den delen av adresserna. Vi använder loggen bara för drift och säkerhet och försöker aldrig ta reda på vem du är.
      </p>
      <p data-testid="granser">
        För att stoppa automatiska anrop räknar servern hur många inloggningsförsök och sökningar som kommer från samma
        IP-adress. Räkningen finns bara i serverns arbetsminne och sparas inte.
      </p>
      <h3 id="ip-lasarkonton">Läsare som loggar in</h3>
      <p>
        När läsningen kräver inloggning loggar varje läsare in med sitt Google-konto. Alla med ett Google-konto kan
        skaffa ett läsarkonto. Du får det första gången du loggar in.
      </p>
      <ul data-testid="lasarkonton">
        <li>
          För ditt läsarkonto sparar vi e-postadressen och namnet från Google-kontot, och när kontot skapades och när du
          senast loggade in (datum). Följer du nämnder, bevakar ärenden eller ändrar notisinställningarna sparas också
          de valen, se <a href="#ip-folj-och-bevaka">Följ nämnder, bevaka ärenden och notiser</a>. Slår du på notiser
          sparas enheten, se <a href="#ip-enhetsnotiser">Notiser till enheten</a>. Inget annat sparas om kontot.
        </li>
        <li>
          Redaktionen ser inte läsarnas e-postadresser eller val, bara hur många läsarkonton det finns. Utgivarna ser
          namnet från Google-kontot i inloggningsloggen, se nedan.
        </li>
        <li>
          Du tar själv bort ditt konto på sidan <RouterLink to="/konto">Mitt konto</RouterLink>. Då raderas kontot och
          allt som hör till det direkt, också läsmarkeringen, Senast aktiv, nämnderna du följer, ärendena du bevakar,
          dina notisinställningar och enheterna med notiser.
          Inloggningsloggen behåller sina rader med
          den pseudonyma koden, och de tas bort efter 3 månader som vanligt.
        </li>
        <li>Ett läsarkonto som inte har loggat in på 12 månader tas bort automatiskt, på samma sätt.</li>
      </ul>
      <h3>Redaktionen</h3>
      <p data-testid="redaktionen">
        När någon i redaktionen loggar in får vi namn och e-postadress från Google-kontot. E-postadressen avgör vilka
        roller personen har. Vem i redaktionen som har registrerat, godkänt, publicerat eller återkallat en uppgift
        sparas med uppgiften, med e-postadress. Bara redaktörer och utgivare ser den, inte läsarna.
        Inloggningarna sparas i en inloggningslogg, och när kontot senast var aktivt sparas också. Båda beskrivs nedan.
      </p>
      <h3 id="ip-konton">Kontona</h3>
      <ul data-testid="konton">
        <li>
          För redaktionens konton sparas e-postadress, namn och roller. Utgivarna i redaktionen lägger till, ändrar och
          tar bort kontona, och bara de ser listan över kontona. Läsarkontona beskrivs ovan.
        </li>
        <li>
          För redaktörer och utgivare sparas också partimedlemskap, politiska uppdrag och anställning eller uppdrag i
          kommunen. Det är deras jävsdeklaration, som visas öppet på Om-sidan med namn och roll men utan e-postadress.
        </li>
        <li>
          Varje ändring av ett konto sparas i en historik med vem som gjorde den, när och vad som ändrades, med namn och
          utan e-postadress.
        </li>
        <li>
          Ett konto som tas bort raderas. Historiken över redaktionens konton finns kvar, och det gör också
          e-postadressen vid de uppgifter som personen har arbetat med. Om läsarkonton skrivs ingen historik.
        </li>
      </ul>
      <h3>Den som kontaktar oss</h3>
      <p>Om du mejlar redaktionen får vi din e-postadress och det du skriver.</p>
    </section>

    <section class="kort" aria-labelledby="ip-andamal">
      <h2 id="ip-andamal">Varför vi behandlar uppgifterna</h2>
      <ul>
        <li>
          <strong>Förtroendevalda:</strong> för att visa vad som har beslutats i kommunen och hur de förtroendevalda har
          agerat, så att invånarna kan granska kommunpolitiken.
        </li>
        <li>
          <strong>Serverloggen:</strong> för att hitta fel och för att upptäcka och stoppa angrepp och överbelastning.
        </li>
        <li>
          <strong>Redaktionen:</strong> för att bara redaktionen ska kunna ändra uppgifter och för att det ska gå att
          följa vem som har gjort vad.
        </li>
        <li>
          <strong>Läsarkonton:</strong> för att du ska kunna logga in och läsa när läsningen kräver inloggning, och för
          att komma ihåg det du själv väljer, som läsmarkeringen för Nytt sedan senast, nämnderna du följer, ärendena du
          bevakar och dina notisinställningar.
        </li>
        <li>
          <strong>Notiser till enheten:</strong> för att skicka de notiser som du själv har slagit på.
        </li>
        <li><strong>Den som kontaktar oss:</strong> för att kunna svara och rätta fel.</li>
      </ul>
    </section>

    <section class="kort" aria-labelledby="ip-grund">
      <h2 id="ip-grund">Rättslig grund</h2>
      <p>
        Uppgifterna om de förtroendevalda behandlas för en uppgift av allmänt intresse, och för vårt och allmänhetens
        berättigade intresse av insyn i hur den offentliga makten utövas. Parti och röster visar politiska åsikter, som
        räknas som känsliga personuppgifter. Det är uppgifter som de förtroendevalda själva har offentliggjort i sitt
        uppdrag, och därför får de behandlas (dataskyddsförordningen artikel 9.2 e).
      </p>
      <p data-testid="journalistiska-andamal">
        Kommunkollen söker utgivningsbevis hos Mediemyndigheten. Med utgivningsbevis gäller dessutom undantaget för journalistiska ändamål:
        dataskyddsförordningen tillämpas inte i den utsträckning den skulle strida mot yttrandefrihetsgrundlagen
        (dataskyddslagen 1 kap. 7 §).
      </p>
      <p>Serverloggen, redaktionens uppgifter och mejl till redaktionen behandlas med stöd av berättigat intresse.</p>
      <p data-testid="lasarkonton-grund">
        Läsarkontona behandlas med stöd av avtal: du ber om tjänsten när du loggar in, och uppgifterna behövs för att
        ge dig den (dataskyddsförordningen artikel 6.1 b).
      </p>
      <p data-testid="enhetsnotiser-grund">
        Notiserna till enheten bygger på ditt samtycke (artikel 6.1 a), som du ger när du slår på dem. Du tar tillbaka det
        när du vill genom att stänga av dem på sidan <RouterLink to="/konto">Mitt konto</RouterLink>.
      </p>
    </section>

    <section class="kort" aria-labelledby="ip-google">
      <h2 id="ip-google">Inloggning med Google</h2>
      <p>
        Redaktionen loggar in med sina Google-konton. När läsningen kräver inloggning loggar också läsarna in med sina
        Google-konton. Annars behöver du inte logga in som läsare. Google ser då att du loggar in på Kommunkollen och
        skickar namn och e-postadress till oss. Vi får aldrig
        lösenordet. Google behandlar uppgifterna enligt
        <a href="https://policies.google.com/privacy?hl=sv">Googles integritetspolicy</a>.
      </p>
    </section>

    <section class="kort" aria-labelledby="ip-inloggningslogg">
      <h2 id="ip-inloggningslogg">Inloggningsloggen</h2>
      <p>För att det ska gå att se vem som har loggat in sparar vi en inloggningslogg.</p>
      <ul data-testid="inloggningslogg">
        <li>
          För en lyckad inloggning sparas tid, namnet från Google-kontot, en pseudonym kod, rollerna och hur personen
          loggade in.
        </li>
        <li>
          Den pseudonyma koden räknas fram ur e-postadressen med en hemlig nyckel på servern. Koden visar att två
          inloggningar gäller samma konto, men e-postadressen går inte att läsa ut ur den.
        </li>
        <li>För ett nekat försök sparas bara tid och skäl.</li>
        <li>E-postadress, IP-adress och webbläsare sparas aldrig i inloggningsloggen.</li>
        <li>Posterna tas bort automatiskt efter 3 månader.</li>
        <li>Bara utgivarna i redaktionen kan se loggen.</li>
      </ul>
      <p>Vi sparar också när ett konto senast var aktivt.</p>
      <ul data-testid="senast-aktiv">
        <li>
          När den som är inloggad använder plattformen sparar vi tiden, högst en gång per 5 minuter, med kontots
          pseudonyma kod. Vilka sidor du har besökt eller vad du har gjort sparas aldrig, bara tidpunkten.
        </li>
        <li>Tiden tas bort automatiskt efter 3 månader, och direkt när kontot tas bort.</li>
        <li>Bara utgivarna i redaktionen kan se den.</li>
      </ul>
    </section>

    <section class="kort" aria-labelledby="ip-nytt-sedan-senast">
      <h2 id="ip-nytt-sedan-senast">Nytt sedan senast</h2>
      <p>
        Den som är inloggad ser via notisikonen i sidhuvudet det som är nytt sedan förra inloggningen. Tiden för förra inloggningen tas ur
        inloggningsloggen.
      </p>
      <ul data-testid="lasmarkering">
        <li>
          När du klickar <em>Rensa alla</em> sparar vi en läsmarkering på servern: tiden och kontots pseudonyma kod,
          samma kod som i inloggningsloggen. Ingenting sparas i webbläsaren.
        </li>
        <li>Läsmarkeringen tas bort automatiskt efter 3 månader, och direkt när kontot tas bort.</li>
        <li>
          Notisikonen finns bara här på webbplatsen. Påminnelser i mobilen eller datorn är en egen sak, se
          <a href="#ip-enhetsnotiser">Notiser till enheten</a>. Vi skickar ingen e-post, och det finns ingen personlig
          kalenderlänk.
        </li>
      </ul>
    </section>

    <section class="kort" aria-labelledby="ip-folj-och-bevaka">
      <h2 id="ip-folj-och-bevaka">Följ nämnder, bevaka ärenden och notiser</h2>
      <p>
        På sidan <RouterLink to="/konto">Mitt konto</RouterLink> kan den som är inloggad välja vilka nämnder och andra
        organ som ska visas, se de ärenden som den bevakar och välja vad som räknas som nytt i notisikonen. Det gäller
        läsare och redaktionen.
      </p>
      <ul data-testid="folj-och-bevaka">
        <li>
          Vi sparar organen du följer, diarienumren för ärendena du bevakar och de grupper i Nytt sedan senast som du har
          stängt av, med kontots pseudonyma kod, samma kod som i inloggningsloggen. Har du inte stängt av något sparas
          inget om notiserna. Ingen e-postadress och ingen tidpunkt sparas med valen, och ingenting sparas i
          webbläsaren. <em>Visa allt</em> gäller bara för stunden och sparas inte.
        </li>
        <li>Redaktionen ser inte dina val, och de skrivs inte i någon logg.</li>
        <li>
          Det går inte att bevaka partier eller enskilda politiker. Det skulle kunna avslöja en politisk åsikt, som är en
          känslig personuppgift.
        </li>
        <li>
          Valen raderas direkt när kontot tas bort, också när ett läsarkonto tas bort automatiskt efter 12 månader utan
          inloggning. Du kan när som helst ändra dem, sluta bevaka ett ärende eller slå på notiserna igen på sidan Mitt
          konto.
        </li>
      </ul>
    </section>

    <section class="kort" aria-labelledby="ip-enhetsnotiser">
      <h2 id="ip-enhetsnotiser">Notiser till enheten</h2>
      <p>
        På sidan <RouterLink to="/konto">Mitt konto</RouterLink> kan den som är inloggad slå på notiser i mobilen eller
        datorn: en påminnelse dagen före sammanträden i de organ som den följer, nya kallelser i de organen och nytt i
        bevakade ärenden. Notiserna är avstängda tills du själv slår på dem,
        enhet för enhet.
      </p>
      <ul data-testid="enhetsnotiser-policy">
        <li>
          När du slår på dem sparar vi enhetens notisadress, två krypteringsnycklar och tiden, med kontots pseudonyma kod
          och aldrig med e-postadressen. Vi sparar också vilka sorters notiser du har valt och när du ändrade valet, så
          att du bara får det som är nytt därefter. I 7 dagar sparar vi att en notis har skickats till enheten och vilka
          sammanträden som stod i påminnelsen, så att du inte får samma två gånger och kan få en rättelse. Uppgifterna skrivs inte i någon logg, och redaktionen ser dem inte.
        </li>
        <li>
          Notisen går via webbläsarens tillverkare, till exempel Apple, Google, Microsoft eller Mozilla. Tillverkaren ser
          att enheten får en notis från Kommunkollen och när, men inte texten, som är krypterad. Tillverkaren kan finnas
          utanför EU, till exempel i USA.
        </li>
        <li>
          I notisen kan organ, dagar och tider stå. Texten kan synas på låst skärm. Vid nytt i ett bevakat ärende står
          varken ärendets rubrik eller diarienummer i texten.
        </li>
        <li>
          Uppgifterna raderas när du stänger av notiserna, väljer <em>Logga ut</em> på enheten eller tar bort kontot, när
          kontot tas bort automatiskt och när tillverkaren meddelar att adressen inte gäller längre. Valet av sorter finns
          kvar tills kontot tas bort.
        </li>
        <li>
          Går inloggningen ut av sig själv fortsätter notiserna. På sidan Mitt konto ser du hur många enheter som har
          notiser och kan stänga av dem på alla samtidigt.
        </li>
      </ul>
    </section>

    <section class="kort" aria-labelledby="ip-lagringstid">
      <h2 id="ip-lagringstid">Hur länge vi sparar uppgifterna</h2>
      <dl class="uppgifter">
        <dt>Serverloggen</dt>
        <dd data-testid="serverlogg-lagringstid">
          Ungefär 14 dagar. Loggen har en största storlek, som räcker till ungefär 14 dagars trafik. När den är full tas
          de äldsta raderna bort. Hela loggen tas också bort varje gång webbplatsen uppdateras.
        </dd>
        <dt>Inloggningsloggen</dt>
        <dd>3 månader.</dd>
        <dt>Läsmarkeringen för Nytt sedan senast</dt>
        <dd>3 månader, eller tills kontot tas bort.</dd>
        <dt>Senast aktiv</dt>
        <dd>3 månader, eller tills kontot tas bort.</dd>
        <dt>Följda organ, bevakade ärenden och notisinställningar</dt>
        <dd data-testid="val-lagringstid">Tills du ändrar dem eller kontot tas bort.</dd>
        <dt>Enheterna med notiser</dt>
        <dd data-testid="enhetsnotiser-lagringstid">
          Tills du stänger av notiserna, loggar ut på enheten eller kontot tas bort. Uppgiften om att en notis har
          skickats sparas i 7 dagar. Valet av sorter sparas så länge kontot finns.
        </dd>
        <dt>Läsarkontona</dt>
        <dd data-testid="lasarkonto-lagringstid">
          Tills du tar bort kontot på sidan Mitt konto, eller 12 månader efter din senaste inloggning.
        </dd>
        <dt>Redaktionens konton</dt>
        <dd>Tills kontot tas bort.</dd>
        <dt>Historiken över kontona</dt>
        <dd>Utan tidsgräns, eftersom den visar vem som har haft vilken behörighet. Den har inga e-postadresser.</dd>
        <dt>Inloggningskakan</dt>
        <dd>14 dagar efter senaste besöket, eller tills du loggar ut.</dd>
        <dt>Förtroendevalda</dt>
        <dd>
          Utan tidsgräns, eftersom uppgifterna visar vad som har beslutats. Det gäller också uppgiften om vem i
          redaktionen som har ändrat något, med e-postadress, även när kontot har tagits bort.
        </dd>
        <dt>Mejl till redaktionen</dt>
        <dd>Så länge vi behöver dem för att hantera det du skriver om.</dd>
      </dl>
    </section>

    <section class="kort" aria-labelledby="ip-kakor">
      <h2 id="ip-kakor">Kakor och lagring</h2>
      <p>
        Kommunkollen sätter bara en kaka, inloggningskakan, och bara när du loggar in, som läsare eller i redaktionen. Dessutom sparas tre val i
        webbläsarens lokala lagring (localStorage), men bara om du själv gör dem. Den lokala lagringen skickas aldrig till
        servern.
      </p>
      <div class="tabellram" tabindex="0" role="region" aria-labelledby="ip-kakor">
        <table class="tabell" data-testid="lagring">
          <thead>
            <tr>
              <th scope="col">Namn</th>
              <th scope="col">Typ</th>
              <th scope="col">Syfte</th>
              <th scope="col">Livslängd</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="l in LAGRING" :key="l.namn" data-testid="lagringspost" :data-namn="l.namn">
              <th scope="row"><code>{{ l.namn }}</code></th>
              <td>{{ l.typ }}</td>
              <td>{{ l.syfte }}</td>
              <td>{{ l.livslangd }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p data-testid="appen-sparar">
        Du kan installera Kommunkollen som app i mobilen. Appen är samma webbplats och använder samma slags kaka och
        lagring. Dessutom sparar den en sida som säger att internet saknas. Appen sparar inget innehåll från
        Kommunkollen i din enhet: inga sidor, inga uppgifter och inga dokument.
      </p>
      <p>
        Kakan, valen och appens sida behövs för funktioner som du själv har valt att använda. Därför frågar vi inte om samtycke (lagen
        om elektronisk kommunikation 9 kap. 28 §). Undantaget är notiserna, som du samtycker till när du slår på dem.
      </p>
      <p v-if="statistik" data-testid="ingen-sparning">
        Besöksstatistiken sätter ingen kaka och sparar inget i webbläsaren, se nedan. Vi har inga annonser och ingen
        spårning. Utöver statistikskriptet hämtar sidan inget från andra webbplatser, och typsnitten ligger på vår egen
        server.
      </p>
      <p v-else data-testid="ingen-sparning">
        Vi har ingen besöksstatistik, inga annonser och ingen spårning. Sidan hämtar inget från andra webbplatser, och
        typsnitten ligger på vår egen server.
      </p>
    </section>

    <section class="kort" aria-labelledby="ip-statistik" data-testid="besoksstatistik">
      <h2 id="ip-statistik">Besöksstatistik</h2>
      <p v-if="statistik" data-testid="statistik-status">
        Vi räknar besöken med <strong>Cloudflare Web Analytics</strong> för att se hur webbplatsen används: hur många
        sidor som visas, vilka sidor som är populära och från vilka webbplatser besökarna kommer.
      </p>
      <p v-else data-testid="statistik-status">
        Besöksstatistiken är avstängd just nu, och sidan hämtar inget skript för den. Om vi slår på den används
        <strong>Cloudflare Web Analytics</strong>, och då gäller det som står här.
      </p>
      <ul data-testid="statistik-villkor">
        <li>
          Ett litet skript från Cloudflare skickar vid varje sidvisning adressen till sidan, sidan du kom från, vilken typ
          av webbläsare och enhet du använder och hur snabbt sidan laddades.
        </li>
        <li>
          Skriptet sätter inga kakor och sparar inget i webbläsaren. Det känner inte igen dig vid nästa besök och följer
          dig inte mellan webbplatser.
        </li>
        <li>
          Statistiken innehåller inga personuppgifter. Cloudflare sparar inte din IP-adress för statistiken, och vi ser
          bara summor, aldrig enskilda besök.
        </li>
        <li>Sidorna för redaktionen (under /redaktion) räknas inte.</li>
        <li>
          Statistiken finns hos Cloudflare, som behandlar den enligt
          <a href="https://www.cloudflare.com/privacypolicy/">Cloudflares integritetspolicy</a>. Se också Vilka som får
          del av uppgifterna nedan.
        </li>
      </ul>
      <p>
        Statistiken sparar inget i din webbläsare och innehåller inga personuppgifter. Därför frågar vi inte om samtycke.
        Om du blockerar skriptet, till exempel med en annonsblockerare, fungerar webbplatsen som vanligt.
      </p>
    </section>

    <section class="kort" aria-labelledby="ip-mottagare">
      <h2 id="ip-mottagare">Vilka som får del av uppgifterna</h2>
      <ul>
        <li>
          <strong>Cloudflare</strong> förmedlar trafiken mellan dig och vår server och skyddar den mot angrepp. Cloudflare
          ser därför din IP-adress och vilken sida du besöker. Cloudflare är ett amerikanskt företag, och uppgifterna
          kan föras över till USA enligt EU:s ramverk för dataskydd mellan EU och USA (Data Privacy Framework).
          <template v-if="statistik">Cloudflare tar också emot besöksstatistiken, se ovan.</template>
        </li>
        <li><strong>Google</strong> får veta när någon loggar in, se ovan.</li>
        <li>
          <strong>Webbläsarens tillverkare</strong> förmedlar notiserna, om du har slagit på dem, se
          <a href="#ip-enhetsnotiser">Notiser till enheten</a>.
        </li>
        <li>Allt annat finns bara på vår egen server. Vi säljer inga uppgifter och lämnar inte ut dem till någon annan.</li>
      </ul>
    </section>

    <section class="kort" aria-labelledby="ip-rattigheter">
      <h2 id="ip-rattigheter">Dina rättigheter</h2>
      <p>
        Du har rätt att få veta vilka uppgifter vi har om dig, att få fel rättade och att invända mot behandlingen. I
        vissa fall har du också rätt att få uppgifter raderade eller att begränsa hur de används. Kontakta redaktionen
        på e-postadressen ovan.
      </p>
      <p>
        Uppgifter ur protokollen rättas om de inte stämmer med protokollet, enligt
        <RouterLink to="/om">rättelsepolicyn</RouterLink>. Om du vill att en uppgift som stämmer ska tas bort, väger vi
        det mot allmänhetens intresse av insyn. Raderna i serverloggen kan vi oftast inte koppla till dig, eftersom vi
        inte vet vilken IP-adress du hade.
      </p>
      <p data-testid="ta-bort-konto">
        Ditt läsarkonto tar du bort själv på sidan <RouterLink to="/konto">Mitt konto</RouterLink>, utan att kontakta
        oss.
      </p>
      <p data-testid="imy">
        Om du tycker att vi behandlar dina uppgifter fel kan du klaga hos Integritetsskyddsmyndigheten,
        <a href="https://www.imy.se/">IMY</a>.
      </p>
    </section>

    <section class="kort" aria-labelledby="ip-andringar">
      <h2 id="ip-andringar">Ändringar</h2>
      <p>
        Om vi ändrar hur vi behandlar personuppgifter, till exempel med en ny kaka eller ett nytt verktyg, ändrar vi den
        här sidan först.
      </p>
      <p>
        Senast ändrad: <time :datetime="SENAST_ANDRAD" data-testid="senast-andrad">{{ datum(SENAST_ANDRAD) }}</time>
      </p>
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
.kort h3 {
  margin: 20px 0 8px;
  font-size: 15px;
}
.kort h2 + h3 {
  margin-top: 0;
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
  max-width: 64ch;
  line-height: 1.55;
}
.tabellram {
  overflow-x: auto;
  margin: 16px 0;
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
  line-height: 1.5;
}
.tabell thead th {
  color: var(--ink-secondary);
  font-weight: 600;
}
.tabell tbody th {
  font-weight: 400;
  white-space: nowrap;
}
@media (max-width: 600px) {
  .kort {
    padding: 16px;
  }
  .uppgifter {
    grid-template-columns: 1fr;
    gap: 4px;
  }
  .uppgifter dd {
    margin-bottom: 8px;
  }
}
</style>
