import vueI18n from '@intlify/eslint-plugin-vue-i18n'
import { defineConfigWithVueTs, vueTsConfigs } from '@vue/eslint-config-typescript'
import pluginVue from 'eslint-plugin-vue'

export default defineConfigWithVueTs(
  { ignores: ['node_modules/**'] },
  pluginVue.configs['flat/recommended'],
  vueTsConfigs.recommended,
  vueI18n.configs.recommended,
  {
    settings: {
      'vue-i18n': { localeDir: './src/locales/*.json', messageSyntaxVersion: '^11.0.0' },
    },
    rules: {
      // Alle Texte müssen übersetzbar sein; ausgenommen sind Zeichen und Einheiten ohne Sprache.
      '@intlify/vue-i18n/no-raw-text': [
        'error',
        { ignorePattern: '^[-–#%·×→:()°.…/|⠿↑↓\\d\\s]+$', ignoreText: ['Dreame Local NG', 'm²'] },
      ],
      '@intlify/vue-i18n/no-missing-keys-in-other-locales': 'error',
      '@typescript-eslint/no-unused-vars': ['error', { varsIgnorePattern: '^_', argsIgnorePattern: '^_' }],
      // Formatierung ist hier Geschmackssache.
      'vue/max-attributes-per-line': 'off',
      'vue/singleline-html-element-content-newline': 'off',
      'vue/html-self-closing': ['error', { html: { void: 'always' } }],
    },
  },
  {
    // Nur api/ spricht mit dem Server.
    files: ['src/**/*.{ts,vue}'],
    ignores: ['src/api/**'],
    rules: { 'no-restricted-globals': ['error', 'fetch', 'XMLHttpRequest'] },
  },
  {
    // lib/ bleibt frei von Oberfläche und Zustand.
    files: ['src/lib/**/*.ts'],
    rules: {
      'no-restricted-imports': ['error', { patterns: ['vue', 'pinia', 'vue-*', '@vueuse/*', '@/stores/*', '@/components/*'] }],
    },
  },
)
