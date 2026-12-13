<script setup lang="ts">
/* De tre paketen före "God jul" i sidhuvudet den 24 december (docs/design.md, Högtidsteman). Dekor. */
</script>

<template>
  <svg viewBox="0 0 56 30" data-testid="julpaket" aria-hidden="true">
    <!-- Korall med vitt band. -->
    <rect class="korall" x="1" y="11" width="20" height="18" rx="1" />
    <path class="band vitt" d="M11 11v18M1 19h20" />
    <path class="vit" d="M11 11C6 11 4 4 7 4s4 4 4 7c0-3 1-7 4-7s1 7-4 7z" />
    <!-- Ljusrosa med blått band. -->
    <rect class="rosa" x="24" y="17" width="16" height="12" rx="1" />
    <path class="band blatt" d="M32 17v12" />
    <path class="bla" d="M32 17c-4 0-6-5-3.5-5S32 15 32 17c0-2 1-5 3.5-5S36 17 32 17z" />
    <!-- Blått med guldgult band. -->
    <rect class="bla" x="43" y="8" width="12" height="21" rx="1" />
    <path class="band gult" d="M49 8v21M43 16h12" />
    <path class="guld" d="M49 8c-4 0-5-6-3-6s3 4 3 6c0-2 1-6 3-6s1 6-3 6z" />
  </svg>
</template>

<style scoped>
svg {
  flex: none;
  overflow: visible;
  stroke: currentColor;
  stroke-width: 1.2;
  stroke-linejoin: round;
}
.korall {
  fill: var(--hogtid-korall);
}
.rosa {
  fill: var(--hogtid-rosa);
}
.bla {
  fill: var(--hogtid-bla);
}
.guld {
  fill: var(--hogtid-guld);
}
.vit {
  fill: var(--hogtid-vit);
}
.band {
  fill: none;
  stroke-width: 2.4;
}
.vitt {
  stroke: var(--hogtid-vit);
}
.blatt {
  stroke: var(--hogtid-bla);
}
.gult {
  stroke: var(--hogtid-guld);
  stroke-width: 2.2;
}
</style>
