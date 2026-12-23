<div align="center">

# VeriHire

**Hệ thống Tuyển dụng Thông minh & Xác thực Hồ sơ Năng lực bằng AI + W3C Verifiable Credentials**

[![VeriHire CI](https://github.com/huiwen-p/verhire/actions/workflows/ci.yml/badge.svg)](https://github.com/huiwen-p/verhire/actions/workflows/ci.yml)
![TypeScript](https://img.shields.io/badge/TypeScript-Strict-3178C6?logo=typescript&logoColor=white)
![NestJS](https://img.shields.io/badge/Backend-NestJS%2011-E0234E?logo=nestjs&logoColor=white)
![Python](https://img.shields.io/badge/Services-FastAPI%20%7C%20uv-3776AB?logo=python&logoColor=white)
![W3C VC](https://img.shields.io/badge/Standard-W3C%20VC%20v2.0%20%7C%20Ed25519-42B9E9)
![Docker](https://img.shields.io/badge/Infra-Docker%20Compose-2496ED?logo=docker&logoColor=white)

</div>

---

## Tổng quan

**VeriHire** là monorepo cho Đồ án Tốt nghiệp _“Nghiên cứu xây dựng hệ thống tuyển dụng thông minh kèm xác thực hồ sơ năng lực bằng AI”_. Hệ thống tách bạch rõ trách nhiệm giữa **AI** (xếp hạng ngữ nghĩa có dẫn chứng và cảnh báo bất nhất nội dung CV) và **Mật mã học** (xác thực toàn vẹn, nguồn phát hành và trạng thái thu hồi chứng chỉ theo chuẩn mở **W3C Verifiable Credentials v2.0**), kết hợp phòng thủ theo chiều sâu cho luồng tiếp nhận tệp và liên kết ngoài.

### 3 Trụ cột Kỹ thuật

1. **AI Matching, Ranking & Phát hiện bất nhất CV (`services/ai-engine`)**
   - Kiến trúc xếp hạng hai tầng (_Retrieval + Reranking_) kèm dẫn chứng đáp ứng / thiếu hụt / chưa đủ thông tin.
   - Cảnh báo bất nhất logic trong nội dung tự khai của CV (chỉ mang tính tham khảo cho nhân sự tuyển dụng).
2. **Xác thực Chứng chỉ Số theo chuẩn mở (`apps/api`, `apps/issuer-sim`, `apps/mobile`)**
   - Chuẩn **W3C VC v2.0**, chữ ký số **Ed25519**, định danh **DID**, danh sách thu hồi **Bitstring Status List** và **Trust Registry**.
   - Dịch vụ mô phỏng đơn vị phát hành độc lập tiến trình/CSDL (`apps/issuer-sim`) + Ví di động ứng viên (`apps/mobile`).
3. **An toàn Thông tin theo Chiều sâu (`apps/api`, `services/doc-sandbox`)**
   - **SSRF Guard** kiểm soát truy cập mạng đầu ra (chống TOCTOU, DNS Rebinding, IP obfuscation, redirect).
   - **Document Sandbox Worker** cô lập phân tích tệp CV không tin cậy, giới hạn tài nguyên và chặn outbound không cần thiết.

---

## Kiến trúc Hệ thống

```mermaid
flowchart LR
  Web["apps/web\nWeb Portal (HR · Admin · Candidate)"] --> API
  Mobile["apps/mobile\nCandidate App & VC Wallet"] --> API

  subgraph Core["apps/api — Modular Monolith 4 tầng"]
    API["Presentation → Application → Domain → Infrastructure"]
  end

  Contracts["@verihire/contracts\nZod Schemas & ErrorCodes"] -.-> Web
  Contracts -.-> Mobile
  Contracts -.-> API
  Contracts -.-> Issuer

  API --> DB[("PostgreSQL\nMulti-tenant Isolation")]
  API --> AI["services/ai-engine\nFastAPI · Matching & Inconsistency"]
  API --> Sandbox["services/doc-sandbox\nIsolated File Worker"]
  API --> Issuer["apps/issuer-sim\nExternal Issuer Simulator"]
```

- Chi tiết quyết định kiến trúc: [docs/adr/README.md](./docs/adr/README.md)
- Quy chuẩn làm việc cho AI Agent & Contributor: [AGENTS.md](./AGENTS.md) · [CONTRIBUTING.md](./CONTRIBUTING.md)

---

## Cấu trúc Workspace

```text
apps/
  api/          Backend Modular Monolith 4 tầng (NestJS 11 + TypeORM + PostgreSQL)
  web/          Web Portal (React + Vite + Tailwind CSS / shadcn-ui + TanStack)
  mobile/       Candidate Mobile App (React Native / Expo + Ví W3C VC)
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

---

## Bắt đầu nhanh (Getting Started)

### Yêu cầu môi trường

- **Node.js** `>= 22` & **pnpm** `12.x`
- **Python** `>= 3.12` & **uv** (cho `services/ai-engine` và `services/doc-sandbox`)
- **Docker & Docker Compose**

### Cài đặt & Chạy kiểm tra

```bash
pnpm install
cp .env.example .env

# Cài đặt môi trường Python (nếu chạy đầy đủ services/*)
cd services/ai-engine && uv sync --all-extras && cd ../..
cd services/doc-sandbox && uv sync --all-extras && cd ../..

pnpm manage up        # Khởi động hạ tầng Docker (PostgreSQL, MinIO, doc-sandbox)
pnpm manage status    # Kiểm tra trạng thái container và endpoint
pnpm check            # Chạy commitlint, lint, typecheck, test, build toàn repo
```

Nếu máy chưa cài môi trường Python cho `services/*`, có thể chạy phần TypeScript trước bằng:

```bash
VERIHIRE_SKIP_PY=1 pnpm check
```

---

## Quality Gates & Bảo mật

| Kiểm tra               | Cơ chế thực thi                                                                                    | Lệnh                           |
| ---------------------- | -------------------------------------------------------------------------------------------------- | ------------------------------ |
| **Type Safety & Lint** | TypeScript `strict`, cấm `any`, ESLint 4-layer boundaries (`apps/api`)                             | `pnpm lint` · `pnpm typecheck` |
| **Automated Tests**    | Vitest (unit/architecture/HTTP), Pytest (`services/*`), Playwright (`apps/e2e`)                    | `pnpm test` · `pnpm test:e2e`  |
| **Commit Convention**  | Husky (`pre-commit` + `commit-msg`) & `@commitlint`                                                | `pnpm test:commitlint`         |
| **Unified Gate & CI**  | Chạy toàn bộ pipeline local & GitHub Actions (`verify-ts`, `verify-python`, `docker-config-check`) | `pnpm check`                   |
