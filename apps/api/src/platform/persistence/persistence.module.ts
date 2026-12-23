import { Global, Module } from '@nestjs/common';
import { TypeOrmModule } from '@nestjs/typeorm';
import { DataSource } from 'typeorm';

import { dataSourceOptions } from './data-source';
import { Sql } from './sql';
import { TransactionalEntityManager } from './transaction-context';
import { TypeOrmUnitOfWork } from './typeorm-unit-of-work';
import { EVENT_BUS, UNIT_OF_WORK } from '../../shared';
import { APP_CONFIG } from '../config/config.module';
import { InProcessEventBus } from '../events/in-process-event-bus';

import type { DynamicModule } from '@nestjs/common';

import type { EntityDefinition } from './data-source';
import type { AppConfig } from '../config/app-config';

@Global()
@Module({})
export class PersistenceModule {
  static forRoot(entities: readonly EntityDefinition[]): DynamicModule {
    return {
      module: PersistenceModule,
      imports: [
        TypeOrmModule.forRootAsync({
          inject: [APP_CONFIG],
          useFactory: (config: AppConfig) =>
            dataSourceOptions(
              { url: config.databaseUrl, ssl: config.databaseSsl, ca: config.databaseSslCa },
              entities,
            ),
        }),
      ],
      providers: [
        { provide: InProcessEventBus, useValue: new InProcessEventBus() },
        { provide: EVENT_BUS, useExisting: InProcessEventBus },
        {
          provide: UNIT_OF_WORK,
          inject: [DataSource, InProcessEventBus],
          useFactory: (dataSource: DataSource, bus: InProcessEventBus) =>
            new TypeOrmUnitOfWork(dataSource, (event) => bus.dispatch(event)),
        },
        {
          provide: TransactionalEntityManager,
          inject: [DataSource],
          useFactory: (dataSource: DataSource) => new TransactionalEntityManager(dataSource),
        },
        {
          provide: Sql,
          inject: [TransactionalEntityManager],
          useFactory: (db: TransactionalEntityManager) => new Sql(db),
        },
      ],
      exports: [EVENT_BUS, UNIT_OF_WORK, TransactionalEntityManager, Sql],
    };
  }
}
