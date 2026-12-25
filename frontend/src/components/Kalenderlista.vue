<script setup lang="ts">
// Kalenderns lista (#269) med flikarna Kommande och Tidigare. Tidigare sammanträden står med de senaste först och
// visas i block om 20. Ett valt sammanträde (`?sammantrade=id`) markeras och visas även om det ligger längre bak.
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import type { Kalenderhandelse } from '../api'
import { sammantradesdatum } from '../format'
import { installt, manadsnamn, tidstext } from '../kalender'
import { organfarg } from '../organ'

const props = defineProps<{
  kommande: Kalenderhandelse[]
  tidigare: Kalenderhandelse[]
  flik: 'kommande' | 'tidigare'
  valt: number | null
  idag: string
}>()
const emit = defineEmits<{ flik: [flik: 'kommande' | 'tidigare'] }>()

const BLOCK = 20
const antal = ref(BLOCK)
watch(
  () => [props.valt, props.tidigare] as const,
  ([id, lista]) => {
    const i = lista.findIndex((h) => h.id === id)
    if (i >= antal.value) antal.value = Math.ceil((i + 1) / BLOCK) * BLOCK
  },
  { immediate: true },
)
const visade = computed(() => (props.flik === 'kommande' ? props.kommande : props.tidigare.slice(0, antal.value)))

function perManad(lista: Kalenderhandelse[]): [string, Kalenderhandelse[]][] {
  const m = new Map<string, Kalenderhandelse[]>()
  for (const h of lista) m.set(h.datum.slice(0, 7), [...(m.get(h.datum.slice(0, 7)) ?? []), h])
  return [...m.entries()]
}

const STATUS: Record<Kalenderhandelse['status'], string> = {
  planerat: 'Planerat',
  installt: 'Inställt',
  borttaget: 'Borttaget ur planen',
  hallet: 'Hållet',
}
function storlek(byte: number): string {
  return byte >= 1_000_000 ? `${(byte / 1_000_000).toFixed(0)} MB` : `${Math.max(1, Math.round(byte / 1_000))} kB`
}

// Flikarna: piltangenterna flyttar mellan dem (WAI-ARIA, Tabs).
const FLIKAR = [
  { id: 'kommande', namn: 'Kommande' },
  { id: 'tidigare', namn: 'Tidigare' },
] as const
function pil(e: KeyboardEvent) {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return
  e.preventDefault()
  const nasta = (e.target as HTMLElement).id === 'flik-kommande' ? 'tidigare' : 'kommande'
  const mal = e.key === 'Home' ? 'kommande' : e.key === 'End' ? 'tidigare' : nasta
  emit('flik', mal)
  nextTick(() => document.getElementById(`flik-${mal}`)?.focus())
}

async function visaValt() {
  if (props.valt === null) return
  await nextTick()
  document.getElementById(`sammantrade-${props.valt}`)?.scrollIntoView({ block: 'center' })
}
onMounted(visaValt)
watch(() => props.valt, visaValt)
</script>

