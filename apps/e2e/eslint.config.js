import base from '@verihire/config/eslint/base';

export default [
  { ignores: ['playwright-report/**', 'test-results/**'] },
  ...base({ tsconfigRootDir: import.meta.dirname }),
];
