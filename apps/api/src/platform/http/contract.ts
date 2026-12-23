import { RequestValidationError } from './api-error';

import type { PipeTransform } from '@nestjs/common';
import type { ZodType, ZodTypeDef } from 'zod';

export type Contract<T> = ZodType<T, ZodTypeDef, unknown>;

export class ResponseContractError extends Error {
  constructor(readonly issues: readonly { path: string; message: string }[]) {
    super('Response does not match its contract');
    this.name = 'ResponseContractError';
  }
}

const issuesOf = (error: {
  issues: readonly { path: readonly (string | number)[]; message: string }[];
}) => error.issues.map((issue) => ({ path: issue.path.join('.'), message: issue.message }));

export function parseRequest<T>(schema: Contract<T>, value: unknown): T {
  const result = schema.safeParse(value);
  if (!result.success) {
    throw new RequestValidationError(issuesOf(result.error));
  }
  return result.data;
}

export class ContractPipe<T> implements PipeTransform<unknown, T> {
  constructor(private readonly schema: Contract<T>) {}

  transform(value: unknown): T {
    return parseRequest(this.schema, value);
  }
}

export function ok<T>(schema: Contract<T>, data: unknown): { success: true; data: T } {
  const result = schema.safeParse(data);
  if (!result.success) {
    throw new ResponseContractError(issuesOf(result.error));
  }
  return { success: true, data: result.data };
}

export interface PageMeta {
  readonly page: number;
  readonly pageSize: number;
  readonly total: number;
}

export function page<T>(
  schema: Contract<T>,
  items: readonly unknown[],
  meta: PageMeta,
): { success: true; data: T[]; meta: PageMeta } {
  return {
    success: true,
    data: items.map((item) => ok(schema, item).data),
    meta: { page: meta.page, pageSize: meta.pageSize, total: meta.total },
  };
}
