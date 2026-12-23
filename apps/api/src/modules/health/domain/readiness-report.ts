export interface ComponentCheck {
  readonly component: string;
  readonly healthy: boolean;
}

export class ReadinessReport {
  private constructor(readonly checks: readonly ComponentCheck[]) {}

  static of(checks: readonly ComponentCheck[]): ReadinessReport {
    return new ReadinessReport(checks);
  }

  get ready(): boolean {
    return this.checks.every((check) => check.healthy);
  }

  get failing(): readonly string[] {
    return this.checks.filter((check) => !check.healthy).map((check) => check.component);
  }
}
