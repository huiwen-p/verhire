import { Test } from '@nestjs/testing';
import request from 'supertest';
import { afterEach, describe, expect, it } from 'vitest';

import { apiErrorEnvelopeSchema } from '@verihire/contracts';

import { READINESS_PROBES } from './application/ports/readiness-probe';
import { HealthModule } from './health.module';
import { SqlReadinessProbe } from './infrastructure/sql-readiness-probe';
import { configureHttp } from '../../platform/http/configure-http';

import type { INestApplication } from '@nestjs/common';
import type { App } from 'supertest/types';

import type { ReadinessProbe } from './application/ports/readiness-probe';

const clock = { now: () => new Date('2026-12-22T10:00:00.000Z') };

async function start(probes: readonly ReadinessProbe[]): Promise<INestApplication<App>> {
  const moduleRef = await Test.createTestingModule({ imports: [HealthModule] })
    .overrideProvider(READINESS_PROBES)
    .useValue(probes)
    .compile();
  const app = moduleRef.createNestApplication<INestApplication<App>>({ logger: false });
  configureHttp(app, { clock, corsOrigins: ['http://localhost:5173'] });
  await app.init();
  return app;
}

describe('GET /api/v1/health*', () => {
  let app: INestApplication<App> | undefined;
  afterEach(async () => {
    await app?.close();
    app = undefined;
  });

  it('adds security headers and answers liveness', async () => {
    app = await start([]);
    const response = await request(app.getHttpServer()).get('/api/v1/health');
    expect(response.status).toBe(200);
    expect(response.headers).toMatchObject({
      'cache-control': 'no-store',
      'content-security-policy': "default-src 'none';frame-ancestors 'none'",
      'x-content-type-options': 'nosniff',
      'x-frame-options': 'DENY',
    });
    expect(response.headers['x-powered-by']).toBeUndefined();
    expect(response.body).toEqual({ success: true, data: { status: 'ok' } });
  });

  it('reports ready when probes pass and 503 contract error when failing', async () => {
    app = await start([
      new SqlReadinessProbe({ query: () => Promise.resolve([{ '?column?': 1 }]) }),
    ]);
    const okResponse = await request(app.getHttpServer()).get('/api/v1/health/ready');
    expect(okResponse.status).toBe(200);
    expect(okResponse.body).toEqual({
      success: true,
      data: { status: 'ready', components: { database: 'ok' } },
    });

    await app.close();
    app = await start([
      new SqlReadinessProbe({ query: () => Promise.reject(new Error('ECONNREFUSED')) }),
    ]);
    const failResponse = await request(app.getHttpServer()).get('/api/v1/health/ready');
    expect(failResponse.status).toBe(503);
    expect(apiErrorEnvelopeSchema.parse(failResponse.body)).toEqual({
      success: false,
      error: {
        code: 'COMMON_SERVICE_UNAVAILABLE',
        message: 'Dịch vụ chưa sẵn sàng',
        details: [{ path: 'database', message: 'Cơ sở dữ liệu chưa sẵn sàng' }],
        timestamp: '2026-12-22T10:00:00.000Z',
        path: '/api/v1/health/ready',
      },
    });
  });

  it('answers an unknown route with the contract 404', async () => {
    app = await start([]);
    const response = await request(app.getHttpServer()).get('/api/v1/non-existent');
    expect(response.status).toBe(404);
    expect(apiErrorEnvelopeSchema.parse(response.body).error.code).toBe('COMMON_NOT_FOUND');
  });
});
