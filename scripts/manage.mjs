#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const composeDev = 'infra/docker/docker-compose.dev.yml';
const command = process.argv[2] ?? 'help';
const isWin = process.platform === 'win32';

function run(cmd, args, { allowFailure = false } = {}) {
  const result = spawnSync(cmd, args, { cwd: root, stdio: 'inherit', shell: isWin });
  if (result.status !== 0 && !allowFailure) {
    process.exit(result.status ?? 1);
  }
  return result.status ?? 1;
}

function compose(args, options) {
  return run('docker', ['compose', '-p', 'verihire-dev', '-f', composeDev, ...args], options);
}

async function probe(name, url) {
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(2_000) });
    process.stdout.write(`  [OK]   ${name.padEnd(14)} ${url} (HTTP ${String(response.status)})\n`);
    return response.ok;
  } catch {
    process.stdout.write(`  [DOWN] ${name.padEnd(14)} ${url}\n`);
    return false;
  }
}

async function status() {
  process.stdout.write('==> Docker infrastructure containers\n');
  compose(['ps'], { allowFailure: true });
  process.stdout.write('\n==> Service health probes\n');
  await probe('api', 'http://127.0.0.1:3000/api/v1/health');
  await probe('web', 'http://127.0.0.1:5173/');
  await probe('issuer-sim', 'http://127.0.0.1:3100/health');
  await probe('ai-engine', 'http://127.0.0.1:8001/health');
  await probe('doc-sandbox', 'http://127.0.0.1:8002/health');
  await probe('minio', 'http://127.0.0.1:19000/minio/health/ready');
}

function help() {
  process.stdout.write(
    [
      'VeriHire Workspace CLI (node scripts/manage.mjs <command>)',
      '',
      'Commands:',
      '  up       Start dev Docker infrastructure (PostgreSQL, MinIO, doc-sandbox) and wait for health',
      '  down     Stop dev Docker infrastructure (keeps volumes)',
      '  reset    Stop dev Docker infrastructure and wipe volumes',
      '  status   Show Docker containers and probe local service health endpoints',
      '  check    Run full repository quality gates (bin/check.mjs)',
      '  help     Show this help message',
      '',
    ].join('\n'),
  );
}

switch (command) {
  case 'up':
    if (!existsSync(resolve(root, composeDev))) {
      process.stderr.write(`Missing ${composeDev}\n`);
      process.exit(1);
    }
    compose(['up', '-d', '--wait']);
    break;
  case 'down':
    compose(['down']);
    break;
  case 'reset':
    compose(['down', '-v', '--remove-orphans']);
    compose(['up', '-d', '--wait']);
    break;
  case 'status':
    await status();
    break;
  case 'check':
    run('node', ['bin/check.mjs']);
    break;
  case 'help':
  case '--help':
  case '-h':
    help();
    break;
  default:
    process.stderr.write(`Unknown command: ${command}\n\n`);
    help();
    process.exit(2);
}
