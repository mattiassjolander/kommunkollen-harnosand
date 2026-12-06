<script setup lang="ts">
// Alla begreppsförklaringar i bokstavsordning (#236), grupperade efter begynnelsebokstav. Varje begrepp har ett
// ankare, till exempel /begrepp#soliditet.
import { computed, nextTick, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { iBokstavsordning, type Begrepp } from '../begrepp'

const versal = (s: string) => s.charAt(0).toLocaleUpperCase('sv') + s.slice(1)

const bokstaver = computed(() => {
  const grupper: { bokstav: string; begrepp: Begrepp[] }[] = []
  for (const b of iBokstavsordning()) {
    const bokstav = b.ord.charAt(0).toLocaleUpperCase('sv')
    const sista = grupper[grupper.length - 1]
    if (sista?.bokstav === bokstav) sista.begrepp.push(b)
    else grupper.push({ bokstav, begrepp: [b] })
  }
  return grupper
})

// Sidan byggs på klienten, så ankaret i adressen följs när listan finns.
const route = useRoute()
onMounted(async () => {
  if (!route.hash) return
  await nextTick()
  document.getElementById(decodeURIComponent(route.hash.slice(1)))?.scrollIntoView()
})
</script>

<template>
  <h1>Begrepp</h1>
  <p class="ingress">
    Förklaringar av ord i ekonomi, politik och planering, i bokstavsordning. I vyerna är ordet prickat understruket
    första gången det förekommer, och förklaringen visas när du för muspekaren över ordet, når det med tangentbordet
    eller trycker på det.
  </p>

  <nav class="bokstaver" aria-label="Bokstäver">
    <a v-for="g in bokstaver" :key="g.bokstav" :href="`#bokstav-${g.bokstav}`">{{ g.bokstav }}</a>
  </nav>

  <section
    v-for="g in bokstaver"
    :id="`bokstav-${g.bokstav}`"
    :key="g.bokstav"
    class="kort"
    :aria-labelledby="`rubrik-${g.bokstav}`"
  >
    <h2 :id="`rubrik-${g.bokstav}`">{{ g.bokstav }}</h2>
    <dl>
      <div v-for="b in g.begrepp" :key="b.id" class="post" data-testid="begreppspost" :data-begrepp="b.id">
        <dt :id="b.id" data-testid="begreppsord">{{ versal(b.ord) }}</dt>
        <dd>
          <p class="forklaring">{{ b.forklaring }}</p>
          <p class="kallrad">
            {{ b.kategori }} · Källa:
            <a v-if="b.kalla.url" :href="b.kalla.url" target="_blank" rel="noopener">{{ b.kalla.namn }}</a>
            <template v-else>{{ b.kalla.namn }}</template>
          </p>
        </dd>
      </div>
    </dl>
  </section>
</template>

<style scoped>
.ingress {
  color: var(--ink-secondary);
  max-width: 72ch;
  margin-bottom: 16px;
}
.bokstaver {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  margin-bottom: 24px;
  font-size: 14px;
  font-weight: 600;
}
/* Målstorlek (#264): bokstäverna är minst 24 × 24 px. */
.bokstaver a {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  min-height: 24px;
}
.kort {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 16px 24px;
  margin-bottom: 16px;
  max-width: 880px;
  scroll-margin-top: 16px;
}
.kort h2 {
  margin: 0 0 8px;
}
dl {
  margin: 0;
}
.post {
  padding: 12px 0;
  border-top: 1px solid var(--line);
  scroll-margin-top: 16px;
}
.post:first-child {
  border-top: 0;
  padding-top: 4px;
}
dt {
  font-weight: 600;
  scroll-margin-top: 16px;
}
dd {
  margin: 4px 0 0;
}
.forklaring {
  margin: 0;
  max-width: 72ch;
  line-height: 1.55;
}
.kallrad {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--ink-muted);
}
.kallrad a {
  color: inherit;
}
</style>
