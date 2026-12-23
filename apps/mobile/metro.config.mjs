// Enable Expo Metro to resolve workspace packages inside the pnpm monorepo.
import { resolve } from 'node:path';

import { getDefaultConfig } from 'expo/metro-config';

const projectRoot = import.meta.dirname;
const monorepoRoot = resolve(projectRoot, '../..');

const config = getDefaultConfig(projectRoot);
config.watchFolders = [monorepoRoot];
config.resolver.nodeModulesPaths = [
  resolve(projectRoot, 'node_modules'),
  resolve(monorepoRoot, 'node_modules'),
];

export default config;
