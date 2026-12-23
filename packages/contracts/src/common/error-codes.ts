import type { ErrorCodeDefinition } from './error-code';

export const CommonErrorCodes = {
  COMMON_VALIDATION_FAILED: {
    httpStatus: 400,
    description: 'Dữ liệu gửi lên không hợp lệ',
  },
  COMMON_UNAUTHORIZED: {
    httpStatus: 401,
    description: 'Chưa đăng nhập hoặc phiên đã hết hạn',
  },
  COMMON_FORBIDDEN: {
    httpStatus: 403,
    description: 'Không đủ quyền thực hiện thao tác này',
  },
  COMMON_NOT_FOUND: {
    httpStatus: 404,
    description: 'Không tìm thấy tài nguyên',
  },
  COMMON_CONFLICT: {
    httpStatus: 409,
    description: 'Dữ liệu xung đột hoặc đã thay đổi',
  },
  COMMON_RATE_LIMITED: {
    httpStatus: 429,
    description: 'Vượt quá giới hạn số yêu cầu',
  },
  COMMON_INTERNAL_ERROR: {
    httpStatus: 500,
    description: 'Lỗi hệ thống nội bộ',
  },
  COMMON_SERVICE_UNAVAILABLE: {
    httpStatus: 503,
    description: 'Dịch vụ tạm thời chưa sẵn sàng',
  },
} as const satisfies Record<string, ErrorCodeDefinition>;
