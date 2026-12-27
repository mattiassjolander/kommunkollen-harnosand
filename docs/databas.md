# Databasen: ER-diagram

Schemat efter migrering `0070_olasta_tabeller.sql`: 83 tabeller och 88 främmande nycklar, uttaget ur databasen den 12 december 2026. Därefter är tabellerna för notiser till enheten (`0077_notiser_till_enheten.sql` och `0078_fler_notiser_till_enheten.sql`) inlagda för hand. Migreringarna i `backend/app/migrations/` gäller om något skiljer sig.

- `PK` är primärnyckel och `FK` främmande nyckel. Texten på en linje är kolumnen med nyckeln.
- Heldragen linje är en främmande nyckel. Streckad linje är en koppling som bara finns i koden.
- En ruta utan kolumner hör till ett annat område.
- Ärenden, kopplingar, lagvarningar, rättelser och andra tabeller med `sammantrade_id` och `paragraf` pekar ut en paragraf. Bara sammanträdet är en främmande nyckel.
- Kolumnerna för granskning och publicering (ADR-0002) är utelämnade i rutorna: `granskad`, `publicerad`, `aterkallad` och `avvisad`, var och en med `_av`, samt `aterkallelse` och `avvisning`. Tabellerna som har någon av dem står under diagrammet.

## Översikt

Sammanträden och ärenden, utan kolumner.

```mermaid
erDiagram
  arende ||--o{ arende_behandling : "arende_id"
  sammantrade ||--o{ arende_behandling : "sammantrade_id"
  sammantrade ||--o{ behandling : "sammantrade_id"
  kallelsepunkt ||--o{ kallelse_diarienummer : "kallelsepunkt_id"
  sammantrade ||--o{ kallelse_diarienummer : "sammantrade_id"
  kallelse ||--o{ kallelsepunkt : "kallelse_id"
  sammantrade ||--o{ koppling : "fran_sammantrade_id"
  sammantrade ||--o{ koppling : "till_sammantrade_id"
  sammantrade ||--o{ narvaro : "sammantrade_id"
  dokument |o--o{ protokollavvikelse : "atgardad_dokument_id"
  dokument ||--o{ protokollavvikelse : "dokument_id"
  sammantrade ||--o{ protokollavvikelse : "sammantrade_id"
  sammantrade ||--o{ rattelse : "sammantrade_id"
  behandling ||--o{ reservation : "behandling_id"
  votering ||--o{ rost : "votering_id"
  dokument |o--o{ sammantrade : "dokument_id"
  behandling ||--o{ votering : "behandling_id"
  behandling ||--o{ yrkande : "behandling_id"
  dokument |o--o{ behandling : "dokument_id"
  sammantrade |o--o{ lagvarning : "sammantrade_id"
  dokument |o--o{ lagvarning : "dokument_id"
```

## Sammanträden och protokoll

