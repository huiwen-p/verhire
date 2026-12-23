'use strict';

// Covers root-level scripts and configuration files outside workspace packages.
const js = require('@eslint/js');
const globals = require('globals');
const prettier = require('eslint-config-prettier');

module.exports = [
  {
    ignores: [
      'node_modules/**',
      'apps/**',
      'packages/**',
      'services/**',
      'dist/**',
      'coverage/**',
      '.turbo/**',
    ],
  },
  {
    ...js.configs.recommended,
    files: ['bin/**/*.mjs', 'scripts/**/*.mjs', 'eslint.config.js'],
  },
  {
    files: ['bin/**/*.mjs', 'scripts/**/*.mjs'],
    languageOptions: {
      ecmaVersion: 2023,
      sourceType: 'module',
      globals: { ...globals.node },
    },
  },
  {
    files: ['eslint.config.js'],
    languageOptions: {
      ecmaVersion: 2023,
      sourceType: 'commonjs',
      globals: { ...globals.node },
    },
  },
  {
    ...prettier,
    files: ['bin/**/*.mjs', 'scripts/**/*.mjs', 'eslint.config.js'],
  },
];
