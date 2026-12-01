<script setup lang="ts">
// En sida som har en plats i navigeringen men som ännu inte är skriven, till exempel Integritet (#198) och
// Tillgänglighet (#199). Ersätt vyn i main.ts när sidan finns.
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const titel = computed(() => (route.meta.titel as string | undefined) ?? 'Sidan')
</script>

<template>
  <h1>{{ titel }}</h1>
  <p data-testid="under-arbete">Sidan skrivs och publiceras innan Kommunkollen blir publik.</p>
</template>
