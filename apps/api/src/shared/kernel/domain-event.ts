export interface DomainEvent<TType extends string = string> {
  readonly type: TType;
  readonly aggregateId: string;
  readonly occurredAt: Date;
}
