'use strict';

// Strict Clean Architecture + DDD layer boundaries for apps/api.
// Uses default: 'disallow' + checkAllOrigins + noInlineConfig so neither developers nor AI
// can silently bypass layering, framework isolation, or config boundaries.

const boundaries = require('eslint-plugin-boundaries');
const importPlugin = require('eslint-plugin-import');

const { assertAcyclic } = require('./context-map');

const LAYERS = ['domain', 'application', 'infrastructure', 'presentation'];

const EXTERNAL_ALLOWED = {
  application: ['@verihire/contracts'],
  presentation: ['@nestjs/common', '@nestjs/core', '@verihire/contracts', 'zod', 'express'],
  module: ['@nestjs/common', '@nestjs/core', '@nestjs/typeorm', 'typeorm'],
};

const TEST_TOOLING = [
  'vitest',
  '@nestjs/testing',
  'supertest',
  'supertest/*',
  '@verihire/contracts',
];

const MESSAGE =
  '[{{from.element.captured.context}}:{{from.element.types.[0]}}] must not import ' +
  '[{{to.element.captured.context}}:{{to.element.types.[0]}}{{to.module.source}}]. ' +
  'See apps/api/eslint/context-map.js and apps/api/eslint/architecture.js.';

const DOUBLE_CAST = {
  selector:
    "TSAsExpression[expression.type='TSAsExpression'][expression.typeAnnotation.type='TSUnknownKeyword']",
  message: 'Double cast through unknown hides a type error; parse or narrow instead.',
};
const RAW_QUERY = {
  selector: "CallExpression[callee.type='MemberExpression'][callee.property.name='query']",
  message: 'Repositories write through TypeORM repositories; raw SQL belongs in *-queries.ts.',
};
const PROCESS_ENV = {
  selector: "MemberExpression[object.name='process'][property.name='env']",
  message: 'Read configuration through AppConfig (platform/config), not process.env.',
};

const to = (type) => ({ to: { element: { type } } });
const toSameContext = (type) => ({
  to: { element: { type, captured: { context: '{{from.element.captured.context}}' } } },
});
const toPackages = (sources) =>
  sources.map((source) => ({ to: { module: { origin: 'external', source } } }));
const TO_ANY_PACKAGE = { to: { module: { origin: ['external', 'core'] } } };

/**
 * @param {{ rootPath: string, roots: readonly string[], contextMap: Record<string, readonly string[]> }} options
 * @returns {import('eslint').Linter.Config[]}
 */
function architecture({ rootPath, roots, contextMap }) {
  assertAcyclic(contextMap);
  const at = (suffix) => roots.map((root) => `${root}/${suffix}`);

  const elements = [
    ...LAYERS.map((layer) => ({
      type: layer,
      pattern: at(`modules/*/${layer}`),
      capture: ['context'],
      partialMatch: false,
    })),
    { type: 'module', pattern: at('modules/*'), capture: ['context'], partialMatch: false },
    { type: 'shared', pattern: at('shared'), partialMatch: false },
    { type: 'platform', pattern: at('platform'), partialMatch: false },
    { type: 'app', pattern: [...roots], partialMatch: false },
  ];

  const crossContext = Object.entries(contextMap)
    .filter(([, upstream]) => upstream.length > 0)
    .map(([context, upstream]) => ({
      from: {
        element: {
          types: ['application', 'infrastructure', 'presentation', 'module'],
          captured: { context },
        },
      },
      allow: {
        to: {
          element: {
            type: 'module',
            captured: { context: [...upstream] },
            fileInternalPath: 'index.ts',
          },
        },
      },
    }));

  const policies = [
    { from: { element: { type: 'shared' } }, allow: [to('shared')] },
    { from: { element: { type: 'domain' } }, allow: [to('shared')] },
    {
      from: { element: { type: 'application' } },
      allow: [to('shared'), toSameContext('domain'), ...toPackages(EXTERNAL_ALLOWED.application)],
    },
    {
      from: { element: { type: 'infrastructure' } },
      allow: [
        to('shared'),
        to('platform'),
        toSameContext('domain'),
        toSameContext('application'),
        TO_ANY_PACKAGE,
      ],
    },
    {
      from: { element: { type: 'presentation' } },
      allow: [
        to('shared'),
        to('platform'),
        toSameContext('application'),
        ...toPackages(EXTERNAL_ALLOWED.presentation),
      ],
    },
    {
      from: { element: { type: 'module' } },
      allow: [
        to('shared'),
        to('platform'),
        ...[...LAYERS, 'module'].map(toSameContext),
        ...toPackages(EXTERNAL_ALLOWED.module),
      ],
    },
    { from: { element: { type: 'platform' } }, allow: [to('shared'), TO_ANY_PACKAGE] },
    {
      from: { element: { type: 'app' } },
      allow: [
        to('shared'),
        to('platform'),
        { to: { element: { type: 'module', fileInternalPath: 'index.ts' } } },
        TO_ANY_PACKAGE,
      ],
    },
    ...crossContext,
    {
      from: { element: { type: 'infrastructure' } },
      disallow: { to: { element: { type: 'platform', fileInternalPath: 'persistence/sql.ts' } } },
      message:
        'Only read models (infrastructure/*-queries.ts) may use platform/persistence/sql; repositories use TypeORM.',
    },
    {
      from: { file: { categories: 'read-model' } },
      allow: { to: { element: { type: 'platform', fileInternalPath: 'persistence/sql.ts' } } },
    },
    { from: { file: { categories: 'test' } }, allow: toPackages(TEST_TOOLING) },
  ];

  return [
    {
      name: 'verihire-api/architecture',
      files: roots.map((root) => `${root}/**/*.ts`),
      plugins: { boundaries, import: importPlugin },
      linterOptions: { noInlineConfig: true },
      settings: {
        'boundaries/root-path': rootPath,
        'boundaries/flag-as-external': {
          customSourcePatterns: ['@verihire/*'],
          outsideRootPath: true,
        },
        'boundaries/elements': elements,
        'boundaries/files': [
          { category: 'test', pattern: '**/*.{test,spec}.ts' },
          { category: 'read-model', pattern: '**/infrastructure/**/*-queries.ts' },
          { category: 'repository', pattern: '**/infrastructure/**/*-repository.ts' },
        ],
      },
      rules: {
        'boundaries/dependencies': [
          'error',
          {
            default: 'disallow',
            checkAllOrigins: true,
            message: MESSAGE,
            policies,
          },
        ],
        'boundaries/no-unknown-dependencies': 'error',
        'import/no-cycle': ['error', { ignoreExternal: true }],
        'no-restricted-syntax': ['error', DOUBLE_CAST, PROCESS_ENV],
      },
    },
    {
      name: 'verihire-api/architecture/repositories',
      files: roots.map((root) => `${root}/modules/*/infrastructure/**/*-repository.ts`),
      rules: { 'no-restricted-syntax': ['error', DOUBLE_CAST, PROCESS_ENV, RAW_QUERY] },
    },
    {
      name: 'verihire-api/architecture/config',
      files: roots.map((root) => `${root}/platform/config/**/*.ts`),
      rules: { 'no-restricted-syntax': ['error', DOUBLE_CAST] },
    },
  ];
}

module.exports = { architecture };
