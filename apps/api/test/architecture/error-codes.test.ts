import { readdirSync, readFileSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';

import { describe, expect, it } from 'vitest';

import { ErrorCodes, isApiErrorCode } from '@verihire/contracts';

import { DomainError } from '../../src/shared';

const srcDir = resolve(__dirname, '../../src');
const CODE = /new DomainError\(\s*'([A-Z][A-Z0-9_]*)'/g;

function sources(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return sources(path);
    return entry.name.endsWith('.ts') && !entry.name.endsWith('.test.ts') ? [path] : [];
  });
}

function thrownCodes(): Map<string, string[]> {
  const codes = new Map<string, string[]>();
  for (const file of sources(srcDir)) {
    for (const match of readFileSync(file, 'utf8').matchAll(CODE)) {
      const code = match[1] ?? '';
      codes.set(code, [...(codes.get(code) ?? []), relative(srcDir, file)]);
    }
  }
  return codes;
}

describe('error codes contract parity', () => {
  it('throws only codes declared in @verihire/contracts', () => {
    const missing = [...thrownCodes()].filter(([code]) => !isApiErrorCode(code));
    expect(missing).toEqual([]);
  });

  it('catches a code missing from the contracts catalogue', () => {
    const sample = `throw new DomainError('NOT_IN_CATALOGUE', 'CONFLICT', 'x');`;
    const found = [...sample.matchAll(CODE)].map((match) => match[1] ?? '');
    expect(found).toEqual(['NOT_IN_CATALOGUE']);
    expect(found.filter((code) => !isApiErrorCode(code))).toEqual(['NOT_IN_CATALOGUE']);
    expect(Object.keys(ErrorCodes)).not.toContain(
      new DomainError('NOT_IN_CATALOGUE', 'CONFLICT', 'x').code,
    );
  });
});
