import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
  // The preset that ships with Next 16.5 needs a newer React-hooks plugin, whose
  // set-state-in-effect rule now reports these effects. They were written before it did
  // and are left as they are here, because changing them is a change to how these pages
  // behave. The rule stays an error in every other file. Follow-up #510: rewrite the
  // effects, then delete this block.
  {
    files: [
      "src/components/librarian/CollectionSuggestions.tsx",
      "src/components/librarian/DuplicateReview.tsx",
      "src/components/librarian/ProjectDescription.tsx",
      "src/components/librarian/ReportDraft.tsx",
      "src/pages/admin/spaces.tsx",
      "src/pages/admin/users.tsx",
      "src/pages/librarian.tsx",
      "src/pages/missions/[[]id].tsx",
      "src/pages/settings.tsx",
    ],
    rules: {
      "react-hooks/set-state-in-effect": "off",
    },
  },
]);

export default eslintConfig;
