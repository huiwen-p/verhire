export { AggregateRoot } from './kernel/aggregate-root';
export { DomainError } from './kernel/domain-error';
export type { DomainErrorDetail, DomainErrorKind } from './kernel/domain-error';
export type { DomainEvent } from './kernel/domain-event';
export { CLOCK, EVENT_BUS, ID_GENERATOR, UNIT_OF_WORK } from './ports';
export type { Clock, DomainEventHandler, EventBus, IdGenerator, UnitOfWork } from './ports';
