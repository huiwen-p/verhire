import { Module } from '@nestjs/common';

import { HealthModule } from './modules/health';
import { ConfigModule } from './platform/config/config.module';
import { PersistenceModule } from './platform/persistence/persistence.module';
import { TimeModule } from './platform/time/time.module';

@Module({
  imports: [ConfigModule, TimeModule, PersistenceModule.forRoot([]), HealthModule],
})
export class AppModule {}
