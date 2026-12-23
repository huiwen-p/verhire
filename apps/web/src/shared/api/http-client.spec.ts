import { describe, expect, it, vi } from 'vitest';

import { HttpClient, HttpError } from './http-client';

describe('HttpClient', () => {
  it('unwraps response envelope data', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        new Response(JSON.stringify({ success: true, data: { status: 'ok' } }), { status: 200 }),
      );
    const client = new HttpClient('/api/v1', fetchMock);
    await expect(client.get<{ status: string }>('/health')).resolves.toEqual({ status: 'ok' });
  });

  it('throws HttpError with contract error payload on non-2xx responses', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          success: false,
          error: {
            code: 'COMMON_NOT_FOUND',
            message: 'Không tìm thấy',
            timestamp: '2026-12-22T10:00:00.000Z',
            path: '/api/v1/missing',
          },
        }),
        { status: 404 },
      ),
    );
    const client = new HttpClient('/api/v1', fetchMock);
    await expect(client.get('/missing')).rejects.toBeInstanceOf(HttpError);
  });
});