```mermaid
erDiagram
  sammantrade {
    bigint id PK
    text organ
    text nyckel
    date datum
    text starttid
    text sluttid
    text plats
    bigint dokument_id FK
    text tolkning
    jsonb avvikelser
    timestamptz tolkad
    boolean ocr
    text plan_nyckel
    date plan_datum
    text plan_starttid
    text plan_status
    text plan_anmarkning
    text plan_url
    integer plan_version
    text plan_kalla
    bigint plan_beslut_sammantrade_id FK
    integer plan_beslut_paragraf
    jsonb kallelse_avvikelser
  }
  behandling {
    bigint id PK
    bigint sammantrade_id FK
    integer ordning
    integer paragraf
    text rubrik
    text_array diarienummer
    text beslut
    text propositionsordning
    jsonb motionarer
    boolean rubrik_ur_arendelistan
    text paragraftext
    bigint dokument_id FK
    integer_array olasta_tabeller
    boolean sekretess
  }
  yrkande {
    bigint id PK
    bigint behandling_id FK
    integer ordning
    text text
    jsonb personer
    text inledning
    text_array att_satser
  }
  reservation {
    bigint id PK
    bigint behandling_id FK
    integer ordning
    text text
    jsonb personer
    text_array partier
  }
  votering {
    bigint id PK
    bigint behandling_id FK
    integer ordning
    text ja_forslag
    text nej_forslag
    integer ja
    integer nej
    integer avstar
    integer franvarande
    text resultat
    text vinnare
  }
  rost {
    bigint id PK
    bigint votering_id FK
    integer ordning
    text namn
    text parti
    text rost
    text ersatt
    text ersatt_parti
  }
  hanvisning {
    bigint id PK
    bigint behandling_id FK
    integer ordning
    text organ
    date datum
    integer paragraf
    text text
  }
  narvaro {
    bigint id PK
    bigint sammantrade_id FK
    integer ordning
    text namn
    text parti
    text roll
    text kategori
    text tjanstgor_for
    text tjanstgor_for_parti
    integer_array paragrafer
    integer_array jav
    boolean tom_plats
  }
  dokumentnarvaro {
    bigint id PK
    bigint sammantrade_id FK
    bigint dokument_id FK
    integer ordning
    text namn
    text parti
    text roll
    text kategori
    text tjanstgor_for
    text tjanstgor_for_parti
    integer_array paragrafer
    integer_array jav
    boolean tom_plats
  }
  sittning {
    bigint id PK
    bigint sammantrade_id FK
    integer ordning
    text plats
    text starttid
    text sluttid
    integer_array paragrafer
    text delegation
  }
  planversion {
    bigint sammantrade_id PK, FK
    integer version PK
    date datum
    text starttid
    text status
    text anmarkning
    text kalltext
    timestamptz hamtad
    bigint korning_id FK
    text kalla
    bigint beslut_sammantrade_id FK
    integer beslut_paragraf
  }
  sammantradesdokument {
    bigint dokument_id PK, FK
    bigint sammantrade_id FK
    text roll
    integer_array paragrafer
    integer sidor
    integer av_sidor
  }
  sammantradesomdirigering {
    bigint fran_id PK
    bigint till_id FK
  }
  sammantrade ||--o{ behandling : "sammantrade_id"
  behandling ||--o{ hanvisning : "behandling_id"
  sammantrade ||--o{ narvaro : "sammantrade_id"
  sammantrade |o--o{ planversion : "beslut_sammantrade_id"
  insamlingskorning |o--o{ planversion : "korning_id"
  sammantrade ||--o{ planversion : "sammantrade_id"
  behandling ||--o{ reservation : "behandling_id"
  votering ||--o{ rost : "votering_id"
  dokument |o--o{ sammantrade : "dokument_id"
  sammantrade |o--o{ sammantrade : "plan_beslut_sammantrade_id"
  sammantrade ||--o{ sittning : "sammantrade_id"
  behandling ||--o{ votering : "behandling_id"
  behandling ||--o{ yrkande : "behandling_id"
  sammantrade ||--o{ dokumentnarvaro : "sammantrade_id"
  dokument ||--o{ dokumentnarvaro : "dokument_id"
  dokument ||--o| sammantradesdokument : "dokument_id"
  sammantrade ||--o{ sammantradesdokument : "sammantrade_id"
  dokument |o--o{ behandling : "dokument_id"
  sammantrade ||--o{ sammantradesomdirigering : "till_id"
```

## Ärenden, kopplingar och kallelser

