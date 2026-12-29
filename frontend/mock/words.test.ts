import { describe, expect, it, vi } from 'vitest'
import type { MethodologyDetail } from '../src/api/types.ts'
import { mockBackend } from './backend.ts'
import { readWords, wordedJson } from './words.ts'

const words = [{ en: 'A rest day.', pt: 'Um dia livre.', es: 'Un día libre.' }]
const body = {
  'A rest day.': 1,
  day: { note: 'A rest day.', more: ['A rest day.', 'A rest day. Or not.'] },
  none: null,
}

describe('what the mock answers', () => {
  it.each([
    ['pt', 'Um dia livre.'],
    ['es', 'Un día libre.'],
  ])('has whole sentences worded for %s, and nothing else', (one, said) => {
    expect(JSON.parse(wordedJson(words)(body, one))).toEqual({
      'A rest day.': 1,
      day: { note: said, more: [said, 'A rest day. Or not.'] },
      none: null,
    })
  })

  it.each(['en', undefined, 'en-GB,en;q=0.9'])(
    'is as it was for %s',
    (language) => {
      expect(wordedJson(words)(body, language)).toBe(JSON.stringify(body))
    },
  )

  it('is as it was where no sentence is worded', () => {
    expect(wordedJson([])(body, 'pt')).toBe(JSON.stringify(body))
  })

  it('finds a sentence sent without its last full stop, and words it without one', () => {
    const answer = wordedJson(words)
    expect(answer({ detail: 'A rest day' }, 'pt')).toBe(
      '{"detail":"Um dia livre"}',
    )
    expect(answer({ detail: 'A rest day' }, 'es')).toBe(
      '{"detail":"Un día libre"}',
    )
    expect(answer({ detail: 'A rest day' }, 'en')).toBe(
      '{"detail":"A rest day"}',
    )
    // No entry with a stop, more than the entry, or a stop too many.
    for (const other of ['A rest', 'A rest day, twice', 'A rest day..', '']) {
      expect(answer([other], 'pt')).toBe(JSON.stringify([other]))
    }
  })

  it('takes an exact entry before one with a full stop', () => {
    const both = [
      ...words,
      { en: 'A rest day', pt: 'Dia livre', es: 'Día libre' },
    ]
    expect(wordedJson(both)(['A rest day', 'A rest day.'], 'pt')).toBe(
      '["Dia livre","Um dia livre."]',
    )
  })

  it('takes its words from words.json', () => {
    expect(Array.isArray(readWords())).toBe(true)
  })
})

/** Made-up checks, one of which holds the separator itself, and the sentence that lists them. */
const checks = [
  {
    en: 'No pot will do. In the way: {rules}.',
    pt: 'Nenhum pote serve. No caminho: {rules}.',
    es: 'Ninguna olla sirve. Lo impide: {rules}.',
  },
  { en: 'Lids fit', pt: 'Tampas servem', es: 'Las tapas encajan' },
  { en: 'Pots are dry', pt: 'Potes secos', es: 'Ollas secas' },
  {
    en: 'Inside a cupboard; no crowding',
    pt: 'Dentro de um armário; sem aperto',
    es: 'Dentro de un armario; sin apreturas',
  },
]

const said = (text: string, language: string, words = checks) =>
  JSON.parse(wordedJson(words)(text, language)) as unknown

