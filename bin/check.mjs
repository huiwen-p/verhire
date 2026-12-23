#!/usr/bin/env node
import { spawnSync } from 'node:child_process';

const gates = ['test:commitlint', 'lint', 'typecheck', 'test', 'build'];

for (const gate of gates) {
  process.stdout.write(`==> pnpm ${gate}\n`);
  // Single command string with shell:true avoids Node DEP0190 and resolves pnpm.cmd on Windows.
  const { status } = spawnSync(`pnpm ${gate}`, { stdio: 'inherit', shell: true });
  if (status !== 0) {
    process.exit(status ?? 1);
  }
}

process.stdout.write('==> all checks passed\n');