```mermaid
erDiagram
  arende {
    bigint id PK
    timestamptz skapad
  }
  arende_behandling {
    bigint sammantrade_id PK, FK
    integer paragraf PK
    bigint arende_id FK
  }
  koppling {
    bigint id PK
    bigint fran_sammantrade_id FK
    integer fran_paragraf
    bigint till_sammantrade_id FK
    integer till_paragraf
    text grund
    text underlag
    text status
    text redaktor
    timestamptz beslutad
    timestamptz skapad
  }
  kopplingsbeslut {
    bigint id PK
    bigint koppling_id FK
    text status
    text redaktor
    timestamptz tid
    text motivering
  }
  kallelse {
    bigint id PK
    text organ
    date datum
    text tid
    text typ
    text titel
    text url
    bigint storlek
    text plats
    boolean pdf_last
    timestamptz forst_sedd
    timestamptz senast_sedd
    bigint korning_id FK
    text punkter_status
    jsonb punkter_fel
    timestamptz punkter_lasta
    bigint ersatt_av FK
    integer sidor
  }
  kallelsepunkt {
    bigint id PK
    bigint kallelse_id FK
    integer ordning
    integer paragraf
    text rubrik
    text tabellrubrik
    text_array diarienummer
    integer sida
    text forslag_inledning
    text forslag
    integer_array forslag_olasta_tabeller
  }
  kallelse_diarienummer {
    bigint sammantrade_id PK, FK
    integer paragraf PK
    bigint kallelsepunkt_id FK
    text_array diarienummer
  }
  webbsandning {
    bigint id PK
    text organ
    date datum
    text url
    text titel
    timestamptz forst_sedd
    timestamptz senast_sedd
    bigint korning_id FK
  }
  arende ||--o{ arende_behandling : "arende_id"
  sammantrade ||--o{ arende_behandling : "sammantrade_id"
  kallelsepunkt ||--o{ kallelse_diarienummer : "kallelsepunkt_id"
  sammantrade ||--o{ kallelse_diarienummer : "sammantrade_id"
  insamlingskorning |o--o{ kallelse : "korning_id"
  kallelse ||--o{ kallelsepunkt : "kallelse_id"
  sammantrade ||--o{ koppling : "fran_sammantrade_id"
  sammantrade ||--o{ koppling : "till_sammantrade_id"
  koppling ||--o{ kopplingsbeslut : "koppling_id"
  insamlingskorning |o--o{ webbsandning : "korning_id"
  kallelse |o--o{ kallelse : "ersatt_av"
```

## Granskning av protokoll

```mermaid
erDiagram
  lagvarning {
    bigint id PK
    text kontroll
    text nyckel
    text lagrum
    text organ
    bigint sammantrade_id FK
    date datum
    integer paragraf
    integer_array paragrafer
    integer sida
    bigint dokument_id FK
    text text
    jsonb underlag
    timestamptz hittad
    boolean hittas
    text status
    date statusdatum
    text anteckning
    text status_satt_av
    timestamptz status_satt
  }
  lagvarning_status {
    bigint id PK
    bigint lagvarning_id FK
    text status
    date statusdatum
    text anteckning
    text satt_av
    timestamptz satt
  }
  protokollavvikelse {
    bigint id PK
    bigint sammantrade_id FK
    text typ
    text nyckel
    integer paragraf
    integer sida
    text text
    bigint dokument_id FK
    timestamptz hittad
    boolean hittas
    bigint atgardad_dokument_id FK
    text status
    date statusdatum
    text anteckning
    text status_satt_av
    timestamptz status_satt
  }
  protokollavvikelse_status {
    bigint id PK
    bigint protokollavvikelse_id FK
    text status
    date statusdatum
    text anteckning
    text satt_av
    timestamptz satt
  }
  protokollgranskning {
    bigint id PK
    bigint sammantrade_id FK
    text fingeravtryck
    text status
    timestamptz andrad
  }
  rattelse {
    bigint id PK
    bigint sammantrade_id FK
    text objekt
    integer paragraf
    integer votering
    text namn
    text falt
    jsonb ursprungligt
    jsonb nytt
    text motivering
    text status
    text redaktor
    timestamptz skapad
    text felet_i
    bigint ersatter_id FK
  }
  artikellank {
    bigint id PK
    bigint sammantrade_id FK
    integer paragraf
    text url
    text titel
    text kalla
    date datum
    text status
    text redaktor
    timestamptz skapad
  }
  dokument |o--o{ protokollavvikelse : "atgardad_dokument_id"
  dokument ||--o{ protokollavvikelse : "dokument_id"
  sammantrade ||--o{ protokollavvikelse : "sammantrade_id"
  protokollavvikelse ||--o{ protokollavvikelse_status : "protokollavvikelse_id"
  rattelse |o--o{ rattelse : "ersatter_id"
  sammantrade ||--o{ rattelse : "sammantrade_id"
  sammantrade ||--o{ protokollgranskning : "sammantrade_id"
  sammantrade ||--o{ artikellank : "sammantrade_id"
  sammantrade |o--o{ lagvarning : "sammantrade_id"
  dokument |o--o{ lagvarning : "dokument_id"
  lagvarning ||--o{ lagvarning_status : "lagvarning_id"
```

