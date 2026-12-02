# Kommunkollen Härnösand

Insyn i hur kommunpolitiken i Härnösand bedrivs. Se README.md.

- Kravspec: `docs/kravspec.md` (beslut i avsnitt 18).
- Grafisk profil: `docs/design.md`. Följ den för allt UI. Plattformen ska behandla alla partier lika, så använd ingen partis grafiska profil.

## Agent skills

### Issue tracker

Issues live in GitHub Issues for mattiassjolander/kommunkollen-harnosand, via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: needs-triage, needs-info, ready-for-agent, ready-for-human, wontfix. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## Integritet

Ingen besöksstatistik, spårning, kaka utöver den nödvändiga inloggningskakan eller extern resurs (till exempel typsnitt eller CDN) utan att frågan om samtycke och integritetspolicyn tas upp igen (#198, kravspecen avsnitt 18). Enda undantaget hittills är besöksstatistiken med Cloudflare Web Analytics utan kakor (#242). CSP:n i `frontend/nginx.conf` stödjer regeln. Ändras kakor, lokal lagring, loggar eller lagringstider ska `frontend/src/views/IntegritetView.vue` ändras samtidigt.
