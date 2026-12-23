import { ErrorCodes, isApiErrorCode } from '@verihire/contracts';

import { DomainError } from '../../shared';

import type { ApiError, ApiErrorCode, ApiErrorDetail } from '@verihire/contracts';

export class RequestValidationError extends Error {
  constructor(readonly details: readonly ApiErrorDetail[]) {
    super('Dữ liệu gửi lên không hợp lệ');
    this.name = 'RequestValidationError';
  }
}

export class ServiceUnavailableError extends Error {
  constructor(readonly details: readonly ApiErrorDetail[]) {
    super('Dịch vụ chưa sẵn sàng');
    this.name = 'ServiceUnavailableError';
  }
}

export interface MappedError {
  readonly status: number;
  readonly body: { readonly success: false; readonly error: ApiError };
  readonly unexpected: boolean;
}

const frameworkCodes: Readonly<Record<number, ApiErrorCode>> = {
  400: 'COMMON_VALIDATION_FAILED',
  401: 'COMMON_UNAUTHORIZED',
  403: 'COMMON_FORBIDDEN',
  404: 'COMMON_NOT_FOUND',
  429: 'COMMON_RATE_LIMITED',
};

const envelope = (
  status: number,
  code: ApiErrorCode,
  message: string,
  details: readonly ApiErrorDetail[],
  context: { path: string; now: Date },
  unexpected = false,
): MappedError => ({
  status,
  unexpected,
  body: {
    success: false,
    error: {
      code,
      message,
      ...(details.length > 0 ? { details: [...details] } : {}),
      timestamp: context.now.toISOString(),
      path: context.path,
    },
  },
});

const internal = (context: { path: string; now: Date }): MappedError =>
  envelope(
    500,
    'COMMON_INTERNAL_ERROR',
    ErrorCodes.COMMON_INTERNAL_ERROR.description,
    [],
    context,
    true,
  );

export function toApiError(
  error: unknown,
  context: { path: string; now: Date; frameworkStatus?: number },
): MappedError {
  if (error instanceof DomainError) {
    if (!isApiErrorCode(error.code)) {
      return internal(context);
    }
    return envelope(
      ErrorCodes[error.code].httpStatus,
      error.code,
      error.message,
      error.details,
      context,
    );
  }
  if (error instanceof RequestValidationError) {
    return envelope(400, 'COMMON_VALIDATION_FAILED', error.message, error.details, context);
  }
  if (error instanceof ServiceUnavailableError) {
    return envelope(503, 'COMMON_SERVICE_UNAVAILABLE', error.message, error.details, context);
  }
  const status = context.frameworkStatus;
  if (status !== undefined) {
    const code = frameworkCodes[status];
    if (code !== undefined) {
      return envelope(status, code, ErrorCodes[code].description, [], context);
    }
  }
  return internal(context);
}
