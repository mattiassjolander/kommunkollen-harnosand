<script setup lang="ts">
// Nyhetslistan (#271), på nyhetssidan och på översikten. Varje nyhet har ett datumblock till vänster, rubriken som
// länk till kommunens sida, märkningen Uppdaterad när kommunen har ändrat nyheten och beskrivningen avkortad efter
// `grans` tecken. "Läs mer på harnosand.se" står bara när texten är avkortad. Hela beskrivningen sparas.
import { computed } from 'vue'
import type { Nyhet } from '../api'
import { avkorta, dag, GRANS, kortManad, langtDatum, perManad } from '../nyheter'

const props = withDefaults(
  defineProps<{
    nyheter: Nyhet[]
    /** Högsta antal tecken i beskrivningen. */
    grans?: number
    /** En rubrik per månad, på nyhetssidan. */
    grupperad?: boolean
    /** Nivån på nyheternas rubriker. Månadsrubrikerna står en nivå över. */
    niva?: 3 | 4
  }>(),
  { grans: GRANS, grupperad: false, niva: 3 },
)

const grupper = computed(() =>
  props.grupperad ? perManad(props.nyheter) : [{ nyckel: 'alla', rubrik: '', nyheter: props.nyheter }],
)
const rader = (lista: Nyhet[]) =>
  lista.map((n) => ({ ...n, kort: n.beskrivning ? avkorta(n.beskrivning, props.grans) : null }))
</script>

<template>
  <div class="nyhetslista">
    <div v-for="g in grupper" :key="g.nyckel" class="manad">
      <component :is="`h${niva - 1}`" v-if="grupperad" class="manadsrubrik" data-testid="manadsrubrik">
        {{ g.rubrik }}
      </component>
      <ol class="nyheter" data-testid="nyheter">
        <li v-for="n in rader(g.nyheter)" :key="n.id" class="nyhet" data-testid="nyhet">
          <time class="datumblock" :datetime="n.publicerad" data-testid="datumblock">
            <span class="dag" aria-hidden="true">{{ dag(n.publicerad) }}</span>
            <span class="kortmanad" aria-hidden="true">{{ kortManad(n.publicerad) }}</span>
            <span class="dold">{{ langtDatum(n.publicerad) }}</span>
          </time>
          <div class="innehall">
            <div class="rubrikrad">
              <component :is="`h${niva}`" class="rubrik">
                <a :href="n.url" target="_blank" rel="noopener">{{ n.titel }}</a>
              </component>
              <span
                v-if="n.andrad"
                class="uppdaterad"
                :title="`Uppdaterad ${langtDatum(n.andrad)}`"
                data-testid="uppdaterad"
              >
                Uppdaterad<span class="dold"> {{ langtDatum(n.andrad) }}</span>
              </span>
            </div>
            <p v-if="n.kort" class="beskrivning" data-testid="beskrivning">{{ n.kort.text }}</p>
            <a
              v-if="n.kort?.avkortad"
              :href="n.url"
              target="_blank"
              rel="noopener"
              class="lasmer"
              data-testid="las-mer"
            >
              Läs mer på harnosand.se<span class="dold">: {{ n.titel }}</span>
            </a>
          </div>
        </li>
      </ol>
    </div>
  </div>
</template>

<style scoped>
.manadsrubrik {
  font-size: 14px;
  color: var(--ink-secondary);
  margin: 20px 0 4px;
}
.manad:first-child .manadsrubrik {
  margin-top: 0;
}
.nyheter {
  list-style: none;
  margin: 0;
  padding: 0;
}
.nyhet {
  display: grid;
  grid-template-columns: 44px minmax(0, 1fr);
  gap: 14px;
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
}
.datumblock {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 48px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--page);
  line-height: 1.1;
}
.dag {
  font-size: 18px;
  font-weight: 600;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
}
.kortmanad {
  font-size: 12px;
  color: var(--ink-secondary);
}
.innehall {
  max-width: 80ch;
}
.rubrikrad {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  column-gap: 8px;
  row-gap: 4px;
}
.rubrik {
  margin: 0;
  font-size: 15px;
}
.uppdaterad {
  display: inline-flex;
  align-items: center;
  height: 18px;
  padding: 0 6px;
  border: 1px solid var(--line-strong);
  border-radius: 4px;
  font-size: 11px;
  color: var(--ink);
  white-space: nowrap;
}
.beskrivning {
  margin: 4px 0 0;
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}
.lasmer {
  display: inline-block;
  margin-top: 4px;
  font-size: 13px;
}
.dold {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
</style>
