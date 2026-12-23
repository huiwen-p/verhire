"""Danh mục dữ liệu nền cho CV giả lập: tên người, tên công ty/trường HƯ CẤU, chức danh theo nhánh.

Tên công ty/trường được ghép từ âm tiết tự đặt để giảm khả năng trùng tổ chức có thật; bước sinh
còn kiểm tra không trùng với bất kỳ công ty nào trong kho JD (data/private/company_map.csv).
"""

from __future__ import annotations

SURNAMES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Đinh", "Trương", "Lâm", "Mai", "Tạ", "Hà", "Cao", "Lưu", "Tô", "Đoàn", "Trịnh", "Chu", "Kiều", "Quách"]
SURNAME_WEIGHTS = [38, 11, 9, 7, 5, 3, 3, 3, 3, 2, 2, 2, 2, 1.5, 1, 1, 1, 1, 1, 1, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.3, 0.3]
MIDDLE_MALE = ["Văn", "Minh", "Đức", "Quốc", "Hoàng", "Thanh", "Hữu", "Công", "Gia", "Tuấn", "Xuân", "Ngọc", "Trọng", "Duy", "Anh", "Bảo", "Đình", "Tiến", "Nhật", "Thế"]
MIDDLE_FEMALE = ["Thị", "Ngọc", "Thu", "Thanh", "Minh", "Phương", "Khánh", "Hoài", "Thùy", "Mai", "Bảo", "Kim", "Hồng", "Diệu", "Quỳnh", "Như", "Hải", "Lan", "Tường", "Bích"]
GIVEN_MALE = ["Anh", "Bình", "Cường", "Dũng", "Duy", "Đạt", "Hải", "Hiếu", "Hoàng", "Hùng", "Huy", "Khang", "Khánh", "Khoa", "Kiên", "Lâm", "Long", "Lộc", "Minh", "Nam", "Nghĩa", "Phong", "Phúc", "Quân", "Quang", "Sơn", "Tài", "Thắng", "Thành", "Thịnh", "Toàn", "Trung", "Tú", "Tuấn", "Việt", "Vinh", "Vũ", "Hưng", "Hiển", "Đăng"]
GIVEN_FEMALE = ["Anh", "Châu", "Chi", "Diệp", "Dung", "Giang", "Hà", "Hạnh", "Hằng", "Hiền", "Hoa", "Huyền", "Hương", "Lan", "Linh", "Ly", "Mai", "My", "Nga", "Ngân", "Ngọc", "Nhi", "Nhung", "Oanh", "Phương", "Quyên", "Quỳnh", "Tâm", "Thảo", "Thư", "Trang", "Trâm", "Uyên", "Vân", "Vy", "Yến", "Hân", "Tiên", "Khuê", "Loan"]
CITIES = ["Hà Nội", "Hồ Chí Minh", "Đà Nẵng", "Hải Phòng", "Cần Thơ", "Bình Dương", "Đồng Nai", "Bắc Ninh", "Huế", "Nha Trang"]
CITY_WEIGHTS = [38, 38, 7, 3, 2, 3, 2, 3, 2, 2]

# Âm tiết tự đặt để ghép tên tổ chức hư cấu
_BRAND_A = ["Vex", "Tami", "Quor", "Luma", "Zen", "Ora", "Kiva", "Nexa", "Thal", "Movi", "Sela", "Dari", "Brio", "Cava", "Elo", "Fyra", "Gona", "Hevi", "Iris", "Jola", "Kora", "Lavi", "Mira", "Nori", "Opa", "Pavi", "Rino", "Sava", "Tova", "Ulva"]
_BRAND_B = ["ra", "lo", "nix", "via", "tek", "sys", "lab", "ion", "ova", "net", "ware", "data", "core", "link", "soft", "logic", "wave", "byte", "path", "grid"]
COMPANY_TYPES_VI = ["Công ty TNHH Phần mềm {b}", "Công ty CP Công nghệ {b}", "Công ty CP Giải pháp {b}", "Công ty TNHH {b} Việt Nam", "Công ty CP Dịch vụ Số {b}", "Công ty TNHH Hệ thống {b}", "Công ty CP Viễn thông {b}", "Công ty CP Tích hợp Hệ thống {b}"]
COMPANY_TYPES_EN = ["{b} Technology JSC", "{b} Software Co., Ltd.", "{b} Solutions JSC", "{b} Digital Co., Ltd.", "{b} Systems Vietnam", "{b} Networks JSC"]
# Tổ chức "người dùng CNTT" (ngân hàng, bán lẻ, sản xuất) — phổ biến với IT support/system
COMPANY_ENTERPRISE_VI = ["Ngân hàng TMCP {b}", "Công ty CP Bán lẻ {b}", "Công ty TNHH Sản xuất {b}", "Công ty CP Bảo hiểm {b}", "Công ty CP Logistics {b}", "Tập đoàn {b}", "Bệnh viện Đa khoa {b}", "Công ty CP Chứng khoán {b}"]
SCHOOL_TYPES_EN = ["{p} University of Technology", "{p} University of Science", "{p} Institute of Technology", "{p} College of Technology", "{p} University of Economics"]
SCHOOL_TYPES = ["Trường Đại học Kỹ thuật {p}", "Trường Đại học Công nghệ {p}", "Học viện Kỹ thuật {p}", "Trường Đại học Khoa học Tự nhiên {p}", "Trường Đại học Bách khoa {p}", "Trường Cao đẳng Công nghệ {p}", "Trường Đại học Kinh tế {p}"]
_PLACE = ["Vân Sơn", "Lạc Thủy", "Hòa Khê", "Đông Phố", "Bảo Lâm", "Thiên Ân", "Nam Hòa", "Phú Khang", "Tân Lộc", "An Hạ", "Minh Lâm", "Kỳ Sơn"]
_PLACE_EN = ["Van Son", "Lac Thuy", "Hoa Khe", "Dong Pho", "Bao Lam", "Thien An", "Nam Hoa", "Phu Khang", "Tan Loc", "An Ha", "Minh Lam", "Ky Son"]

