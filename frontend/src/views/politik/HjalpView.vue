<script setup lang="ts">
// Användarmanualen för redaktionen (#241). Texten står i backend/app/manual/hjalp.md och hämtas från API:t, som
// bara ger den till redaktörer och utgivare (läsare får 403). Länkarna i texten till plattformens sidor öppnas i
// appen, utan att sidan laddas om.
import { computed, inject, onMounted, ref, type Ref } from 'vue'
import { useRouter } from 'vue-router'
import { EjBehorig, EjInloggad, hamtaHjalp, type Hjalp, type Jag } from '../../api'

const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const behorig = computed(() => !!jag.value?.roller.some((r) => r === 'redaktor' || r === 'utgivare'))
const router = useRouter()

const hjalp = ref<Hjalp | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)
const EJ_BEHORIG = 'Användarmanualen visas bara för redaktörer och utgivare.'

onMounted(async () => {
  if (!behorig.value) return void (laddar.value = false)
  try {
    hjalp.value = await hamtaHjalp()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof EjBehorig ? EJ_BEHORIG : e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
})

/** En länk i manualen till en sida i appen öppnas med routern. Ankare och nya flikar fungerar som vanligt. */
function klick(e: MouseEvent) {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
  const a = (e.target as HTMLElement).closest('a')
  const href = a?.getAttribute('href')
  if (!href || !href.startsWith('/') || href.startsWith('/api/')) return
  e.preventDefault()
  void router.push(href)
}
</script>

<template>
  <header class="vyhuvud">
    <h1>Användarmanual</h1>
    <p class="ingress">
      Hur redaktionen arbetar i Kommunkollen: rollerna, granskningsflödet, redaktionens sidor, inläsningen och
      datainsamlingen.
    </p>
  </header>

  <p v-if="!behorig" class="saknas" data-testid="ej-behorig">{{ EJ_BEHORIG }}</p>
  <p v-else-if="laddar" class="saknas">Hämtar användarmanualen …</p>
  <p v-else-if="fel" class="saknas fel" role="alert">{{ fel }}</p>
  <div v-else-if="hjalp" class="manual-layout">
    <nav class="innehall" aria-labelledby="innehall-rubrik">
      <h2 id="innehall-rubrik">Innehåll</h2>
      <ol>
        <li v-for="r in hjalp.innehall" :key="r.id">
          <a :href="`#${r.id}`">{{ r.rubrik }}</a>
        </li>
      </ol>
    </nav>
    <!-- Texten kommer från en fil i repot, inte från användare, och kan därför visas som HTML. -->
    <article class="kort manual" data-testid="manual" @click="klick" v-html="hjalp.html"></article>
  </div>
</template>

<style scoped>
.vyhuvud {
  margin-bottom: 24px;
}
.ingress {
  color: var(--ink-secondary);
  margin: 0;
  max-width: 70ch;
}
.saknas {
  color: var(--ink-secondary);
}
.fel {
  color: var(--status-critical);
}
.manual-layout {
  display: grid;
  grid-template-columns: minmax(0, 880px) 220px;
  gap: 32px;
  align-items: start;
}
.innehall {
  grid-column: 2;
  grid-row: 1;
  position: sticky;
  top: 16px;
  font-size: 13px;
}
.innehall h2 {
  font-size: 13px;
  color: var(--ink-secondary);
  margin: 0 0 8px;
}
.innehall ol {
  margin: 0;
  padding-left: 20px;
}
/* Målstorlek (#264): länkarna i innehållsförteckningen är 24 px höga. */
.innehall a {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
}
.kort {
  grid-column: 1;
  grid-row: 1;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  min-width: 0;
}
@media (max-width: 1100px) {
  .manual-layout {
    grid-template-columns: minmax(0, 1fr);
  }
  .innehall,
  .kort {
    grid-column: 1;
    grid-row: auto;
    position: static;
  }
}

/* Innehållet kommer från v-html och nås bara med :deep. */
.manual :deep(h2) {
  margin: 32px 0 12px;
  padding-top: 24px;
  border-top: 1px solid var(--line);
  scroll-margin-top: 16px;
}
.manual :deep(p:first-child) {
  margin-top: 0;
}
.manual :deep(h3) {
  margin: 20px 0 8px;
  font-size: 15px;
}
.manual :deep(p),
.manual :deep(li) {
  max-width: 72ch;
  line-height: 1.55;
}
.manual :deep(ul),
.manual :deep(ol) {
  padding-left: 22px;
}
.manual :deep(li + li) {
  margin-top: 6px;
}
.manual :deep(table) {
  border-collapse: collapse;
  font-size: 13px;
  width: 100%;
  margin: 12px 0 16px;
  display: block;
  overflow-x: auto;
}
.manual :deep(th),
.manual :deep(td) {
  padding: 6px 16px 6px 0;
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
}
.manual :deep(thead th) {
  color: var(--ink-secondary);
  font-weight: 600;
  white-space: nowrap;
}
.manual :deep(img) {
  display: block;
  max-width: 100%;
  height: auto;
  margin: 12px 0 16px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
}
.manual :deep(code) {
  font-size: 12px;
}
</style>
