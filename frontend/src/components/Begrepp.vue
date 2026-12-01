<script lang="ts">
import { ref } from 'vue'

// Var i vyn varje begrepp förekommer. Bara den första förekomsten i dokumentordning märks (#236).
// Vyn byts genom att komponenterna avmonteras, så registret följer vyn utan att nollställas.
const forekomster = new Map<string, Set<HTMLElement>>()
const andrad = ref(0)
let nasta = 0

function forsta(id: string): HTMLElement | null {
  let forst: HTMLElement | null = null
  for (const el of forekomster.get(id) ?? []) {
    if (!forst || forst.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_PRECEDING) forst = el
  }
  return forst
}
</script>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, watch } from 'vue'
import type { Begrepp } from '../begrepp'

// Ett begrepp i löptext eller en rubrik. Första förekomsten i vyn får en prickad understrykning och en
// förklaring som visas vid hover, tangentbordsfokus och tryck, och som stängs med Esc (WCAG 1.4.13).
// Utanför en länk är ordet en knapp. I en länk (iLank) kan ordet inte vara en egen knapp: då beskriver
// förklaringen länken, visas när länken får fokus, och första trycket på en pekskärm visar förklaringen i
// stället för att följa länken.
const props = defineProps<{ begrepp: Begrepp; iLank?: boolean }>()

const rot = ref<HTMLElement | null>(null)
const tips = ref<HTMLElement | null>(null)
const tipsId = `begrepp-${++nasta}`
const markerad = computed(() => andrad.value >= 0 && !!rot.value && forsta(props.begrepp.id) === rot.value)
const oppen = ref(false)
const lage = ref({ top: 0, left: 0 })
let stangning: ReturnType<typeof setTimeout> | undefined
let pekare = ''
let lank: HTMLAnchorElement | null = null

function registrera(id: string) {
  if (!rot.value) return
  if (!forekomster.has(id)) forekomster.set(id, new Set())
  forekomster.get(id)!.add(rot.value)
  andrad.value++
}
function avregistrera(id: string) {
  if (!rot.value) return
  forekomster.get(id)?.delete(rot.value)
  andrad.value++
}
onMounted(() => registrera(props.begrepp.id))
watch(
  () => props.begrepp.id,
  (nytt, gammalt) => {
    avregistrera(gammalt)
    registrera(nytt)
  },
)

async function placera() {
  const ord = rot.value?.getBoundingClientRect()
  if (!ord) return
  await nextTick()
  const t = tips.value
  const bredd = t?.offsetWidth ?? 0
  const hojd = t?.offsetHeight ?? 0
  const left = Math.max(8, Math.min(ord.left, window.innerWidth - bredd - 8))
  const nedanfor = ord.bottom + 6 + hojd <= window.innerHeight || ord.top - 6 - hojd < 0
  lage.value = { top: nedanfor ? ord.bottom + 6 : ord.top - 6 - hojd, left }
}

function visa() {
  clearTimeout(stangning)
  if (oppen.value) return
  oppen.value = true
  void placera()
}
function stang() {
  clearTimeout(stangning)
  oppen.value = false
}
/** Pekaren lämnar ordet eller förklaringen. En kort fördröjning låter pekaren flytta över till förklaringen. */
function lamna() {
  clearTimeout(stangning)
  stangning = setTimeout(() => {
    const aktiv = document.activeElement
    if (aktiv && (rot.value?.contains(aktiv) || aktiv === lank)) return
    oppen.value = false
  }, 150)
}
function tangent(e: KeyboardEvent) {
  if (e.key === 'Escape' && oppen.value) stang()
}
function utanfor(e: PointerEvent) {
  const mal = e.target as Node
  if (rot.value?.contains(mal) || tips.value?.contains(mal)) return
  stang()
}
function pekareNer(e: PointerEvent) {
  pekare = e.pointerType
}
/** I en länk: första trycket på en pekskärm visar förklaringen, nästa följer länken. */
function tryckILank(e: MouseEvent) {
  if (pekare === 'touch' && !oppen.value) {
    e.preventDefault()
    e.stopPropagation()
    visa()
  }
}

