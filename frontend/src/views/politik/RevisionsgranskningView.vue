<script setup lang="ts">
import { computed, inject, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { EjInloggad, Saknas, hamtaGranskning, type Revisionsdokument, type Revisionsgranskning } from '../../api'
import { datum, filstorlek } from '../../format'
import { dokumenttitel } from '../../navigering'
import AttSatser from '../../components/AttSatser.vue'
import Organetikett from '../../components/Organetikett.vue'
import Rekommendationer from '../../components/Rekommendationer.vue'
import Revisionsbedomning from '../../components/Revisionsbedomning.vue'
import Saknatsvar from '../../components/Saknatsvar.vue'

// Sidan för en av revisionens granskningar (#337): uppgifterna ur rapporten och nämndernas svar, en rad per granskat
// organ. Svaren är kopplingar som en redaktör har bekräftat, och besluten återges som de står i protokollen. Revisionens
// bedömning och rekommendationerna kommer ur den publicerade analysen, och visas bara när den finns.

const route = useRoute()
const utloggad = inject<() => void>('utloggad', () => {})

const g = ref<Revisionsgranskning | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)
const saknas = ref(false)

watch(
  () => route.params.id,
  async (id) => {
    laddar.value = true
    saknas.value = false
    fel.value = null
    try {
      g.value = await hamtaGranskning(Number(id))
      document.title = dokumenttitel(route.path, g.value.titel)
    } catch (e) {
      if (e instanceof EjInloggad) return utloggad()
      if (e instanceof Saknas) saknas.value = true
      else fel.value = e instanceof Error ? e.message : String(e)
    } finally {
      laddar.value = false
    }
  },
  { immediate: true },
)

/** En rad per organ, med behandlingarna och de publicerade svaren. */
const rader = computed(() =>
  (g.value?.organ ?? []).map((organ) => ({
    organ,
    svar: g.value!.svar.filter((s) => s.sammantrade.organ.id === organ.id),
    publicerade: g.value!.publicerade_svar.filter((d) => d.organ?.id === organ.id),
  })),
)
const uppraknat = (namn: string[]) =>
  namn.length > 1 ? `${namn.slice(0, -1).join(', ')} och ${namn[namn.length - 1]}` : (namn[0] ?? '')
const organlista = computed(() =>
  uppraknat((g.value?.organ ?? []).map((o, i) => (i ? o.namn.toLocaleLowerCase('sv') : o.namn))),
)
const utanProtokoll = computed(() =>
  uppraknat((g.value?.organ ?? []).filter((o) => !o.protokoll).map((o) => `${o.namn.toLocaleLowerCase('sv')}s`)),
)

/** Typerna som analyseras i den första versionen (beslut 2 i #337). */
const analyseras = computed(() => g.value?.typ === 'fordjupad' || g.value?.typ === 'uppfoljande')
const antalRekommendationer = computed(() => g.value?.analys?.rekommendationer.length ?? 0)

const senaste = (d: Revisionsdokument) => d.versioner[0]
const tidigare = (d: Revisionsdokument) => d.versioner.slice(1)
function pdftext(d: Revisionsdokument): string {
  const { sidor, storlek } = senaste(d)
  return `PDF, ${sidor ? (sidor === 1 ? '1 sida' : `${sidor} sidor`) : filstorlek(storlek)}`
}
</script>