Har kolumner för granskning och publicering: `protokollgranskning`, `rattelse`, `artikellank`.

## Ledamöter och val

```mermaid
erDiagram
  ledamot {
    bigint id PK
    text namn
    bigint huvud_id FK
  }
  ledamot_handelse {
    bigint id PK
    text typ
    bigint ledamot_id FK
    bigint huvud_id FK
    bigint tidigare_huvud_id FK
    text redaktor
    timestamptz tid
    text namn
    boolean automatisk
  }
  namnforslag {
    bigint id PK
    bigint ledamot_id FK
    bigint annat_id FK
    text skal
    text status
    timestamptz skapad
    text beslutad_av
    timestamptz beslutad
  }
  partitillhorighet {
    bigint id PK
    bigint ledamot_id FK
    text parti
    date fran
    date till
    text motivering
    text status
    bigint ersatter_id FK
    text redaktor
    timestamptz skapad
    bigint batch
  }
  personuppgift {
    bigint id PK
    bigint ledamot_id FK
    text kon
    integer fodelsear
    text kalla
    text status
    text redaktor
    timestamptz skapad
  }
  valkoppling {
    bigint id PK
    integer valar
    integer kandidatnummer
    bigint ledamot_id FK
    text status
    text skal
    timestamptz skapad
    text beslutad_av
    timestamptz beslutad
  }
  valkandidat {
    integer valar PK
    integer kandidatnummer PK
    text parti
    text listnummer
    integer ordning
    text namn
    integer alder
    text kon
    text folkbokforingskommun
    boolean giltig
    timestamptz gallrad
    timestamptz hamtad
  }
  valledamot {
    integer valar PK
    integer kandidatnummer PK
    text parti
    integer mandat
    text namn
    date invald
    date avgang
    boolean personvald
    integer alder
    text kon
    timestamptz hamtad
  }
  valersattare {
    integer valar PK
    text parti
    integer ledamot_kandidatnummer PK
    integer ersattargrupp
    integer ersattarordning PK
    integer kandidatnummer
    text namn
    timestamptz hamtad
  }
  valandring {
    bigint id PK
    text tabell
    text nyckel
    text falt
    text tidigare
    text nytt
    bigint korning_id FK
    timestamptz hamtad
  }
  valfil {
    integer valar PK
    text fil PK
    text url
    text stampel
    timestamptz hamtad
  }
  rostberattigade {
    integer valar PK
    integer kvinnor
    integer man
    integer a18_29
    integer a30_49
    integer a50_64
    integer a65
    integer totalt
    timestamptz hamtad
  }
  ledamot |o--o{ ledamot : "huvud_id"
  partitillhorighet |o--o{ partitillhorighet : "ersatter_id"
  ledamot ||--o{ partitillhorighet : "ledamot_id"
  ledamot ||--o{ personuppgift : "ledamot_id"
  insamlingskorning |o--o{ valandring : "korning_id"
  ledamot ||--o{ valkoppling : "ledamot_id"
  ledamot |o--o{ ledamot_handelse : "ledamot_id"
  ledamot |o--o{ ledamot_handelse : "huvud_id"
  ledamot |o--o{ ledamot_handelse : "tidigare_huvud_id"
  ledamot ||--o{ namnforslag : "ledamot_id"
  ledamot ||--o{ namnforslag : "annat_id"
  valkandidat |o..o{ valkoppling : "valar, kandidatnummer"
  valkandidat |o..o{ valledamot : "valar, kandidatnummer"
  valledamot |o..o{ valersattare : "valar, ledamot_kandidatnummer"
```

Har kolumner för granskning och publicering: `partitillhorighet`, `personuppgift`.

## Ekonomi, budget och rankningar