/** The cases are the server's own (`tests/words/test_catalog.py`). */
describe('a sentence around a list of entries', () => {
  it.each([
    ['one', 'Lids fit', 'Tampas servem', 'Las tapas encajan'],
    [
      'two',
      'Pots are dry; Lids fit',
      'Potes secos; Tampas servem',
      'Ollas secas; Las tapas encajan',
    ],
    [
      'one with the separator',
      'Inside a cupboard; no crowding',
      'Dentro de um armário; sem aperto',
      'Dentro de un armario; sin apreturas',
    ],
    [
      'three',
      'Lids fit; Inside a cupboard; no crowding; Pots are dry',
      'Tampas servem; Dentro de um armário; sem aperto; Potes secos',
      'Las tapas encajan; Dentro de un armario; sin apreturas; Ollas secas',
    ],
  ])('is worded piece by piece, with its stop and without: %s', (...list) => {
    const [, rules, pt, es] = list
    const text = `No pot will do. In the way: ${rules}`

    for (const stop of ['', '.']) {
      expect(said(text + stop, 'pt')).toBe(
        `Nenhum pote serve. No caminho: ${pt}${stop}`,
      )
      expect(said(text + stop, 'es')).toBe(
        `Ninguna olla sirve. Lo impide: ${es}${stop}`,
      )
      expect(said(text + stop, 'en')).toBe(text + stop)
    }
  })

  it.each([
    'Lids fit; Cups are blue',
    'Cups are blue; Lids fit',
    'Cups are blue',
    'Lids fit; Inside a cupboard',
    'Lids fit;Pots are dry',
    'Lids fit; ',
    'Lids fit; ; Pots are dry',
    'Lids fit, Pots are dry',
    'Lids fit.; Pots are dry',
    '',
    '8',
  ])('is as it was, whole, when not all of it is entries: "%s"', (rules) => {
    for (const stop of ['', '.']) {
      const text = `No pot will do. In the way: ${rules}${stop}`
      expect(said(text, 'pt')).toBe(text)
      expect(said(text, 'es')).toBe(text)
    }
  })

  it('is as it was when the list can be read in two ways', () => {
    const both = [
      ...checks,
      { en: 'Inside a cupboard', pt: 'Num armário', es: 'En un armario' },
      { en: 'no crowding', pt: 'sem aperto', es: 'sin apreturas' },
    ]
    const frame = (rules: string) => `No pot will do. In the way: ${rules}.`
    const twoWays = frame('Lids fit; Inside a cupboard; no crowding')

    expect(said(twoWays, 'pt', both)).toBe(twoWays)
    // The value alone is an entry, and an exact entry goes first.
    expect(said(frame('Inside a cupboard; no crowding'), 'pt', both)).toBe(
      'Nenhum pote serve. No caminho: Dentro de um armário; sem aperto.',
    )
  })

  it('is not read outside a sentence, nor in one with two placeholders', () => {
    const two = [
      ...checks,
      {
        en: '{one} beside {two}',
        pt: '{one} junto de {two}',
        es: '{one} junto a {two}',
      },
    ]

    for (const text of ['Lids fit; Pots are dry', 'Lids fit beside Lids fit']) {
      expect(said(text, 'pt', two)).toBe(text)
    }
  })
})

/** The cases are the server's own (`tests/words/test_catalog.py`). */
describe('a text that ends in line breaks', () => {
  const cups = [
    ...checks,
    {
      en: 'A cup is full. Drink it first.',
      pt: 'Uma xícara está cheia. Beba primeiro.',
      es: 'Una taza está llena. Bébela primero.',
    },
    {
      en: '{pots} on the shelf',
      pt: '{pots} na prateleira',
      es: '{pots} en el estante',
    },
  ]

  it.each([
    [
      'with its stop',
      'A cup is full. Drink it first.',
      'Uma xícara está cheia. Beba primeiro.',
      'Una taza está llena. Bébela primero.',
    ],
    [
      'without its stop',
      'A cup is full. Drink it first',
      'Uma xícara está cheia. Beba primeiro',
      'Una taza está llena. Bébela primero',
    ],
    [
      'around a value',
      'Lids fit on the shelf',
      'Tampas servem na prateleira',
      'Las tapas encajan en el estante',
    ],
    [
      'with a value at its end',
      'No pot will do. In the way: Lids fit',
      'Nenhum pote serve. No caminho: Tampas servem',
      'Ninguna olla sirve. Lo impide: Las tapas encajan',
    ],
  ])('keeps them after its wording: %s', (_what, en, pt, es) => {
    for (const breaks of ['', '\n', '\n\n']) {
      expect(said(en + breaks, 'pt', cups)).toBe(pt + breaks)
      expect(said(en + breaks, 'es', cups)).toBe(es + breaks)
      expect(said(en + breaks, 'en', cups)).toBe(en + breaks)
    }
  })

  it.each([
    'A cup is full.\nDrink it first.\n',
    '\nA cup is full. Drink it first.',
    'A cup is full. Drink it first. \n',
    'A cup is empty.\n',
    '\n',
  ])('is as it was when it is another text: %j', (text) => {
    expect(said(text, 'pt', cups)).toBe(text)
    expect(said(text, 'es', cups)).toBe(text)
  })
})

