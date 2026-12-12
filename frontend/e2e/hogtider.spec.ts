import { expect, test } from '@playwright/test'
import {
  adventssondagar,
  adventstema,
  ljushojd,
  midsommarafton,
  paskdagen,
  skapaTema,
  temaFor,
  valdagen,
} from '../src/hogtider'

// Enhetstester av datumlogiken för högtidsteman (issue #70). De behöver ingen webbläsare.

const namn = (datum: string) => temaFor(datum)?.namn ?? null
const text = (datum: string) => temaFor(datum)?.text ?? null

test.describe('temaFor', () => {
  test('påsk: skärtorsdag till annandag påsk, 2026 och 2027', () => {
    expect(paskdagen(2026)).toEqual({ ar: 2026, manad: 4, dag: 5 })
    expect(paskdagen(2027)).toEqual({ ar: 2027, manad: 3, dag: 28 })
    expect(namn('2026-04-01')).toBeNull()
    for (const d of ['2026-04-02', '2026-04-03', '2026-04-04', '2026-04-05', '2026-04-06']) {
      expect(namn(d), d).toBe('pask')
    }
    expect(namn('2026-04-07')).toBeNull()
    expect(namn('2027-03-24')).toBeNull()
    for (const d of ['2027-03-25', '2027-03-26', '2027-03-27', '2027-03-28', '2027-03-29']) {
      expect(namn(d), d).toBe('pask')
    }
    expect(namn('2027-03-30')).toBeNull()
    expect(text('2026-04-05')).toBe('Glad påsk')
  })

  test('midsommar: afton och dag, 2026 och 2027', () => {
    expect(midsommarafton(2026)).toEqual({ ar: 2026, manad: 6, dag: 19 })
    expect(midsommarafton(2027)).toEqual({ ar: 2027, manad: 6, dag: 25 })
    expect(namn('2026-06-18')).toBeNull()
    expect(namn('2026-06-19')).toBe('midsommar')
    expect(namn('2026-06-20')).toBe('midsommar')
    expect(namn('2026-06-21')).toBeNull()
    expect(namn('2027-06-25')).toBe('midsommar')
    expect(namn('2027-06-26')).toBe('midsommar')
  })

  test('valdagen: andra söndagen i september valåren, med länk till val.se', () => {
    expect(valdagen(2026)).toEqual({ ar: 2026, manad: 9, dag: 13 })
    expect(valdagen(2027)).toBeNull()
    expect(valdagen(2030)).toEqual({ ar: 2030, manad: 9, dag: 8 })
    const t = temaFor('2026-09-13')
    expect(t?.namn).toBe('valdagen')
    expect(t?.text).toBe('I dag är det val')
    expect(t?.lank?.href).toBe('https://www.val.se/')
    expect(namn('2026-09-12')).toBeNull()
    expect(namn('2027-09-12')).toBeNull()
  })

  test('Härnösands dag 11 mars: antal år sedan 1585 och källan som tooltip', () => {
    const t = temaFor('2026-03-11')
    expect(t?.namn).toBe('harnosandsdag')
    expect(t?.text).toBe('Härnösand fick sina stadsprivilegier i dag för 441 år sedan (1585)')
    expect(t?.symbol).toBe('vagen')
    expect(t?.tooltip).toBe(
      'Den 11 mars 1585 fick Härnösand sina stadsprivilegier av Johan III. Det är den dag som brukar firas.',
    )
    expect(text('2030-03-11')).toContain('445 år sedan')
    expect(namn('2026-03-12')).toBeNull()
    expect(namn('2026-09-14')).toBeNull()
  })

  test('nedräkningen de 30 dagarna före Härnösands dag, med skottår', () => {
    expect(namn('2026-02-08')).toBeNull()
    expect(temaFor('2026-02-09')).toEqual({
      namn: 'nedrakning',
      text: '30 dagar kvar till Härnösands dag – 441 år sedan stadsprivilegierna',
      symbol: null,
    })
    expect(text('2026-03-01')).toBe('10 dagar kvar till Härnösands dag – 441 år sedan stadsprivilegierna')
    expect(text('2026-03-09')).toBe('2 dagar kvar till Härnösands dag – 441 år sedan stadsprivilegierna')
    expect(text('2026-03-10')).toBe('I morgon är det Härnösands dag')
    // 2028 är skottår: nedräkningen börjar den 10 februari.
    expect(namn('2028-02-09')).toBeNull()
    expect(text('2028-02-10')).toBe('30 dagar kvar till Härnösands dag – 443 år sedan stadsprivilegierna')
  })

  test('gränsdagar för jul, lucia och nyår', () => {
    expect(namn('2026-12-12')).toBe('advent')
    expect(namn('2026-12-13')).toBe('lucia')
    expect(namn('2026-12-14')).toBe('advent')
    expect(namn('2026-12-23')).toBe('advent')
    expect(namn('2026-12-24')).toBe('jul')
    expect(namn('2026-12-25')).toBe('jul')
    expect(namn('2026-12-26')).toBe('jul')
    expect(namn('2026-12-27')).toBeNull()
    expect(namn('2026-12-30')).toBeNull()
    expect(namn('2026-12-31')).toBe('nyar')
    expect(namn('2027-01-01')).toBe('nyar')
    expect(namn('2027-01-02')).toBeNull()
    for (const d of ['2026-12-25', '2026-12-26']) {
      expect(temaFor(d), d).toEqual({ namn: 'jul', text: 'God jul', symbol: 'stjarnan' })
    }
  })

  test('nationaldagen', () => {
    expect(temaFor('2026-06-06')).toEqual({ namn: 'nationaldagen', text: 'Sveriges nationaldag', symbol: 'flagga' })
    expect(namn('2026-06-05')).toBeNull()
  })

  test('vanliga dagar och politiskt laddade dagar har inget tema', () => {
    for (const d of ['2026-11-24', '2026-11-28', '2026-05-01', '2026-11-01', '2026-07-15']) {
      expect(temaFor(d), d).toBeNull()
    }
  })

  test('internationella kvinnodagen får inget eget tema, bara nedräkningen', () => {
    expect(namn('2026-03-08')).toBe('nedrakning')
  })

  test('räknar i svensk tid', () => {
    // 23:30 UTC den 23 december är 00:30 den 24 december i Sverige.
    expect(temaFor(new Date('2026-12-23T23:30:00Z'))?.namn).toBe('jul')
    // 22:30 UTC den 26 december är 23:30 samma dag i Sverige, fortfarande jul.
    expect(temaFor(new Date('2026-12-26T22:30:00Z'))?.namn).toBe('jul')
    expect(temaFor(new Date('2026-12-26T23:30:00Z'))).toBeNull()
  })
})

