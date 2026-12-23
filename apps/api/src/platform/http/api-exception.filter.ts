import { Catch, HttpException, Logger } from '@nestjs/common';

import { toApiError } from './api-error';

import type { ArgumentsHost, ExceptionFilter } from '@nestjs/common';
import type { Request, Response } from 'express';

import type { Clock } from '../../shared';

@Catch()
export class ApiExceptionFilter implements ExceptionFilter {
  private readonly logger = new Logger('ApiExceptionFilter');

  constructor(private readonly clock: Clock) {}

  catch(exception: unknown, host: ArgumentsHost): void {
    const http = host.switchToHttp();
    const request = http.getRequest<Request>();
    const response = http.getResponse<Response>();
    const mapped = toApiError(exception, {
      path: request.originalUrl || request.url,
      now: this.clock.now(),
      ...(exception instanceof HttpException ? { frameworkStatus: exception.getStatus() } : {}),
    });
    if (mapped.unexpected) {
      this.logger.error(
        exception instanceof Error ? (exception.stack ?? exception.message) : String(exception),
      );
    }
    response.status(mapped.status).json(mapped.body);
  }
}
