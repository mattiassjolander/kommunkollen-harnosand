<script setup lang="ts">
import { computed, inject, nextTick, ref, watch, type Ref } from 'vue'
import GemensamNamnd from '../../components/GemensamNamnd.vue'
import Artikellankar from '../../components/Artikellankar.vue'
import AttSatser from '../../components/AttSatser.vue'
import { useRoute, useRouter } from 'vue-router'
import {
  EjInloggad,
  hamtaSammantrade,
  Saknas,
  TIDNINGSARTIKLAR,
  type Jag,
  type KommandeSammantrade as Kommande,
  type Markningsid,
  type Person,
  type Sammantrade,
  type Sammanstallningsfilter,
} from '../../api'
import { tidsintervall, paragraftext, parti, sammantradesdatum } from '../../format'
import Harledningsmarkering from '../../components/Harledningsmarkering.vue'
import Kallelsemarkering from '../../components/Kallelsemarkering.vue'
import Periodmarkering from '../../components/Periodmarkering.vue'
import Partimarkering from '../../components/Partimarkering.vue'
import Rattelseformular from '../../components/Rattelseformular.vue'
import Rattelsemarkering from '../../components/Rattelsemarkering.vue'
import Protokollkalla from '../../components/Protokollkalla.vue'
import Lagvarningsmarkering from '../../components/Lagvarningsmarkering.vue'
import Tolkningsmarkering from '../../components/Tolkningsmarkering.vue'
import Protokollgranskning from '../../components/Protokollgranskning.vue'
import Felaktighetsmarkering from '../../components/Felaktighetsmarkering.vue'
import Avvikelsetext from '../../components/Avvikelsetext.vue'
import Markningar from '../../components/Markningar.vue'
import Markningsfilter from '../../components/Markningsfilter.vue'
import Protokollsammanstallning from '../../components/Protokollsammanstallning.vue'
import IKorthet from '../../components/IKorthet.vue'
import Tidningsartikelchip from '../../components/Tidningsartikelchip.vue'
import KommandeSammantrade from '../../components/KommandeSammantrade.vue'
import Underlagslank from '../../components/Underlagslank.vue'
import OlastParagraf from '../../components/OlastParagraf.vue'

const route = useRoute()
const router = useRouter()
const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const arRedaktor = computed(() => jag.value?.roller.includes('redaktor') ?? false)
// Granskningen av protokollet (#176) gör en redaktör eller utgivare.
const kanGranska = computed(() => arRedaktor.value || (jag.value?.roller.includes('utgivare') ?? false))

const s = ref<Sammantrade | null>(null)
// Ett planerat sammanträde med en läst kallelse (#314). När protokollet kommer är det samma sida.
const kommande = ref<Kommande | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

