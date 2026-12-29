import js from "@eslint/js";
import globals from "globals";

// Prueft das von extract_js.py erzeugte JavaScript der Web-UI: Fehlerquellen, kein Stil.
export default [
  js.configs.recommended,
  {
    files: ["build/*.js"],
    languageOptions: { sourceType: "script", globals: globals.browser },
    rules: {
      "no-empty": ["error", { allowEmptyCatch: true }],
      "no-redeclare": ["error", { builtinGlobals: false }],
      "no-unused-vars": ["error", { args: "none", caughtErrors: "none", ignoreRestSiblings: true }],
      "no-useless-assignment": "off",
      "preserve-caught-error": "off",
    },
  },
];
