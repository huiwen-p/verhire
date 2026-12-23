import { z } from 'zod';

import { isApiErrorCode } from '../error-codes';

export const apiErrorDetailSchema = z.object({
  path: z.string(),
  message: z.string(),
});
export type ApiErrorDetail = z.infer<typeof apiErrorDetailSchema>;

export const apiErrorSchema = z.object({
  code: z.string().refine(isApiErrorCode, 'Unknown API error code'),
  message: z.string(),
  details: z.array(apiErrorDetailSchema).optional(),
  timestamp: z.string().datetime(),
  path: z.string(),
});
export type ApiError = z.infer<typeof apiErrorSchema>;

export const apiErrorEnvelopeSchema = z.object({
  success: z.literal(false),
  error: apiErrorSchema,
});
export type ApiErrorEnvelope = z.infer<typeof apiErrorEnvelopeSchema>;

export const pageMetaSchema = z.object({
  page: z.number().int().min(1),
  pageSize: z.number().int().min(1),
  total: z.number().int().min(0),
});
export type PageMeta = z.infer<typeof pageMetaSchema>;

export interface ResponseEnvelope<T> {
  readonly success: true;
  readonly data: T;
  readonly meta?: PageMeta;
}