<template>
  <p v-if="laddar">Hämtar uppgifter…</p>
  <p v-else-if="saknas">Granskningen finns inte.</p>
  <p v-else-if="fel" class="fel">Kunde inte hämta uppgifter: {{ fel }}</p>
  <template v-else-if="g">
    <header class="vyhuvud">
      <p class="tillbaka"><RouterLink to="/politik/revision">‹ Revision</RouterLink></p>
      <h1>{{ g.titel }}</h1>
      <p class="meta" data-testid="meta">
        <template v-if="g.typnamn">{{ g.typnamn }} · </template>
        <template v-if="g.publicerad">Publicerad {{ datum(g.publicerad) }}</template>
        <template v-else>{{ g.ar }}</template>
      </p>
    </header>

    <section class="kort" aria-labelledby="om-rubrik" data-testid="om-granskningen">
      <h2 id="om-rubrik">Om granskningen</h2>
      <template v-if="g.har_rapport">
        <dl class="falt">
          <dt>Rapportens datum</dt>
          <dd>
            <template v-if="g.rapportdatum">{{ datum(g.rapportdatum) }}</template>
            <span v-else class="saknas">Framgår inte</span>
          </dd>
          <template v-if="g.typ !== 'revisionsberattelse'">
            <dt>Granskade organ</dt>
            <dd data-testid="granskade-organ">
              <template v-if="organlista">{{ organlista }}</template>
              <span v-else class="saknas">Framgår inte</span>
            </dd>
            <dt>Utförd av</dt>
            <dd>
              <template v-if="g.utford_av">{{ g.utford_av }}</template>
              <span v-else class="saknas">Framgår inte</span>
            </dd>
            <dt>Sista svarsdag</dt>
            <dd data-testid="sista-svarsdag">
              <template v-if="g.sista_svarsdag">{{ datum(g.sista_svarsdag) }}</template>
              <span v-else class="saknas">Framgår inte{{ g.har_foljebrev ? '' : ', rapporten är publicerad utan följebrev' }}</span>
            </dd>
          </template>
        </dl>
        <ul v-if="g.avvikelser.length" class="avvikelser" data-testid="avvikelser">
          <li v-for="a in g.avvikelser" :key="a"><span class="etikett">Avvikelse</span> {{ a }}</li>
        </ul>
        <template v-if="g.rapport">
          <p class="rapportlank">
            <a :href="senaste(g.rapport).kopia" target="_blank" rel="noopener" data-testid="rapport">Öppna rapporten ({{ pdftext(g.rapport) }})</a>
          </p>
          <p v-if="g.rapport.borttagen" class="not" data-testid="borttagen">
            Rapporten togs bort från kommunens sida {{ datum(g.rapport.borttagen) }}. Länken går till plattformens kopia.
          </p>
          <ul v-if="tidigare(g.rapport).length" class="lista" data-testid="tidigare-versioner">
            <li v-for="v in tidigare(g.rapport)" :key="v.version">
              <a :href="v.kopia" target="_blank" rel="noopener">Tidigare version</a>, ersatt {{ datum(v.ersatt) }}
            </li>
          </ul>
        </template>
      </template>
      <p v-else class="not forsta" data-testid="utan-rapport">
        Rapporten finns inte på kommunens sida Revisionen. Granskningen är känd genom nämndernas svar i protokollen.
      </p>
    </section>

    <section
      v-if="g.analys || g.foljs_upp_av.length || (analyseras && g.har_rapport)"
      class="kort"
      aria-labelledby="bedomning-rubrik"
      data-testid="revisionens-bedomning"
    >
      <h2 id="bedomning-rubrik">Revisionens bedömning</h2>
      <Revisionsbedomning v-if="g.analys" :a="g.analys" />
      <p v-else class="not forsta" data-testid="ingen-analys">
        Bedömningen och rekommendationerna är inte sammanställda här än. De finns i rapporten.
      </p>
      <div v-for="u in g.foljs_upp_av" :key="u.id" class="uppfoljd" data-testid="foljs-upp-av">
        <h3>Revisionens uppföljning {{ u.ar }}</h3>
        <blockquote>”{{ u.bedomning.text }}”</blockquote>
        <p class="kallrad">
          Ordagrant ur <RouterLink :to="`/politik/revision/${u.id}`">{{ u.titel }}</RouterLink>,
          <a :href="u.bedomning.lank" target="_blank" rel="noopener">s. {{ u.bedomning.sida }}</a>
        </p>
      </div>
    </section>

    <section class="kort" aria-labelledby="svar-rubrik" data-testid="namndernas-svar">
      <h2 id="svar-rubrik">Nämndernas svar</h2>
      <p v-if="g.typ === 'revisionsberattelse' && !g.svar.length" class="not forsta">
        Revisionsberättelsen är ställd till kommunfullmäktige, som beslutar om ansvarsfrihet. Plattformen söker därför
        inte efter svar från nämnderna på den.
      </p>
      <template v-else>
        <table v-if="rader.length" class="tabell">
          <thead>
            <tr>
              <th scope="col">Organ</th>
              <th scope="col">Svar</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in rader" :key="r.organ.id" data-testid="organrad" :data-organ="r.organ.id">
              <th scope="row"><Organetikett :id="r.organ.id" :namn="r.organ.namn" /></th>
              <td>
                <div v-for="s in r.svar" :key="`${s.sammantrade.id}:${s.paragraf}`" class="svar" data-testid="svar">
                  <RouterLink :to="`/politik/sammantraden/${s.sammantrade.id}/paragraf/${s.paragraf}`">
                    {{ datum(s.sammantrade.datum) }}, § {{ s.paragraf }} {{ s.rubrik }}
                  </RouterLink>
                  <AttSatser
                    v-if="s.inledning || s.att_satser.length"
                    class="beslut"
                    :inledning="s.inledning"
                    :att-satser="s.att_satser"
                    :lista-fran="2"
                    :tabelletikett="`Tabell i beslutet § ${s.paragraf}`"
                  />
                </div>
                <Saknatsvar v-if="!r.svar.length" :organ="[r.organ]" />
                <p v-for="d in r.publicerade" :key="d.id" class="publicerat" data-testid="publicerat-svar">
                  <a :href="senaste(d).kopia" target="_blank" rel="noopener">Svaret på kommunens sida ({{ pdftext(d) }})</a>{{ d.publicerad ? `, publicerat ${datum(d.publicerad)}` : '' }}
                </p>
              </td>
            </tr>
          </tbody>
        </table>
        <Saknatsvar v-else :organ="[]" />
        <p class="kallrad" data-testid="svar-anteckning">
          Ett svar kan finnas utan att det syns i ett protokoll som Kommunkollen har läst.
          <template v-if="utanProtokoll">Kommunkollen läser inte {{ utanProtokoll }} protokoll.</template>
        </p>
      </template>
    </section>

    <section v-if="g.analys" class="kort" aria-labelledby="rekommendationer-rubrik" data-testid="rekommendationer">
      <h2 id="rekommendationer-rubrik">{{ antalRekommendationer === 1 ? '1 rekommendation' : `${antalRekommendationer} rekommendationer` }}</h2>
      <p class="not forsta mellan">
        Varje rekommendation följs upp per organ. Statusen kommer ur organens svar, protokoll och revisionens
        uppföljningar. Ingen uppgift betyder att Kommunkollen inte har någon källa om en åtgärd, inte att inget har gjorts.
      </p>
      <Rekommendationer :a="g.analys" />
    </section>

    <p class="kallrad sist" data-testid="kallrad">
      Källa: <a :href="g.kalla.url" target="_blank" rel="noopener">harnosand.se, {{ g.kalla.titel }}</a>
      <template v-if="g.rapport && !g.rapport.borttagen">
        · <a :href="g.rapport.kommunens_url" target="_blank" rel="noopener">Rapporten hos kommunen</a>
      </template>
      <template v-if="g.kalla.kontrollerad"> · Kontrollerad {{ datum(g.kalla.kontrollerad) }}</template>.
      {{ g.har_rapport ? "Uppgifterna är lästa ur rapporten efter fasta regler, och svaren är hämtade ur protokollen." : "Svaren är hämtade ur protokollen." }}
      <template v-if="g.analys">Bedömningen, rekommendationerna och uppföljningen är framtagna med AI och granskade av redaktionen.</template>
    </p>
  </template>
