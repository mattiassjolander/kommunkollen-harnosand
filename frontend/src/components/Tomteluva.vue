<script setup lang="ts">
/*
 * Tomteluvan som ligger ovanpå H i logotypen 1–24 december (docs/design.md, Högtidsteman). Den är ett eget lager,
 * så att logotypens filer inte ändras, och dekor, så att skärmläsare hoppar över den. App.vue placerar den.
 */
</script>

<template>
  <svg viewBox="0 0 40 36" data-testid="tomteluva" aria-hidden="true">
    <path
      class="tyg"
      d="M6 27C8 14 16 4 27 4c6 0 9 5 9 14-3-4-5-5-7-5 2 4 3 9 4 14z"
      stroke-width="1.6"
      stroke-linejoin="round"
    />
    <circle class="pals" cx="36" cy="20" r="3.6" stroke-width="1.2" />
    <rect class="pals" x="3" y="25" width="33" height="8" rx="4" stroke-width="1.2" />
  </svg>
</template>

<style scoped>
svg {
  display: block;
  overflow: visible;
  stroke: var(--hogtid-korall-linje);
}
.tyg {
  fill: var(--hogtid-korall);
}
.pals {
  fill: var(--hogtid-vit);
}
</style>