MAJORS = {
    "computer_science": ["Khoa học Máy tính", "Computer Science"],
    "information_technology": ["Công nghệ Thông tin", "Information Technology"],
    "information_systems": ["Hệ thống Thông tin", "Information Systems"],
    "software_engineering": ["Kỹ thuật Phần mềm", "Software Engineering"],
    "network_telecom": ["Mạng máy tính và Truyền thông dữ liệu", "Computer Networks and Data Communications"],
    "information_security": ["An toàn Thông tin", "Information Security"],
    "electronics": ["Kỹ thuật Điện tử - Viễn thông", "Electronics and Telecommunications"],
    "data_math": ["Toán Tin", "Mathematics and Computer Science"],
    "business_economics": ["Hệ thống Thông tin Quản lý", "Management Information Systems"],
}
DEFAULT_MAJOR_BY_ROLE = {
    "network": "network_telecom", "system_infra": "information_technology", "security": "information_security",
    "software_dev": "software_engineering", "data_ai": "data_math", "ba_pm_product": "information_systems",
    "qa_test": "information_technology", "devops_cloud": "computer_science", "it_support": "information_technology",
    "hardware_embedded": "electronics", "telecom": "electronics", "other_it": "information_technology",
}

# Chức danh theo nhánh: (tiếng Việt, tiếng Anh)
ROLE_TITLES = {
    "network": [("Kỹ sư Mạng", "Network Engineer"), ("Chuyên viên Quản trị Mạng", "Network Administrator"), ("Kỹ sư Vận hành Mạng (NOC)", "NOC Engineer")],
    "system_infra": [("Kỹ sư Hệ thống", "System Engineer"), ("Chuyên viên Quản trị Hệ thống", "System Administrator"), ("Kỹ sư Hạ tầng", "Infrastructure Engineer")],
    "security": [("Chuyên viên An toàn Thông tin", "Information Security Specialist"), ("Chuyên viên Giám sát An ninh mạng (SOC)", "SOC Analyst"), ("Kỹ sư Bảo mật", "Security Engineer"), ("Chuyên viên Kiểm thử Xâm nhập", "Penetration Tester")],
    "software_dev": [("Lập trình viên Backend", "Backend Developer"), ("Lập trình viên Fullstack", "Fullstack Developer"), ("Kỹ sư Phần mềm", "Software Engineer"), ("Lập trình viên Frontend", "Frontend Developer")],
    "data_ai": [("Chuyên viên Phân tích Dữ liệu", "Data Analyst"), ("Kỹ sư Dữ liệu", "Data Engineer"), ("Kỹ sư AI", "AI Engineer"), ("Chuyên viên Khoa học Dữ liệu", "Data Scientist")],
    "ba_pm_product": [("Chuyên viên Phân tích Nghiệp vụ", "Business Analyst"), ("Quản lý Dự án CNTT", "IT Project Manager"), ("Quản lý Sản phẩm", "Product Owner")],
    "qa_test": [("Kỹ sư Kiểm thử", "QA Engineer"), ("Chuyên viên Kiểm thử Phần mềm", "Software Tester"), ("Kỹ sư Kiểm thử Tự động", "Automation Test Engineer")],
    "devops_cloud": [("Kỹ sư DevOps", "DevOps Engineer"), ("Kỹ sư Cloud", "Cloud Engineer"), ("Kỹ sư SRE", "Site Reliability Engineer")],
    "it_support": [("Nhân viên Hỗ trợ Kỹ thuật", "IT Support Specialist"), ("Nhân viên IT Helpdesk", "IT Helpdesk"), ("Chuyên viên Hỗ trợ Ứng dụng", "Application Support Specialist")],
    "hardware_embedded": [("Kỹ sư Phần mềm Nhúng", "Embedded Software Engineer"), ("Kỹ sư Phần cứng", "Hardware Engineer")],
    "telecom": [("Kỹ sư Viễn thông", "Telecom Engineer"), ("Kỹ sư Tối ưu Vô tuyến", "RF Optimization Engineer")],
    "other_it": [("Chuyên viên CNTT", "IT Specialist"), ("Kỹ sư Giải pháp", "Solutions Engineer")],
}
LEVEL_PREFIX = {
    "intern": ("Thực tập sinh", "Intern"), "fresher": ("", "Fresher"), "junior": ("", "Junior"),
    "middle": ("", ""), "senior": ("", "Senior"), "lead": ("Trưởng nhóm", "Lead"),
    "manager": ("Trưởng phòng", "Manager"),
}

