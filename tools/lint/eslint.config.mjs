import js from "@eslint/js";
import globals from "globals";

const UI = "dreame_local/app/webui/static/js";
const off = (names) => Object.fromEntries(Object.keys(names).map((name) => [name, "off"]));

// JavaScript der Web-UI: Fehlerquellen, kein Stil. Aufruf aus dem Hauptordner (siehe package.json).
export default [
  js.configs.recommended,
  {
    files: [`${UI}/**/*.js`],
    languageOptions: { sourceType: "module", globals: globals.browser },
    rules: {
      "no-empty": ["error", { allowEmptyCatch: true }],
      "no-unused-vars": ["error", { args: "none", caughtErrors: "none", ignoreRestSiblings: true }],
      "no-useless-assignment": "off",
      "preserve-caught-error": "off",
    },
  },
  {
    // lib/ bleibt frei von DOM und Oberflaeche, damit ein anderes Frontend es uebernehmen kann.
    files: [`${UI}/lib/**/*.js`],
    languageOptions: { globals: { ...off(globals.browser), ...globals["shared-node-browser"] } },
    rules: { "no-restricted-imports": ["error", { patterns: ["../*"] }] },
  },
];
