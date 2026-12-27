<script setup lang="ts">
// Så lägger läsaren Kommunkollen på hemskärmen (#375). Avsnittet står alltid på Mitt konto, med stegen för iPhone och
// Android. Knappen visas bara när webbläsaren har en egen installationsfråga som går att öppna.
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { arInstallerad, installera, kanInstallera } from '../app-i-mobilen'

const installerad = arInstallerad()
const rubrik = ref<HTMLElement | null>(null)

// Från rutan på Översikten (/konto#konto-app): avsnittet ritas först när kontot har hämtats.
const route = useRoute()
onMounted(() => {
  if (route.hash !== '#konto-app') return
  rubrik.value?.scrollIntoView()
  rubrik.value?.focus({ preventScroll: true })
})

async function oppnaFragan() {
  // Knappen försvinner när frågan öppnas, eftersom den bara går att öppna en gång.
  await installera()
  rubrik.value?.focus({ preventScroll: true })
}
</script>

<template>
  <section class="kort" aria-labelledby="konto-app" data-testid="konto-app">
    <h2 id="konto-app" ref="rubrik" tabindex="-1">Kommunkollen som app</h2>
    <p>
      Du kan lägga Kommunkollen på mobilens hemskärm. Då får det en egen ikon och öppnas som en app. Appen är samma
      webbplats och behöver internet.
    </p>
    <p v-if="installerad" data-testid="app-installerad"><strong>Du använder appen nu.</strong></p>
    <button v-if="kanInstallera" type="button" class="knapp" data-testid="installera-app" @click="oppnaFragan">
      Installera appen
    </button>
    <div class="steg">
      <div>
        <h3>iPhone</h3>
        <ol>
          <li>Öppna Kommunkollen i Safari.</li>
          <li>Tryck på delningsknappen, en fyrkant med en pil uppåt. Syns den inte, tryck först på de tre prickarna.</li>
          <li>Välj <strong>Lägg till på hemskärmen</strong>. Du kan behöva rulla ner i listan.</li>
          <li>Finns valet <strong>Öppna som webbapp</strong> ska det vara på. Tryck på <strong>Lägg till</strong>.</li>
          <li>Öppna appen från hemskärmen och logga in en gång till.</li>
        </ol>
      </div>
      <div>
        <h3>Android</h3>
        <ol>
          <li>Öppna Kommunkollen i Chrome.</li>
          <li>Tryck på de tre prickarna uppe till höger.</li>
          <li>Välj <strong>Lägg till på startskärmen</strong> eller <strong>Installera app</strong>.</li>
          <li>Välj <strong>Installera</strong>.</li>
        </ol>
      </div>
    </div>
  </section>
</template>

<style scoped>
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
  max-width: 880px;
}
#konto-app:focus {
  outline: none;
}
p,
li {
  max-width: 72ch;
  line-height: 1.55;
}
.steg {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 32px;
  margin-top: 16px;
}
ol {
  margin: 8px 0 0;
  padding-left: 20px;
}
li + li {
  margin-top: 6px;
}
.knapp {
  font: inherit;
  font-weight: 600;
  min-height: 44px;
  padding: 10px 16px;
  border: 1px solid var(--accent);
  border-radius: var(--radius);
  background: var(--accent);
  color: var(--surface);
  cursor: pointer;
}
@media (max-width: 600px) {
  .kort {
    padding: 16px;
  }
  .steg {
    grid-template-columns: minmax(0, 1fr);
    gap: 16px;
  }
}
</style>
