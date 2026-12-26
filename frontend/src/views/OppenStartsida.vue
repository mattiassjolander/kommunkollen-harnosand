<script setup lang="ts">
// Den öppna startsidan (#367): visas för den som inte är inloggad när läsningen kräver inloggning, också på en
// djuplänk till en stängd sida. Den beskriver Kommunkollen och visar inga uppgifter ur protokollen. Google kräver att
// startsidan beskriver appen och länkar till integritetspolicyn för att visa appens namn i inloggningen (docs/drift.md).
// Det som sidan säger om vad som sparas ska stämma med IntegritetView.vue.
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import type { Inloggningsmetod } from '../api'
import Inloggningsval from '../components/Inloggningsval.vue'
import Redaktionsuppgift from '../components/Redaktionsuppgift.vue'
import { malEfterInloggning } from '../inloggning'
import { REDAKTIONSUPPGIFTER as u } from '../redaktionsuppgifter'

defineProps<{ metod: Inloggningsmetod }>()
const emit = defineEmits<{ inloggad: [] }>()
const route = useRoute()
const mal = computed(() => malEfterInloggning(route.fullPath))
</script>

<template>
  <figure class="platsbild">
    <img
      src="/platsvarumarke/kvall-i-harnosand.jpg"
      alt="Härnösand en vinterkväll, med upplysta hus och en bro som speglas i isen"
    />
    <figcaption>Foto: Härnösands platsvarumärke</figcaption>
  </figure>

  <div class="topp" data-testid="oppen-startsida">
    <div class="intro">
      <h1>Följ kommunpolitiken i Härnösand</h1>
      <p class="ingress">
        Kommunkollen visar vad som beslutas i Härnösands kommun, hur partierna och ledamöterna röstar och hur kommunens
        ekonomi utvecklas. Uppgifterna kommer ur kommunens egna handlingar och andra öppna källor.
      </p>
    </div>

    <section class="kort inloggning" aria-labelledby="start-logga-in">
      <h2 id="start-logga-in">Logga in för att läsa</h2>
      <p v-if="route.path !== '/'" data-testid="djuplank">
        Sidan du vill öppna kräver inloggning. Du kommer dit när du har loggat in.
      </p>
      <p v-if="metod.lasarkonton" data-testid="inloggningstext">
        Du loggar in med ditt Google-konto. Första gången får du ett läsarkonto.
      </p>
      <p v-else data-testid="inloggningstext">
        Du loggar in med ditt Google-konto. Just nu kan bara den som redan har ett konto logga in.
      </p>
      <Inloggningsval :metod="metod" :mal="mal" @inloggad="emit('inloggad')" />
      <p class="liten">
        Vi sparar din e-postadress och ditt namn från Google. Läs mer i
        <RouterLink to="/integritet">integritetspolicyn</RouterLink>.
      </p>
    </section>

    <div class="gora">
      <h2>Det här kan du göra</h2>
      <ul class="lista">
        <li>Läsa beslut, voteringar och reservationer från fullmäktige, styrelsen och nämnderna.</li>
        <li>Se kommande sammanträden och vilka ärenden som ska behandlas.</li>
        <li>Se de förtroendevaldas uppdrag och hur de har röstat.</li>
        <li>Jämföra partiernas budgetförslag sida vid sida.</li>
        <li>Följa kommunens ekonomi och jämföra Härnösand med andra kommuner.</li>
        <li>Följa nämnder och bevaka ärenden som du är intresserad av.</li>
      </ul>
    </div>
  </div>

  <div class="rutnat">
    <section class="kort" aria-labelledby="start-vem">
      <h2 id="start-vem">Vem står bakom?</h2>
      <p>
        Kommunkollen drivs av <Redaktionsuppgift :varde="u.organisation" /> och {{ u.uppdrag }}. Syftet är att de
        politiska besluten ska vara transparenta. Uppgifterna hämtas från kommunen och andra öppna källor, tolkas och
        görs sökbara.
      </p>
      <p>
        Sidan är inte en kanal för Härnösands kommun eller för något parti. Redaktionens partimedlemskap och politiska
        uppdrag redovisas öppet.
      </p>
      <p>
        <a :href="u.webbplats.url">Mer om {{ u.ansvarigUtgivare }} på {{ u.webbplats.namn }}</a>
      </p>
      <p><RouterLink to="/om">Mer om Kommunkollen och redaktionen</RouterLink></p>
    </section>
    <section class="kort" aria-labelledby="start-varfor">
      <h2 id="start-varfor">Varför behöver jag logga in?</h2>
      <p>
        Innehållet visas bara för den som är inloggad. Med ett konto kommer Kommunkollen också ihåg vilka nämnder du
        följer och vilka ärenden du bevakar, och visar vad som är nytt sedan du var här senast.
      </p>
    </section>
    <section class="kort" aria-labelledby="start-sparas">
      <h2 id="start-sparas">Vad sparas om mig?</h2>
      <p>
        Din e-postadress och ditt namn från Google, när du loggar in och senast var aktiv, och det du själv väljer att
        följa. Vi får aldrig ditt lösenord. Du kan när som helst ta bort ditt läsarkonto.
      </p>
      <p><RouterLink to="/integritet">Läs integritetspolicyn</RouterLink></p>
    </section>
  </div>
</template>

<style scoped>
.platsbild {
  position: relative;
  margin: 0 0 24px;
  height: 200px;
  overflow: hidden;
  border-radius: var(--radius);
}
.platsbild img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: 50% 40%;
  display: block;
}
.platsbild figcaption {
  position: absolute;
  right: 12px;
  bottom: 6px;
  color: #ffffff;
  font-size: 12px;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.7);
}
h1 {
  color: var(--accent);
}
.topp {
  display: grid;
  grid-template: 'intro logga-in' auto 'gora logga-in' 1fr / minmax(0, 1fr) 360px;
  gap: 24px 48px;
  align-items: start;
  margin-bottom: 32px;
}
.intro {
  grid-area: intro;
}
.gora {
  grid-area: gora;
}
.ingress {
  margin: 0;
  max-width: 65ch;
  font-size: 16px;
  color: var(--ink-secondary);
}
.lista {
  margin: 8px 0 0;
  padding-left: 20px;
  max-width: 65ch;
}
.lista li {
  margin-bottom: 6px;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
}
.kort p {
  margin: 8px 0 0;
}
.inloggning {
  grid-area: logga-in;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.inloggning p {
  margin: 0;
}
.liten {
  font-size: 13px;
  color: var(--ink-secondary);
}
.rutnat {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}
a {
  color: var(--accent);
}
@media (max-width: 900px) {
  .platsbild {
    height: 120px;
    margin-bottom: 16px;
  }
  .topp {
    grid-template: 'intro' 'logga-in' 'gora' / minmax(0, 1fr);
  }
  .rutnat {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
