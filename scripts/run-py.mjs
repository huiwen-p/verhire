#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const [, , serviceArg, action] = process.argv;

if (!serviceArg || !action) {
  process.stderr.write('Usage: node scripts/run-py.mjs <service-dir> <lint|typecheck|test|dev>\n');
  process.exit(2);
}

if (process.env.VERIHIRE_SKIP_PY === '1') {
  process.stdout.write(`[skip-py] Skipping Python task for ${serviceArg} (${action})\n`);
  process.exit(0);
}

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const serviceDir = resolve(repoRoot, serviceArg);
const isWin = process.platform === 'win32';

function commandExists(cmd, args = ['--version']) {
  const result = spawnSync(cmd, args, { stdio: 'ignore', shell: isWin });
  return result.status === 0;
}

function resolveRunner() {
  const venvCandidates = [
    process.env.VIRTUAL_ENV
      ? join(process.env.VIRTUAL_ENV, isWin ? 'Scripts/python.exe' : 'bin/python')
      : null,
    join(serviceDir, isWin ? '.venv/Scripts/python.exe' : '.venv/bin/python'),
  ].filter(Boolean);

  for (const py of venvCandidates) {
    if (existsSync(py)) {
      return { kind: 'python', cmd: py };
    }
  }

  if (commandExists('uv')) {
    return { kind: 'uv', cmd: 'uv' };
  }

  for (const candidate of isWin ? ['py', 'python'] : ['python3', 'python']) {
    const args = candidate === 'py' ? ['-3', '--version'] : ['--version'];
    if (commandExists(candidate, args)) {
      return { kind: 'python', cmd: candidate, prefix: candidate === 'py' ? ['-3'] : [] };
    }
  }

  return null;
}

const runner = resolveRunner();

if (!runner) {
  process.stderr.write(
    `Python environment not found for ${serviceArg}.\n` +
      `Create .venv or install dependencies with "uv sync --all-extras" inside ${serviceArg}.\n` +
      `To temporarily skip Python tasks on a Node-only host, set VERIHIRE_SKIP_PY=1.\n`,
  );
  process.exit(1);
}

const appModule = serviceArg.includes('ai-engine') ? 'ai_engine.main:app' : 'doc_sandbox.main:app';
const port = serviceArg.includes('ai-engine') ? '8001' : '8002';

const taskArgs = {
  lint: ['-m', 'ruff', 'check', 'src', 'tests'],
  typecheck: ['-m', 'mypy', 'src'],
  test: ['-m', 'pytest'],
  dev: ['-m', 'uvicorn', appModule, '--reload', '--host', '127.0.0.1', '--port', port],
}[action];

if (!taskArgs) {
  process.stderr.write(`Unknown action: ${action}\n`);
  process.exit(2);
}

const execCmd = runner.kind === 'uv' ? 'uv' : runner.cmd;
const execArgs =
  runner.kind === 'uv' ? ['run', 'python', ...taskArgs] : [...(runner.prefix ?? []), ...taskArgs];

const result = spawnSync(execCmd, execArgs, {
  cwd: serviceDir,
  stdio: 'inherit',
  shell: isWin,
});

process.exit(result.status ?? 1);
