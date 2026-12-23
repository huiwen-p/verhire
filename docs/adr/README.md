# Architecture Decision Records (ADR)

| ADR      | Quyết định nền tảng                                                                                                    |
| -------- | ---------------------------------------------------------------------------------------------------------------------- |
| ADR-0001 | Monorepo polyglot `pnpm + Turborepo` kết hợp wrapper mỏng cho `services/*` Python                                      |
| ADR-0002 | Modular Monolith (`apps/api`) 4 tầng cưỡng chế bằng `eslint-plugin-boundaries` + `context-map.js`                      |
| ADR-0003 | Contract-first toàn tuyến (`@verihire/contracts`) kiểm định cả request/response và mã lỗi                              |
| ADR-0004 | Cô lập `services/doc-sandbox` (network `internal: true`, `read_only`, `cap_drop: ALL`) và tách riêng `apps/issuer-sim` |
