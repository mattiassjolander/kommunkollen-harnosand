# Kommunkollen Härnösand

Insyn i hur kommunpolitiken i Härnösand bedrivs. Se README.md.

- Kravspec: `docs/kravspec.md` (beslut i avsnitt 18).
- Grafisk profil: `docs/design.md`. Följ den för allt UI. Plattformen ska behandla alla partier lika, så använd ingen partis grafiska profil.
- Karta över koden: `docs/karta.md` visar var sidor, designbegrepp, datakällor och redaktionens flöde finns. Läs den innan du söker igenom koden. Den som lägger till en sida, en datakälla eller ett nytt designbegrepp, eller flyttar något som kartan nämner, ändrar `docs/karta.md` i samma PR.

## Agent skills

### Issue tracker

Issues live in GitHub Issues for mattiassjolander/kommunkollen-harnosand, via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## Integritet

Ingen besöksstatistik, spårning, kaka utöver den nödvändiga inloggningskakan eller extern resurs (till exempel typsnitt eller CDN) utan att frågan om samtycke och integritetspolicyn tas upp igen (#198, kravspecen avsnitt 18). Undantagen hittills är besöksstatistiken med Cloudflare Web Analytics utan kakor (#242) och notiserna till enheten, som läsaren samtycker till genom att slå på dem och som går via webbläsarens tillverkare (#376). CSP:n i `frontend/nginx.conf` stödjer regeln. Ändras kakor, lokal lagring, loggar eller lagringstider ska `frontend/src/views/IntegritetView.vue` ändras samtidigt.
