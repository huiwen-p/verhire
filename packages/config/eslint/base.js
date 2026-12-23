'use strict';

// Shared ESLint 9 flat config for every TypeScript package in the monorepo.
// Consumers call `base({ tsconfigRootDir: __dirname })` from their eslint.config.js.

const js = require('@eslint/js');
const tseslint = require('typescript-eslint');
const importPlugin = require('eslint-plugin-import');
const unusedImports = require('eslint-plugin-unused-imports');
const prettierConfig = require('eslint-config-prettier');
const globals = require('globals');

const IGNORE_PATTERNS = [
  '**/dist/**',
  '**/dist-prod/**',
  '**/dist-ui/**',
  '**/coverage/**',
  '**/node_modules/**',
  '**/.turbo/**',
  '**/.expo/**',
];
const TS_FILES = ['**/*.ts', '**/*.tsx', '**/*.mts', '**/*.cts'];
const JS_FILES = ['**/*.js', '**/*.cjs', '**/*.mjs'];

/**
 * Validate options shared by every profile.
 * @param {{ tsconfigRootDir?: unknown } | undefined} options
 * @returns {string}
 */
function resolveTsconfigRootDir(options) {
  const tsconfigRootDir = options && options.tsconfigRootDir;
  if (typeof tsconfigRootDir !== 'string' || tsconfigRootDir.length === 0) {
    throw new TypeError(
      '@verihire/config/eslint: `tsconfigRootDir` is required, e.g. base({ tsconfigRootDir: __dirname })',
    );
  }
  return tsconfigRootDir;
}

/**
 * Restrict every config object of a preset to the given file globs.
 * @template {object} T
 * @param {readonly T[]} configs
 * @param {readonly string[]} files
 * @returns {Array<T & { files: string[] }>}
 */
function scopeToFiles(configs, files) {
  return configs.map((config) => ({ ...config, files: [...files] }));
}

const PRETTIER_CONFIG = { name: 'verihire/prettier', ...prettierConfig };

/**
 * Core config objects shared by every profile, without the trailing Prettier override.
 * @param {{ tsconfigRootDir: string }} options
 * @returns {import('eslint').Linter.Config[]}
 */
function core(options) {
  const tsconfigRootDir = resolveTsconfigRootDir(options);

  return [
    { name: 'verihire/ignores', ignores: IGNORE_PATTERNS },
    { name: 'verihire/js-recommended', ...js.configs.recommended },
    {
      name: 'verihire/js-files',
      files: JS_FILES,
      languageOptions: { globals: { ...globals.node } },
    },
    ...scopeToFiles(tseslint.configs.recommendedTypeChecked, TS_FILES),
    {
      name: 'verihire/typescript',
      files: TS_FILES,
      plugins: {
        import: importPlugin,
        'unused-imports': unusedImports,
      },
      languageOptions: {
        parserOptions: {
          projectService: true,
          tsconfigRootDir,
        },
      },
      settings: {
        ...importPlugin.flatConfigs.typescript.settings,
        'import/internal-regex': '^@verihire/',
        'import/resolver': {
          typescript: {
            alwaysTryTypes: true,
            project: tsconfigRootDir,
          },
        },
      },
      rules: {
        '@typescript-eslint/no-explicit-any': 'error',
        '@typescript-eslint/consistent-type-imports': [
          'error',
          { prefer: 'type-imports', fixStyle: 'separate-type-imports' },
        ],
        'unused-imports/no-unused-imports': 'error',
        'import/order': [
          'error',
          {
            groups: [
              'builtin',
              'external',
              'internal',
              ['parent', 'sibling', 'index'],
              'object',
              'type',
            ],
            sortTypesGroup: true,
            'newlines-between': 'always',
            'newlines-between-types': 'always',
            alphabetize: { order: 'asc', caseInsensitive: true },
          },
        ],
      },
    },
  ];
}

/**
 * @param {{ tsconfigRootDir: string }} options
 * @returns {import('eslint').Linter.Config[]}
 */
function base(options) {
  return [...core(options), PRETTIER_CONFIG];
}

module.exports = base;
module.exports.core = core;
module.exports.PRETTIER_CONFIG = PRETTIER_CONFIG;
module.exports.TS_FILES = TS_FILES;
module.exports.resolveTsconfigRootDir = resolveTsconfigRootDir;
