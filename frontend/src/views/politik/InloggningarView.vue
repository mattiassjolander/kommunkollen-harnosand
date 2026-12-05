<script setup lang="ts">
// Inloggningsloggen (#227): vem som har loggat in och när, de senaste 3 månaderna. Bara för utgivare.
// Loggen har ingen e-postadress. Ett konto känns igen på sin pseudonyma kod, även om namnet ändras. Senast aktiv
// (#270) sparas med samma kod.
import { computed, inject, onMounted, ref, type Ref } from 'vue'
import { EjBehorig, EjInloggad, hamtaInloggningslogg, type Inloggningslogg, type Jag } from '../../api'
import { tabelldatum } from '../../format'

const utloggad = inject<() => void>('utloggad', () => {})
const jag = inject<Ref<Jag | null>>('jag', ref(null))
const behorig = computed(() => !!jag.value?.roller.includes('utgivare'))

const logg = ref<Inloggningslogg | null>(null)
const laddar = ref(true)
const fel = ref<string | null>(null)

const ROLLER: Record<string, string> = { lasare: 'läsare', redaktor: 'redaktör', utgivare: 'utgivare' }
const METODER: Record<string, string> = { google: 'Google', test: 'Test' }
const rolltext = (roller: string[]) => roller.map((r) => ROLLER[r] ?? r).join(', ')

const nekadeTotalt = computed(() =>
  (logg.value?.nekade ?? []).reduce((n, d) => n + d.ej_behorig + d.misslyckad, 0),
)

onMounted(async () => {
  if (!behorig.value) return void (laddar.value = false)
  try {
    logg.value = await hamtaInloggningslogg()
  } catch (e) {
    if (e instanceof EjInloggad) return utloggad()
    fel.value = e instanceof EjBehorig ? 'Inloggningarna visas bara för utgivare.' : e instanceof Error ? e.message : String(e)
  } finally {
    laddar.value = false
  }
})
</script>

<template>
  <header class="vyhuvud">
    <h1>Inloggningar</h1>
    <p class="ingress">
      Vem som har loggat in i Kommunkollen och när, de senaste 3 månaderna. Äldre poster tas bort automatiskt. Loggen
      sparar inga e-postadresser, IP-adresser eller webbläsare. Ett konto känns igen på sin kod, som är densamma även
      om namnet ändras. Nekade försök sparas bara med tid och skäl. Senast aktiv är när kontot senast använde
      plattformen, uppdaterat högst var femte minut. Kontona hanteras under
      <RouterLink to="/redaktion/redaktionen">Redaktionen</RouterLink>.
    </p>
  </header>

  <p v-if="!behorig" class="saknas" data-testid="ej-behorig">Inloggningarna visas bara för utgivare.</p>
  <p v-else-if="laddar" class="saknas">Hämtar inloggningarna …</p>
  <p v-else-if="fel" class="saknas fel" role="alert">{{ fel }}</p>
  <template v-else-if="logg">
    <section class="kort" aria-labelledby="rubrik-konton">
      <h2 id="rubrik-konton">Konton</h2>
      <p v-if="!logg.konton.length" class="saknas">Ingen har loggat in de senaste 3 månaderna.</p>
      <table v-else class="tabell" data-testid="konton">
        <thead>
          <tr>
            <th scope="col">Namn</th>
            <th scope="col">Kod</th>
            <th scope="col">Roller</th>
            <th scope="col">Senaste inloggning</th>
            <th scope="col">Senast aktiv</th>
            <th scope="col" class="hoger">Inloggningar</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="k in logg.konton" :key="k.kod" data-testid="konto">
            <th scope="row">{{ k.namn }}</th>
            <td><code>{{ k.kod }}</code></td>
            <td>{{ rolltext(k.roller) }}</td>
            <td class="siffror">{{ tabelldatum(k.senaste) }}</td>
            <td class="siffror" data-testid="senast-aktiv">{{ tabelldatum(k.senast_aktiv) }}</td>
            <td class="hoger siffror">{{ k.antal }}</td>
          </tr>
        </tbody>
      </table>
    </section>

    <section class="kort" aria-labelledby="rubrik-inloggningar">
      <h2 id="rubrik-inloggningar">Alla inloggningar</h2>
      <p v-if="!logg.inloggningar.length" class="saknas">Inga inloggningar de senaste 3 månaderna.</p>
      <table v-else class="tabell" data-testid="inloggningar">
        <thead>
          <tr>
            <th scope="col">Tid</th>
            <th scope="col">Namn</th>
            <th scope="col">Kod</th>
            <th scope="col">Roller</th>
            <th scope="col">Metod</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(i, n) in logg.inloggningar" :key="n" data-testid="inloggning">
            <td class="siffror">{{ tabelldatum(i.tid) }}</td>
            <td>{{ i.namn }}</td>
            <td><code>{{ i.kod }}</code></td>
            <td>{{ rolltext(i.roller) }}</td>
            <td data-testid="metod">{{ METODER[i.metod] ?? i.metod }}</td>
          </tr>
        </tbody>
      </table>
    </section>

    <section class="kort" aria-labelledby="rubrik-nekade">
      <h2 id="rubrik-nekade">Nekade försök per dag</h2>
      <p class="forklaring">
        <strong>Ej behörig:</strong> kontot finns inte bland kontona under Redaktionen eller har en overifierad
        e-postadress.
        <strong>Misslyckad:</strong> inloggningen avbröts eller kunde inte slutföras.
      </p>
      <p v-if="!nekadeTotalt" class="saknas">Inga nekade försök de senaste 3 månaderna.</p>
      <table v-else class="tabell" data-testid="nekade">
        <thead>
          <tr>
            <th scope="col">Dag</th>
            <th scope="col" class="hoger">Ej behörig</th>
            <th scope="col" class="hoger">Misslyckad</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in logg.nekade" :key="d.dag">
            <td class="siffror">{{ tabelldatum(d.dag) }}</td>
            <td class="hoger siffror">{{ d.ej_behorig }}</td>
            <td class="hoger siffror">{{ d.misslyckad }}</td>
          </tr>
        </tbody>
      </table>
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
.saknas {
  color: var(--ink-secondary);
}
.fel {
  color: var(--status-critical);
}
.forklaring {
  margin: 0 0 12px;
  font-size: 13px;
  color: var(--ink-secondary);
  max-width: 70ch;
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
.siffror {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.hoger {
  text-align: right !important;
}
code {
  font-size: 12px;
  color: var(--ink-secondary);
}
</style>
