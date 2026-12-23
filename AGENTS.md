# AGENTS.md — VeriHire

## Nguồn tài liệu chính (Source of Truth)

- Bộ tài liệu dự án: `d:\ĐATN\docs\verihire-docs\` (đọc nhóm `ai/` để nắm `task-workflow.md`, `guardrails.md`, `review-policy.md`, `context-map.md`, `knowledge-maintenance.md`).
- API & Schema contracts: `packages/contracts` (`@verihire/contracts`).
- Architecture Decision Records (ADR): `docs/adr/`.

## Cấu trúc Monorepo

- `apps/web` — Web Portal (Doanh nghiệp/HR, Quản trị nền tảng, Ứng viên).
- `apps/mobile` — Ứng dụng di động cho Ứng viên (Ví W3C VC Wallet, ứng tuyển nhanh, theo dõi trạng thái).
- `apps/api` — Backend Modular Monolith 4 tầng.
- `apps/issuer-sim` — Dịch vụ mô phỏng đơn vị phát hành chứng chỉ độc lập.
- `apps/e2e` — Bộ kiểm thử đầu-cuối (Playwright).
- `services/ai-engine` — Dịch vụ AI Matching, Ranking & phát hiện bất nhất CV (Python).
- `services/doc-sandbox` — Worker cô lập phân tích tệp tài liệu (Python).
- `packages/contracts`, `packages/config` — Schema dùng chung và cấu hình lint/tsconfig/prettier.

## Lệnh kiểm tra chuẩn

- Kiểm tra tổng hợp: `pnpm check`
- Lint & Typecheck: `pnpm lint` ; `pnpm typecheck`
- Kiểm thử: `pnpm test` ; `pnpm test:integration` ; `pnpm test:e2e`
