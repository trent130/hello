import nextVitals from "eslint-config-next/core-web-vitals";
import nextTypescript from "eslint-config-next/typescript";

const config = [
  {
    ignores: [
      ".next/**",
      "node_modules/**",
      "coverage/**",
      "playwright-report/**",
      "test-results/**",
    ],
  },
  ...nextVitals,
  ...nextTypescript,
  {
    rules: {
      // eslint-config-next@16 ships react-hooks v7's compiler rules, which
      // flag pre-existing data-fetching effects. They were not part of the
      // Next 14 lint baseline; keep this upgrade lint-neutral rather than
      // rewriting pages that work.
      "react-hooks/set-state-in-effect": "off",
      "react-hooks/immutability": "off",
    },
  },
];

export default config;