```mermaid
erDiagram
  matt {
    text id PK
    text datakalla_id FK
    text titel
    text beskrivning
    text enhet
    date kallans_publicering
    timestamptz uppdaterad
  }
  observation {
    bigint id PK
    text matt_id FK
    text omrade
    text period
    numeric varde
    date kallans_publicering
    timestamptz hamtad
    integer version
    bigint korning_id FK
  }
  skatteunderlagsprognos {
    bigint id PK
    text cirkular
    text kommun
    integer version
    text url
    text filnamn
    text sha256
    numeric skattesats
    jsonb ar
    jsonb rader
    jsonb invanare
    timestamptz hamtad
    bigint korning_id FK
  }
  budgetforslag {
    bigint id PK
    integer budgetar
    text nyckel
    text_array partier
    text titel
    text typ
    boolean antagen
    text filnamn
    text sha256
    bytea original
    jsonb inlast
    jsonb uppgifter
    text anmarkning
    text status
    text_array redaktorer
    timestamptz skapad
    timestamptz andrad
    bigint ersatter_id FK
    text andring
    text budgetbehandling
  }
  planforutsattningar {
    bigint id PK
    integer budgetar
    text filnamn
    jsonb uppgifter
    text status
    text_array redaktorer
    timestamptz skapad
    timestamptz andrad
    bigint ersatter_id FK
    text andring
    text budgetbehandling
  }
  uppfoljning {
    bigint id PK
    integer budgetar
    text filnamn
    jsonb uppgifter
    text status
    text_array redaktorer
    timestamptz skapad
    timestamptz andrad
    bigint ersatter_id FK
    text andring
  }
  uppfoljningsdokument {
    bigint uppfoljning_id PK, FK
    text nyckel PK
    text filnamn
    bytea innehall
  }
  rankning {
    text id PK
    text titel
    text avsandare
    text avsandartyp
    text beskrivning
    text url
    text metod_url
    text villkor
    text datakalla_id FK
  }
  rankning_placering {
    bigint id PK
    text rankning_id FK
    text kommun
    integer ar
    integer placering
    integer antal
    numeric poang
    numeric max_poang
    text kalla_url
    timestamptz hamtad
    integer version
    bigint korning_id FK
  }
  rankning_delmatt {
    bigint id PK
    text rankning_id FK
    text kommun
    integer ar
    text delmatt
    text namn
    text grupp
    text enhet
    numeric varde
    text svar
    numeric riksvarde
    integer placering
    text kalla_url
    timestamptz hamtad
    integer version
    bigint korning_id FK
  }
  rankning_metodbyte {
    text rankning_id PK, FK
    integer ar PK
    text beskrivning
    text registrerad_av
    timestamptz registrerad
  }
  budgetforslag |o--o{ budgetforslag : "ersatter_id"
  datakalla ||--o{ matt : "datakalla_id"
  insamlingskorning ||--o{ observation : "korning_id"
  matt ||--o{ observation : "matt_id"
  planforutsattningar |o--o{ planforutsattningar : "ersatter_id"
  datakalla ||--o{ rankning : "datakalla_id"
  insamlingskorning |o--o{ rankning_delmatt : "korning_id"
  rankning ||--o{ rankning_delmatt : "rankning_id"
  rankning ||--o{ rankning_metodbyte : "rankning_id"
  insamlingskorning |o--o{ rankning_placering : "korning_id"
  rankning ||--o{ rankning_placering : "rankning_id"
  insamlingskorning ||--o{ skatteunderlagsprognos : "korning_id"
  uppfoljning |o--o{ uppfoljning : "ersatter_id"
  uppfoljning ||--o{ uppfoljningsdokument : "uppfoljning_id"
```

Har kolumner för granskning och publicering: `skatteunderlagsprognos`, `budgetforslag`, `planforutsattningar`, `uppfoljning`.

## Detaljplaner

