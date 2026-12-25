<script setup lang="ts">
import { computed, inject, nextTick, ref, watch, type Ref } from 'vue'
import Artikellankar from '../../components/Artikellankar.vue'
import Arendetidslinje from '../../components/Arendetidslinje.vue'
import Bevakaknapp from '../../components/Bevakaknapp.vue'
import AttSatser from '../../components/AttSatser.vue'
import { useRoute, useRouter } from 'vue-router'
import {
  BEHANDLINGSTYPER, EjInloggad, hamtaBehandling, Saknas, type Behandling, type Jag, type Votering } from '../../api'
import { tidsintervall, namnOchParti, rosttext, sammantradesdatum } from '../../format'
import Harledningsmarkering from '../../components/Harledningsmarkering.vue'
import Kallelsemarkering from '../../components/Kallelsemarkering.vue'
import Underlagslank from '../../components/Underlagslank.vue'
import Periodmarkering from '../../components/Periodmarkering.vue'
import Partimarkering from '../../components/Partimarkering.vue'
import Protokollkalla from '../../components/Protokollkalla.vue'
import Lagvarningsmarkering from '../../components/Lagvarningsmarkering.vue'
import Personrad from '../../components/Personrad.vue'
import Kopplingsformular from '../../components/Kopplingsformular.vue'
import Rattelseformular from '../../components/Rattelseformular.vue'
import Rattelsemarkering from '../../components/Rattelsemarkering.vue'
import Tolkningsmarkering from '../../components/Tolkningsmarkering.vue'
import Markningar from '../../components/Markningar.vue'
import { useBrodsmula } from '../../brodsmula'

const route = useRoute()
const router = useRouter()
const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const arRedaktor = computed(() => jag.value?.roller.includes('redaktor') ?? false)

const b = ref<Behandling | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

