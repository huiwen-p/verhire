import { describe, expect, it, vi } from 'vitest';

import { fetchApiHealth } from './health-client';

describe('mobile fetchApiHealth', () => {
  it('parses shared @verihire/contracts health payload', async () => {
    const mockFetch = vi
      .fn()
      .mockResolvedValue(
        new Response(JSON.stringify({ success: true, data: { status: 'ok' } }), { status: 200 }),
      );
    await expect(fetchApiHealth('http://127.0.0.1:3000/api/v1', mockFetch)).resolves.toEqual({
      status: 'ok',
    });
  });
});