```mermaid
erDiagram
  detaljplan {
    bigint id PK
    text sokvag
    text url
    text namn
    text rubrik
    text typ
    text skede
    date skede_datum
    jsonb skeden
    text_array diarienummer
    text_array avvikelser
    date sidan_uppdaterad
    timestamptz forst_sedd
    timestamptz senast_sedd
    timestamptz senast_last
    date inte_under_framtagande
  }
  detaljplan_dokument {
    bigint id PK
    bigint plan_id FK
    text url
    text titel
    text grupp
    integer ordning
    text sha256
    integer storlek
    bytea innehall
    timestamptz hamtad
    bigint korning_id FK
    timestamptz forst_sedd
    timestamptz senast_sedd
    date borttagen
  }
  detaljplan_skede {
    bigint id PK
    bigint plan_id FK
    text skede
    date datum
    timestamptz sedd
    bigint korning_id FK
  }
  detaljplan_koppling {
    bigint id PK
    bigint plan_id FK
    bigint sammantrade_id FK
    integer paragraf
    text grund
    text underlag
    text status
    text redaktor
    timestamptz beslutad
    timestamptz skapad
  }
  detaljplan_kopplingsbeslut {
    bigint id PK
    bigint koppling_id FK
    text status
    text redaktor
    timestamptz tid
    text motivering
  }
  detaljplan ||--o{ detaljplan_skede : "plan_id"
  insamlingskorning |o--o{ detaljplan_skede : "korning_id"
  detaljplan ||--o{ detaljplan_dokument : "plan_id"
  insamlingskorning |o--o{ detaljplan_dokument : "korning_id"
  detaljplan ||--o{ detaljplan_koppling : "plan_id"
  sammantrade ||--o{ detaljplan_koppling : "sammantrade_id"
  detaljplan_koppling ||--o{ detaljplan_kopplingsbeslut : "koppling_id"
```

## Styrande dokument och processer

```mermaid
erDiagram
  styrande_dokument {
    bigint id PK
    text sitevision_id
    text url
    text filnamn
    text titel
    text_array kategorier
    timestamptz forst_sedd
    timestamptz senast_sedd
    date borttagen
  }
  styrande_dokument_version {
    bigint id PK
    bigint dokument_id FK
    integer version
    text url
    text sha256
    integer storlek
    bytea innehall
    timestamptz hamtad
    bigint korning_id FK
    timestamptz ersatt
    text_array sidor
    boolean ocr
    text textfel
    jsonb dokumentinformation
  }
  styrande_kategori {
    text namn PK
    integer ordning
  }
  motstridighet {
    bigint id PK
    text typ
    text nyckel
    text forklaring
    jsonb citat
    jsonb uppgift
    bigint_array dokument_ids
    jsonb versioner
    text kalla
    text grund
    text status
    text_array redaktorer
    timestamptz skapad
    text anmalan
    date anmalan_datum
    text anteckning
    date dokument_andrat
  }
  motstridighet_status {
    bigint id PK
    bigint motstridighet_id FK
    text status
    date statusdatum
    text anteckning
    text satt_av
    timestamptz satt
  }
  process {
    bigint id PK
    text namn
    text beskrivning
    integer ordning
    text status
    text_array redaktorer
    timestamptz skapad
    text skapad_av
    text stegnyckel
    timestamptz steg_inlasta
  }
  process_steg {
    bigint id PK
    bigint process_id FK
    integer ordning
    text vem
    text vad
    text nar
    bigint dokument_id FK
    integer version
    integer sida
    text paragraf
    text citat
    date dokument_andrat
    text aktor
  }
  process_overgang {
    bigint fran_steg PK, FK
    bigint till_steg PK, FK
    text villkor
  }
  styrande_dokument ||--o{ styrande_dokument_version : "dokument_id"
  insamlingskorning |o--o{ styrande_dokument_version : "korning_id"
  motstridighet ||--o{ motstridighet_status : "motstridighet_id"
  process ||--o{ process_steg : "process_id"
  styrande_dokument ||--o{ process_steg : "dokument_id"
  process_steg ||--o{ process_overgang : "fran_steg"
  process_steg ||--o{ process_overgang : "till_steg"
```

Har kolumner för granskning och publicering: `motstridighet`, `process`.

## Källor, insamling och dokument

