export type DomainErrorKind = 'VALIDATION' | 'NOT_FOUND' | 'CONFLICT' | 'FORBIDDEN' | 'INVARIANT';

export interface DomainErrorDetail {
  readonly path: string;
  readonly message: string;
}

/**
 * The single domain error type thrown by application/domain code.
 * `code` must exist in `@verihire/contracts` (`ErrorCodes`), verified by error-codes.test.ts.
 */
export class DomainError extends Error {
  readonly code: string;
  readonly kind: DomainErrorKind;
  readonly details: readonly DomainErrorDetail[];

  constructor(
    code: string,
    kind: DomainErrorKind,
    message: string,
    details: readonly DomainErrorDetail[] = [],
  ) {
    super(message);
    this.name = 'DomainError';
    this.code = code;
    this.kind = kind;
    this.details = details;
  }
}
