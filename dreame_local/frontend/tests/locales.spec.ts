import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { preferredLocale } from '@/i18n'

type Tree = { [key: string]: string | Tree }
function flatten(tree: Tree, prefix = ''): [string, string][] {
  return Object.entries(tree).flatMap(([key, value]): [string, string][] =>
    typeof value === 'string' ? [[prefix + key, value]] : flatten(value, `${prefix}${key}.`),
  )
}
// Als Datei gelesen, weil der Import bereits übersetzte Nachrichten liefert.
const read = (locale: string) => new Map(flatten(JSON.parse(readFileSync(`src/locales/${locale}.json`, 'utf-8'))))
const german = read('de')
const english = read('en')
const sources = Object.values(
  import.meta.glob<string>(['/src/**/*.vue', '/src/**/*.ts'], { eager: true, query: '?raw', import: 'default' }),
).join('\n')

describe('Sprachdateien', () => {
  it('haben dieselben Schlüssel', () => expect([...english.keys()].sort()).toEqual([...german.keys()].sort()))

  it('verwenden dieselben Platzhalter und Mehrzahlformen', () => {
    const shape = (text: string) => [[...new Set(text.match(/\{\w+\}/g))].sort(), text.split(' | ').length]
    for (const [key, text] of german) expect([key, ...shape(english.get(key)!)]).toEqual([key, ...shape(text)])
  })

  it('enthalten keine unbenutzten Schlüssel', () => {
    // Zusammengesetzte Schlüssel wie `enum.${group}.${value}` stehen als Vorlage im Quelltext.
    const templates = [...sources.matchAll(/['`]([a-zA-Z]+\.[^'`\s]*\$\{[^'`]*)`/g)].map(
      ([, template]) => new RegExp(`^${template!.replace(/\$\{[^}]*\}/g, '¤').replace(/[.*+?^()|[\]\\]/g, '\\$&').replace(/¤/g, '\\w+')}$`),
    )
    const byValue = new RegExp(`^(${['enum', 'property', ...[...sources.matchAll(/dynamicKey\('([\w.]+)'/g)].map(([, group]) => group)].join('|')})\\.`)
    const unused = [...german.keys()].filter(
      (key) => !byValue.test(key) && !sources.includes(`'${key}'`) && !sources.includes(`keypath="${key}"`) && !templates.some((template) => template.test(key)),
    )
    expect(unused).toEqual([])
  })
})

it('wählt die erste unterstützte Sprache des Browsers', () => {
  expect(preferredLocale(['fr-FR', 'de-AT', 'en'])).toBe('de')
  expect(preferredLocale(['EN-gb'])).toBe('en')
  expect(preferredLocale(['fr'])).toBe('en')
  expect(preferredLocale([])).toBe('en')
})
