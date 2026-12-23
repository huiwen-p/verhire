import 'reflect-metadata';

import { NestFactory } from '@nestjs/core';

import { AppModule } from './app.module';
import { APP_CONFIG } from './platform/config/config.module';
import { configureHttp } from './platform/http/configure-http';
import { systemClock } from './platform/time/time.module';

import type { AppConfig } from './platform/config/app-config';

async function bootstrap(): Promise<void> {
  const app = await NestFactory.create(AppModule, { bufferLogs: true });
  const config = app.get<AppConfig>(APP_CONFIG);
  configureHttp(app, { clock: systemClock, corsOrigins: config.corsOrigins });
  await app.listen(config.port, config.host);
}

void bootstrap();