watch(oppen, (o) => {
  if (o) {
    document.addEventListener('keydown', tangent)
    document.addEventListener('pointerdown', utanfor)
    window.addEventListener('scroll', placera, true)
    window.addEventListener('resize', placera)
  } else {
    document.removeEventListener('keydown', tangent)
    document.removeEventListener('pointerdown', utanfor)
    window.removeEventListener('scroll', placera, true)
    window.removeEventListener('resize', placera)
  }
})

// I en länk kopplas förklaringen till länken: den beskriver länken och visas när länken får fokus.
function kopplaLank() {
  lank = rot.value?.closest('a') ?? null
  if (!lank) return
  const beskriven = (lank.getAttribute('aria-describedby') ?? '').split(' ').filter(Boolean)
  lank.setAttribute('aria-describedby', [...beskriven, tipsId].join(' '))
  lank.addEventListener('focus', visa)
  lank.addEventListener('blur', stang)
}
function lossaLank() {
  if (!lank) return
  const kvar = (lank.getAttribute('aria-describedby') ?? '').split(' ').filter((i) => i && i !== tipsId)
  if (kvar.length) lank.setAttribute('aria-describedby', kvar.join(' '))
  else lank.removeAttribute('aria-describedby')
  lank.removeEventListener('focus', visa)
  lank.removeEventListener('blur', stang)
  lank = null
}
watch(
  markerad,
  (m) => {
    if (!props.iLank) return
    if (m) void nextTick(kopplaLank)
    else lossaLank()
  },
  { flush: 'post' },
)

onBeforeUnmount(() => {
  lossaLank()
  oppen.value = false
  avregistrera(props.begrepp.id)
})
</script>

<template>
  <!-- Inga mellanslag runt ordet, så att det kan stå mitt i en mening. -->
  <span ref="rot" class="begrepp"
    ><template v-if="markerad"
      ><span
        v-if="iLank"
        class="ord"
        data-testid="begrepp"
        :data-begrepp="begrepp.id"
        @mouseenter="visa"
        @mouseleave="lamna"
        @pointerdown="pekareNer"
        @click="tryckILank"
        ><slot /></span
      ><button
        v-else
        type="button"
        class="ord"
        data-testid="begrepp"
        :data-begrepp="begrepp.id"
        :aria-describedby="tipsId"
        @mouseenter="visa"
        @mouseleave="lamna"
        @focus="visa"
        @blur="stang"
        @click="visa"
        ><slot /></button
      ><Teleport to="body">
        <span
          v-show="oppen"
          :id="tipsId"
          ref="tips"
          role="tooltip"
          class="begreppstips"
          data-testid="begreppsforklaring"
          :style="{ top: `${lage.top}px`, left: `${lage.left}px` }"
          @mouseenter="visa"
          @mouseleave="lamna"
        >
          <span class="forklaring">{{ begrepp.forklaring }}</span>
          <span class="kalla">Källa: {{ begrepp.kalla.namn }}</span>
        </span>
      </Teleport></template
    ><slot v-else
  /></span>
</template>

<style scoped>
.ord {
  text-decoration: underline dotted;
  text-decoration-thickness: 1px;
  text-underline-offset: 3px;
  cursor: help;
}
button.ord {
  display: inline;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  letter-spacing: inherit;
  text-align: inherit;
}
.begreppstips {
  position: fixed;
  z-index: 50;
  display: flex;
  flex-direction: column;
  gap: 4px;
  width: max-content;
  max-width: min(320px, calc(100vw - 16px));
  padding: 8px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface-raised);
  box-shadow: var(--shadow-float);
  color: var(--ink);
  font-size: 13px;
  font-weight: 400;
  line-height: 1.45;
  text-align: left;
  text-transform: none;
  white-space: normal;
}
.kalla {
  font-size: 12px;
  color: var(--ink-muted);
}
</style>
