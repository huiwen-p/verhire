import { Global, Module } from '@nestjs/common';

import { loadConfig } from './app-config';
import { processEnvironment } from './env';

export const APP_CONFIG = Symbol('AppConfig');

@Global()
@Module({
  providers: [
    {
      provide: APP_CONFIG,
      useFactory: () => loadConfig(processEnvironment()),
    },
  ],
  exports: [APP_CONFIG],
})
export class ConfigModule {}
