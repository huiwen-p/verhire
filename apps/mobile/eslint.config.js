import react from '@verihire/config/eslint/react';

export default [
  { name: 'verihire/mobile-ignores', ignores: ['.expo/**', 'dist/**'] },
  ...react({ tsconfigRootDir: import.meta.dirname, a11y: false }),
];
