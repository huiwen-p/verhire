## Mục tiêu

<!-- Tóm tắt ngắn gọn thay đổi này giải quyết vấn đề gì / thuộc Vertical Slice nào -->

## Thay đổi chính

- [ ] `@verihire/contracts` (schemas / error codes)
- [ ] `apps/api` (tuân thủ 4 tầng & `tenant_id`)
- [ ] `services/ai-engine` / `services/doc-sandbox`
- [ ] `apps/web` / `apps/mobile` / `apps/issuer-sim`
- [ ] `docs/` / `infra/`

## Kiểm chứng (Verification)

- [ ] `pnpm check` pass
- [ ] Python checks (`ruff`, `mypy`, `pytest`) pass (nếu chạm `services/*`)
- [ ] Đã kiểm tra ảnh hưởng kiến trúc, bảo mật và migration (nếu có)

## Rủi ro / Lưu ý triển khai

- <!-- Ghi rõ migration, biến môi trường mới hoặc giới hạn đã biết (nếu không có ghi "Không") -->