async function ladda() {
  laddar.value = true
  fel.value = null
  try {
    const svar = await hamtaSammantrade(String(route.params.id))
    kommande.value = 'kommande' in svar ? svar : null
    s.value = 'kommande' in svar ? null : svar
    // Ett sammanslaget sammanträde (#229): adressen byts till det sammanträde det slogs ihop med.
    if (svar.id !== Number(route.params.id)) {
      router.replace({ path: `/politik/sammantraden/${svar.id}`, query: route.query, hash: route.hash })
    }
    // Chippet i sammanträdeslistan leder till #tidningsartiklar (#273). Sidan finns först när sammanträdet är hämtat.
    laddar.value = false
    if (route.hash) await nextTick(() => document.getElementById(route.hash.slice(1))?.scrollIntoView())
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof Saknas ? 'Sammanträdet finns inte.' : e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
}
watch(() => route.params.id, ladda, { immediate: true })

// Efter en granskning hämtas sammanträdet om, utan att sidan laddas om.
async function granskningenAndrad() {
  try {
    const svar = await hamtaSammantrade(String(route.params.id))
    if (!('kommande' in svar)) s.value = svar
  } catch {
    /* markeringen uppdateras vid nästa laddning */
  }
}

const GRUPPER: { kategori: Person['kategori']; titel: string }[] = [
  { kategori: 'beslutande', titel: 'Beslutande' },
  { kategori: 'ej_tjanstgorande', titel: 'Närvarande ersättare, ej tjänstgörande' },
  { kategori: 'franvarande', titel: 'Frånvarande' },
  { kategori: 'ovrig', titel: 'Övriga närvarande' },
]
const narvaro = computed(() =>
  GRUPPER.map((g) => ({ ...g, personer: s.value?.narvaro.filter((p) => p.kategori === g.kategori) ?? [] })).filter(
    (g) => g.personer.length,
  ),
)

function anteckning(p: Person): string {
  const delar: string[] = []
  if (p.tom_plats) delar.push(`Tom plats (${p.namn} var frånvarande)`)
  if (p.tjanstgor_for) delar.push(`Tjänstgör för ${p.tjanstgor_for.namn} (${parti(p.tjanstgor_for.parti)})`)
  if (p.paragrafer)
    delar.push(`${p.kategori === 'beslutande' ? 'Beslutande' : 'Närvarande'} vid ${paragraftext(p.paragrafer)}`)
  if (p.jav.length) delar.push(`Jäv ${paragraftext(p.jav)}`)
  return delar.join(' · ')
}
// Filtret på märkning (#162) speglas i URL:en. Det har också valet Har tidningsartiklar (#273), som inte är en märkning.
const markning = computed<Markningsid | typeof TIDNINGSARTIKLAR | ''>({
  get: () => (typeof route.query.markning === 'string' ? (route.query.markning as Markningsid) : ''),
  set: (v) => router.replace({ query: { ...route.query, markning: v || undefined, visa: undefined }, hash: route.hash }),
})
const markningsantal = computed(() => {
  const antal: Partial<Record<Markningsid, number>> = {}
  for (const b of s.value?.behandlingar ?? []) for (const m of b.markningar) antal[m.id] = (antal[m.id] ?? 0) + 1
  return antal
})
const tidningsartikelantal = computed(() => s.value?.behandlingar.filter((b) => b.tidningsartiklar).length ?? 0)
// Ett tal i sammanställningen (#195) visar bara sina paragrafer, och valet speglas i URL:en (visa=).
const VISA: Record<Sammanstallningsfilter, string> = {
  arenden: 'ärenden',
  beslut: 'beslut',
  forslag_vidare: 'förslag vidare',
  information: 'informationsärenden',
  oenighet: 'med oenighet',
  votering: 'med votering',
  reservation: 'med reservation',
  aterremitterad: 'återremitterade',
  bordlagd: 'bordlagda',
  jav: 'med anmält jäv',
  motioner: 'med nya motioner',
  medborgarforslag: 'med nya medborgarförslag',
  interpellationer: 'med nya interpellationer',
  i_korthet: 'med oenighet, återremiss eller bordläggning',
}
const visa = computed<Sammanstallningsfilter | ''>({
  get: () => {
    const v = route.query.visa
    return typeof v === 'string' && v in VISA ? (v as Sammanstallningsfilter) : ''
  },
  // Ett tal ersätter märkningsfiltret, så att listan inte filtreras på två sätt utan att det syns.
  set: (v) => router.replace({ query: { ...route.query, visa: v || undefined, markning: undefined }, hash: route.hash }),
})
const visadeParagrafer = computed(() =>
  visa.value && s.value?.sammanstallning ? new Set(s.value.sammanstallning.filter[visa.value] ?? []) : null,
)
const visade = computed(
  () =>
    s.value?.behandlingar.filter(
      (b) =>
        (!markning.value ||
          (markning.value === TIDNINGSARTIKLAR ? !!b.tidningsartiklar : b.markningar.some((m) => m.id === markning.value))) &&
        (!visadeParagrafer.value || visadeParagrafer.value.has(b.paragraf)),
    ) ?? [],
)
/**
 * Paragraferna som inte kunde läsas (#358), på sin plats i listan: de mellan den föregående behandlingen och
 * `paragraf`, eller de efter den sista (null). I en filtrerad lista visas de inte.
 */
function olastaFore(paragraf: number | null) {
  if (markning.value || visa.value || !s.value) return []
  const nummer = s.value.behandlingar.map((b) => b.paragraf)
  const fore = Math.max(0, ...nummer.filter((n) => paragraf === null || n < paragraf))
  return s.value.olasta_paragrafer.filter((p) => p.paragraf > fore && (paragraf === null || p.paragraf < paragraf))
}
const tid = computed(() => (s.value ? tidsintervall(s.value.starttid, s.value.sluttid) : null))
// Paragrafer som en sittning beslutade på delegation (#85).
const delegation = computed(
  () => new Map(s.value?.sittningar.flatMap((x) => (x.delegation ? x.paragrafer.map((p) => [p, x.delegation!]) : [])) ?? []),
)
</script>

<template>
  <p v-if="laddar">Hämtar uppgifter…</p>
  <p v-else-if="fel" class="fel">{{ fel }}</p>

  <KommandeSammantrade v-else-if="kommande" :s="kommande" />

  <template v-else-if="s">
    <header class="vyhuvud">
      <h1>{{ s.organ.namn }}</h1>
      <p class="ingress" data-testid="sammantradesinfo">
        <span class="forsta-versal">{{ sammantradesdatum(s.datum) }}</span>
        <template v-if="tid">, {{ tid }}</template>
        <template v-if="s.plats"> · {{ s.plats }}</template>
        <template v-if="s.paragrafer">
          · {{ s.paragrafer[0] === s.paragrafer[1] ? `§ ${s.paragrafer[0]}` : `§§ ${s.paragrafer[0]}–${s.paragrafer[1]}` }}
        </template>
      </p>
      <p class="markering">
        <Tolkningsmarkering :ej-tolkad="s.tolkning === 'ej_tolkad'" :ocr="s.ocr" :granskad="s.granskad" />
        <Felaktighetsmarkering :sammantrade="s" />
      </p>
      <GemensamNamnd :organ="s.organ.id" />
      <Protokollkalla :protokoll="s.protokoll" :dokument="s.dokument" />
    </header>

    <Protokollgranskning v-if="kanGranska" :sammantrade-id="s.id" @andrat="granskningenAndrad" />
    <Lagvarningsmarkering :sammantrade-id="s.id" />

    <Protokollsammanstallning
      v-model="visa"
      :sammantrade-id="s.id"
      :sammanstallning="s.sammanstallning"
      :ej-tolkad="s.tolkning === 'ej_tolkad'"
      :ocr="s.ocr"
      :granskad="s.granskad"
    />

    <!-- I korthet (#293): bara för tolkade protokoll, mellan sammanställningen och Behandlingar. -->
    <IKorthet
      v-if="s.tolkning !== 'ej_tolkad' && s.sammanstallning?.i_korthet"
      v-model="visa"
      :sammantrade-id="s.id"
      :i-korthet="s.sammanstallning.i_korthet"
    />

    <section v-if="s.avvikelser.length" class="kort avvikelser" data-testid="avvikelser" aria-labelledby="avv-rubrik">
      <h2 id="avv-rubrik">Avvikelser vid tolkningen</h2>
      <p class="ingress">Det här stämde inte med det förväntade när protokollet lästes. Kontrollera mot protokollet.</p>
      <ul>
        <li v-for="(a, i) in s.avvikelser" :key="i"><Avvikelsetext :avvikelse="a" /></li>
      </ul>
    </section>

    <section v-if="s.sittningar.length" class="kort" aria-labelledby="sitt-rubrik" data-testid="sittningar">
      <h2 id="sitt-rubrik">Sittningar</h2>
      <p class="ingress">
        Protokollet omfattar {{ s.sittningar.length }} sittningar samma dag, var och en med egen plats, tid och
        beslutande.
      </p>
      <div v-for="x in s.sittningar" :key="x.nummer" class="sittning" data-testid="sittning">
        <h3>Sittning {{ x.nummer }} · {{ paragraftext(x.paragrafer) }}</h3>
        <p class="sittningsinfo">
          <template v-if="tidsintervall(x.starttid, x.sluttid)">{{ tidsintervall(x.starttid, x.sluttid) }}</template>
          <template v-if="x.plats"><template v-if="x.starttid"> · </template>{{ x.plats }}</template>
        </p>
        <p v-if="x.delegation" class="delegation" data-testid="delegation">Beslut av {{ x.delegation }} på delegation</p>
        <p class="sittningsinfo" data-testid="sittningens-beslutande">
          Beslutande ({{ x.beslutande.length }}):
          <template v-for="(p, i) in x.beslutande" :key="p.namn"
            ><template v-if="i">, </template
            ><RouterLink v-if="p.ledamot_id" :to="`/politik/ledamoter/${p.ledamot_id}`">{{ p.namn }}</RouterLink
            ><template v-else>{{ p.namn }}</template> ({{ parti(p.parti) }})</template
          >
        </p>
      </div>
    </section>

    <Artikellankar :lankar="s.artikellankar ?? []" :sammantrade-id="s.id" :paragraf="null" />

    <section class="kort" aria-labelledby="beh-rubrik">
      <h2 id="beh-rubrik">Behandlingar</h2>
      <p v-if="!s.behandlingar.length" class="ingress">Inga behandlingar kunde läsas ur protokollet.</p>
      <div v-else class="filterrad">
        <Markningsfilter v-model="markning" :antal="markningsantal" :tidningsartiklar="tidningsartikelantal" />
        <p v-if="markning || visa" class="antal-visade" data-testid="antal-visade">
          {{ visade.length }} av {{ s.behandlingar.length }} behandlingar<template v-if="visa">: {{ VISA[visa] }}</template>
          <button v-if="visa" type="button" class="visa-alla" data-testid="visa-alla" @click="visa = ''">Visa alla</button>
        </p>
      </div>
      <ol class="behandlingar" data-testid="behandlingar">
        <template v-for="b in visade" :key="b.paragraf">
        <OlastParagraf v-for="p in olastaFore(b.paragraf)" :key="`olast-${p.paragraf}`" :olast="p" />
        <li data-testid="behandling" :data-paragraf="b.paragraf">
          <RouterLink :to="`/politik/sammantraden/${s.id}/paragraf/${b.paragraf}`" class="paragraf">
            <span class="nr">§ {{ b.paragraf }}</span>
            <span class="rubrik">{{ b.rubrik || 'Rubrik saknas' }}</span>
          </RouterLink>
          <span v-if="b.rubrik_ur_arendelistan" class="etikett" data-testid="rubrik-ur-arendelistan">
            Rubriken hämtad ur ärendelistan
          </span>
          <span
            v-if="b.ocr"
            class="etikett"
            data-testid="paragraf-ocr"
            title="Sidan är publicerad som en bild utan text. Texten är läst med OCR (textigenkänning) och kan innehålla läsfel."
          >
            Läst med OCR
          </span>
          <span v-if="b.dokument" class="etikett" data-testid="behandlingens-dokument">Källa: {{ b.dokument.text }}</span>
          <span v-if="b.diarienummer.length" class="dnr">{{ b.diarienummer.join(', ') }}</span>
          <Kallelsemarkering v-if="b.diarienummer_kallelse" :kalla="b.diarienummer_kallelse" />
          <!-- Underlaget ur kallelsen på punktens sida i kommunens PDF (#314). -->
          <Underlagslank v-if="b.underlag" class="underlag" :underlag="b.underlag" etikett="Underlag ur kallelsen," />
          <Markningar :markningar="b.markningar" class="chips" />
          <Tidningsartikelchip
            v-if="b.tidningsartiklar"
            :antal="b.tidningsartiklar"
            :till="`/politik/sammantraden/${s.id}/paragraf/${b.paragraf}#tidningsartiklar`"
            class="artikelchip"
          />
          <span v-if="delegation.has(b.paragraf)" class="etikett" data-testid="pa-delegation">
            Beslut av {{ delegation.get(b.paragraf) }} på delegation
          </span>
          <span v-if="b.rattelser && Object.keys(b.rattelser).length" class="etikett" data-testid="har-rattelse">
            Rättad av redaktionen
          </span>
          <p v-if="b.sekretess && b.rubrik !== 'Ärendet omfattas av sekretess'" class="beslut" data-testid="sekretess">Ärendet omfattas av sekretess</p>
          <p v-if="b.text_utelamnad" class="beslut" data-testid="text-utelamnad">
            Paragrafens text visas inte här. Den finns i
            <a :href="s.protokoll?.url" target="_blank" rel="noopener">kommunens protokoll</a>.
          </p>
          <!-- Punktlista från två att-satser, annars löptext (#296). -->
          <AttSatser v-if="b.beslut" class="beslut" data-testid="beslutstext" :inledning="b.inledning"
            :att-satser="b.att_satser" :lista-fran="2" :tabelletikett="`Tabell i beslutet § ${b.paragraf}`"
            :olasta-tabeller="b.olasta_tabeller" dokument="protokollet" />
          <p v-else-if="b.paragraftext" class="beslut" data-testid="paragraftext">{{ b.paragraftext }}</p>
        </li>
        </template>
        <OlastParagraf v-for="p in olastaFore(null)" :key="`olast-${p.paragraf}`" :olast="p" />
      </ol>
    </section>

    <section class="kort" aria-labelledby="narv-rubrik" data-testid="narvaro">
      <h2 id="narv-rubrik">Närvaro</h2>
      <p class="ingress">Som protokollet anger det, med partitillhörighet vid det här sammanträdet.</p>
      <p v-if="!narvaro.length" class="ingress">Närvarolistan kunde inte läsas ur protokollet.</p>
      <div v-for="g in narvaro" :key="g.kategori" class="grupp">
        <h3>{{ g.titel }} <span class="antal">({{ g.personer.length }})</span></h3>
        <table class="tabell" :data-testid="`narvaro-${g.kategori}`">
          <thead>
            <tr>
              <th scope="col">Namn</th>
              <th scope="col">Parti</th>
              <th scope="col">Roll</th>
              <th scope="col">Anteckning</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in g.personer" :key="p.namn + p.roll" data-testid="person">
              <th scope="row">
                <RouterLink v-if="p.ledamot_id" :to="`/politik/ledamoter/${p.ledamot_id}`">{{ p.namn }}</RouterLink>
                <template v-else>{{ p.namn }}</template>
              </th>
              <td>
                <Partimarkering :parti="p.parti" />
                <Harledningsmarkering v-if="p.parti_harlett" :kalla="p.parti_harlett" />
                <Periodmarkering v-if="p.partitillhorighet" :period="p.partitillhorighet" />
                <Rattelsemarkering v-if="p.rattelser?.parti" :rattelse="p.rattelser.parti" falt="parti" />
              </td>
              <td>{{ p.roll ?? '–' }}</td>
              <td>{{ anteckning(p) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="arRedaktor && s.narvaro.length" class="kort" aria-labelledby="ratta-rubrik">
      <h2 id="ratta-rubrik">Rätta parti i närvarolistan</h2>
      <p class="ingress">
        Rättelsen sparas som utkast. Den visas för läsarna när en annan person med rollen utgivare har granskat och
        publicerat den. Ett härlett parti kan bekräftas på samma sätt.
      </p>
      <Rattelseformular
        :narvaro="{ sammantrade_id: s.id, personer: s.narvaro.filter((p) => p.kategori !== 'ovrig') }"
        @utloggad="utloggad"
      />
    </section>
  </template>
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
.markering {
  margin: 12px 0 0;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: baseline;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 24px;
  margin-bottom: 24px;
  overflow-x: auto;
}
.kort h2 {
  margin-bottom: 12px;
}
.avvikelser ul {
  margin: 12px 0 0;
  padding-left: 20px;
  font-size: 13px;
}
.filterrad {
  display: flex;
  align-items: flex-end;
  gap: 16px;
  margin-bottom: 8px;
}
.antal-visade {
  margin: 0;
  font-size: 13px;
  color: var(--ink-secondary);
}
.chips {
  margin-left: 8px;
}
.artikelchip {
  margin-left: 8px;
  vertical-align: 1px;
}
.visa-alla {
  margin-left: 8px;
  padding: 2px 10px;
  font: inherit;
  font-size: 12px;
  color: var(--ink);
  background: var(--surface-raised);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  cursor: pointer;
}
.behandlingar {
  list-style: none;
  margin: 0;
  padding: 0;
}
.behandlingar li {
  padding: 12px 0;
  border-bottom: 1px solid var(--line);
}
.paragraf {
  display: inline-flex;
  align-items: baseline;
  gap: 12px;
  /* Målstorlek (#264): minst 24 px hög, eftersom märkningarna står tätt intill. */
  min-height: 24px;
  padding-block: 2px;
  font-weight: 600;
  color: var(--ink);
  text-decoration: none;
}
.paragraf:hover .rubrik {
  color: var(--accent);
  text-decoration: underline;
}
.nr {
  min-width: 48px;
  font-variant-numeric: tabular-nums;
  color: var(--ink-secondary);
}
.dnr {
  margin-left: 12px;
  font-size: 12px;
  color: var(--ink-muted);
}
.underlag {
  margin-left: 12px;
}
.etikett {
  margin-left: 8px;
  padding: 1px 6px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  font-size: 11px;
  color: var(--ink-secondary);
  white-space: nowrap;
}
.beslut {
  margin: 6px 0 0 60px;
  font-size: 13px;
  color: var(--ink-secondary);
  white-space: pre-line;
  max-width: 80ch;
}
.sittning + .sittning {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
.sittning h3 {
  font-size: 14px;
  margin: 16px 0 4px;
}
.sittningsinfo,
.delegation {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--ink-secondary);
  max-width: 80ch;
}
.sittningsinfo a {
  color: var(--accent);
}
.delegation {
  color: var(--ink);
  font-weight: 600;
}
.grupp + .grupp {
  margin-top: 20px;
}
.grupp h3 {
  font-size: 14px;
  margin: 16px 0 8px;
}
.antal {
  color: var(--ink-muted);
  font-weight: 400;
}
.tabell {
  border-collapse: collapse;
  font-size: 13px;
  width: 100%;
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
  font-weight: 600;
}
.saknas {
  color: var(--ink-muted);
  font-style: italic;
}
.fel {
  color: var(--status-critical);
}
</style>
