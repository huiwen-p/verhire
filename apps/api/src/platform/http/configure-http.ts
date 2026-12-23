import helmet from 'helmet';

import { ApiExceptionFilter } from './api-exception.filter';

import type { INestApplication } from '@nestjs/common';
import type { NextFunction, Request, Response } from 'express';

import type { Clock } from '../../shared';
import type { AppConfig } from '../config/app-config';

export function configureHttp(
  app: INestApplication,
  options: { clock: Clock; corsOrigins: AppConfig['corsOrigins'] },
): void {
  app.setGlobalPrefix('api/v1');
  app.use(
    helmet({
      contentSecurityPolicy: {
        directives: {
          defaultSrc: ["'none'"],
          baseUri: null,
          fontSrc: null,
          formAction: null,
          frameAncestors: ["'none'"],
          imgSrc: null,
          objectSrc: null,
          scriptSrc: null,
          scriptSrcAttr: null,
          styleSrc: null,
          upgradeInsecureRequests: null,
        },
      },
      crossOriginEmbedderPolicy: false,
      frameguard: { action: 'deny' },
      hsts: { maxAge: 31_536_000, includeSubDomains: true },
    }),
  );
  app.use((_request: Request, response: Response, next: NextFunction) => {
    response.setHeader('Cache-Control', 'no-store');
    next();
  });
  app.enableCors({ origin: [...options.corsOrigins], exposedHeaders: ['Content-Disposition'] });
  app.useGlobalFilters(new ApiExceptionFilter(options.clock));
  app.enableShutdownHooks();
}
