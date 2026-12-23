import { Module } from '@nestjs/common';
import { DataSource } from 'typeorm';

import { CheckReadiness } from './application/check-readiness';
import { READINESS_PROBES } from './application/ports/readiness-probe';
import { SqlReadinessProbe } from './infrastructure/sql-readiness-probe';
import { HealthController } from './presentation/health.controller';

import type { ReadinessProbe } from './application/ports/readiness-probe';

@Module({
  controllers: [HealthController],
  providers: [
    {
      provide: READINESS_PROBES,
      inject: [DataSource],
      useFactory: (dataSource: DataSource): readonly ReadinessProbe[] => [
        new SqlReadinessProbe(dataSource),
      ],
    },
    {
      provide: CheckReadiness,
      inject: [READINESS_PROBES],
      useFactory: (probes: readonly ReadinessProbe[]) => new CheckReadiness(probes),
    },
  ],
})
export class HealthModule {}
