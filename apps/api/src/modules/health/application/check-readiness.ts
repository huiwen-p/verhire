import { ReadinessReport } from '../domain/readiness-report';

import type { ReadinessProbe } from './ports/readiness-probe';

export class CheckReadiness {
  constructor(
    private readonly probes: readonly ReadinessProbe[],
    private readonly timeoutMs = 2_000,
  ) {}

  async execute(): Promise<ReadinessReport> {
    const checks = await Promise.all(
      this.probes.map(async (probe) => ({
        component: probe.component,
        healthy: await this.passes(probe),
      })),
    );
    return ReadinessReport.of(checks);
  }

  private async passes(probe: ReadinessProbe): Promise<boolean> {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const timeout = new Promise<never>((_, reject) => {
      timer = setTimeout(() => reject(new Error(`${probe.component} timed out`)), this.timeoutMs);
    });
    try {
      await Promise.race([probe.check(), timeout]);
      return true;
    } catch {
      return false;
    } finally {
      clearTimeout(timer);
    }
  }
}
