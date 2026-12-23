'use strict';

const base = require('./eslint/base');

module.exports = [
  ...base({ tsconfigRootDir: __dirname }),
  {
    files: ['**/*.js'],
    languageOptions: { sourceType: 'commonjs' },
  },
];
