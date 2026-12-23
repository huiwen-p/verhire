# VeriHire

Monorepo cho đồ án tốt nghiệp **“Xây dựng hệ thống tuyển dụng thông minh kèm xác thực hồ sơ năng lực bằng AI”**.

## Cấu trúc Workspace

```text
apps/
  api/          Backend Modular Monolith (NestJS 11 + TypeORM + PostgreSQL)
  web/          Web Portal (React + Vite + Tailwind CSS / shadcn-ui + TanStack)
  mobile/       Candidate Mobile App (React Native / Expo)
  issuer-sim/   External Issuer Simulator độc lập tiến trình & CSDL
  e2e/          Kiểm thử đầu-cuối Playwright
services/
  ai-engine/    Python FastAPI cho AI Matching, LLM Reranking & CV Inconsistency
  doc-sandbox/  Python Worker cô lập xử lý tệp CV không tin cậy
packages/
  config/       ESLint 9, TypeScript strict, Prettier dùng chung
  contracts/    Zod schemas, DTOs và bảng mã lỗi ErrorCodes dùng chung
infra/
  docker/       Docker Compose dev/prod và cấu hình Nginx/Postgres
scripts/        CLI điều phối local (manage.mjs, run-py.mjs, commitlint.self-check.mjs)
bin/            Quality gate runner (check.mjs)
```

## Bắt đầu nhanh

```bash
pnpm install
cp .env.example .env
pnpm manage up        # Khởi động PostgreSQL, MinIO, doc-sandbox (Docker)
pnpm manage status    # Kiểm tra trạng thái container và endpoint
pnpm check            # Chạy commitlint, lint, typecheck, test, build toàn repo
```

Nếu máy chưa cài môi trường Python cho `services/*`, có thể chạy kiểm tra phần TypeScript trước bằng `VERIHIRE_SKIP_PY=1 pnpm check`.