async function ladda() {
  laddar.value = true
  fel.value = null
  try {
    b.value = await hamtaBehandling(String(route.params.id), String(route.params.paragraf))
    // Ett sammanslaget sammanträde (#229): adressen byts till det sammanträde det slogs ihop med.
    if (b.value.sammantrade.id !== Number(route.params.id)) {
      router.replace({
        path: `/politik/sammantraden/${b.value.sammantrade.id}/paragraf/${route.params.paragraf}`,
        query: route.query,
        hash: route.hash,
      })
    }
    // Chippet vid behandlingen på sammanträdet leder till #tidningsartiklar (#273).
    laddar.value = false
    if (route.hash) await nextTick(() => document.getElementById(route.hash.slice(1))?.scrollIntoView())
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Saknas ? 'Paragrafen finns inte i sammanträdet.' : e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
/** Efter en koppling för hand: ärendets väg läses om utan att sidan och formulärets besked försvinner. */
async function laddaArendet() {
  try {
    const ny = await hamtaBehandling(String(route.params.id), String(route.params.paragraf))
    if (b.value?.sammantrade.id === ny.sammantrade.id && b.value.paragraf === ny.paragraf) b.value = ny
  } catch (e) {
    if (e instanceof EjInloggad) utloggad()
  }
}
watch(() => [route.params.id, route.params.paragraf], ladda, { immediate: true })
// Bevakningen av ärendet (#307) hör till den som är inloggad.
watch(() => jag.value?.epost, () => void ladda())

const sammantradeslank = computed(() => `/politik/sammantraden/${route.params.id}`)
const lank = (p: number) => `${sammantradeslank.value}/paragraf/${p}`
// Brödsmulan (#262): Politik och beslut › sammanträdet ›. Paragrafen står i h1.
useBrodsmula(() => [
  { namn: b.value ? `${b.value.sammantrade.organ.namn} ${b.value.sammantrade.datum ?? ''}`.trim() : 'Sammanträde', till: sammantradeslank.value },
])

const ANTAL = ['ja', 'nej', 'avstar', 'franvarande'] as const

/** Protokollets text och voteringslistan anger olika siffror. */
function avviker(v: Votering) {
  return ANTAL.some((k) => v.angivet[k] !== null && v.angivet[k] !== v.lista[k])
}
function angivet(v: Votering) {
  return ANTAL.filter((k) => v.angivet[k] !== null)
    .map((k) => `${v.angivet[k]} ${rosttext(k).toLowerCase()}`)
    .join(', ')
}
function vinnande(v: Votering) {
  if (v.vinnare === 'ja') return v.ja_forslag ?? 'ja-förslaget'
  if (v.vinnare === 'nej') return v.nej_forslag ?? 'nej-förslaget'
  return null
}
const voteringsrubrik = (v: Votering, antal: number) => (antal > 1 ? `Votering ${v.nummer}` : 'Votering')
</script>

<template>
  <p v-if="laddar">Hämtar uppgifter…</p>
  <p v-else-if="fel" class="fel">{{ fel }}</p>

  <template v-else-if="b">
    <header class="vyhuvud">
      <p class="overrubrik">
        § {{ b.paragraf }} · {{ b.sammantrade.organ.namn }},
        <span class="forsta-versal">{{ sammantradesdatum(b.sammantrade.datum) }}</span>
      </p>
      <h1>{{ b.rubrik || 'Rubrik saknas' }}</h1>
      <p v-if="b.rubrik_ur_arendelistan" class="ingress" data-testid="rubrik-ur-arendelistan">
        Rubriken hämtad ur ärendelistan. Den hittades inte i paragrafen.
      </p>
      <p v-if="b.sekretess && b.rubrik !== 'Ärendet omfattas av sekretess'" class="ingress" data-testid="sekretess">Ärendet omfattas av sekretess</p>
      <p v-if="b.text_utelamnad" class="ingress" data-testid="text-utelamnad">
        Paragrafens text visas inte här. Den finns i
        <a :href="(b.kalla ?? b.sammantrade.protokoll).url" target="_blank" rel="noopener">kommunens protokoll</a>.
      </p>
      <p v-if="b.rattelser?.rubrik" class="rattelserad">
        <Rattelsemarkering :rattelse="b.rattelser.rubrik" falt="rubrik" />
      </p>
      <p v-if="b.diarienummer.length || b.rattelser?.diarienummer" class="ingress" data-testid="diarienummer">
        Diarienummer {{ b.diarienummer.join(', ') || 'saknas' }}
        <Kallelsemarkering v-if="b.diarienummer_kallelse" :kalla="b.diarienummer_kallelse" />
        <Rattelsemarkering v-if="b.rattelser?.diarienummer" :rattelse="b.rattelser.diarienummer" falt="diarienummer" />
      </p>
      <p class="ingress" data-testid="typ">
        Typ: {{ BEHANDLINGSTYPER.find((t) => t.id === b?.typ)?.namn ?? 'kunde inte klassas' }}
        <Rattelsemarkering v-if="b.rattelser?.typ" :rattelse="b.rattelser.typ" falt="typ" />
      </p>
      <p v-if="b.sittning" class="ingress" data-testid="sittning">
        <template v-if="b.sittning.delegation">Beslut av {{ b.sittning.delegation }} på delegation. </template>
        Sittning {{ b.sittning.nummer }}<template v-if="tidsintervall(b.sittning.starttid, b.sittning.sluttid)"
          >, {{ tidsintervall(b.sittning.starttid, b.sittning.sluttid) }}</template
        ><template v-if="b.sittning.plats"> · {{ b.sittning.plats }}</template>
      </p>
      <p v-if="b.markningar.length" class="markningsrad"><Markningar :markningar="b.markningar" /></p>
      <p class="markering"><Tolkningsmarkering :ocr="b.sammantrade.ocr" :granskad="b.sammantrade.granskad" /></p>
      <Protokollkalla :protokoll="b.kalla ?? b.sammantrade.protokoll" :paragraf="b.paragraf" />
      <!-- Underlaget ur kallelsen på punktens sida i kommunens PDF (#314). -->
      <p v-if="b.underlag" class="ingress">
        <Underlagslank :underlag="b.underlag" etikett="Underlag ur kallelsen," />
      </p>
    </header>

    <Lagvarningsmarkering :sammantrade-id="b.sammantrade.id" :paragraf="b.paragraf" />

    <section v-if="b.paragraftext" class="kort" aria-labelledby="paragraftext-rubrik">
      <h2 id="paragraftext-rubrik">I paragrafen</h2>
      <p class="beslut" data-testid="paragraftext">{{ b.paragraftext }}</p>
    </section>

    <section class="kort" aria-labelledby="beslut-rubrik">
      <h2 id="beslut-rubrik">Beslut</h2>
      <!-- Punktlista från två att-satser, annars löptext (#296). -->
      <AttSatser v-if="b.beslut" class="beslut" data-testid="beslut" :inledning="b.inledning" :att-satser="b.att_satser"
        :lista-fran="2" :tabelletikett="`Tabell i beslutet § ${b.paragraf}`" :olasta-tabeller="b.olasta_tabeller"
        dokument="protokollet" />
      <p v-else class="saknas" data-testid="beslut">Protokollet anger inget beslut för paragrafen.</p>
      <p v-if="b.rattelser?.beslut" class="rattelserad">
        <Rattelsemarkering :rattelse="b.rattelser.beslut" falt="beslut" />
      </p>
      <!-- Skälen står under beslutet men är inte en del av det (#347). -->
      <div v-if="b.aterremisskal.length" class="skal" data-testid="aterremisskal">
        <h3>Skäl för återremiss</h3>
        <div v-for="(s, i) in b.aterremisskal" :key="i" class="skalet" data-testid="skal">
          <p class="beslut" data-testid="skaltext">{{ s.text }}</p>
          <p v-if="s.personer.length" class="anteckning" data-testid="skal-personer">
            Lämnat av <Personrad :personer="s.personer" />
          </p>
        </div>
      </div>
    </section>

    <section v-if="b.arende" class="kort" aria-labelledby="arende-rubrik" data-testid="arende">
      <h2 id="arende-rubrik">Ärende</h2>
      <Arendetidslinje v-if="b.arende.antal_behandlingar > 1" :arende="b.arende" />
      <p v-else class="arendetext">Ingen annan behandling är kopplad till ärendet än.</p>
      <RouterLink :to="`/politik/arenden/${b.arende.id}`" data-testid="arendelank">Ärendets väg ›</RouterLink>
      <Bevakaknapp
        v-if="jag && typeof b.arende.bevakas === 'boolean'"
        v-model:bevakas="b.arende.bevakas"
        :arende-id="b.arende.id"
        :kan-bevakas="b.arende.kan_bevakas ?? false"
      />
    </section>

    <section
      v-if="b.styrande_dokument?.length"
      class="kort"
      aria-labelledby="styrdok-rubrik"
      data-testid="faststallda-dokument"
    >
      <h2 id="styrdok-rubrik">Styrande dokument</h2>
      <p class="arendetext">Fastställde enligt dokumentinformationen (samma organ, datum och diarienummer):</p>
      <ul>
        <li v-for="s in b.styrande_dokument" :key="s.id">
          <RouterLink :to="`/politik/styrande-dokument/${s.id}`">{{ s.titel }}</RouterLink>
        </li>
      </ul>
    </section>

    <section v-if="b.detaljplaner?.length" class="kort" aria-labelledby="plan-rubrik" data-testid="kopplade-planer">
      <h2 id="plan-rubrik">Detaljplaner</h2>
      <p class="arendetext">Behandlingen gäller enligt redaktionen:</p>
      <ul>
        <li v-for="pl in b.detaljplaner" :key="pl.id">
          <RouterLink :to="`/politik/detaljplaner/${pl.id}`">{{ pl.namn }}</RouterLink>
        </li>
      </ul>
    </section>

    <section v-if="b.revision?.length" class="kort" aria-labelledby="revision-rubrik" data-testid="kopplade-granskningar">
      <h2 id="revision-rubrik">Revision</h2>
      <p class="arendetext">Behandlingen är enligt redaktionen ett svar till kommunens revisorer på:</p>
      <ul>
        <li v-for="g in b.revision" :key="g.id">
          <RouterLink :to="`/politik/revision/${g.id}`">{{ g.titel }}</RouterLink> ({{ g.ar }})
        </li>
      </ul>
    </section>

    <Artikellankar :lankar="b.artikellankar ?? []" :sammantrade-id="b.sammantrade.id" :paragraf="b.paragraf" />

    <section v-if="b.yrkanden.length" class="kort" aria-labelledby="yrk-rubrik" data-testid="yrkanden">
      <h2 id="yrk-rubrik">Yrkanden</h2>
      <ul class="yrkanden">
        <li v-for="(y, i) in b.yrkanden" :key="i" data-testid="yrkande">
          <AttSatser :inledning="y.inledning" :att-satser="y.att_satser" />
          <p v-if="y.personer.length" class="anteckning" data-testid="yrkandets-personer">
            <Personrad :personer="y.personer" />
          </p>
        </li>
      </ul>
      <template v-if="b.propositionsordning">
        <h3>Propositionsordning</h3>
        <p class="lopande" data-testid="propositionsordning">{{ b.propositionsordning }}</p>
      </template>
    </section>

    <section
      v-for="v in b.voteringar"
      :id="`votering-${v.nummer}`"
      :key="v.nummer"
      class="kort"
      :aria-labelledby="`vot-rubrik-${v.nummer}`"
      data-testid="votering"
      :data-nummer="v.nummer"
    >
      <h2 :id="`vot-rubrik-${v.nummer}`">
        <a :href="`#votering-${v.nummer}`" class="ankare">{{ voteringsrubrik(v, b.voteringar.length) }}</a>
      </h2>
      <dl class="forslag">
        <dt>Ja</dt>
        <dd data-testid="ja-forslag">{{ v.ja_forslag ?? 'Anges inte i protokollet' }}</dd>
        <dt>Nej</dt>
        <dd data-testid="nej-forslag">{{ v.nej_forslag ?? 'Anges inte i protokollet' }}</dd>
      </dl>

      <p class="utfall" data-testid="utfall">
        <span class="tal">{{ v.lista.ja }}</span> ja, <span class="tal">{{ v.lista.nej }}</span> nej,
        <span class="tal">{{ v.lista.avstar }}</span> avstår<template v-if="v.lista.franvarande">,
          <span class="tal">{{ v.lista.franvarande }}</span> frånvarande</template>
        <span class="anteckning"> enligt voteringslistan</span>
      </p>
      <p v-if="avviker(v)" class="avvikelse" data-testid="avvikelse">
        Protokollets text anger {{ angivet(v) }}. Listan visas som den står i protokollet.
      </p>
      <p v-if="vinnande(v)" data-testid="vinnare">
        <strong>Bifölls:</strong> {{ vinnande(v) }} ({{ v.vinnare }})
      </p>
      <p v-else-if="v.resultat" data-testid="vinnare">
        <strong>Ordföranden konstaterar</strong> att {{ v.resultat }}.
      </p>

      <h3>Per parti</h3>
      <table class="tabell" data-testid="per-parti">
        <thead>
          <tr>
            <th scope="col">Parti</th>
            <th scope="col" class="hoger">Ja</th>
            <th scope="col" class="hoger">Nej</th>
            <th scope="col" class="hoger">Avstår</th>
            <th scope="col" class="hoger">Frånvarande</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in v.per_parti" :key="p.parti ?? ''" data-testid="partirad" :data-parti="p.parti ?? ''">
            <th scope="row"><Partimarkering :parti="p.parti" /></th>
            <td class="tal hoger" data-testid="ja">{{ p.ja }}</td>
            <td class="tal hoger" data-testid="nej">{{ p.nej }}</td>
            <td class="tal hoger" data-testid="avstar">{{ p.avstar }}</td>
            <td class="tal hoger" data-testid="franvarande">{{ p.franvarande }}</td>
          </tr>
        </tbody>
      </table>

      <details class="ledamoter" data-testid="per-ledamot">
        <summary>Röster per ledamot ({{ v.roster.length }})</summary>
        <table class="tabell">
          <thead>
            <tr>
              <th scope="col">Ledamot</th>
              <th scope="col">Parti</th>
              <th scope="col">Röst</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(r, i) in v.roster" :key="i" data-testid="rost" :data-rost="r.rost">
              <th scope="row">
                <RouterLink v-if="r.ledamot_id" :to="`/politik/ledamoter/${r.ledamot_id}`">{{ r.namn }}</RouterLink>
                <template v-else>{{ r.namn ?? 'Tom stol' }}</template>
                <span v-if="r.ersatt" class="anteckning">
                  · ersättare för {{ namnOchParti(r.ersatt.namn, r.ersatt.parti) }}
                </span>
              </th>
              <td><Partimarkering :parti="r.parti" /><Periodmarkering v-if="r.partitillhorighet" :period="r.partitillhorighet" /></td>
              <td>
                {{ rosttext(r.rost) }}
                <Rattelsemarkering v-if="r.rattelser?.rost" :rattelse="r.rattelser.rost" falt="rost" />
              </td>
            </tr>
          </tbody>
        </table>
      </details>
    </section>

    <section v-if="b.reservationer.length" class="kort" aria-labelledby="res-rubrik" data-testid="reservationer">
      <h2 id="res-rubrik">Reservationer</h2>
      <ul class="yrkanden">
        <li v-for="(r, i) in b.reservationer" :key="i" data-testid="reservation">
          <p class="yrkandetext">{{ r.text }}</p>
          <p v-if="r.partier.length || r.personer.length" class="anteckning">
            <template v-for="p in r.partier" :key="p"><Partimarkering :parti="p" />{{ ' ' }}</template>
            <template v-for="(p, j) in r.personer" :key="p.namn">
              <template v-if="j || r.partier.length"> · </template>
              <RouterLink v-if="p.ledamot_id" :to="`/politik/ledamoter/${p.ledamot_id}`">{{ p.namn }}</RouterLink>
              <template v-else>{{ p.namn }}</template>
              {{ ' ' }}<Partimarkering :parti="p.parti" /><Periodmarkering v-if="p.partitillhorighet" :period="p.partitillhorighet" />
            </template>
          </p>
        </li>
      </ul>
    </section>

    <section class="kort" aria-labelledby="besl-rubrik" data-testid="beslutande">
      <h2 id="besl-rubrik">Beslutande vid paragrafen <span class="antal">({{ b.beslutande.length }})</span></h2>
      <p class="ingress">
        Räknat ur närvarolistan, med hänsyn till jäv och ersättare som tjänstgjorde bara vid vissa paragrafer.
      </p>
      <ul class="personer">
        <li v-for="p in b.beslutande" :key="p.namn" data-testid="person">
          <RouterLink v-if="p.ledamot_id" :to="`/politik/ledamoter/${p.ledamot_id}`">{{ p.namn }}</RouterLink>
          <template v-else>{{ p.namn }}</template>
          <Partimarkering :parti="p.parti" />
          <Harledningsmarkering v-if="p.parti_harlett" :kalla="p.parti_harlett" />
          <Periodmarkering v-if="p.partitillhorighet" :period="p.partitillhorighet" />
          <Rattelsemarkering v-if="p.rattelser?.parti" :rattelse="p.rattelser.parti" falt="parti" />
          <span v-if="p.tjanstgor_for" class="anteckning">
            tjänstgör för {{ namnOchParti(p.tjanstgor_for.namn, p.tjanstgor_for.parti) }}
          </span>
        </li>
      </ul>
      <template v-if="b.jav.length">
        <h3>Jäv</h3>
        <ul class="personer" data-testid="jav">
          <li v-for="p in b.jav" :key="p.namn">
            <RouterLink v-if="p.ledamot_id" :to="`/politik/ledamoter/${p.ledamot_id}`">{{ p.namn }}</RouterLink>
            <template v-else>{{ p.namn }}</template>
            <Partimarkering :parti="p.parti" />
            <Harledningsmarkering v-if="p.parti_harlett" :kalla="p.parti_harlett" />
            <Periodmarkering v-if="p.partitillhorighet" :period="p.partitillhorighet" />
          </li>
        </ul>
      </template>
    </section>

    <section v-if="arRedaktor" class="kort" aria-labelledby="koppla-rubrik" data-testid="koppla">
      <h2 id="koppla-rubrik">Koppla till ett annat ärende</h2>
      <p class="ingress">
        Gör det här när behandlingen hör till samma ärende som en annan men plattformen inte har kopplat ihop dem. Sök upp
        den andra behandlingen och ange varför de hör ihop. Kopplingen gäller direkt och kan ändras i efterhand.
      </p>
      <Kopplingsformular
        :key="`${b.sammantrade.id}/${b.paragraf}`"
        :behandling="b"
        @utloggad="utloggad"
        @kopplad="laddaArendet"
      />
    </section>

    <section v-if="arRedaktor" class="kort" aria-labelledby="ratt-rubrik" data-testid="ratta">
      <h2 id="ratt-rubrik">Rätta en uppgift</h2>
      <p class="ingress">
        Rättelsen sparas som utkast. Den visas för läsarna först när en annan person med rollen utgivare har granskat
        och publicerat den. Tolkningen ändras inte och visas tillsammans med rättelsen.
      </p>
      <Rattelseformular :behandling="b" @utloggad="utloggad" />
    </section>

    <nav class="blader" aria-label="Paragrafer">
      <RouterLink v-if="b.foregaende !== null" :to="lank(b.foregaende)" data-testid="foregaende">
        ‹ § {{ b.foregaende }}
      </RouterLink>
      <span v-else />
      <RouterLink v-if="b.nasta !== null" :to="lank(b.nasta)" data-testid="nasta">§ {{ b.nasta }} ›</RouterLink>
    </nav>
  </template>
</template>

<style scoped>
.markningsrad {
  margin: 8px 0 0;
}
.vyhuvud {
  margin-bottom: 24px;
}
.overrubrik {
  font-size: 13px;
  color: var(--ink-secondary);
  margin: 0 0 4px;
}
.forsta-versal {
  display: inline-block;
}
.ingress {
  color: var(--ink-secondary);
  margin: 0;
  max-width: 70ch;
}
.markering {
  margin: 12px 0 0;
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
.kort h3 {
  font-size: 14px;
  margin: 20px 0 8px;
}
.antal {
  color: var(--ink-muted);
  font-weight: 400;
}
.rattelserad {
  margin: 8px 0 0;
}
.arendetext {
  margin: 0 0 8px;
}
.beslut {
  white-space: pre-line;
  max-width: 80ch;
  margin: 0;
}
.skal {
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
.kort .skal h3 {
  margin-top: 0;
}
.skalet + .skalet {
  margin-top: 12px;
}
.skalet .anteckning {
  margin: 4px 0 0;
  font-size: 13px;
}
.personer {
  columns: 3 240px;
  margin: 12px 0 0;
  padding: 0;
  list-style: none;
  font-size: 13px;
}
.personer li {
  break-inside: avoid;
}
/* Målstorlek (#264): namnen står tätt i spalter, så länken är 24 px hög. */
.personer li > a {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
}
.anteckning {
  display: block;
  font-size: 12px;
  color: var(--ink-muted);
}
.saknas {
  color: var(--ink-muted);
  font-style: italic;
}
.blader {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
}
.blader a {
  color: var(--accent);
}
.fel {
  color: var(--status-critical);
}
.yrkanden {
  list-style: none;
  margin: 0;
  padding: 0;
}
.yrkanden > li {
  padding: 8px 0;
  border-bottom: 1px solid var(--line);
}
.yrkanden > li:last-child {
  border-bottom: none;
}
.yrkandetext,
.lopande {
  margin: 0;
  max-width: 80ch;
}
.yrkanden .anteckning {
  display: block;
  margin-top: 4px;
  font-size: 13px;
}
.ankare {
  color: inherit;
  text-decoration: none;
}
.ankare:hover {
  text-decoration: underline;
}
.forslag {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 4px 16px;
  margin: 0 0 12px;
  max-width: 80ch;
}
.forslag dt {
  font-weight: 600;
  color: var(--ink-secondary);
}
.forslag dd {
  margin: 0;
}
.utfall {
  margin: 0 0 8px;
}
.tal {
  font-variant-numeric: tabular-nums;
}
.avvikelse {
  color: var(--status-warning);
  font-size: 13px;
  margin: 0 0 8px;
}
.tabell {
  border-collapse: collapse;
  font-size: 13px;
  width: 100%;
  max-width: 640px;
}
.tabell th,
.tabell td {
  padding: 6px 16px 6px 0;
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
}
.tabell thead th {
  color: var(--ink-secondary);
  font-weight: 600;
  white-space: nowrap;
}
.tabell tbody th {
  font-weight: 400;
}
.hoger {
  text-align: right !important;
}
.ledamoter {
  margin-top: 16px;
}
.ledamoter summary {
  cursor: pointer;
  font-weight: 600;
  font-size: 14px;
  margin-bottom: 8px;
}
</style>