<template>
  <div class="flikar" role="tablist" aria-label="Sammanträden" @keydown="pil">
    <button
      v-for="f in FLIKAR"
      :id="`flik-${f.id}`"
      :key="f.id"
      type="button"
      role="tab"
      :aria-selected="flik === f.id"
      :aria-controls="`flikpanel-${f.id}`"
      :tabindex="flik === f.id ? 0 : -1"
      :data-testid="`flik-${f.id}`"
      @click="emit('flik', f.id)"
    >
      {{ f.namn }} <span class="antal">({{ f.id === 'kommande' ? kommande.length : tidigare.length }})</span>
    </button>
  </div>

  <div :id="`flikpanel-${flik}`" role="tabpanel" :aria-labelledby="`flik-${flik}`" class="flikpanel">
    <p v-if="flik === 'tidigare'" class="anteckning">Sammanträdena under de senaste 12 månaderna, de senaste först.</p>
    <p v-if="!visade.length" class="saknas">
      {{ flik === 'kommande' ? 'Inga kommande sammanträden finns i planerna.' : 'Inga tidigare sammanträden.' }}
    </p>
    <div v-for="[m, lista] in perManad(visade)" :key="m" class="manadsgrupp">
      <h2>{{ manadsnamn(`${m}-01`) }}</h2>
      <ul class="lista" :data-testid="flik">
        <li
          v-for="h in lista"
          :id="`sammantrade-${h.id}`"
          :key="h.id"
          class="handelse"
          :class="{ installt: installt(h), vald: h.id === valt }"
          data-testid="kalenderhandelse"
          :data-organ="h.organ.id"
          :data-datum="h.datum"
          :data-status="h.status"
        >
          <div class="nar">
            <span class="datum">{{ sammantradesdatum(h.datum) }}</span>
            <span class="tid">{{ tidstext(h) }}</span>
          </div>
          <div class="vad">
            <strong class="organnamn" :style="{ '--organ': organfarg(h.organ.id) }">{{ h.organ.namn }}</strong>
            <span v-if="installt(h)" class="statusetikett">{{ STATUS[h.status] }}</span>
            <span v-if="h.plats && !installt(h)" class="plats" data-testid="plats" :data-kalla="h.plats_kalla">
              {{ h.plats }}<template v-if="h.plats_antagen"> (enligt senaste protokollet)</template>
              <template v-else-if="h.plats_kalla === 'kallelse'"> (enligt kallelsen)</template>
            </span>
            <RouterLink
              v-if="h.beslut"
              class="beslutskalla"
              data-testid="enligt-beslut"
              :to="`/politik/sammantraden/${h.beslut.sammantrade_id}/paragraf/${h.beslut.paragraf}`"
            >
              Enligt beslut i protokollet ({{ h.beslut.organ.namn.toLowerCase() }} {{ h.beslut.datum }} §
              {{ h.beslut.paragraf }})
            </RouterLink>
          </div>
          <div class="lankar">
            <RouterLink v-if="h.protokoll" :to="`/politik/sammantraden/${h.id}`">Protokoll</RouterLink>
            <span v-else-if="flik === 'tidigare' && !installt(h)" class="anteckning">
              Protokollet finns inte i Kommunkollen än
            </span>
            <!-- Före protokollet: sammanträdets sida med kallelsens ärenden (#314). -->
            <RouterLink
              v-if="!h.protokoll && h.kallelsens_punkter"
              :to="`/politik/sammantraden/${h.id}`"
              data-testid="kallelsens-arenden"
            >
              Ärendena enligt kallelsen
            </RouterLink>
            <a v-if="h.kallelse" :href="h.kallelse.url" rel="noopener" data-testid="kallelse">
              {{ h.kallelse.typ === 'kungorelse' ? 'Kungörelse' : 'Kallelse' }}
            </a>
            <template v-if="flik === 'kommande'">
              <a v-for="x in h.handlingar" :key="x.url" :href="x.url" rel="noopener" data-testid="handlingar">
                Handlingar<template v-if="x.storlek"> ({{ storlek(x.storlek) }})</template>
              </a>
            </template>
            <a
              v-if="h.webbsandning && (flik === 'kommande' || h.webbsandning.inspelning)"
              :href="h.webbsandning.url"
              rel="noopener"
              data-testid="webbsandning"
            >
              {{ h.webbsandning.inspelning ? 'Inspelning' : 'Webb-tv' }}
            </a>
            <a
              v-if="!installt(h) && flik === 'kommande'"
              :href="`/kalender/sammantraden/${h.id}.ics`"
              :download="`${h.organ.flode ?? h.organ.id.toLowerCase()}-${h.datum}.ics`"
              data-testid="ladda-ner-ics"
            >
              Lägg till i kalendern
            </a>
          </div>
        </li>
      </ul>
    </div>
    <button
      v-if="flik === 'tidigare' && antal < tidigare.length"
      type="button"
      class="knapp fler"
      data-testid="visa-fler"
      @click="antal += BLOCK"
    >
      Visa {{ Math.min(BLOCK, tidigare.length - antal) }} till
    </button>
  </div>
</template>

<style scoped>
.flikar {
  display: flex;
  gap: 4px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 8px;
}
.flikar button {
  font: inherit;
  font-size: 14px;
  padding: 8px 14px;
  border: none;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  background: none;
  color: var(--ink-secondary);
  cursor: pointer;
}
.flikar button[aria-selected='true'] {
  color: var(--ink);
  font-weight: 600;
  border-bottom-color: var(--accent);
}
.antal {
  font-weight: 400;
  color: var(--ink-muted);
}
.manadsgrupp h2 {
  font-size: 14px;
  color: var(--ink-secondary);
  margin: 16px 0 6px;
}
.lista {
  list-style: none;
  margin: 0;
  padding: 0;
}
.handelse {
  display: grid;
  grid-template-columns: 240px 1fr auto;
  gap: 12px;
  padding: 10px 8px;
  border-bottom: 1px solid var(--line);
  font-size: 14px;
}
.handelse.vald {
  background: var(--accent-wash);
}
.nar,
.vad {
  display: flex;
  flex-direction: column;
}
.tid,
.plats {
  color: var(--ink-secondary);
  font-size: 13px;
}
.beslutskalla {
  font-size: 12px;
}
.lankar {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
  font-size: 13px;
}
/* Målstorlek (#264): länkarna står under varandra och är 24 px höga. */
.lankar a {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
}
.handelse.installt .datum,
.handelse.installt .tid,
.handelse.installt strong {
  text-decoration: line-through;
  color: var(--ink-muted);
}
.statusetikett {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-secondary);
}
.organnamn {
  border-left: 4px solid var(--organ);
  padding-left: 8px;
}
.anteckning {
  color: var(--ink-muted);
  font-size: 12px;
  margin: 4px 0 0;
}
.saknas {
  color: var(--ink-secondary);
}
.knapp {
  font: inherit;
  font-size: 13px;
  padding: 6px 14px;
  border-radius: var(--radius);
  border: 1px solid var(--line);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
.fler {
  margin-top: 12px;
}
@media (max-width: 640px) {
  .handelse {
    grid-template-columns: 1fr;
  }
  .lankar {
    align-items: flex-start;
  }
}
</style>