/** The server's own words, as it exported them. */
describe('the words of the server', () => {
  const words = readWords()
  const inTheWay = words.find((one) => one.en.endsWith('In the way: {rules}.'))!

  it('leaves a template with a number in it alone', () => {
    for (const text of [
      'Password must be 1 to 1024 characters long',
      'Name must be 1 to 64 characters long',
    ]) {
      expect(said(text, 'pt', words)).toBe(text)
      expect(said(text, 'es', words)).toBe(text)
    }
  })

  // Its work grows with the square of the catalog, past the usual five seconds.
  it('has one reading for any entry beside one that holds the separator', () => {
    const entries = words.filter((one) => !one.en.includes('{'))
    const holding = entries.filter((one) => one.en.includes('; '))
    const answer = wordedJson(words)
    expect(holding.length).toBeGreaterThan(1)

    for (const language of ['pt', 'es'] as const) {
      const lists = entries.flatMap((one) =>
        holding.flatMap((other) => [
          [one, other],
          [other, one],
        ]),
      )
      const framed = (frame: string, texts: string[]) =>
        frame.replace('{rules}', texts.join('; '))
      expect(
        JSON.parse(
          answer(
            lists.map((list) =>
              framed(
                inTheWay.en,
                list.map((one) => one.en),
              ),
            ),
            language,
          ),
        ),
      ).toEqual(
        lists.map((list) =>
          framed(
            inTheWay[language],
            list.map((one) => one[language]),
          ),
        ),
      )
    }
  }, 30_000)

  /** What the mock answers to a page in the scene of a week refused, asked as the browser asks. */
  function answered<T>(path: string, language: string): T {
    const use = vi.fn()
    const { configureServer } = mockBackend()
    ;(configureServer as (server: unknown) => void)({ middlewares: { use } })
    const end = vi.fn()
    use.mock.calls[0]![0](
      {
        method: 'GET',
        url: path,
        headers: {
          referer: 'http://localhost/planning?plan=refused',
          'accept-language': language,
        },
      },
      { setHeader: vi.fn(), end },
      vi.fn(),
    )
    return JSON.parse(end.mock.calls[0]![0] as string) as T
  }

  /** What a methodology says that the server words: all but its sources. */
  function textsOf(one: MethodologyDetail): string[] {
    const templates = [
      ...one.templates,
      ...one.phases.flatMap((phase) => phase.key_templates ?? []),
    ]
    return [
      one.name,
      one.summary,
      one.progression,
      one.meant_for?.sentence,
      one.key_sessions.double_days?.sentence,
      ...one.rules.map((rule) => rule.sentence),
      ...one.phases.map((phase) => phase.progression),
      ...templates.flatMap((each) => [
        each.name,
        each.description,
        each.hr_ceiling,
      ]),
    ].filter((text) => typeof text === 'string')
  }

  it.each(['made_up_polarized', 'made_up_norwegian', 'made_up_long_distance'])(
    'word all of a methodology that stands for a file of the server: %s',
    (id) => {
      const path = `/api/v1/methodologies/${id}`
      const english = textsOf(answered<MethodologyDetail>(path, 'en'))
      const entries = new Map(words.map((one) => [one.en, one]))
      const entryOf = (text: string) => entries.get(text.replace(/\n$/, ''))

      expect(english.filter((text) => entryOf(text) === undefined)).toEqual([])
      // As the file's own longer texts do.
      expect(english[1]).toMatch(/\.\n$/)
      for (const language of ['pt', 'es'] as const) {
        expect(textsOf(answered<MethodologyDetail>(path, language))).toEqual(
          english.map(
            (text) =>
              entryOf(text)![language] + (text.endsWith('\n') ? '\n' : ''),
          ),
        )
      }
    },
  )

  it.each(['made_up_polarized', 'made_up_norwegian', 'made_up_long_distance'])(
    'word what the sources of a methodology back, and leave field paths as written: %s',
    (id) => {
      const sourcesIn = (language: string) =>
        answered<MethodologyDetail>(`/api/v1/methodologies/${id}`, language)
          .sources
      const english = sourcesIn('en')
      const entryOf = (text: string) => words.find((one) => one.en === text)
      const unworded = english
        .map((one) => one.supports)
        .filter((text) => entryOf(text) === undefined)

      expect(unworded).not.toEqual([])
      expect(unworded.length).toBeLessThan(english.length)
      for (const text of unworded) {
        expect(text).toMatch(/^[a-z_]+[._][a-z_.]+(;? [a-z_]+[._][a-z_.]+)*$/)
      }
      for (const language of ['pt', 'es'] as const) {
        expect(sourcesIn(language)).toEqual(
          english.map((one) => ({
            ...one,
            supports: entryOf(one.supports)?.[language] ?? one.supports,
          })),
        )
      }
    },
  )

  /** The sentence beside the brief of the week Generate would make, which the mock's own day decides. */
  function refused(language: string): string {
    const { next } = answered<{ next: { week_start: string } }>(
      '/api/v1/plan',
      language,
    )
    return answered<{ refused: string }>(
      `/api/v1/plan/brief?week_start=${next.week_start}`,
      language,
    ).refused
  }

  it.each([
    [
      'en',
      "No week that the windows can hold passes the methodology's rules. In the way: Hours between key sessions at least the minimum; Consecutive hard days at most the maximum",
    ],
    [
      'pt',
      'Nenhuma semana que caiba nas janelas respeita as regras da metodologia. O que impede: Pelo menos o mínimo de horas entre treinos-chave; Dias fortes seguidos dentro do máximo',
    ],
    [
      'es',
      'Ninguna semana que quepa en las franjas respeta las reglas de la metodología. Lo que lo impide: Al menos el mínimo de horas entre sesiones clave; Días fuertes seguidos dentro del máximo',
    ],
  ])('says what is in the way of a week the mock refuses, in %s', (...one) => {
    const [language, sentence] = one
    expect(refused(language)).toBe(sentence)
  })
})
