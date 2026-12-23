import { readdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join, relative, resolve } from 'node:path';

import { ESLint } from 'eslint';
import { beforeAll, describe, expect, it } from 'vitest';

import type { Linter } from 'eslint';

const load = createRequire(__filename);
type ContextMap = Record<string, readonly string[]>;

const base = load('@verihire/config/eslint/base') as (options: {
  tsconfigRootDir: string;
}) => Linter.Config[];
const { architecture } = load('../../eslint/architecture') as {
  architecture: (options: {
    rootPath: string;
    roots: readonly string[];
    contextMap: ContextMap;
  }) => Linter.Config[];
};
const { CONTEXT_MAP, assertAcyclic } = load('../../eslint/context-map') as {
  CONTEXT_MAP: ContextMap;
  assertAcyclic: (map: ContextMap) => string[];
};
const realConfig = load('../../eslint.config.js') as Linter.Config[];

const appDir = resolve(__dirname, '../..');
const fixturesRoot = 'test/architecture/fixtures/src';
const FIXTURE_CONTEXT_MAP: ContextMap = { alpha: ['beta'], beta: [], gamma: [] };

const VIOLATIONS: Readonly<Record<string, string>> = {
  'modules/alpha/domain/bad-nest.ts': 'boundaries/dependencies',
  'modules/alpha/domain/bad-typeorm.ts': 'boundaries/dependencies',
  'modules/alpha/domain/bad-node-fs.ts': 'boundaries/dependencies',
  'modules/alpha/domain/bad-application.ts': 'boundaries/dependencies',
  'modules/alpha/application/bad-infrastructure.ts': 'boundaries/dependencies',
  'modules/alpha/application/bad-deep-import.ts': 'boundaries/dependencies',
  'modules/alpha/application/bad-undeclared-context.ts': 'boundaries/dependencies',
  'modules/alpha/application/bad-double-cast.ts': 'no-restricted-syntax',
  'modules/alpha/application/cycle-a.ts': 'import/no-cycle',
  'modules/alpha/application/cycle-b.ts': 'import/no-cycle',
  'modules/alpha/presentation/bad-domain.ts': 'boundaries/dependencies',
  'modules/alpha/infrastructure/bad-process-env.ts': 'no-restricted-syntax',
  'modules/alpha/infrastructure/bad-sql-repository.ts': 'boundaries/dependencies',
  'modules/alpha/infrastructure/bad-raw-query-repository.ts': 'no-restricted-syntax',
  'platform/bad-imports-module.ts': 'boundaries/dependencies',
};

const VALID = [
  'app.module.ts',
  'shared/index.ts',
  'platform/logger.ts',
  'platform/persistence/sql.ts',
  'modules/alpha/index.ts',
  'modules/alpha/alpha.module.ts',
  'modules/alpha/domain/order.ts',
  'modules/alpha/application/place-order.ts',
  'modules/alpha/infrastructure/order-repository.ts',
  'modules/alpha/infrastructure/order-queries.ts',
  'modules/alpha/presentation/order.controller.ts',
  'modules/beta/index.ts',
  'modules/beta/application/beta-api.ts',
  'modules/gamma/index.ts',
  'modules/gamma/application/gamma-api.ts',
];

describe('context map', () => {
  it('is acyclic and lists every module folder', () => {
    expect(assertAcyclic(CONTEXT_MAP)).toHaveLength(Object.keys(CONTEXT_MAP).length);
    const folders = readdirSync(join(appDir, 'src/modules'), { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => entry.name);
    expect(folders.filter((folder) => !Object.hasOwn(CONTEXT_MAP, folder))).toEqual([]);
  });

  it('rejects module-level cycles and undeclared contexts', () => {
    expect(() => assertAcyclic({ a: ['b'], b: ['c'], c: ['a'] })).toThrow(
      'Context cycle: a -> b -> c -> a',
    );
    expect(() => assertAcyclic({ a: ['ghost'] })).toThrow('Unknown context "ghost"');
  });
});

describe('architecture rules on fixtures', () => {
  const messages = new Map<string, Linter.LintMessage[]>();

  beforeAll(async () => {
    const eslint = new ESLint({
      cwd: appDir,
      ignore: false,
      overrideConfigFile: true,
      overrideConfig: [
        ...base({ tsconfigRootDir: appDir }),
        ...architecture({
          rootPath: appDir,
          roots: [fixturesRoot],
          contextMap: FIXTURE_CONTEXT_MAP,
        }),
      ],
    });
    for (const result of await eslint.lintFiles([fixturesRoot])) {
      messages.set(
        relative(join(appDir, fixturesRoot), result.filePath).replace(/\\/g, '/'),
        result.messages,
      );
    }
  });

  it('lints every fixture file', () => {
    expect([...messages.keys()].sort()).toEqual([...Object.keys(VIOLATIONS), ...VALID].sort());
  });

  it.each(Object.entries(VIOLATIONS))('%s is reported by %s', (file, rule) => {
    const reported = (messages.get(file) ?? []).map((message) => message.ruleId);
    expect(reported).toContain(rule);
  });

  it.each(VALID)('%s passes every architecture rule', (file) => {
    expect(messages.get(file)).toEqual([]);
  });
});

describe('real configuration', () => {
  it('applies architecture rules to src without violations', async () => {
    const block = realConfig.find((config) => config.name === 'verihire-api/architecture');
    expect(block?.files).toEqual(['src/**/*.ts']);
    expect(block?.rules?.['boundaries/dependencies']).toBeDefined();

    const eslint = new ESLint({ cwd: appDir });
    const results = await eslint.lintFiles(['src']);
    const problems = results.flatMap((result) =>
      result.messages.map((message) => ({
        file: relative(appDir, result.filePath),
        rule: message.ruleId,
        message: message.message,
      })),
    );
    expect(problems).toEqual([]);
  });
});
