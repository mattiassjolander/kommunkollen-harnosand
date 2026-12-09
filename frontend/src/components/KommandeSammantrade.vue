<script setup lang="ts">
// Sammanträdessidan före protokollet (#314): kallelsens punkter i ordning med preliminär paragraf, rubrik,
// diarienummer, underlaget i kommunens PDF, förslaget till beslut (#319) och ärendets tidigare behandlingar med
// märkningar. När protokollet kommer är det samma
// sida (samma sammanträde), och den visar behandlingarna i stället. Plattformen sparar ingen kopia av PDF:en.
import { computed } from 'vue'
import type { KommandeSammantrade, Tidigarebehandling } from '../api'
import { filstorlek, sammantradesdatum } from '../format'
import AttSatser from './AttSatser.vue'
import Avvikelsetext from './Avvikelsetext.vue'
import Markningar from './Markningar.vue'
import Underlagslank from './Underlagslank.vue'

const props = defineProps<{ s: KommandeSammantrade }>()

const STATUS: Partial<Record<KommandeSammantrade['status'], string>> = {
  installt: 'Inställt',
  borttaget: 'Borttaget ur sammanträdesplanen',
}
const DOKUMENT: Record<KommandeSammantrade['kallelse']['typ'], string> = {
  kungorelse: 'Kungörelsen',
  kallelse: 'Kallelsen',
  handlingar: 'Handlingarna',
}
const visarSidor = computed(() => props.s.kallelse.status === 'last')

/** "föreslår kommunfullmäktige att …": början av beslutet, högst 160 tecken. */
function kortBeslut(b: Tidigarebehandling): string {
  const t = (b.beslut ?? '').replace(/\s+/g, ' ').trim()
  if (!t) return b.rubrik ?? ''
  return t.length > 160 ? `${t.slice(0, 157).trimEnd()} …` : t
}
function utfall(b: Tidigarebehandling): string {
  if (b.utfall.typ === 'forslag') return `Förslag till ${b.utfall.organ}`
  return { aterremiss: 'Återremitterad', bordlaggning: 'Bordlagd', beslut: 'Beslut' }[b.utfall.typ]
}
</script>

