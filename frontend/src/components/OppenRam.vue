<script setup lang="ts">
// Ramen för den som inte är inloggad när läsningen kräver inloggning (#367): den öppna startsidan, Om, Integritet och
// Tillgänglighet. Den hämtar inget från API:t och har ingen sökruta, statusrad eller meny, eftersom de är stängda.
import { useRoute } from 'vue-router'
import { LANKRAD } from '../navigering'
import Temavaljare from './Temavaljare.vue'

defineProps<{ startsida: boolean }>()
const route = useRoute()
</script>

<template>
  <div class="oppen-ram">
    <a class="hoppa" href="#innehall">Hoppa till innehållet</a>
    <header class="sidhuvud">
      <div class="bredd rad">
        <RouterLink to="/" class="namn">Kommunkollen Härnösand</RouterLink>
        <RouterLink v-if="!startsida" to="/" class="logga-in" data-testid="till-inloggningen">Logga in</RouterLink>
        <Temavaljare />
      </div>
    </header>
    <main id="innehall" class="bredd innehall" tabindex="-1">
      <slot />
    </main>
    <footer class="sidfot">
      <div class="bredd fotrad">
        <p>Oberoende granskning. Inte en kanal för Härnösands kommun.</p>
        <nav aria-label="Om webbplatsen" data-testid="lankrad">
          <ul>
            <li v-for="l in LANKRAD" :key="l.till">
              <RouterLink :to="l.till" :aria-current="route.path === l.till ? 'page' : undefined">{{ l.namn }}</RouterLink>
            </li>
          </ul>
        </nav>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.oppen-ram {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
.bredd {
  width: 100%;
  max-width: 1120px;
  margin: 0 auto;
  padding-left: 48px;
  padding-right: 48px;
}
.sidhuvud {
  background: var(--sidhuvud);
  color: var(--sidhuvud-ink);
}
.rad {
  display: flex;
  align-items: center;
  gap: 16px;
  padding-top: 12px;
  padding-bottom: 12px;
}
.namn {
  margin-right: auto;
  font-size: 16px;
  font-weight: 600;
  color: inherit;
  text-decoration: none;
}
.logga-in {
  display: inline-flex;
  align-items: center;
  min-height: 36px;
  padding: 0 12px;
  border: 1px solid currentColor;
  border-radius: var(--radius);
  color: inherit;
  text-decoration: none;
  white-space: nowrap;
}
.logga-in:hover {
  background: rgba(255, 255, 255, 0.12);
}
.sidhuvud a:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: 2px;
}
.innehall {
  flex: 1;
  padding-top: 32px;
  padding-bottom: 32px;
}
.innehall:focus {
  outline: none;
}
.sidfot {
  border-top: 1px solid var(--line);
  font-size: 13px;
  color: var(--ink-secondary);
}
.fotrad {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px 24px;
  padding-top: 16px;
  padding-bottom: 24px;
}
.fotrad p {
  margin: 0;
}
.fotrad ul {
  display: flex;
  gap: 16px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.fotrad a {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  color: var(--accent);
}
.hoppa {
  position: absolute;
  left: 8px;
  top: -48px;
  z-index: 100;
  padding: 8px 12px;
  background: var(--surface-raised);
  color: var(--accent);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
}
.hoppa:focus {
  top: 8px;
}
@media (max-width: 900px) {
  .bredd {
    padding-left: 16px;
    padding-right: 16px;
  }
  .innehall {
    padding-top: 16px;
    padding-bottom: 24px;
  }
  .logga-in,
  .namn {
    min-height: 44px;
    display: inline-flex;
    align-items: center;
  }
}
</style>
