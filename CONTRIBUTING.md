# Quy trình phát triển VeriHire

## Yêu cầu môi trường

- Node.js `>= 22` (xem `.nvmrc`) và `pnpm` theo `packageManager` trong `package.json`.
- Docker Desktop / Docker Engine cho PostgreSQL, MinIO và `doc-sandbox`.
- Python `>= 3.12` + `uv` (khuyến nghị) cho `services/ai-engine` và `services/doc-sandbox`.

## Quy tắc chất lượng mã nguồn

- TypeScript bật `strict`, `noUncheckedIndexedAccess` và `exactOptionalPropertyTypes` toàn workspace.
- Cấm `any`, `as unknown as`, đọc `process.env` ngoài `platform/config`, và bỏ qua rule kiến trúc bằng `eslint-disable` trong `apps/api`.
- Giao tiếp chéo module ở `apps/api` phải khai báo trong `apps/api/eslint/context-map.js` (không chu trình) và chỉ import qua `index.ts`.
- Giao tiếp chéo feature ở `apps/web` chỉ qua `index.ts`.
- Mọi mã lỗi `DomainError` trong Backend phải tồn tại trong `@verihire/contracts`.
- Commit dùng Conventional Commits (`<type>(<scope>): <mô tả>`); các scope hợp lệ khai báo tại `commitlint.config.js`.

## Lệnh thường dùng

| Lệnh                 | Tác dụng                                                                        |
| -------------------- | ------------------------------------------------------------------------------- |
| `pnpm check`         | Chạy toàn bộ cổng kiểm tra (`commitlint`, `lint`, `typecheck`, `test`, `build`) |
| `pnpm manage up`     | Khởi động hạ tầng Docker dev                                                    |
| `pnpm manage down`   | Dừng hạ tầng Docker dev                                                         |
| `pnpm manage status` | Kiểm tra container và ping `/health` các dịch vụ                                |
| `pnpm dev`           | Chạy chế độ phát triển các workspace                                            |
