import { describe, expect, it } from 'vitest';

import { ConfigError, loadConfig } from './app-config';

describe('loadConfig', () => {
  it('loads valid development defaults and drops empty env entries', () => {
    const config = loadConfig({
      NODE_ENV: 'development',
      DATABASE_URL: 'postgres://verihire:verihire@localhost:55432/verihire',
      JWT_SECRET: '',
    });

    expect(config.production).toBe(false);
    expect(config.port).toBe(3000);
    expect(config.jwtSecret).toBeUndefined();
    expect(config.storage).toBeUndefined();
    expect(config.corsOrigins).toEqual(['http://localhost:5173', 'http://127.0.0.1:5173']);
  });

  it('rejects partial storage configuration', () => {
    expect(() =>
      loadConfig({
        DATABASE_URL: 'postgres://verihire:verihire@localhost:55432/verihire',
        MINIO_ENDPOINT: 'http://127.0.0.1:19000',
      }),
    ).toThrow(ConfigError);
  });

  it('fails fast in production when required secrets or storage are absent', () => {
    expect(() =>
      loadConfig({
        NODE_ENV: 'production',
        DATABASE_URL: 'postgres://verihire:verihire@localhost:55432/verihire',
        CORS_ORIGIN: '*',
      }),
    ).toThrow(ConfigError);
  });
});