</template>

<style scoped>
.vyhuvud {
  margin-bottom: 16px;
}
.tillbaka {
  margin: 0 0 4px;
  font-size: 13px;
}
.meta {
  color: var(--ink-secondary);
  font-size: 13px;
  margin: 4px 0 0;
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
.falt {
  display: grid;
  grid-template-columns: minmax(120px, max-content) minmax(0, 1fr);
  gap: 6px 24px;
  margin: 0;
  font-size: 13px;
}
.falt dt {
  color: var(--ink-secondary);
}
.falt dd {
  margin: 0;
}
.saknas {
  color: var(--ink-muted);
}
.rapportlank {
  margin: 16px 0 0;
}
.avvikelser {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
  font-size: 13px;
}
.etikett {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-secondary);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 0 6px;
  margin-right: 4px;
}
.lista {
  margin: 8px 0 0;
  padding-left: 20px;
  font-size: 13px;
}
.not {
  color: var(--ink-muted);
  font-size: 13px;
  margin: 8px 0 0;
  max-width: 70ch;
}
.not.forsta {
  margin: 0;
}
.not.mellan {
  margin-bottom: 16px;
}
.uppfoljd {
  margin-top: 16px;
}
.uppfoljd h3 {
  margin: 0 0 4px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-secondary);
}
.uppfoljd blockquote {
  margin: 0;
  padding-left: 12px;
  border-left: 2px solid var(--line-strong);
  max-width: 70ch;
}
.uppfoljd .kallrad {
  margin-top: 4px;
}
.tabell {
  border-collapse: collapse;
  font-size: 13px;
  width: 100%;
}
.tabell th,
.tabell td {
  padding: 10px 24px 10px 0;
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
}
.tabell td {
  width: 100%;
}
.tabell thead th {
  color: var(--ink-secondary);
  font-weight: 600;
}
.tabell tbody th {
  font-weight: 600;
  white-space: nowrap;
}
.svar + .svar,
.publicerat {
  margin: 12px 0 0;
}
.beslut {
  margin-top: 4px;
  max-width: 70ch;
  color: var(--ink-secondary);
}
.kallrad {
  margin: 12px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.kallrad.sist {
  margin: 0 0 24px;
}
.fel {
  color: var(--status-critical);
}
/* Smal skärm: organet står över sina svar, och tabellhuvudet finns kvar för skärmläsare. */
@media (max-width: 600px) {
  .kort {
    padding: 16px;
  }
  .falt {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
  }
  .falt dd {
    margin-bottom: 8px;
  }
  .tabell,
  .tabell tbody,
  .tabell tr,
  .tabell tbody th,
  .tabell td {
    display: block;
  }
  .tabell thead {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .tabell tbody tr {
    border-bottom: 1px solid var(--line);
    padding: 10px 0;
  }
  .tabell tbody th,
  .tabell td {
    border: 0;
    padding: 2px 0;
  }
}
</style>