```mermaid
erDiagram
  datakalla {
    text id PK
    text titel
    text url
  }
  insamlingskorning {
    bigint id PK
    text utlosare
    timestamptz startad
    timestamptz avslutad
    text status
    timestamptz planerad_tid
  }
  kallkorning {
    bigint korning_id PK, FK
    text datakalla_id PK, FK
    text status
    integer antal_nya
    integer antal_andrade
    integer antal_oforandrade
    text fel
    timestamptz startad
    timestamptz avslutad
    date kallans_senaste_publicering
    integer antal_ersatta
  }
  dokument {
    bigint id PK
    text datakalla_id FK
    text url
    integer version
    text filnamn
    text typ
    text organ
    text sha256
    integer storlek
    bytea innehall
    timestamptz hamtad
    bigint korning_id FK
  }
  dokumenttext {
    bigint dokument_id PK, FK
    text_array sidor
    boolean ocr
    text fel
    timestamptz last
  }
  nyhet {
    bigint id PK
    text guid
    text titel
    text beskrivning
    text url
    timestamptz forst_sedd
    timestamptz andrad
    bigint korning_id FK
  }
  larm {
    text nyckel PK
    text rubrik
    text meddelande
    timestamptz sedan
  }
  schema_migrering {
    text namn PK
    timestamptz kord
  }
  datakalla ||--o{ dokument : "datakalla_id"
  insamlingskorning ||--o{ dokument : "korning_id"
  dokument ||--o| dokumenttext : "dokument_id"
  datakalla ||--o{ kallkorning : "datakalla_id"
  insamlingskorning ||--o{ kallkorning : "korning_id"
  insamlingskorning |o--o{ nyhet : "korning_id"
```

Har kolumner för granskning och publicering: `nyhet`.

## Sökindex

```mermaid
erDiagram
  sokenhet {
    bigint id PK
    text typ
    text nyckel
    bigint sammantrade_id FK
    text rubrik
    text undertitel
    text organ
    date datum
    integer ar
    text lank
    text dokument
    integer sida
    text_array markeringar
    text_array exakt
    text text_a
    text text_b
    text text_c
    tsvector sokvektor
    text sha256
    timestamptz text_andrad
    timestamptz andrad
    text vektor_sha256
    text vektor_modell
    jsonb markningar
  }
  sokstycke {
    bigint enhet_id PK, FK
    integer ordning PK
    integer sida
    text text
    text modell
    vector vektor
  }
  sokindex_ombyggnad {
    bigint id PK
    timestamptz startad
    timestamptz klar
  }
  sammantrade |o--o{ sokenhet : "sammantrade_id"
  sokenhet ||--o{ sokstycke : "enhet_id"
```

## Konton och läsarens val

```mermaid
erDiagram
  konto {
    integer id PK
    text epost
    text namn
    text_array roller
    text partimedlemskap
    text politiska_uppdrag
    text anstallning_i_kommunen
    boolean ansvarig_utgivare
    date skapad
    date senast_inloggad
  }
  kontohistorik {
    integer id PK
    timestamptz tid
    text handelse
    text namn
    text utford_av
    text_array andringar
  }
  inloggningslogg {
    bigint id PK
    timestamptz tid
    text utfall
    text kod
    text namn
    text_array roller
    text metod
  }
  senast_aktiv {
    text kod PK
    timestamptz tid
  }
  lasmarkering {
    text kod PK
    timestamptz rensad
  }
  foljt_organ {
    text kod PK
    text organ PK
  }
  bevakning {
    text kod PK
    text serie PK
    text diarienummer PK
  }
  avstangd_notis {
    text kod PK
    text grupp PK
  }
  notisenhet {
    bigint id PK
    text kod
    text adress
    text p256dh
    text auth
    timestamptz skapad
  }
  enhetsutskick {
    bigint enhet_id PK, FK
    text sort PK
    text nyckel PK
    text status
    integer forsok
    timestamptz nasta_forsok
    timestamptz tid
    jsonb sammantraden
  }
  enhetsnotisval {
    text kod PK
    text sort PK
    boolean pa
    timestamptz andrad
  }
  notishandelse {
    text nyckel PK
    text sort
    text organ
    date datum
    integer paragraf
    text diarienummer
    timestamptz tid
    date dag
  }
  utskickstillfalle {
    text sort PK
    text nyckel PK
    timestamptz klart
  }
  notisenhet ||--o{ enhetsutskick : "enhet_id"
  inloggningslogg |o..o{ enhetsnotisval : "kod"
  inloggningslogg |o..o{ notisenhet : "kod"
  inloggningslogg |o..o{ senast_aktiv : "kod"
  inloggningslogg |o..o{ lasmarkering : "kod"
  inloggningslogg |o..o{ foljt_organ : "kod"
  inloggningslogg |o..o{ bevakning : "kod"
  inloggningslogg |o..o{ avstangd_notis : "kod"
```

Läsarens val sparas under en pseudonym kod som räknas fram ur e-postadressen. Därför finns ingen nyckel till `konto`.