VI_LEVEL_SUFFIX = {"fresher": "(Fresher)", "junior": "(Junior)", "senior": "(Senior)"}

# Vai trò lân cận (N1) — nhiễu khó
ADJACENT_ROLES = {
    "network": ["system_infra", "security", "telecom", "it_support"],
    "system_infra": ["network", "devops_cloud", "it_support", "security"],
    "security": ["network", "system_infra", "devops_cloud"],
    "software_dev": ["devops_cloud", "qa_test", "data_ai"],
    "data_ai": ["software_dev", "ba_pm_product"],
    "ba_pm_product": ["qa_test", "data_ai"],
    "qa_test": ["software_dev", "ba_pm_product"],
    "devops_cloud": ["system_infra", "software_dev"],
    "it_support": ["system_infra", "network"],
    "hardware_embedded": ["software_dev", "telecom"],
    "telecom": ["network", "hardware_embedded"],
    "other_it": ["it_support", "ba_pm_product"],
}

# N2 — trùng từ khóa, khác bản chất (vai trò kinh doanh/hành chính quanh sản phẩm CNTT)
KEYWORD_TRAP_ROLES = [
    ("Nhân viên Kinh doanh Thiết bị Mạng", "Network Equipment Sales Executive"),
    ("Chuyên viên Kinh doanh Giải pháp Phần mềm", "Software Solutions Sales Executive"),
    ("Nhân viên Kinh doanh Dịch vụ Cloud", "Cloud Services Account Executive"),
    ("Chuyên viên Marketing Sản phẩm Bảo mật", "Security Product Marketing Executive"),
    ("Nhân viên Mua hàng Thiết bị CNTT", "IT Procurement Officer"),
    ("Chuyên viên Tuyển dụng IT", "IT Recruiter"),
]
# N3 — ngoài ngành hẳn
NON_IT_ROLES = [
    ("Kế toán Tổng hợp", "General Accountant", ["Lập báo cáo tài chính", "Quyết toán thuế", "Đối chiếu công nợ"], ["Prepared financial statements", "Tax finalization", "Reconciled receivables and payables"]),
    ("Chuyên viên Marketing", "Marketing Executive", ["Lập kế hoạch truyền thông", "Quản lý fanpage", "Tổ chức sự kiện"], ["Planned communication campaigns", "Managed social media pages", "Organized events"]),
    ("Kỹ sư Cơ khí", "Mechanical Engineer", ["Thiết kế khuôn", "Bảo trì máy CNC", "Giám sát dây chuyền"], ["Designed molds", "Maintained CNC machines", "Supervised production lines"]),
    ("Chuyên viên Nhân sự", "HR Executive", ["Tuyển dụng", "Tính lương", "Đào tạo hội nhập"], ["Recruitment", "Payroll", "Onboarding training"]),
    ("Nhân viên Chăm sóc Khách hàng", "Customer Service Officer", ["Tiếp nhận khiếu nại", "Tư vấn sản phẩm", "Theo dõi đơn hàng"], ["Handled complaints", "Advised customers on products", "Tracked orders"]),
    ("Kỹ sư Xây dựng", "Civil Engineer", ["Giám sát thi công", "Lập dự toán", "Nghiệm thu công trình"], ["Supervised construction", "Prepared cost estimates", "Handled project acceptance"]),
]
TEMPLATES = ["t01_classic_one_column", "t02_modern_two_column", "t03_timeline", "t04_compact_table", "t05_skills_first", "t06_project_heavy"]


def brand(rng) -> str:  # noqa: ANN001
    return rng.choice(_BRAND_A) + rng.choice(_BRAND_B)


def place(rng, lang: str = "vi") -> str:  # noqa: ANN001
    return rng.choice(_PLACE_EN if lang == "en" else _PLACE)
