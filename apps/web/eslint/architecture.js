import { readdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join } from 'node:path';

const requireConfig = createRequire(import.meta.resolve('@verihire/config/package.json'));
const importPlugin = requireConfig('eslint-plugin-import');

export function architecture({ rootPath }) {
  const featuresDir = join(rootPath, 'src/features');
  const features = readdirSync(featuresDir, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name);

  const zones = [
    { target: './src/shared', from: ['./src/features', './src/app', './src/layouts'] },
    { target: './src/features', from: ['./src/app', './src/layouts'] },
  ];

  const crossFeatureZones = features.map((feature) => ({
    target: `./src/features/!(${feature})/**`,
    from: `./src/features/${feature}`,
    except: ['./index.ts', './index.tsx'],
    message: 'Import other features through their public index only.',
  }));

  return [
    {
      name: 'verihire/web-architecture',
      files: ['src/**/*.{ts,tsx}'],
      ignores: ['src/**/*.{spec,test}.{ts,tsx}'],
      plugins: { import: importPlugin },
      settings: { 'import/resolver': { typescript: { project: rootPath } } },
      rules: { 'import/no-restricted-paths': ['error', { basePath: rootPath, zones }] },
    },
    {
      name: 'verihire/web-feature-boundaries',
      files: ['src/features/**/*.{ts,tsx}'],
      ignores: ['src/**/*.{spec,test}.{ts,tsx}'],
      rules: {
        'import/no-restricted-paths': [
          'error',
          { basePath: rootPath, zones: [...zones, ...crossFeatureZones] },
        ],
      },
    },
    {
      name: 'verihire/web-layout-boundaries',
      files: ['src/layouts/**/*.{ts,tsx}'],
      ignores: ['src/**/*.{spec,test}.{ts,tsx}'],
      rules: {
        'import/no-restricted-paths': [
          'error',
          { basePath: rootPath, zones: [{ target: './src/layouts', from: './src/features' }] },
        ],
      },
    },
  ];
}
