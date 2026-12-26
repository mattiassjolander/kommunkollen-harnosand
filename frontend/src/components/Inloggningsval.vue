<script setup lang="ts">
// Knapparna för att logga in, beskeden efter en misslyckad inloggning och efter ett borttaget konto. Används av den
// öppna startsidan (#367) och av inloggningssidan, som visas när läsningen är öppen.
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { testinloggning, type Inloggningsmetod } from '../api'
import { malEfterInloggning } from '../inloggning'

const props = defineProps<{
  metod: Inloggningsmetod
  /** Sidan att komma till efter Google-inloggningen. Servern godtar bara en sökväg på den egna webbplatsen. */
  mal?: string
}>()
const emit = defineEmits<{ inloggad: [] }>()
const route = useRoute()
const router = useRouter()

const googleAdress = computed(
  () => '/api/auth/google/start' + (props.mal && props.mal !== '/' ? `?mal=${encodeURIComponent(props.mal)}` : ''),
)
const testroller = computed(() =>
  // Med öppen läsning finns inget skäl att logga in som läsare.
  [
    { roll: 'lasare', namn: 'läsare' },
    { roll: 'redaktor', namn: 'redaktör' },
    { roll: 'utgivare', namn: 'utgivare' },
  ].filter((r) => !(props.metod.anonym_lasning && r.roll === 'lasare')),
)
// Läsaren har tagit bort sitt konto på sidan Mitt konto (#306).
const kontoBorttaget = computed(() => route.query.konto === 'borttaget')

const felmeddelande = computed(() => {
  if (route.query.fel === 'ej-behorig')
    // Med läsarkonton släpps alla in vars e-postadress Google har bekräftat.
    return props.metod.lasarkonton
      ? 'Det gick inte att logga in, eftersom Google inte har bekräftat kontots e-postadress. Bekräfta adressen hos Google eller välj ett annat konto.'
      : 'Det Google-kontot har inte åtkomst till Kommunkollen. Just nu kan bara den som redan har ett konto logga in.'
  if (route.query.fel === 'inloggning-misslyckades') return 'Inloggningen misslyckades. Försök igen.'
  return null
})

async function loggaInSom(roll: string) {
  await testinloggning(roll)
  await router.replace(malEfterInloggning(route.fullPath))
  emit('inloggad')
}
</script>

<template>
  <div class="val">
    <p v-if="felmeddelande" class="fel" role="alert" data-testid="inloggningsfel">{{ felmeddelande }}</p>
    <p v-if="kontoBorttaget" class="text" role="status" data-testid="konto-borttaget">
      Ditt konto är borttaget, och allt som hörde till det.
    </p>

    <a v-if="metod.google" class="knapp primar" :href="googleAdress">Logga in med Google</a>
    <p v-else-if="!metod.test" class="text">Ingen inloggningsmetod är konfigurerad.</p>

    <div v-if="metod.test" class="test">
      <p class="testetikett">Testmiljö</p>
      <button v-for="r in testroller" :key="r.roll" class="knapp" type="button" @click="loggaInSom(r.roll)">
        Logga in som {{ r.namn }} (test)
      </button>
    </div>
  </div>
</template>

<style scoped>
.val {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.text {
  color: var(--ink-secondary);
  margin: 0;
}
.fel {
  margin: 0;
  color: var(--ink);
  border-left: 3px solid var(--status-critical);
  padding-left: 12px;
}
.knapp {
  display: block;
  text-align: center;
  padding: 10px 16px;
  border-radius: var(--radius);
  border: 1px solid var(--line-strong);
  background: var(--surface-raised);
  color: var(--ink);
  font: inherit;
  text-decoration: none;
  cursor: pointer;
}
.knapp:hover {
  background: var(--accent-wash);
}
.primar {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--surface-raised);
  font-weight: 600;
}
.primar:hover {
  background: var(--accent);
  opacity: 0.9;
}
.test {
  display: flex;
  flex-direction: column;
  gap: 8px;
  border-top: 1px solid var(--line);
  padding-top: 12px;
}
.testetikett {
  margin: 0;
  font-size: 12px;
  color: var(--ink-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
</style>
