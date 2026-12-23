'use strict';

// Prettier only on staged files: type-aware ESLint runs per workspace in `pnpm lint` / CI.
module.exports = {
  '*.{ts,tsx,js,jsx,mjs,cjs,json,md,yml,css,html}': ['prettier --write'],
};
