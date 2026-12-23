import react from '@verihire/config/eslint/react';

import { architecture } from './eslint/architecture.js';

export default [
  { name: 'verihire/web-ignores', ignores: ['dist/**', 'dist-prod/**', 'test/**'] },
  ...react({ tsconfigRootDir: import.meta.dirname }),
  ...architecture({ rootPath: import.meta.dirname }),
];
