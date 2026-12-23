import { strict as assert } from 'node:assert';
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';

import { ESLint } from 'eslint';

import { architecture } from '../../eslint/architecture.js';

test('web architecture boundaries enforce layers, feature public APIs, and test exemptions', async () => {
  const root = await mkdtemp(join(tmpdir(), 'verihire-web-arch-'));
  try {
    const files = {
      'src/features/alpha/index.ts': 'export const alpha = 1;\n',
      'src/features/alpha/private.ts': 'export const privateValue = 1;\n',
      'src/features/beta/index.ts': 'export const beta = 1;\n',
      'src/app/index.ts': 'export const app = 1;\n',
      'src/layouts/index.ts': 'export const layout = 1;\n',
      'src/shared/index.ts': 'export const shared = 1;\n',
    };
    for (const [name, content] of Object.entries(files)) {
      const file = join(root, name);
      await mkdir(join(file, '..'), { recursive: true });
      await writeFile(file, content);
    }

    const eslint = new ESLint({
      cwd: root,
      overrideConfigFile: true,
      overrideConfig: architecture({ rootPath: root }),
    });

    const check = async (file, text) => {
      const [result] = await eslint.lintText(text, { filePath: join(root, file) });
      return result.messages.filter((message) => message.ruleId === 'import/no-restricted-paths');
    };

    const bad = [
      ['src/shared/bad.ts', "import '../../src/features/alpha/private';"],
      ['src/shared/bad.ts', "import '../app';"],
      ['src/shared/bad.ts', "import '../layouts';"],
      ['src/features/beta/bad.ts', "import '../../app';"],
      ['src/features/beta/bad.ts', "import '../../layouts';"],
      ['src/features/beta/bad.ts', "import '../alpha/private';"],
      ['src/layouts/bad.ts', "import '../features/alpha';"],
    ];

    for (const [file, text] of bad) {
      assert.equal((await check(file, text)).length, 1, text);
    }
    assert.equal((await check('src/features/beta/good.ts', "import '../alpha';")).length, 0);
    assert.equal((await check('src/features/beta/good.ts', "import '../alpha/index';")).length, 0);
    assert.equal((await check('src/shared/example.spec.tsx', "import '../app';")).length, 0);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
});
