#!/usr/bin/env node
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const load = require('@commitlint/load').default;
const lint = require('@commitlint/lint').default;

const cases = [
  {
    name: 'happy path: conventional type with known scope',
    message: 'feat(api): thêm kiểm tra sức khỏe cho dịch vụ',
    expectValid: true,
  },
  {
    name: 'invalid: unknown scope',
    message: 'feat(unknown): thêm tính năng ngoài phạm vi',
    expectValid: false,
  },
  {
    name: 'edge: Vietnamese subject without scope',
    message: 'refactor: siết ranh giới module qua index công khai',
    expectValid: true,
  },
  {
    name: 'edge: GitHub merge commit ignored by default',
    message: 'Merge pull request #1 from feat/init',
    expectValid: true,
  },
];

const config = await load();
let failed = 0;

for (const testCase of cases) {
  const report = await lint(testCase.message, config.rules, {
    defaultIgnores: true,
    helpUrl: config.helpUrl,
  });
  if (report.valid !== testCase.expectValid) {
    failed += 1;
    process.stderr.write(`FAIL ${testCase.name}: ${testCase.message}\n`);
    for (const error of report.errors) {
      process.stderr.write(`  - ${error.name}: ${error.message}\n`);
    }
    continue;
  }
  process.stdout.write(`PASS ${testCase.name}\n`);
}

if (failed > 0) {
  process.exit(1);
}

process.stdout.write('commitlint self-check passed\n');
