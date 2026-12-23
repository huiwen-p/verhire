import { describe, expect, it } from 'vitest';

import { ErrorCodes, isApiErrorCode } from './error-codes';
import { apiErrorEnvelopeSchema, healthLiveSchema, healthReadySchema } from './index';

describe('contracts error catalogue and health schemas', () => {
  it('recognizes defined error codes and rejects unknown ones', () => {
    expect(isApiErrorCode('COMMON_VALIDATION_FAILED')).toBe(true);
    expect(isApiErrorCode('NOT_A_REAL_CODE')).toBe(false);
    expect(Object.keys(ErrorCodes).length).toBeGreaterThanOrEqual(8);
  });

  it('validates error envelope and health payloads', () => {
    expect(
      apiErrorEnvelopeSchema.parse({
        success: false,
        error: {
          code: 'COMMON_NOT_FOUND',
          message: 'Không tìm thấy',
          timestamp: '2026-12-22T10:00:00.000Z',
          path: '/api/v1/unknown',
        },
      }).success,
    ).toBe(false);

    expect(healthLiveSchema.parse({ status: 'ok' })).toEqual({ status: 'ok' });
    expect(healthReadySchema.parse({ status: 'ready', components: { database: 'ok' } })).toEqual({
      status: 'ready',
      components: { database: 'ok' },
    });
  });
});
