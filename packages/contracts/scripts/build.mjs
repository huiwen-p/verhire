#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import { mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(fileURLToPath(import.meta.url));
const pkgRoot = join(root, '..');

function runTsc(config) {
  const { status } = spawnSync(`tsc -p ${config}`, {
    cwd: pkgRoot,
    stdio: 'inherit',
    shell: true,
  });
  if (status !== 0) {
    process.exit(status ?? 1);
  }
}

function writePackageJson(dir, type) {
  const targetDir = join(pkgRoot, dir);
  mkdirSync(targetDir, { recursive: true });
  writeFileSync(join(targetDir, 'package.json'), JSON.stringify({ type }));
}

rmSync(join(pkgRoot, 'dist'), { recursive: true, force: true });

runTsc('tsconfig.cjs.json');
runTsc('tsconfig.esm.json');
writePackageJson('dist/esm', 'module');
writePackageJson('dist/cjs', 'commonjs');
