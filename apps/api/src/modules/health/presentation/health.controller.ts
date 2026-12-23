import { Controller, Get, Inject } from '@nestjs/common';

import { healthLiveSchema, healthReadySchema } from '@verihire/contracts';

import { ServiceUnavailableError } from '../../../platform/http/api-error';
import { ok } from '../../../platform/http/contract';
import { CheckReadiness } from '../application/check-readiness';

import type { HealthLive, HealthReady } from '@verihire/contracts';

const COMPONENT_MESSAGES: Readonly<Record<string, string>> = {
  database: 'Cơ sở dữ liệu chưa sẵn sàng',
};

@Controller('health')
export class HealthController {
  constructor(@Inject(CheckReadiness) private readonly checkReadiness: CheckReadiness) {}

  @Get()
  live(): { success: true; data: HealthLive } {
    return ok(healthLiveSchema, { status: 'ok' });
  }

  @Get('ready')
  async ready(): Promise<{ success: true; data: HealthReady }> {
    const report = await this.checkReadiness.execute();
    if (!report.ready) {
      throw new ServiceUnavailableError(
        report.failing.map((component) => ({
          path: component,
          message: COMPONENT_MESSAGES[component] ?? `${component} chưa sẵn sàng`,
        })),
      );
    }
    return ok(healthReadySchema, {
      status: 'ready',
      components: Object.fromEntries(report.checks.map((check) => [check.component, 'ok'])),
    });
  }
}
