<script setup lang="ts">
// Granskning av budget jämfört med utfall (#83). Uppföljningen läses in ur uppfoljning.json och rättas i filen;
// här kontrolleras varje siffra mot sidan i dokumentet, och en utgivare som inte läst in den granskar, publicerar
// och vid behov återkallar den. En utgivare kan kassera en väntande uppföljning som inte ska publiceras, till exempel
// fel fil (#207). Återkallade och kasserade visas som historik.
import { computed, inject, onMounted, reactive, ref, type Ref } from 'vue'
import {
  Andrad,
  EjInloggad,
  aterkallaUppfoljning,
  granskaUppfoljning,
  hamtaUppfoljningsutkast,
  kasseraUppfoljning,
  publiceraUppfoljning,
  type Jag,
  type Uppfoljningsutkast,
} from '../api'
import { datumTid } from '../format'
import Kasseringsformular from './Kasseringsformular.vue'

const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const arUtgivare = computed(() => jag.value?.roller.includes('utgivare') ?? false)
const oppna = ref<Uppfoljningsutkast[]>([])
const publicerade = ref<Uppfoljningsutkast[]>([])
const aterkallade = ref<Uppfoljningsutkast[]>([])
// Uppföljningen som kasseras, en i taget.
const kasseras = ref<number | null>(null)
const meddelande = reactive<Record<number, string>>({})
const motivering = reactive<Record<number, string>>({})
const fel = ref<string | null>(null)

async function ladda() {
  try {
    const [u, g, p, a] = await Promise.all([
      hamtaUppfoljningsutkast('utkast'),
      hamtaUppfoljningsutkast('granskad'),
      hamtaUppfoljningsutkast('publicerad'),
      hamtaUppfoljningsutkast('aterkallad'),
    ])
    oppna.value = [...u, ...g]
    publicerade.value = p
    aterkallade.value = a
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Error ? e.message : String(e)
  }
}
onMounted(ladda)

const egen = (u: Uppfoljningsutkast) => !!jag.value && u.redaktorer.includes(jag.value.epost)
const nr = (v: number | null | undefined) => (v === null || v === undefined ? '–' : String(v).replace('.', ','))
const orsaker = (u: Uppfoljningsutkast) => [
  ...u.berakning.namnder.flatMap((n) => n.orsaker.map((o) => ({ ...o, organ: n.organ }))),
  ...u.berakning.orsaker.map((o) => ({ ...o, organ: 'Nämnderna i stort' })),
]
const lank = (url: string | undefined, b: { sida: number | null } | null) => (url && b?.sida ? `${url}#page=${b.sida}` : undefined)

// Har uppgiften ändrats sedan den hämtades visas den nya versionen, och knappen gäller därefter den (#330).
async function steg(u: Uppfoljningsutkast, gor: () => Promise<Uppfoljningsutkast>, klart: string) {
  meddelande[u.id] = ''
  try {
    await gor()
    meddelande[u.id] = klart
    kasseras.value = null
    await ladda()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    if (e instanceof Andrad) await ladda()
    meddelande[u.id] = e instanceof Error ? e.message : String(e)
  }
}
</script>

