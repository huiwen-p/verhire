import swc from 'unplugin-swc';
import { defineConfig } from 'vitest/config';

// SWC preserves emitDecoratorMetadata so NestJS DI works in tests.
export default defineConfig({
  plugins: [swc.vite({ module: { type: 'es6' } })],
  test: {
    environment: 'node',
    include: ['src/**/*.{test,spec}.ts', 'test/**/*.{test,spec}.ts'],
    exclude: ['dist/**', 'node_modules/**', 'test/architecture/fixtures/**', '**/*.int.test.ts'],
    testTimeout: 60_000,
    hookTimeout: 120_000,
  },
});
