<script setup lang="ts">
// Två förslags förändring mot planförutsättningarna per nämnd, för Jämför två förslag (#283). Samma divergerande
// form som Forandringsdiagram: en liggande stapel från en nollinje, åt höger för en ökning och åt vänster för en
// minskning. Varje nämnd har en stapel för A och en för B på samma skala. A och B skiljs åt med två neutrala toner,
// accenten för A och mörkgrått för B, aldrig med partifärger. Bokstaven och beloppet står i varje staplas etikett, så
// att färgen inte bär informationen ensam. Saknar ett förslag uppgiften står texten (till exempel "Inte avlästa") i
// stället för en stapel, aldrig noll.
import { computed, ref } from 'vue'
import { talforandring } from '../format'

export interface Seriepunkt {
  /** Förändringen mot planförutsättningarna i mnkr. null = ingen stapel, och `saknas` står i stället. */
  forandring: number | null
  saknas?: string
}
export interface Tvaserierad {
  organ: string
  a: Seriepunkt
  b: Seriepunkt
}

// `namn` är förslagens titlar och `kalla` källan, för tipset som visas vid hover.
const props = defineProps<{ rader: Tvaserierad[]; etikett: string; period: string; namn: { a: string; b: string }; kalla: string }>()
const aktiv = ref<string | null>(null)
const text = (p: Seriepunkt) => (p.forandring !== null ? `${talforandring(p.forandring, 'mnkr')} mot planförutsättningarna` : (p.saknas ?? 'Anges inte'))

const doman = computed(() => {
  const alla = props.rader.flatMap((r) => [r.a.forandring ?? 0, r.b.forandring ?? 0])
  const min = Math.min(0, ...alla)
  const max = Math.max(0, ...alla)
  return { min, spann: max - min || 1 }
})
const pos = (x: number) => ((x - doman.value.min) / doman.value.spann) * 100
const serier = (r: Tvaserierad) => [
  { slag: 'a' as const, p: r.a },
  { slag: 'b' as const, p: r.b },
]
</script>

<template>
  <div class="tvaserier" role="list" :aria-label="`${etikett} ${period}, mnkr`" @mouseleave="aktiv = null">
    <div
      v-for="r in rader"
      :key="r.organ"
      class="rad"
      :class="{ aktiv: aktiv === r.organ }"
      role="listitem"
      data-testid="tvaseriestapel"
      :data-organ="r.organ"
      @mouseenter="aktiv = r.organ"
    >
      <span class="titel">{{ r.organ }}</span>
      <span class="serier">
        <span v-for="s in serier(r)" :key="s.slag" class="serie" :data-slag="s.slag">
          <span class="spar" aria-hidden="true">
            <template v-if="s.p.forandring !== null">
              <span class="noll" :style="{ left: `${pos(0)}%` }" />
              <span
                class="stapel"
                :class="s.slag"
                :style="{
                  left: `${pos(Math.min(s.p.forandring, 0))}%`,
                  width: `${Math.max(Math.abs(pos(s.p.forandring) - pos(0)), 0.4)}%`,
                }"
              />
            </template>
          </span>
          <span class="varde" data-testid="serievarde">
            <span class="bokstav" :class="s.slag">{{ s.slag.toUpperCase() }}</span>{{ " " }}
            <span v-if="s.p.forandring !== null" class="tal">{{ talforandring(s.p.forandring, 'mnkr') }}</span>
            <span v-else class="saknas">{{ s.p.saknas ?? 'Anges inte' }}</span>
          </span>
        </span>
      </span>
      <span v-if="aktiv === r.organ" class="tips" role="tooltip" aria-hidden="true">
        <strong>{{ r.organ }} {{ period }}</strong>
        <span v-for="s in serier(r)" :key="s.slag" class="tal"><strong>{{ s.slag.toUpperCase() }}</strong> {{ namn[s.slag] }}: {{ text(s.p) }}</span>
        <span class="tipskalla">{{ kalla }}</span>
      </span>
    </div>
  </div>
</template>

<style scoped>
.tvaserier {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
}
.rad {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 15rem) minmax(0, 1fr);
  align-items: center;
  gap: 2px 12px;
  padding: 3px 0;
  border-bottom: 1px solid var(--line);
}
.rad.aktiv {
  background: var(--accent-wash);
}
.rad:last-child {
  border-bottom: 0;
}
@media (max-width: 560px) {
  .rad {
    grid-template-columns: minmax(0, 1fr);
  }
}
.titel {
  color: var(--ink);
}
.serier {
  display: grid;
  gap: 2px;
}
.serie {
  display: grid;
  grid-template-columns: minmax(80px, 1fr) 8.5rem;
  align-items: center;
  gap: 12px;
}
.spar {
  position: relative;
  height: 14px;
}
.noll {
  position: absolute;
  top: -3px;
  bottom: -3px;
  border-left: 1px solid var(--ink-muted);
  z-index: 1;
}
.stapel {
  position: absolute;
  top: 2px;
  bottom: 2px;
  border-radius: 2px;
}
.stapel.a {
  background: var(--accent);
}
.stapel.b {
  background: var(--ink-secondary);
}
.varde {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.bokstav {
  font-weight: 600;
}
.bokstav.a {
  color: var(--accent);
}
.bokstav.b {
  color: var(--ink-secondary);
}
.saknas {
  color: var(--ink-muted);
  font-style: italic;
}
.tips {
  position: absolute;
  right: 0;
  bottom: 100%;
  z-index: 3;
  background: var(--surface-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: var(--shadow-float);
  padding: 8px 12px;
  display: flex;
  flex-direction: column;
  pointer-events: none;
  max-width: min(32rem, 100%);
}
.tipskalla {
  font-size: 12px;
  color: var(--ink-muted);
}
</style>