<template>
  <p v-if="fel" class="fel" role="alert">Kunde inte hämta uppföljningen: {{ fel }}</p>
  <section v-if="oppna.length" aria-labelledby="uppfoljning-rubrik">
    <h2 id="uppfoljning-rubrik" class="sektion">Budget och utfall</h2>
    <ul class="lista">
      <li v-for="u in oppna" :key="u.id" class="kort" data-testid="uppfoljningsutkast" :data-budgetar="u.budgetar">
        <div class="huvud">
          <strong>Budget och utfall {{ u.budgetar }}</strong>
          <span class="etikett" :data-status="u.status">{{ u.status === 'utkast' ? 'Utkast' : 'Granskad' }}</span>
          <span class="meta">{{ u.filnamn }}</span>
        </div>
        <p class="meta">
          Läst in av {{ u.redaktorer.join(', ') }}, senast {{ datumTid(u.andrad) }}.
          <template v-if="u.granskad_av">Granskat av {{ u.granskad_av }}.</template>
          Rätta i filen och läs in den igen.
        </p>
        <p v-if="u.andring" class="meta">Ny version av den publicerade: {{ u.andring.motivering }}</p>
        <p class="meta">
          <template v-if="u.dokument.arsredovisning">
            <a :href="u.dokument.arsredovisning.url" target="_blank" rel="noopener">{{ u.dokument.arsredovisning.titel }}</a>.
          </template>
          <template v-if="u.dokument.delarsrapport">
            <a :href="u.dokument.delarsrapport.url" target="_blank" rel="noopener">{{ u.dokument.delarsrapport.titel }}</a>.
          </template>
          <template v-if="u.antagen">Antagen budget: {{ u.antagen.titel }}.</template>
          <template v-else>Inget antaget budgetförslag finns för {{ u.budgetar }}.</template>
        </p>
        <div class="rulla">
          <table class="tabell">
            <thead>
              <tr>
                <th scope="col">Post</th>
                <th scope="col" class="num">Antagen</th>
                <th scope="col" class="num">Budget</th>
                <th scope="col" class="num">Utfall</th>
                <th scope="col" class="num">Avvikelse enligt dokumentet</th>
                <th scope="col" class="num">Räknad</th>
                <th scope="col" class="num">Prognosavvikelse</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Årets resultat</th>
                <td class="num">{{ nr(u.berakning.resultat.antagen?.mnkr) }}</td>
                <td class="num"><a v-if="u.berakning.resultat.reviderad" :href="lank(u.dokument.arsredovisning?.url, u.berakning.resultat.reviderad)" target="_blank" rel="noopener">{{ nr(u.berakning.resultat.reviderad.mnkr) }}</a><template v-else>–</template></td>
                <td class="num"><a v-if="u.berakning.resultat.utfall" :href="lank(u.dokument.arsredovisning?.url, u.berakning.resultat.utfall)" target="_blank" rel="noopener">{{ nr(u.berakning.resultat.utfall.mnkr) }}</a><template v-else>–</template></td>
                <td class="num">{{ nr(u.berakning.resultat.kontroll?.angiven) }}</td>
                <td class="num" :data-avviker="u.berakning.resultat.kontroll && !u.berakning.resultat.kontroll.stammer ? 'ja' : undefined">{{ nr(u.berakning.resultat.avvikelse_reviderad?.mnkr) }}</td>
                <td class="num"><a v-if="u.berakning.resultat.prognos" :href="lank(u.dokument.delarsrapport?.url, u.berakning.resultat.prognos)" target="_blank" rel="noopener">{{ nr(u.berakning.resultat.prognosavvikelse?.mnkr) }}</a><template v-else>–</template></td>
              </tr>
              <tr v-for="n in u.berakning.namnder" :key="n.organ" :data-organ="n.organ">
                <th scope="row">{{ n.organ }}</th>
                <td class="num">{{ nr(n.antagen?.mnkr) }}</td>
                <td class="num"><a v-if="n.reviderad" :href="lank(u.dokument.arsredovisning?.url, n.reviderad)" target="_blank" rel="noopener">{{ nr(n.reviderad.mnkr) }}</a><template v-else>–</template></td>
                <td class="num"><a v-if="n.utfall" :href="lank(u.dokument.arsredovisning?.url, n.utfall)" target="_blank" rel="noopener">{{ nr(n.utfall.mnkr) }}</a><template v-else>–</template></td>
                <td class="num">{{ nr(n.kontroll?.angiven) }}</td>
                <td class="num" :data-avviker="n.kontroll && !n.kontroll.stammer ? 'ja' : undefined" data-testid="uppfoljning-raknad">{{ nr(n.avvikelse_reviderad?.mnkr) }}</td>
                <td class="num"><a v-if="n.prognosavvikelse" :href="lank(u.dokument.delarsrapport?.url, n.prognosavvikelse)" target="_blank" rel="noopener">{{ nr(n.prognosavvikelse.mnkr) }}</a><template v-else>–</template></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="meta">
          Räknad avvikelse är budget minus nettokostnad för nämnderna och resultat minus budget för resultatet. Markerade
          rader skiljer sig mer än avrundningen från dokumentets avvikelse.
          <template v-if="u.berakning.utan_uppfoljning.length">
            I årsplanen men inte i filen: {{ u.berakning.utan_uppfoljning.map((x) => x.organ).join(', ') }}.
          </template>
        </p>
        <details v-if="u.berakning.revideringar_utredda || orsaker(u).length" class="detaljer" data-testid="revideringar-utkast">
          <summary>Revideringar och orsaker</summary>
          <ul v-if="u.berakning.revideringar_utredda" class="punkter">
            <template v-for="n in u.berakning.namnder" :key="n.organ">
              <li v-for="r in n.revideringar" :key="`${n.organ}-${r.beslut.datum}-${r.beslut.paragraf}`">
                {{ n.organ }} {{ nr(r.mnkr) }}: {{ r.beslut.organ }} {{ r.beslut.datum }} § {{ r.beslut.paragraf }}
                <template v-if="r.beslut.hittad">({{ r.beslut.rubrik }})</template>
                <strong v-else>(finns inte i protokollen)</strong>
                <template v-if="r.belopp_sida">, beloppet ur årsredovisningen s. {{ r.belopp_sida }}</template>
              </li>
              <li v-if="n.ej_kopplat !== null" data-testid="ej-kopplat-utkast">{{ n.organ }} {{ nr(n.ej_kopplat) }}: ej kopplat till beslut</li>
            </template>
          </ul>
          <p v-else class="meta">Revideringarna är inte utredda för året.</p>
          <ul class="punkter">
            <li v-for="(o, i) in orsaker(u)" :key="i">
              {{ o.organ }}:
              <a :href="lank(o.dokument === 'arsredovisning' ? u.dokument.arsredovisning?.url : u.dokument.delarsrapport?.url, o)" target="_blank" rel="noopener">s. {{ o.sida }}</a>
              ”{{ o.text }}”
            </li>
          </ul>
        </details>
        <div class="knappar">
          <button v-if="arUtgivare && u.status === 'utkast'" type="button" :disabled="egen(u)" :title="egen(u) ? 'Du har läst in uppföljningen' : ''" data-testid="granska-uppfoljning" @click="steg(u, () => granskaUppfoljning(u), 'Granskat.')">Granska</button>
          <button v-if="arUtgivare && u.status === 'granskad'" type="button" :disabled="egen(u)" data-testid="publicera-uppfoljning" @click="steg(u, () => publiceraUppfoljning(u), 'Publicerat.')">Publicera</button>
          <button v-if="arUtgivare && kasseras !== u.id" type="button" data-testid="kassera" @click="kasseras = u.id">Kassera</button>
          <span v-if="meddelande[u.id]" class="meddelande" role="status">{{ meddelande[u.id] }}</span>
        </div>
        <Kasseringsformular
          v-if="kasseras === u.id"
          uppgiften="uppföljningen"
          historik="Återkallad och kasserad budget och utfall"
          @kassera="(m) => steg(u, () => kasseraUppfoljning(u, m), 'Kasserat.')"
          @avbryt="kasseras = null"
        />
      </li>
    </ul>
  </section>
  <section v-if="arUtgivare && publicerade.length" aria-labelledby="uppfoljning-publicerad-rubrik">
    <h2 id="uppfoljning-publicerad-rubrik" class="sektion">Publicerad budget och utfall</h2>
    <ul class="lista">
      <li v-for="u in publicerade" :key="u.id" class="kort" data-testid="publicerad-uppfoljning">
        <div class="huvud">
          <strong>Budget och utfall {{ u.budgetar }}</strong>
          <RouterLink :to="{ path: '/ekonomi/budget-och-utfall', query: { ar: u.budgetar } }">Visa</RouterLink>
        </div>
        <form class="knappar" @submit.prevent="steg(u, () => aterkallaUppfoljning(u, motivering[u.id] ?? ''), 'Återkallat.')">
          <input v-model="motivering[u.id]" aria-label="Motivering" placeholder="Varför återkallas uppgifterna?" />
          <button type="submit">Återkalla</button>
          <span v-if="meddelande[u.id]" class="meddelande" role="status">{{ meddelande[u.id] }}</span>
        </form>
      </li>
    </ul>
  </section>
  <section v-if="aterkallade.length" aria-labelledby="uppfoljning-aterkallad-rubrik">
    <h2 id="uppfoljning-aterkallad-rubrik" class="sektion">Återkallad och kasserad budget och utfall</h2>
    <p class="meta">
      Återkallade är tillbakadragna för rättning tills en rättad fil har publicerats. Kasserade publicerades aldrig. Nästa
      inläsning av filen skapar ett nytt utkast.
    </p>
    <ul class="lista">
      <li
        v-for="u in aterkallade"
        :key="u.id"
        class="kort"
        data-testid="aterkallad-uppfoljning"
        :data-id="u.id"
        :data-kasserad="u.publicerad ? undefined : ''"
      >
        <div class="huvud">
          <strong>Budget och utfall {{ u.budgetar }}</strong>
          <span class="etikett" data-status="aterkallad">{{ u.publicerad ? 'Återkallad' : 'Kasserad' }}</span>
          <span class="meta">av {{ u.aterkallad_av }}, {{ datumTid(u.aterkallad) }}</span>
        </div>
        <p class="meta" data-testid="aterkallelse">{{ u.aterkallelse }}</p>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.sektion {
  font-size: 16px;
  margin: 24px 0 8px;
}
.lista {
  list-style: none;
  padding: 0;
  margin: 0;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px 20px;
  margin-bottom: 12px;
}
.huvud {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 12px;
  align-items: baseline;
}
.etikett {
  font-size: 12px;
  padding: 1px 8px;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
}
.meta {
  font-size: 13px;
  color: var(--ink-secondary);
  margin: 8px 0;
}
.rulla {
  overflow-x: auto;
}
.detaljer {
  font-size: 13px;
  margin: 8px 0;
}
.punkter {
  margin: 4px 0;
  padding-left: 20px;
}
.tabell {
  border-collapse: collapse;
  width: 100%;
  font-size: 13px;
}
.tabell th,
.tabell td {
  text-align: left;
  padding: 4px 8px;
  border-bottom: 1px solid var(--line);
}
.tabell tbody th {
  font-weight: 400;
}
.tabell .num {
  text-align: right;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.tabell a {
  color: inherit;
}
[data-avviker='ja'] {
  font-weight: 600;
  outline: 2px solid var(--line-strong);
}
.knappar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-top: 8px;
}
.knappar input {
  font: inherit;
  font-size: 13px;
  min-width: 260px;
  padding: 4px 8px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink);
}
button {
  font: inherit;
  font-size: 13px;
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--ink);
  cursor: pointer;
}
button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.meddelande {
  font-size: 13px;
}
</style>