<template>
  <header class="vyhuvud">
    <h1>{{ s.organ.namn }}</h1>
    <p class="ingress" data-testid="sammantradesinfo">
      <span class="forsta-versal">{{ sammantradesdatum(s.datum) }}</span>
      <template v-if="s.starttid">, kl. {{ s.starttid }}</template>
      <template v-if="s.plats"> · {{ s.plats }}</template>
    </p>
    <p class="markering-rad">
      <span class="markering" data-testid="kommande-sammantrade" role="note">
        <span class="ikon" aria-hidden="true">◷</span>
        Kommande sammanträde, enligt kallelsen
      </span>
      <span v-if="STATUS[s.status]" class="markering" data-testid="kommande-status">{{ STATUS[s.status] }}</span>
    </p>
    <p class="kallelse" data-testid="kallelsen">
      <a
        v-if="s.kallelse.url"
        :href="s.kallelse.url"
        target="_blank"
        rel="noopener"
        class="kallelselank"
        data-testid="kallelselank"
        >{{ DOKUMENT[s.kallelse.typ] }}: {{ s.kallelse.titel }}
        <span class="fil"
          >(PDF<template v-if="s.kallelse.storlek">, {{ filstorlek(s.kallelse.storlek) }}</template
          ><template v-if="s.kallelse.sidor">, {{ s.kallelse.sidor }} sidor</template>)</span
        ></a
      >
      <template v-else>{{ DOKUMENT[s.kallelse.typ] }}: {{ s.kallelse.titel }}</template>
    </p>
    <p v-if="s.kallelse.finns_inte_langre" class="borta" data-testid="kallelsen-finns-inte" role="note">
      Kallelsen finns inte längre på kommunens webbplats (senast sedd {{ s.kallelse.senast_sedd }}). Punkterna,
      diarienumren och sidorna står kvar, men utan länkar.
    </p>
  </header>

  <p class="nyckeltal" data-testid="antal">
    <span><strong>{{ s.antal.punkter }}</strong> {{ s.antal.punkter === 1 ? 'punkt' : 'punkter' }} i kallelsen</span
    ><template v-if="visarSidor">, <span><strong>{{ s.antal.med_underlag }}</strong> med underlag</span></template
    >, <span
      ><strong>{{ s.antal.arenden_med_tidigare_behandlingar }}</strong>
      {{ s.antal.arenden_med_tidigare_behandlingar === 1 ? 'ärende' : 'ärenden' }} med tidigare behandlingar</span
    >
  </p>

  <section v-if="s.avvikelser.length" class="kort avvikelser" data-testid="avvikelser" aria-labelledby="avv-rubrik">
    <h2 id="avv-rubrik">Avvikelser vid läsningen</h2>
    <ul>
      <li v-for="(a, i) in s.avvikelser" :key="i"><Avvikelsetext :avvikelse="a" /></li>
    </ul>
  </section>

  <section class="kort" aria-labelledby="punkter-rubrik">
    <h2 id="punkter-rubrik">Ärenden enligt kallelsen</h2>
    <p class="ingress">
      Föredragningslistan som kallelsen anger den. Paragrafnumren är preliminära och kan ändras i protokollet.
      <template v-if="visarSidor && s.kallelse.url">
        Underlaget öppnas i kommunens PDF på rätt sida. Sidorna står i texten, eftersom alla mobiler inte öppnar
        rätt sida.</template
      >
    </p>
    <ol class="punkter" data-testid="punkter">
      <li v-for="p in s.punkter" :key="p.ordning" data-testid="punkt" :data-paragraf="p.paragraf ?? ''">
        <p class="punktrubrik">
          <span class="nr" :title="p.paragraf ? 'Preliminärt paragrafnummer enligt kallelsen' : undefined">
            <template v-if="p.paragraf">§ {{ p.paragraf }}</template>
          </span>
          <span class="rubrik">{{ p.rubrik || 'Rubrik saknas' }}</span>
        </p>
        <p class="punktinfo">
          <span v-if="p.diarienummer.length" class="dnr" data-testid="punktens-dnr">{{ p.diarienummer.join(', ') }}</span>
          <Underlagslank v-if="p.underlag" :underlag="p.underlag" />
          <RouterLink
            v-for="(a, i) in p.arenden"
            :key="a.id"
            :to="`/politik/arenden/${a.id}`"
            class="arendelank"
            data-testid="arendelank"
            >Ärendet<template v-if="p.arenden.length > 1"> {{ i + 1 }}</template></RouterLink
          >
        </p>
        <div v-if="p.forslag" class="forslag" data-testid="forslag">
          <h3>Förslag till beslut</h3>
          <!-- Punktlista från två att-satser, annars löptext, som besluten (#296). -->
          <AttSatser class="forslagstext" :inledning="p.forslag.inledning" :att-satser="p.forslag.att_satser"
            :lista-fran="2" :tabelletikett="`Tabell i förslaget${p.paragraf ? ` § ${p.paragraf}` : ''}`"
            :olasta-tabeller="p.forslag.olasta_tabeller" dokument="kallelsen" />
        </div>
        <div v-for="a in p.arenden" :key="a.id" class="tidigare" data-testid="tidigare-behandlingar">
          <h3>Tidigare behandlingar</h3>
          <ul>
            <li v-for="b in a.behandlingar" :key="`${b.sammantrade.id}-${b.paragraf}`" data-testid="tidigare-behandling">
              <RouterLink :to="`/politik/sammantraden/${b.sammantrade.id}/paragraf/${b.paragraf}`" class="behandlingslank"
                >{{ b.sammantrade.organ.namn }} {{ b.sammantrade.datum }} § {{ b.paragraf }}</RouterLink
              >:
              <span class="beslut">{{ kortBeslut(b) }}</span>
              <span class="utfall"> ({{ utfall(b) }})</span>
              <Markningar v-if="b.markningar.length" :markningar="b.markningar" class="chips" />
            </li>
          </ul>
        </div>
      </li>
    </ol>
  </section>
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
.forsta-versal {
  display: inline-block;
}
.forsta-versal::first-letter {
  text-transform: uppercase;
}
.markering-rad {
  margin: 12px 0 0;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.markering {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--ink-secondary);
  border: 1px dotted var(--line-strong);
  border-radius: var(--radius);
  padding: 2px 8px;
}
.ikon {
  font-size: 11px;
  color: var(--ink-muted);
}
.kallelse {
  margin: 12px 0 0;
  font-size: 14px;
}
.kallelselank {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  min-height: 24px;
  color: var(--accent);
}
.fil {
  color: var(--ink-secondary);
}
.borta {
  margin: 8px 0 0;
  font-size: 13px;
  color: var(--ink-secondary);
  max-width: 80ch;
}
.nyckeltal {
  margin: 0 0 24px;
  font-size: 15px;
  color: var(--ink-secondary);
}
.nyckeltal strong {
  font-size: 20px;
  font-weight: 600;
  color: var(--ink);
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
}
.kort h2 {
  margin-bottom: 12px;
}
.avvikelser ul {
  margin: 12px 0 0;
  padding-left: 20px;
  font-size: 13px;
}
.punkter {
  list-style: none;
  margin: 16px 0 0;
  padding: 0;
}
.punkter > li {
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
}
.punktrubrik {
  display: flex;
  align-items: baseline;
  gap: 12px;
  margin: 0;
  font-weight: 600;
}
.nr {
  flex: 0 0 48px;
  font-variant-numeric: tabular-nums;
  color: var(--ink-secondary);
}
.punktinfo {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 16px;
  margin: 4px 0 0 60px;
}
.punktinfo:empty {
  display: none;
}
.dnr {
  font-size: 12px;
  color: var(--ink-muted);
}
.arendelank {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  font-size: 13px;
  color: var(--accent);
}
.forslag {
  margin: 8px 0 0 60px;
  max-width: 80ch;
  font-size: 14px;
}
.forslag h3 {
  margin: 0 0 2px;
  font-size: 13px;
}
/* En uppställning efter en att-sats behåller sina rader, som i kallelsen. */
.forslagstext :deep(p),
.forslagstext :deep(li) {
  white-space: pre-line;
}
.chips {
  margin-left: 6px;
}
.tidigare {
  margin: 8px 0 0 60px;
  padding: 12px 16px;
  background: var(--page);
  border-radius: var(--radius);
  max-width: 80ch;
}
.tidigare h3 {
  margin: 0 0 4px;
  font-size: 13px;
}
.tidigare ul {
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 13px;
}
.tidigare li {
  padding: 2px 0;
}
.behandlingslank {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  color: var(--accent);
}
.beslut {
  color: var(--ink);
}
.utfall {
  color: var(--ink-secondary);
}
@media (max-width: 640px) {
  .punktinfo,
  .forslag,
  .tidigare {
    margin-left: 0;
  }
}
</style>
