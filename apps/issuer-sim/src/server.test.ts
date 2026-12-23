import { afterEach, describe, expect, it } from 'vitest';

import { createIssuerServer } from './server';

import type { Server } from 'node:http';

describe('issuer-sim server', () => {
  let server: Server | undefined;

  afterEach(async () => {
    if (server) {
      await new Promise<void>((resolve) => server?.close(() => resolve()));
      server = undefined;
    }
  });

  it('answers GET /health', async () => {
    server = createIssuerServer();
    await new Promise<void>((resolve) => server?.listen(0, '127.0.0.1', resolve));
    const address = server.address();
    const port = typeof address === 'object' && address ? address.port : 0;

    const response = await fetch(`http://127.0.0.1:${String(port)}/health`);
    expect(response.status).toBe(200);
    await expect(response.json()).resolves.toEqual({ success: true, data: { status: 'ok' } });
  });
});
