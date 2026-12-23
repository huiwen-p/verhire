'use strict';

const base = require('@verihire/config/eslint/base');

const { architecture } = require('./eslint/architecture');
const { CONTEXT_MAP } = require('./eslint/context-map');

module.exports = [
  // Fixtures break architecture rules intentionally; test/architecture/architecture.test.ts lints them.
  { ignores: ['dist/**', 'test/architecture/fixtures/**'] },
  ...base({ tsconfigRootDir: __dirname }),
  ...architecture({ rootPath: __dirname, roots: ['src'], contextMap: CONTEXT_MAP }),
];
