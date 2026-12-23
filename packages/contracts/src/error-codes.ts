import { CommonErrorCodes } from './common/error-codes';

export const ErrorCodes = { ...CommonErrorCodes } as const;
export type ApiErrorCode = keyof typeof ErrorCodes;

export function isApiErrorCode(value: string): value is ApiErrorCode {
  return Object.hasOwn(ErrorCodes, value);
}