// Advent och jul (#332): luvan 1–24 december, ljusstaken från första advent till och med 24 december
// och paketen på julafton.
test.describe('advent', () => {
  const tanda = (datum: string) => temaFor(datum)?.ljus ?? 0

  const SONDAGAR: Record<number, { fore: string[]; pa: string[] }> = {
    2026: {
      fore: ['2026-11-28', '2026-12-05', '2026-12-12', '2026-12-19'],
      pa: ['2026-11-29', '2026-12-06', '2026-12-13', '2026-12-20'],
    },
    2027: {
      fore: ['2027-11-27', '2027-12-04', '2027-12-11', '2027-12-18'],
      pa: ['2027-11-28', '2027-12-05', '2027-12-12', '2027-12-19'],
    },
    2028: {
      fore: ['2028-12-02', '2028-12-09', '2028-12-16', '2028-12-23'],
      pa: ['2028-12-03', '2028-12-10', '2028-12-17', '2028-12-24'],
    },
  }

  for (const [ar, { fore, pa }] of Object.entries(SONDAGAR)) {
    test(`adventssöndagarna ${ar} och antalet tända ljus dagen före och på varje advent`, () => {
      const tva = (n: number) => String(n).padStart(2, '0')
      expect(adventssondagar(Number(ar)).map((d) => `${d.ar}-${tva(d.manad)}-${tva(d.dag)}`)).toEqual(pa)
      expect(fore.map(tanda)).toEqual([0, 1, 2, 3])
      expect(pa.map(tanda)).toEqual([1, 2, 3, 4])
      expect(tanda(`${ar}-12-24`)).toBe(4)
      expect(tanda(`${ar}-12-25`)).toBe(0)
    })
  }

  test('2026 dag för dag', () => {
    const stake = { namn: 'advent', text: null, symbol: 'ljusstake' }
    expect(temaFor('2026-11-28')).toBeNull()
    expect(temaFor('2026-11-29')).toEqual({ ...stake, text: 'Första advent', ljus: 1 })
    expect(temaFor('2026-11-30')).toEqual({ ...stake, ljus: 1 })
    expect(temaFor('2026-12-01')).toEqual({ ...stake, ljus: 1, luva: true })
    expect(temaFor('2026-12-06')).toEqual({ ...stake, text: 'Andra advent', ljus: 2, luva: true })
    expect(temaFor('2026-12-12')).toEqual({ ...stake, ljus: 2, luva: true })
    expect(temaFor('2026-12-13')).toEqual({
      namn: 'lucia',
      text: 'Glad lucia och tredje advent',
      symbol: 'ljusstake',
      ljus: 3,
      luva: true,
    })
    expect(temaFor('2026-12-20')).toEqual({ ...stake, text: 'Fjärde advent', ljus: 4, luva: true })
    expect(temaFor('2026-12-24')).toEqual({
      namn: 'jul',
      text: 'God jul',
      symbol: 'ljusstake',
      ljus: 4,
      luva: true,
      paket: true,
    })
  })

  test('lucia utan advent har raden som förut, med ljusstaken', () => {
    expect(text('2027-12-12')).toBe('Tredje advent')
    expect(temaFor('2027-12-13')).toEqual({ namn: 'lucia', text: 'Glad lucia', symbol: 'ljusstake', ljus: 3, luva: true })
    expect(text('2028-12-13')).toBe('Glad lucia')
  })

  test('2028: luvan före första advent, och fjärde advent på julafton', () => {
    expect(temaFor('2028-11-30')).toBeNull()
    for (const d of ['2028-12-01', '2028-12-02']) {
      expect(temaFor(d), d).toEqual({ namn: 'advent', text: null, symbol: null, luva: true })
    }
    expect(text('2028-12-03')).toBe('Första advent')
    expect(temaFor('2028-12-24')).toMatchObject({ text: 'God jul', ljus: 4, luva: true, paket: true })
  })

  test('räknar i svensk tid', () => {
    expect(temaFor(new Date('2026-11-28T22:30:00Z'))).toBeNull()
    expect(temaFor(new Date('2026-11-28T23:30:00Z'))?.text).toBe('Första advent')
    expect(temaFor(new Date('2026-12-24T22:30:00Z'))?.paket).toBe(true)
    expect(temaFor(new Date('2026-12-24T23:30:00Z'))?.symbol).toBe('stjarnan')
  })

  test('ljusen brinner ner ett steg per advent', () => {
    const hojder = (n: number) => [0, 1, 2, 3].map((i) => ljushojd(i, n))
    expect(hojder(1)).toEqual([17, 17, 17, 17])
    expect(hojder(2)).toEqual([13.5, 17, 17, 17])
    expect(hojder(3)).toEqual([10, 13.5, 17, 17])
    expect(hojder(4)).toEqual([6.5, 10, 13.5, 17])
  })

  test('förhandsvisningen av advent följer dagen, och lucias och julens är oförändrade', () => {
    const dag = (ar: number, manad: number, d: number) => ({ ar, manad, dag: d })
    expect(adventstema(dag(2026, 12, 13))).toEqual(temaFor('2026-12-13'))
    expect(adventstema(dag(2026, 12, 25))).toEqual(temaFor('2026-12-25'))
    expect(adventstema(dag(2026, 11, 28))).toBeNull()
    expect(adventstema(dag(2026, 12, 27))).toBeNull()
    expect(adventstema(dag(2026, 6, 6))).toBeNull()
    expect(skapaTema('lucia', dag(2026, 12, 13))).toEqual({ namn: 'lucia', text: 'Glad lucia', symbol: 'ljus' })
    expect(skapaTema('jul', dag(2026, 12, 24))).toEqual({ namn: 'jul', text: 'God jul', symbol: 'stjarnan' })
  })
})
