#!/usr/bin/env python3
"""
generate_bdd.py
Tạo bộ tài liệu thiết kế ngoại bộ (BD/DD) cho dự án AI Speaking Analytics.
Output: 3 file Excel tại thư mục gốc dự án.
"""
from __future__ import annotations

import os
from datetime import date
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

# ─── Hằng số ─────────────────────────────────────────────────────────────────

TODAY = date.today().strftime("%d/%m/%Y")
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Màu (RRGGBB — openpyxl PatternFill)
C_HDR_BG   = "1F3864"   # Xanh đậm — tiêu đề chính
C_HDR_FG   = "FFFFFF"   # Trắng
C_SUB_BG   = "2E75B6"   # Xanh vừa — tiêu đề phụ
C_YEL_BG   = "FFE699"   # Vàng — nhóm chức năng
C_CYN_BG   = "D9E1F2"   # Xanh nhạt — xen kẽ
C_GRN_BG   = "E2EFDA"   # Xanh lá nhạt
C_GRY_BG   = "F2F2F2"   # Xám nhạt
C_RED_FG   = "FF0000"   # Đỏ (bắt buộc)
C_BLK      = "000000"

SYSTEM_NAME = "AI Speaking Analytics"


# ─── Tiện ích style ───────────────────────────────────────────────────────────

def _fill(color: str) -> PatternFill:
    return PatternFill(patternType="solid", fgColor=color)


def _font(color: str = C_BLK, bold: bool = False, size: int = 10) -> Font:
    return Font(color=color, bold=bold, name="Arial", size=size)


def _border() -> Border:
    s = Side(style="thin")
    return Border(left=s, right=s, top=s, bottom=s)


def _align(h: str = "left", wrap: bool = True) -> Alignment:
    return Alignment(horizontal=h, vertical="center", wrap_text=wrap)


def _s(cell, value: Any = None, bg: str | None = None, bold: bool = False,
       fg: str = C_BLK, ha: str = "left", brd: bool = True, size: int = 10):
    if value is not None:
        cell.value = value
    if bg:
        cell.fill = _fill(bg)
    cell.font = _font(fg, bold, size)
    cell.alignment = _align(ha)
    if brd:
        cell.border = _border()


def hdr(ws, row: int, cols: list[str], widths: list[int] | None = None):
    """Hàng tiêu đề màu xanh đậm."""
    for ci, text in enumerate(cols, 1):
        c = ws.cell(row=row, column=ci)
        _s(c, text, bg=C_HDR_BG, bold=True, fg=C_HDR_FG, ha="center")
    if widths:
        for ci, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(ci)].width = w
    ws.row_dimensions[row].height = 22


def sec(ws, row: int, col: int, text: str, ncols: int, bg: str = C_YEL_BG):
    """Section header — merge nhiều cột."""
    c = ws.cell(row=row, column=col, value=text)
    _s(c, bg=bg, bold=True, ha="left")
    if ncols > 1:
        ws.merge_cells(start_row=row, start_column=col,
                       end_row=row, end_column=col + ncols - 1)
    ws.row_dimensions[row].height = 22


def row(ws, r: int, vals: list[Any], bg: str | None = None):
    """Hàng dữ liệu thông thường."""
    for ci, v in enumerate(vals, 1):
        c = ws.cell(row=r, column=ci)
        _s(c, v, bg=bg)
    ws.row_dimensions[r].height = 20


def blank(ws, r: int):
    ws.row_dimensions[r].height = 8


# ─── Sheet TABLE ──────────────────────────────────────────────────────────────

def make_table_sheet(ws, func_id: str, func_name: str):
    ws.title = "TABLE"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 40
    ws.column_dimensions["C"].width = 20
    ws.column_dimensions["D"].width = 20

    # Tiêu đề tài liệu
    c = ws.cell(row=1, column=1, value="TÀI LIỆU THIẾT KẾ NGOẠI BỘ")
    ws.merge_cells("A1:D1")
    _s(c, bg=C_HDR_BG, bold=True, fg=C_HDR_FG, ha="center", size=14)
    ws.row_dimensions[1].height = 30

    meta = [
        ("Tên hệ thống",   SYSTEM_NAME),
        ("Function ID",    func_id),
        ("Tên chức năng",  func_name),
        ("Ngày tạo",       TODAY),
        ("Người tạo",      "AI Speaking Analytics Team"),
        ("Phiên bản",      "1.0"),
        ("Trạng thái",     "Draft"),
    ]
    for i, (label, val) in enumerate(meta, 2):
        _s(ws.cell(row=i, column=1), label, bg=C_CYN_BG, bold=True)
        c2 = ws.cell(row=i, column=2, value=val)
        _s(c2, bg=None)
        ws.merge_cells(start_row=i, start_column=2, end_row=i, end_column=4)
        ws.row_dimensions[i].height = 20

    blank(ws, len(meta) + 2)

    # Danh sách sheet
    r_start = len(meta) + 3
    hdr(ws, r_start, ["STT", "Tên Sheet", "Mô tả", "Trạng thái"])
    sheets = [
        ("1",  "TABLE",                  "Thông tin tài liệu",             "●"),
        ("2",  "Lịch sử chỉnh sửa",      "Lịch sử thay đổi phiên bản",    "●"),
        ("3",  "Khái quát chức năng",     "Tổng quan, CRUD, luồng xử lý",  "●"),
        ("4",  "Giao diện màn hình",      "Mockup và mô tả UI",             "●"),
        ("5",  "IPO",                     "Input / Process / Output",       "●"),
        ("6",  "Chi tiết điều khiển",     "Đặc tả từng control trên UI",   "●"),
        ("7",  "Thông báo",               "Danh sách message hệ thống",    "●"),
        ("8",  "API",                     "Danh sách endpoint",             "●"),
        ("9",  "Request",                 "Tham số đầu vào từng API",       "●"),
        ("10", "Response",                "Cấu trúc đầu ra từng API",      "●"),
        ("11", "SQL",                     "Câu truy vấn SQL",               "●"),
        ("12", "Yêu cầu thêm thông tin",  "Câu hỏi cần xác nhận",          "●"),
    ]
    for i, s in enumerate(sheets):
        bg = C_GRY_BG if i % 2 == 0 else None
        row(ws, r_start + 1 + i, list(s), bg=bg)


# ─── Sheet Lịch sử chỉnh sửa ─────────────────────────────────────────────────

def make_history_sheet(ws):
    ws.title = "Lịch sử chỉnh sửa"
    ws.sheet_view.showGridLines = False
    widths = [8, 15, 30, 40, 20]
    hdr(ws, 1, ["Phiên bản", "Ngày thay đổi", "Người thực hiện",
                "Nội dung thay đổi", "Ghi chú"], widths)
    row(ws, 2, ["1.0", TODAY, "AI Speaking Analytics Team",
                "Tạo mới tài liệu", ""])


# ─── Sheet Khái quát chức năng ────────────────────────────────────────────────

def make_overview_sheet(ws, func_id: str, func_name: str,
                        functions: list[str], db_tables: list[tuple],
                        task_flow: str, performance: str):
    ws.title = "Khái quát chức năng"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["C"].width = 6
    ws.column_dimensions["D"].width = 6
    ws.column_dimensions["E"].width = 6
    ws.column_dimensions["F"].width = 6
    ws.column_dimensions["G"].width = 40

    r = 1
    # Tiêu đề
    c = ws.cell(row=r, column=1, value=f"KHÁI QUÁT CHỨC NĂNG — {func_id}: {func_name}")
    ws.merge_cells(f"A{r}:G{r}")
    _s(c, bg=C_HDR_BG, bold=True, fg=C_HDR_FG, ha="center", size=11)
    ws.row_dimensions[r].height = 26

    r += 1
    blank(ws, r)
    r += 1

    # Chức năng chủ yếu
    sec(ws, r, 1, "1. CHỨC NĂNG CHỦ YẾU", 7)
    r += 1
    for fi, fn in enumerate(functions, 1):
        c = ws.cell(row=r, column=1, value=fi)
        _s(c, ha="center")
        c2 = ws.cell(row=r, column=2, value=fn)
        _s(c2)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=7)
        ws.row_dimensions[r].height = 20
        r += 1

    r += 1
    # CRUD matrix
    sec(ws, r, 1, "2. BẢNG DỮ LIỆU SỬ DỤNG", 7)
    r += 1
    hdr(ws, r, ["STT", "Tên bảng", "C", "R", "U", "D", "Ghi chú"])
    r += 1
    for i, (tname, c_op, r_op, u_op, d_op, note) in enumerate(db_tables):
        bg = C_GRY_BG if i % 2 == 0 else None
        row(ws, r, [i + 1, tname, c_op, r_op, u_op, d_op, note], bg=bg)
        r += 1

    r += 1
    # Luồng task
    sec(ws, r, 1, "3. LUỒNG XỬ LÝ (TASK FLOW)", 7)
    r += 1
    c = ws.cell(row=r, column=1, value=task_flow)
    ws.merge_cells(start_row=r, start_column=1, end_row=r + 6, end_column=7)
    _s(c, bg=C_GRY_BG, ha="left")
    ws.row_dimensions[r].height = 15
    for rr in range(r, r + 7):
        ws.row_dimensions[rr].height = 15
    r += 7

    r += 1
    # Performance
    sec(ws, r, 1, "4. YÊU CẦU HIỆU NĂNG", 7)
    r += 1
    c = ws.cell(row=r, column=1, value=performance)
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
    _s(c)
    ws.row_dimensions[r].height = 20


# ─── Sheet Giao diện màn hình ─────────────────────────────────────────────────

def make_screen_sheet(ws, screens: list[dict]):
    """
    screens: list of {name, type, mockup, items: [(no, name, format, req, note)], buttons}
    """
    ws.title = "Giao diện màn hình"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 10
    ws.column_dimensions["E"].width = 18
    ws.column_dimensions["F"].width = 22
    ws.column_dimensions["G"].width = 38

    r = 1
    c = ws.cell(row=r, column=1, value="GIAO DIỆN MÀN HÌNH")
    ws.merge_cells(f"A{r}:G{r}")
    _s(c, bg=C_HDR_BG, bold=True, fg=C_HDR_FG, ha="center", size=11)
    ws.row_dimensions[r].height = 26

    for idx, scr in enumerate(screens, 1):
        r += 2
        sec(ws, r, 1, f"({idx}) {scr['name']}  |  Loại: {scr['type']}", 7, bg=C_YEL_BG)
        r += 1

        # Mockup
        c = ws.cell(row=r, column=1, value=scr["mockup"])
        ws.merge_cells(start_row=r, start_column=1, end_row=r + 7, end_column=4)
        _s(c, bg=C_GRY_BG)
        ws.row_dimensions[r].height = 12
        for rr in range(r, r + 8):
            ws.row_dimensions[rr].height = 13

        # Mô tả bên phải
        desc_r = r
        if "desc" in scr:
            c2 = ws.cell(row=desc_r, column=5, value="Mô tả chức năng")
            _s(c2, bg=C_SUB_BG, bold=True, fg=C_HDR_FG, ha="center")
            ws.merge_cells(start_row=desc_r, start_column=5,
                           end_row=desc_r, end_column=7)
            ws.row_dimensions[desc_r].height = 20
            desc_r += 1
            c3 = ws.cell(row=desc_r, column=5, value=scr["desc"])
            ws.merge_cells(start_row=desc_r, start_column=5,
                           end_row=r + 6, end_column=7)
            _s(c3)
            ws.row_dimensions[desc_r].height = 13

        r += 8

        # Bảng items
        if scr.get("items"):
            hdr(ws, r, ["STT", "Tên mục", "Kiểu định dạng", "Bắt buộc",
                        "Validation", "Mô tả"], [5, 28, 14, 10, 18, 38])
            ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=7)
            r += 1
            for item in scr["items"]:
                row(ws, r, list(item))
                r += 1

        if scr.get("buttons"):
            sec(ws, r, 1, f"Nút bấm: {scr['buttons']}", 7, bg=C_CYN_BG)
            r += 1


# ─── Sheet IPO ────────────────────────────────────────────────────────────────

def make_ipo_sheet(ws, ipos: list[dict]):
    """ipos: [{name, input, process, output}]"""
    ws.title = "IPO"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 20
    ws.column_dimensions["B"].width = 35
    ws.column_dimensions["C"].width = 42
    ws.column_dimensions["D"].width = 35

    r = 1
    c = ws.cell(row=r, column=1, value="INPUT / PROCESS / OUTPUT")
    ws.merge_cells(f"A{r}:D{r}")
    _s(c, bg=C_HDR_BG, bold=True, fg=C_HDR_FG, ha="center", size=11)
    ws.row_dimensions[r].height = 26

    r += 1
    hdr(ws, r, ["Chức năng", "INPUT", "XỬ LÝ (PROCESS)", "OUTPUT"])
    r += 1

    for i, ipo in enumerate(ipos):
        bg = C_GRY_BG if i % 2 == 0 else None
        row(ws, r, [ipo["name"], ipo["input"], ipo["process"], ipo["output"]], bg=bg)
        ws.row_dimensions[r].height = 45
        r += 1


# ─── Sheet Chi tiết điều khiển ───────────────────────────────────────────────

def make_control_sheet(ws, controls: list[dict]):
    """controls: [{screen, no, item, item_id, type, max_len, mandatory, validation}]"""
    ws.title = "Chi tiết điều khiển"
    ws.sheet_view.showGridLines = False

    hdr(ws, 1, ["Màn hình", "STT", "Tên mục", "Item ID", "Kiểu",
                "Độ dài tối đa", "Bắt buộc", "Quy tắc kiểm tra"],
        [24, 5, 28, 18, 14, 14, 10, 45])

    for i, ctrl in enumerate(controls, 1):
        bg = C_GRY_BG if i % 2 == 0 else None
        row(ws, i + 1, [
            ctrl.get("screen", ""),
            i,
            ctrl.get("item", ""),
            ctrl.get("item_id", ""),
            ctrl.get("type", ""),
            ctrl.get("max_len", ""),
            ctrl.get("mandatory", ""),
            ctrl.get("validation", ""),
        ], bg=bg)


# ─── Sheet Thông báo ─────────────────────────────────────────────────────────

def make_notification_sheet(ws, notifications: list[tuple]):
    """notifications: [(id, type, content, variable)]"""
    ws.title = "Thông báo"
    ws.sheet_view.showGridLines = False

    hdr(ws, 1, ["Mã thông báo", "Loại", "Nội dung", "Biến động", "HTTP Status"],
        [18, 12, 55, 20, 12])

    for i, n in enumerate(notifications, 1):
        bg = C_GRY_BG if i % 2 == 0 else None
        row(ws, i + 1, list(n), bg=bg)


# ─── Sheet API ────────────────────────────────────────────────────────────────

def make_api_sheet(ws, apis: list[tuple]):
    """apis: [(stt, name, method, url, desc, auth)]"""
    ws.title = "API"
    ws.sheet_view.showGridLines = False

    hdr(ws, 1, ["STT", "Tên API", "Method", "URL", "Mô tả", "Cần xác thực"],
        [5, 35, 8, 45, 45, 14])

    for i, api in enumerate(apis, 1):
        bg = C_GRY_BG if i % 2 == 0 else None
        row(ws, i + 1, list(api), bg=bg)


# ─── Sheet Request ────────────────────────────────────────────────────────────

def make_request_sheet(ws, api_requests: list[dict]):
    """api_requests: [{api_name, method, url, params: [(stt,name,type,req,desc,example)]}]"""
    ws.title = "Request"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 25
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 10
    ws.column_dimensions["E"].width = 38
    ws.column_dimensions["F"].width = 28

    r = 1
    c = ws.cell(row=r, column=1, value="THAM SỐ ĐẦU VÀO (REQUEST)")
    ws.merge_cells(f"A{r}:F{r}")
    _s(c, bg=C_HDR_BG, bold=True, fg=C_HDR_FG, ha="center", size=11)
    ws.row_dimensions[r].height = 26

    for api_def in api_requests:
        r += 1
        sec(ws, r, 1,
            f"{api_def['method']}  {api_def['url']}  —  {api_def['api_name']}", 6, bg=C_YEL_BG)
        r += 1
        hdr(ws, r, ["STT", "Tên tham số", "Kiểu dữ liệu", "Bắt buộc", "Mô tả", "Ví dụ"])
        r += 1
        if not api_def.get("params"):
            c = ws.cell(row=r, column=1, value="(Không có tham số)")
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
            _s(c, bg=C_GRY_BG, ha="center")
            r += 1
        else:
            for pi, p in enumerate(api_def["params"]):
                bg = C_GRY_BG if pi % 2 == 0 else None
                row(ws, r, list(p), bg=bg)
                ws.row_dimensions[r].height = 20
                r += 1


# ─── Sheet Response ───────────────────────────────────────────────────────────

def make_response_sheet(ws, api_responses: list[dict]):
    """api_responses: [{api_name, method, url, fields: [(stt,name,type,desc,example)]}]"""
    ws.title = "Response"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 40
    ws.column_dimensions["E"].width = 28

    r = 1
    c = ws.cell(row=r, column=1, value="CẤU TRÚC ĐẦU RA (RESPONSE)")
    ws.merge_cells(f"A{r}:E{r}")
    _s(c, bg=C_HDR_BG, bold=True, fg=C_HDR_FG, ha="center", size=11)
    ws.row_dimensions[r].height = 26

    for api_def in api_responses:
        r += 1
        sec(ws, r, 1,
            f"{api_def['method']}  {api_def['url']}  —  {api_def['api_name']}", 5, bg=C_CYN_BG)
        r += 1
        hdr(ws, r, ["STT", "Tên tham số", "Kiểu dữ liệu", "Mô tả", "Ví dụ"])
        r += 1
        for pi, p in enumerate(api_def["fields"]):
            bg = C_GRY_BG if pi % 2 == 0 else None
            row(ws, r, list(p), bg=bg)
            ws.row_dimensions[r].height = 20
            r += 1


# ─── Sheet SQL ────────────────────────────────────────────────────────────────

def make_sql_sheet(ws, sql_blocks: list[dict]):
    """sql_blocks: [{function, sql}]"""
    ws.title = "SQL"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 26
    ws.column_dimensions["B"].width = 85

    r = 1
    c = ws.cell(row=r, column=1, value="CÂU TRUY VẤN SQL")
    ws.merge_cells(f"A{r}:B{r}")
    _s(c, bg=C_HDR_BG, bold=True, fg=C_HDR_FG, ha="center", size=11)
    ws.row_dimensions[r].height = 26

    for blk in sql_blocks:
        r += 1
        c1 = ws.cell(row=r, column=1, value=blk["function"])
        _s(c1, bg=C_YEL_BG, bold=True)
        c2 = ws.cell(row=r, column=2, value=blk["sql"])
        _s(c2, bg=C_GRY_BG)
        ws.row_dimensions[r].height = max(20, blk["sql"].count("\n") * 15 + 15)
        r += 1


# ─── Sheet Yêu cầu thêm thông tin ────────────────────────────────────────────

def make_question_sheet(ws, questions: list[tuple]):
    ws.title = "Yêu cầu thêm thông tin"
    ws.sheet_view.showGridLines = False
    hdr(ws, 1,
        ["STT", "Vấn đề cần xác nhận", "Người xử lý", "Deadline", "Trạng thái", "Ghi chú"],
        [5, 55, 22, 14, 14, 28])
    for i, q in enumerate(questions, 1):
        bg = C_GRY_BG if i % 2 == 0 else None
        row(ws, i + 1, list(q), bg=bg)


# ═══════════════════════════════════════════════════════════════════════════════
# FILE ID01 — Xác thực & Tài khoản
# ═══════════════════════════════════════════════════════════════════════════════

def build_id01() -> str:
    wb = Workbook()
    ws_table = wb.active

    FUNC_ID   = "ID01"
    FUNC_NAME = "Xác thực và Quản lý Tài khoản Người học"

    make_table_sheet(ws_table, FUNC_ID, FUNC_NAME)

    # Lịch sử
    make_history_sheet(wb.create_sheet())

    # Khái quát
    make_overview_sheet(
        wb.create_sheet(),
        FUNC_ID, FUNC_NAME,
        functions=[
            "Đăng ký tài khoản người học mới",
            "Đăng nhập bằng email và mật khẩu, nhận JWT token",
            "Xem thông tin hồ sơ cá nhân (email, tên, cấp JLPT)",
            "Đăng xuất (hủy phiên đăng nhập phía client)",
        ],
        db_tables=[
            ("users", "●", "●", "○", "○", "Bảng người dùng chính"),
        ],
        task_flow=(
            "Người học\n"
            "  │\n"
            "  ├─[Chưa có tài khoản]──► POST /auth/register ──► Tạo user trong DB ──► 201 Created\n"
            "  │\n"
            "  ├─[Đã có tài khoản]────► POST /auth/login ────► Kiểm tra hash password\n"
            "  │                                                       │\n"
            "  │                                                       ▼\n"
            "  │                                             Tạo JWT (HS256, 7 ngày)\n"
            "  │                                                       │\n"
            "  │                                                       ▼ 200 OK + accessToken\n"
            "  │\n"
            "  ├─[Đang đăng nhập]─────► GET /auth/me ────────► Giải mã JWT ──► Trả user object\n"
            "  │\n"
            "  └─[Muốn thoát]─────────► POST /auth/logout ────► 204 No Content"
        ),
        performance="Thời gian phản hồi < 500 ms cho tất cả endpoint. Hỗ trợ ≥ 100 request/giây.",
    )

    # Giao diện màn hình
    make_screen_sheet(wb.create_sheet(), screens=[
        {
            "name": "Màn hình Đăng ký",
            "type": "Cập nhật",
            "mockup": (
                "┌─────────────────────────────┐\n"
                "│  AI Speaking Analytics      │\n"
                "│  ─────────────────────────  │\n"
                "│  * Email                    │\n"
                "│  [__________________________]│\n"
                "│                             │\n"
                "│  * Mật khẩu                 │\n"
                "│  [__________________________]│\n"
                "│                             │\n"
                "│  * Tên hiển thị             │\n"
                "│  [__________________________]│\n"
                "│                             │\n"
                "│  * Cấp JLPT  [N5 ▼]        │\n"
                "│                             │\n"
                "│  [      Đăng ký      ]      │\n"
                "│  Đã có tài khoản? Đăng nhập │\n"
                "└─────────────────────────────┘"
            ),
            "desc": "Màn hình tạo tài khoản mới.\nNgười học nhập thông tin cơ bản.\nSau khi đăng ký thành công, redirect sang màn hình Đăng nhập.",
            "items": [
                ("1", "* Email", "X(255)", "Có", "Format email hợp lệ, không trùng", ""),
                ("2", "* Mật khẩu", "X(255)", "Có", "Tối thiểu 8 ký tự", ""),
                ("3", "* Tên hiển thị", "X(100)", "Có", "1–100 ký tự", ""),
                ("4", "* Cấp JLPT", "Dropdown", "Có", "N5, N4, N3, N2, N1", "N5"),
            ],
            "buttons": "Đăng ký (gọi POST /auth/register) | Đăng nhập (chuyển trang)",
        },
        {
            "name": "Màn hình Đăng nhập",
            "type": "Cập nhật",
            "mockup": (
                "┌─────────────────────────────┐\n"
                "│  Đăng nhập                  │\n"
                "│  ─────────────────────────  │\n"
                "│  * Email                    │\n"
                "│  [__________________________]│\n"
                "│                             │\n"
                "│  * Mật khẩu                 │\n"
                "│  [__________________________]│\n"
                "│                             │\n"
                "│  [      Đăng nhập     ]     │\n"
                "│  Chưa có tài khoản? Đăng ký │\n"
                "└─────────────────────────────┘"
            ),
            "desc": "Xác thực người học.\nSau khi thành công, token JWT được lưu vào localStorage.\nRedirect sang trang chủ.",
            "items": [
                ("1", "* Email", "X(255)", "Có", "Format email hợp lệ", "user@example.com"),
                ("2", "* Mật khẩu", "X(255)", "Có", "Không để trống", ""),
            ],
            "buttons": "Đăng nhập (gọi POST /auth/login) | Đăng ký (chuyển trang)",
        },
        {
            "name": "Màn hình Hồ sơ cá nhân",
            "type": "Danh sách / Xem",
            "mockup": (
                "┌─────────────────────────────┐\n"
                "│  Hồ sơ cá nhân              │\n"
                "│  ─────────────────────────  │\n"
                "│  [Avatar]                   │\n"
                "│  Tên: Nguyễn Văn A          │\n"
                "│  Email: user@example.com    │\n"
                "│  Cấp JLPT: N5              │\n"
                "│  Ngày tạo: 08/05/2026       │\n"
                "│                             │\n"
                "│  [Đăng xuất]               │\n"
                "└─────────────────────────────┘"
            ),
            "desc": "Hiển thị thông tin người dùng hiện tại.\nDữ liệu lấy từ GET /auth/me (cần Bearer token).\nNút Đăng xuất gọi POST /auth/logout.",
            "items": [
                ("1", "ID người dùng", "X(36)", "—", "UUID, chỉ hiển thị", ""),
                ("2", "Email", "X(255)", "—", "Chỉ hiển thị", ""),
                ("3", "Tên hiển thị", "X(100)", "—", "Chỉ hiển thị", ""),
                ("4", "Cấp JLPT", "X(2)", "—", "N5/N4/N3/N2/N1", ""),
                ("5", "Ngày tạo", "DD/MM/YYYY", "—", "Chỉ hiển thị", ""),
            ],
            "buttons": "Đăng xuất (gọi POST /auth/logout, xóa token)",
        },
    ])

    # IPO
    make_ipo_sheet(wb.create_sheet(), ipos=[
        {
            "name": "Đăng ký tài khoản",
            "input": "email (VARCHAR 255, bắt buộc)\npassword (VARCHAR 255, bắt buộc)\ndisplayName (VARCHAR 100, bắt buộc)\njlptLevel (ENUM N5/N4/N3/N2/N1)",
            "process": "1. Validate format email\n2. Kiểm tra email chưa tồn tại trong DB\n3. Hash password (bcrypt)\n4. INSERT vào bảng users\n5. Trả object user (không trả password)",
            "output": "HTTP 201: { user: {id, email, displayName, avatarUrl, jlptLevel} }\nHTTP 409: EMAIL_ALREADY_EXISTS\nHTTP 422: VALIDATION_ERROR",
        },
        {
            "name": "Đăng nhập",
            "input": "email (VARCHAR 255, bắt buộc)\npassword (VARCHAR 255, bắt buộc)",
            "process": "1. SELECT user WHERE email = ?\n2. So sánh password với hash (bcrypt.verify)\n3. Tạo JWT (HS256, payload: user_id, exp: 7 ngày)\n4. Trả user + accessToken",
            "output": "HTTP 200: { user: {...}, accessToken: 'jwt...' }\nHTTP 401: INVALID_CREDENTIALS\nHTTP 422: VALIDATION_ERROR",
        },
        {
            "name": "Xem hồ sơ cá nhân",
            "input": "Header: Authorization: Bearer <token>",
            "process": "1. Giải mã JWT, lấy user_id\n2. SELECT * FROM users WHERE id = user_id\n3. Trả raw user object",
            "output": "HTTP 200: { id, email, displayName, avatarUrl, jlptLevel, createdAt }\nHTTP 401: UNAUTHORIZED",
        },
        {
            "name": "Đăng xuất",
            "input": "Header: Authorization: Bearer <token>",
            "process": "1. Xác thực token hợp lệ (middleware)\n2. Server stateless — không lưu blacklist\n3. Client xóa token khỏi localStorage",
            "output": "HTTP 204: No Content\nHTTP 401: UNAUTHORIZED",
        },
    ])

    # Chi tiết điều khiển
    make_control_sheet(wb.create_sheet(), controls=[
        {"screen": "Đăng ký", "item": "* Email", "item_id": "txt_email", "type": "Text Input", "max_len": "255", "mandatory": "Có", "validation": "Regex email; không trùng DB"},
        {"screen": "Đăng ký", "item": "* Mật khẩu", "item_id": "txt_password", "type": "Password", "max_len": "255", "mandatory": "Có", "validation": "Tối thiểu 8 ký tự"},
        {"screen": "Đăng ký", "item": "* Tên hiển thị", "item_id": "txt_display_name", "type": "Text Input", "max_len": "100", "mandatory": "Có", "validation": "1–100 ký tự, không rỗng"},
        {"screen": "Đăng ký", "item": "* Cấp JLPT", "item_id": "sel_jlpt", "type": "Dropdown", "max_len": "2", "mandatory": "Có", "validation": "Một trong: N5, N4, N3, N2, N1"},
        {"screen": "Đăng nhập", "item": "* Email", "item_id": "login_email", "type": "Text Input", "max_len": "255", "mandatory": "Có", "validation": "Regex email"},
        {"screen": "Đăng nhập", "item": "* Mật khẩu", "item_id": "login_password", "type": "Password", "max_len": "255", "mandatory": "Có", "validation": "Không rỗng"},
    ])

    # Thông báo
    make_notification_sheet(wb.create_sheet(), notifications=[
        ("ERR_EMAIL_EXISTS",    "Lỗi",       "Email đã được đăng ký. Vui lòng dùng email khác.", "", "409"),
        ("ERR_INVALID_CRED",   "Lỗi",       "Email hoặc mật khẩu không đúng.", "", "401"),
        ("ERR_UNAUTHORIZED",   "Lỗi",       "Bạn chưa đăng nhập hoặc phiên đã hết hạn.", "", "401"),
        ("ERR_VALIDATION",     "Lỗi",       "Dữ liệu đầu vào không hợp lệ.", "", "422"),
        ("SUC_REGISTER",       "Thành công", "Đăng ký thành công. Vui lòng đăng nhập.", "", "201"),
        ("SUC_LOGIN",          "Thành công", "Đăng nhập thành công.", "", "200"),
        ("SUC_LOGOUT",         "Thành công", "Đã đăng xuất thành công.", "", "204"),
    ])

    # API
    make_api_sheet(wb.create_sheet(), apis=[
        ("1", "Đăng ký tài khoản",       "POST",  "/auth/register",     "Tạo tài khoản người học mới",              "Không"),
        ("2", "Đăng nhập",               "POST",  "/auth/login",         "Xác thực và nhận JWT access token",        "Không"),
        ("3", "Xem hồ sơ cá nhân",       "GET",   "/auth/me",            "Lấy thông tin người dùng đang đăng nhập",  "Có"),
        ("4", "Đăng xuất",               "POST",  "/auth/logout",        "Hủy phiên đăng nhập (stateless)",          "Có"),
    ])

    # Request
    make_request_sheet(wb.create_sheet(), api_requests=[
        {
            "api_name": "Đăng ký tài khoản",
            "method": "POST",
            "url": "/auth/register",
            "params": [
                ("1", "email",       "VARCHAR(255)", "Có",  "Địa chỉ email người dùng",         "user@example.com"),
                ("2", "password",    "VARCHAR(255)", "Có",  "Mật khẩu (tối thiểu 8 ký tự)",    "password123"),
                ("3", "displayName", "VARCHAR(100)", "Có",  "Tên hiển thị của người dùng",      "Nguyễn Văn A"),
                ("4", "jlptLevel",   "VARCHAR(2)",   "Có",  "Cấp JLPT: N5 / N4 / N3 / N2 / N1", "N5"),
            ],
        },
        {
            "api_name": "Đăng nhập",
            "method": "POST",
            "url": "/auth/login",
            "params": [
                ("1", "email",    "VARCHAR(255)", "Có", "Địa chỉ email đã đăng ký",  "user@example.com"),
                ("2", "password", "VARCHAR(255)", "Có", "Mật khẩu tài khoản",        "password123"),
            ],
        },
        {
            "api_name": "Xem hồ sơ cá nhân",
            "method": "GET",
            "url": "/auth/me",
            "params": [
                ("H", "Authorization", "Header", "Có", "Bearer <accessToken>", "Bearer eyJ..."),
            ],
        },
        {
            "api_name": "Đăng xuất",
            "method": "POST",
            "url": "/auth/logout",
            "params": [
                ("H", "Authorization", "Header", "Có", "Bearer <accessToken>", "Bearer eyJ..."),
            ],
        },
    ])

    # Response
    make_response_sheet(wb.create_sheet(), api_responses=[
        {
            "api_name": "Đăng ký tài khoản",
            "method": "POST",
            "url": "/auth/register",
            "fields": [
                ("1", "user",             "Object",       "Thông tin người dùng vừa tạo",          ""),
                ("2", "user.id",          "VARCHAR(36)",  "UUID của người dùng",                    "550e8400-..."),
                ("3", "user.email",       "VARCHAR(255)", "Email đăng ký",                          "user@example.com"),
                ("4", "user.displayName", "VARCHAR(100)", "Tên hiển thị",                           "Nguyễn Văn A"),
                ("5", "user.avatarUrl",   "VARCHAR / null", "URL ảnh đại diện (có thể null)",       "null"),
                ("6", "user.jlptLevel",   "VARCHAR(2)",   "Cấp JLPT",                               "N5"),
            ],
        },
        {
            "api_name": "Đăng nhập",
            "method": "POST",
            "url": "/auth/login",
            "fields": [
                ("1", "user",             "Object",       "Thông tin người dùng",                  ""),
                ("2", "user.id",          "VARCHAR(36)",  "UUID người dùng",                        "550e8400-..."),
                ("3", "user.email",       "VARCHAR(255)", "Email",                                  "user@example.com"),
                ("4", "user.displayName", "VARCHAR(100)", "Tên hiển thị",                           "Nguyễn Văn A"),
                ("5", "user.avatarUrl",   "VARCHAR / null", "URL ảnh đại diện",                    "null"),
                ("6", "user.jlptLevel",   "VARCHAR(2)",   "Cấp JLPT",                               "N5"),
                ("7", "accessToken",      "VARCHAR",      "JWT token — lưu vào localStorage",       "eyJhbGc..."),
            ],
        },
        {
            "api_name": "Xem hồ sơ cá nhân",
            "method": "GET",
            "url": "/auth/me",
            "fields": [
                ("1", "id",          "VARCHAR(36)",  "UUID người dùng",           "550e8400-..."),
                ("2", "email",       "VARCHAR(255)", "Email",                     "user@example.com"),
                ("3", "displayName", "VARCHAR(100)", "Tên hiển thị",              "Nguyễn Văn A"),
                ("4", "avatarUrl",   "VARCHAR / null", "URL ảnh đại diện",       "null"),
                ("5", "jlptLevel",   "VARCHAR(2)",   "Cấp JLPT",                 "N5"),
                ("6", "createdAt",   "DATETIME",     "Thời điểm tạo tài khoản",  "2026-05-08T00:00:00Z"),
            ],
        },
        {
            "api_name": "Đăng xuất",
            "method": "POST",
            "url": "/auth/logout",
            "fields": [
                ("—", "(Không có body)", "—", "HTTP 204 No Content", ""),
            ],
        },
    ])

    # SQL
    make_sql_sheet(wb.create_sheet(), sql_blocks=[
        {
            "function": "Đăng ký tài khoản",
            "sql": (
                "-- Kiểm tra email chưa tồn tại\n"
                "SELECT COUNT(*) FROM users WHERE email = :email;\n\n"
                "-- Tạo người dùng mới\n"
                "INSERT INTO users (id, email, password_hash, display_name, jlpt_level,\n"
                "                   avatar_url, created_at, lu_datetime)\n"
                "VALUES (:uuid, :email, :bcrypt_hash, :display_name, :jlpt_level,\n"
                "        NULL, NOW(), NOW());"
            ),
        },
        {
            "function": "Đăng nhập",
            "sql": (
                "-- Lấy thông tin người dùng để so sánh mật khẩu\n"
                "SELECT id, email, password_hash, display_name, avatar_url, jlpt_level\n"
                "FROM users\n"
                "WHERE email = :email\n"
                "  AND active_flag = 1\n"
                "LIMIT 1;"
            ),
        },
        {
            "function": "Xem hồ sơ cá nhân",
            "sql": (
                "-- Lấy thông tin người dùng từ JWT payload (user_id)\n"
                "SELECT id, email, display_name, avatar_url, jlpt_level, created_at\n"
                "FROM users\n"
                "WHERE id = :user_id\n"
                "  AND active_flag = 1;"
            ),
        },
    ])

    # Yêu cầu thêm thông tin
    make_question_sheet(wb.create_sheet(), questions=[
        ("1", "Có cần chức năng quên mật khẩu / reset qua email không?",
         "Product Owner", "", "Chờ xác nhận"),
        ("2", "JWT expiry hiện tại là 7 ngày — có cần refresh token không?",
         "Backend Lead", "", "Chờ xác nhận"),
        ("3", "Có cần xác thực email sau khi đăng ký (email verification) không?",
         "Product Owner", "", "Chờ xác nhận"),
    ])

    path = os.path.join(PROJECT_ROOT, "BD_DD_XacThucTaiKhoan.xlsx")
    wb.save(path)
    print(f"✓ Đã tạo: {path}")
    return path


# ═══════════════════════════════════════════════════════════════════════════════
# FILE ID02 — Luyện tập Hội thoại
# ═══════════════════════════════════════════════════════════════════════════════

def build_id02() -> str:
    wb = Workbook()
    ws_table = wb.active

    FUNC_ID   = "ID02"
    FUNC_NAME = "Luyện tập Hội thoại và Đánh giá Phiên học"

    make_table_sheet(ws_table, FUNC_ID, FUNC_NAME)
    make_history_sheet(wb.create_sheet())

    make_overview_sheet(
        wb.create_sheet(),
        FUNC_ID, FUNC_NAME,
        functions=[
            "Xem danh sách kịch bản hội thoại tiếng Nhật",
            "Xem chi tiết một kịch bản (mục tiêu, từ vựng, ngữ pháp, các bước)",
            "Tạo phiên học mới cho kịch bản được chọn",
            "Lấy phiên học đang hoạt động của người dùng",
            "Gửi tin nhắn và nhận phản hồi từ AI theo kịch bản",
            "Xem lịch sử hội thoại của phiên học",
            "Kết thúc phiên học (cập nhật trạng thái completed)",
            "Xem kết quả đánh giá sau khi kết thúc phiên học",
        ],
        db_tables=[
            ("scenarios",        "○", "●", "○", "○", "Kịch bản hội thoại (seed data)"),
            ("learning_sessions","●", "●", "●", "○", "Phiên học của người dùng"),
            ("session_messages", "●", "●", "○", "○", "Lịch sử tin nhắn chat"),
            ("users",            "○", "●", "○", "○", "Xác thực người dùng"),
        ],
        task_flow=(
            "Người học\n"
            "  │\n"
            "  ├─► GET /scenarios ──────────────► Xem danh sách kịch bản\n"
            "  │         │\n"
            "  │         ▼\n"
            "  │   GET /scenarios/{id} ──────────► Xem chi tiết kịch bản\n"
            "  │         │\n"
            "  │         ▼\n"
            "  │   POST /learning/sessions ───────► Tạo phiên học mới (hoặc 409 nếu đã có)\n"
            "  │         │\n"
            "  │         ▼\n"
            "  │   [Vòng lặp hội thoại]\n"
            "  │   POST /ai/chat ────────────────► Gửi tin nhắn ── Nhận phản hồi AI + meta\n"
            "  │         │\n"
            "  │         ▼ (khi hoàn thành tất cả steps)\n"
            "  │   PATCH /learning/sessions/{id}/end ─► Kết thúc phiên học\n"
            "  │         │\n"
            "  │         ▼\n"
            "  └─── GET /evaluation/{sessionId} ──► Xem kết quả đánh giá"
        ),
        performance=(
            "Chat AI (POST /ai/chat): < 3 giây (bao gồm thời gian LLM). "
            "Các endpoint GET: < 500 ms. Hỗ trợ ≥ 50 concurrent user."
        ),
    )

    make_screen_sheet(wb.create_sheet(), screens=[
        {
            "name": "Danh sách kịch bản",
            "type": "Danh sách",
            "mockup": (
                "┌──────────────────────────────┐\n"
                "│  Kịch bản luyện tập          │\n"
                "│  ────────────────────────    │\n"
                "│  [🍜 Gọi món tại nhà hàng]  │\n"
                "│   Cấp: N5 | Thời gian: 10p  │\n"
                "│   Danh mục: Dining           │\n"
                "│  ────────────────────────    │\n"
                "│  [🛍 Mua sắm]               │\n"
                "│   Cấp: N5 | Thời gian: 8p   │\n"
                "│  ────────────────────────    │\n"
                "│  [...]                      │\n"
                "└──────────────────────────────┘"
            ),
            "desc": "Hiển thị tất cả kịch bản.\nLọc theo cấp JLPT của người học.\nNhấn vào kịch bản để xem chi tiết.\nGọi GET /scenarios.",
            "items": [
                ("1", "Tên kịch bản", "X(200)", "—", "Hiển thị từ trường title", ""),
                ("2", "Cấp độ", "X(2)", "—", "N5/N4/N3", ""),
                ("3", "Thời lượng", "X(20)", "—", "Ước tính thời gian luyện", ""),
                ("4", "Danh mục", "X(50)", "—", "Dining, Shopping...", ""),
            ],
            "buttons": "Chọn kịch bản (chuyển sang màn hình Chi tiết)",
        },
        {
            "name": "Chi tiết kịch bản & Bắt đầu học",
            "type": "Lựa chọn",
            "mockup": (
                "┌──────────────────────────────┐\n"
                "│  Gọi món tại nhà hàng        │\n"
                "│  ────────────────────────    │\n"
                "│  Mục tiêu:                   │\n"
                "│  - Gọi món bằng tiếng Nhật   │\n"
                "│  - Hỏi về thực đơn           │\n"
                "│                              │\n"
                "│  Từ vựng: ひとり、ふたり...   │\n"
                "│  Ngữ pháp: ~をください       │\n"
                "│                              │\n"
                "│  [Bắt đầu luyện tập]        │\n"
                "└──────────────────────────────┘"
            ),
            "desc": "Xem mục tiêu, từ vựng, ngữ pháp.\nNhấn Bắt đầu → POST /learning/sessions.\nNếu có session active → chuyển sang Chat.",
            "items": [
                ("1", "Mục tiêu", "X", "—", "Danh sách objectives", ""),
                ("2", "Từ vựng", "X", "—", "Từ gợi ý", ""),
                ("3", "Ngữ pháp", "X", "—", "Cú pháp cần dùng", ""),
                ("4", "Số bước", "Z,ZZ9", "—", "Tổng số step của kịch bản", ""),
            ],
            "buttons": "Bắt đầu luyện tập (POST /learning/sessions) | Quay lại",
        },
        {
            "name": "Màn hình Chat AI",
            "type": "Cập nhật",
            "mockup": (
                "┌──────────────────────────────┐\n"
                "│  Gọi món tại nhà hàng  [1/3] │\n"
                "│  ────────────────────────    │\n"
                "│  AI: いらっしゃいませ！      │\n"
                "│  何名様ですか？              │\n"
                "│                              │\n"
                "│  Bạn: ひとりです。           │\n"
                "│                              │\n"
                "│  AI: かしこまりました。       │\n"
                "│  ────────────────────────    │\n"
                "│  [____________________] [送] │\n"
                "└──────────────────────────────┘"
            ),
            "desc": "Giao diện chat theo luồng kịch bản.\nHiển thị bước hiện tại (currentStepIndex).\nGửi tin nhắn → POST /ai/chat.\nMeta.isStepComplete = true → chuyển bước.\nMeta.nextStepIndex = null → kết thúc.",
            "items": [
                ("1", "Tin nhắn AI", "X", "—", "Hiển thị nội dung content của assistant", ""),
                ("2", "* Tin nhắn người dùng", "X(2000)", "Có", "Ô nhập liệu", ""),
                ("3", "Bước hiện tại", "Z,ZZ9 / Z,ZZ9", "—", "currentStepIndex + 1 / tổng", ""),
            ],
            "buttons": "Gửi (POST /ai/chat) | Kết thúc phiên (PATCH /end)",
        },
        {
            "name": "Màn hình Kết quả đánh giá",
            "type": "Kết quả xử lý",
            "mockup": (
                "┌──────────────────────────────┐\n"
                "│  Kết quả luyện tập           │\n"
                "│  ────────────────────────    │\n"
                "│  Điểm tổng: 87/100          │\n"
                "│                              │\n"
                "│  Ngữ pháp:      90/100       │\n"
                "│  Từ vựng:       85/100       │\n"
                "│  Phát âm:       80/100       │\n"
                "│  Độ trôi chảy:  88/100       │\n"
                "│                              │\n"
                "│  Nhận xét: Tốt! Cần luyện   │\n"
                "│  thêm về phát âm.            │\n"
                "│  [Luyện lại] [Về trang chủ] │\n"
                "└──────────────────────────────┘"
            ),
            "desc": "Hiển thị điểm sau khi kết thúc phiên.\nGọi GET /evaluation/{sessionId}.\nHiện điểm từng bước và điểm tổng.",
            "items": [
                ("1", "Điểm tổng", "Z,ZZ9", "—", "overallScore / 100", ""),
                ("2", "Ngữ pháp", "Z,ZZ9", "—", "grammar / 100", ""),
                ("3", "Từ vựng", "Z,ZZ9", "—", "vocabulary / 100", ""),
                ("4", "Phát âm", "Z,ZZ9", "—", "pronunciation / 100", ""),
                ("5", "Độ trôi chảy", "Z,ZZ9", "—", "fluency / 100", ""),
                ("6", "Nhận xét chung", "X", "—", "feedback string", ""),
            ],
            "buttons": "Luyện lại (POST /learning/sessions) | Về trang chủ",
        },
    ])

    make_ipo_sheet(wb.create_sheet(), ipos=[
        {
            "name": "Tạo phiên học",
            "input": "Header: Authorization Bearer\nBody: scenarioId (VARCHAR, bắt buộc)",
            "process": "1. Kiểm tra scenario tồn tại\n2. Kiểm tra không có session active (nếu có → 409)\n3. INSERT learning_sessions (status=active, currentStepIndex=0)\n4. Trả session object",
            "output": "HTTP 201: raw session\nHTTP 409: SESSION_ALREADY_ACTIVE\nHTTP 404: SCENARIO_NOT_FOUND",
        },
        {
            "name": "Chat với AI",
            "input": "Header: Authorization Bearer\nBody: sessionId (UUID), content (string)",
            "process": "1. Kiểm tra session active\n2. Load lịch sử chat + context kịch bản\n3. Gọi LLM (Claude) với system prompt kịch bản\n4. Đánh giá đầu ra: isStepComplete, nextStepIndex\n5. INSERT session_messages (2 rows: user + assistant)\n6. Trả assistant message + meta",
            "output": "HTTP 200: { id, role, content, timestamp, meta: {isStepComplete, nextStepIndex} }\nHTTP 404: SESSION_NOT_FOUND\nHTTP 400: SESSION_NOT_ACTIVE",
        },
        {
            "name": "Kết thúc phiên học",
            "input": "Header: Authorization Bearer\nPath: sessionId (UUID)",
            "process": "1. Xác thực session thuộc user\n2. UPDATE status='completed', completedAt=NOW()\n3. Tính điểm tổng từ session_messages\n4. Trả session object đã cập nhật",
            "output": "HTTP 200: { id, status, completedAt, score, ... }\nHTTP 404: SESSION_NOT_FOUND\nHTTP 403: FORBIDDEN",
        },
        {
            "name": "Xem đánh giá",
            "input": "Header: Authorization Bearer\nPath: sessionId (UUID)",
            "process": "1. Lấy session + all messages\n2. Tính: avgScore, grammar, vocabulary, pronunciation, fluency\n3. Tổng hợp feedback từ LLM responses\n4. Trả EvaluationResult object",
            "output": "HTTP 200: { sessionId, steps, avgScore, grammar, vocabulary, pronunciation, fluency, overallScore, feedback }\nHTTP 404: SESSION_NOT_FOUND",
        },
    ])

    make_control_sheet(wb.create_sheet(), controls=[
        {"screen": "Chat AI", "item": "* Tin nhắn", "item_id": "txt_message", "type": "Textarea", "max_len": "2000", "mandatory": "Có", "validation": "Không rỗng khi nhấn Gửi"},
        {"screen": "Chat AI", "item": "sessionId", "item_id": "hidden_session_id", "type": "Hidden", "max_len": "36", "mandatory": "Có", "validation": "UUID hợp lệ"},
        {"screen": "Tạo phiên", "item": "scenarioId", "item_id": "hidden_scenario_id", "type": "Hidden", "max_len": "50", "mandatory": "Có", "validation": "Tồn tại trong DB scenarios"},
    ])

    make_notification_sheet(wb.create_sheet(), notifications=[
        ("ERR_SESSION_ACTIVE",   "Lỗi",       "Bạn đang có phiên học chưa kết thúc cho kịch bản này.", "", "409"),
        ("ERR_SESSION_NOT_FOUND","Lỗi",       "Không tìm thấy phiên học.", "", "404"),
        ("ERR_SCENARIO_NOT_FOUND","Lỗi",      "Kịch bản không tồn tại.", "", "404"),
        ("ERR_SESSION_INACTIVE", "Lỗi",       "Phiên học đã kết thúc, không thể tiếp tục chat.", "", "400"),
        ("ERR_FORBIDDEN",        "Lỗi",       "Bạn không có quyền truy cập phiên học này.", "", "403"),
        ("SUC_SESSION_CREATED",  "Thành công", "Phiên học mới đã được tạo.", "", "201"),
        ("SUC_SESSION_ENDED",    "Thành công", "Phiên học đã kết thúc. Xem kết quả đánh giá.", "", "200"),
        ("INFO_STEP_COMPLETE",   "Thông tin",  "Bước &1 hoàn thành! Chuyển sang bước &2.", "&1=stepIdx, &2=nextIdx", "200"),
    ])

    make_api_sheet(wb.create_sheet(), apis=[
        ("1",  "Danh sách kịch bản",           "GET",   "/scenarios",                              "Lấy tất cả kịch bản học tiếng Nhật",                   "Có"),
        ("2",  "Chi tiết kịch bản",             "GET",   "/scenarios/{id}",                         "Lấy thông tin đầy đủ một kịch bản",                    "Có"),
        ("3",  "Tạo phiên học mới",             "POST",  "/learning/sessions",                      "Tạo phiên học cho kịch bản đã chọn",                   "Có"),
        ("4",  "Phiên học đang hoạt động",      "GET",   "/learning/session/active/{scenarioId}",   "Lấy phiên học chưa kết thúc của kịch bản",             "Có"),
        ("5",  "Danh sách phiên học",           "GET",   "/learning/sessions",                      "Tất cả phiên học của người dùng hiện tại",             "Có"),
        ("6",  "Kết thúc phiên học",            "PATCH", "/learning/sessions/{id}/end",             "Đánh dấu phiên học hoàn thành",                        "Có"),
        ("7",  "Chat với AI",                   "POST",  "/ai/chat",                                "Gửi tin nhắn, nhận phản hồi AI kèm meta tiến độ",      "Có"),
        ("8",  "Lịch sử hội thoại",             "GET",   "/ai/chat/{sessionId}/history",            "Lấy toàn bộ tin nhắn của phiên học",                   "Có"),
        ("9",  "Kết quả đánh giá phiên",        "GET",   "/evaluation/{sessionId}",                 "Điểm chi tiết: ngữ pháp, từ vựng, phát âm, trôi chảy", "Có"),
        ("10", "Danh sách kết quả đánh giá",    "GET",   "/evaluation",                             "Tất cả kết quả đánh giá của người dùng",               "Có"),
    ])

    make_request_sheet(wb.create_sheet(), api_requests=[
        {
            "api_name": "Tạo phiên học mới",
            "method": "POST",
            "url": "/learning/sessions",
            "params": [
                ("H", "Authorization",  "Header",       "Có", "Bearer <accessToken>",                   "Bearer eyJ..."),
                ("1", "scenarioId",     "VARCHAR(50)",  "Có", "ID của kịch bản học (slug hoặc UUID)",   "restaurant-order-n5"),
            ],
        },
        {
            "api_name": "Chat với AI",
            "method": "POST",
            "url": "/ai/chat",
            "params": [
                ("H", "Authorization",  "Header",       "Có", "Bearer <accessToken>",                   "Bearer eyJ..."),
                ("1", "sessionId",      "VARCHAR(36)",  "Có", "UUID của phiên học đang hoạt động",      "550e8400-..."),
                ("2", "content",        "TEXT",         "Có", "Nội dung tin nhắn của người học",        "ひとりです"),
            ],
        },
        {
            "api_name": "Kết thúc phiên học",
            "method": "PATCH",
            "url": "/learning/sessions/{id}/end",
            "params": [
                ("H", "Authorization",  "Header",       "Có", "Bearer <accessToken>",                   "Bearer eyJ..."),
                ("P", "id",             "VARCHAR(36)",  "Có", "UUID phiên học (path param)",            "550e8400-..."),
            ],
        },
        {
            "api_name": "Xem danh sách kịch bản",
            "method": "GET",
            "url": "/scenarios",
            "params": [
                ("H", "Authorization", "Header", "Có", "Bearer <accessToken>", "Bearer eyJ..."),
            ],
        },
    ])

    make_response_sheet(wb.create_sheet(), api_responses=[
        {
            "api_name": "Tạo phiên học",
            "method": "POST",
            "url": "/learning/sessions",
            "fields": [
                ("1", "id",                 "VARCHAR(36)",   "UUID phiên học",                       "550e8400-..."),
                ("2", "scenarioId",         "VARCHAR(50)",   "ID kịch bản",                          "restaurant-order-n5"),
                ("3", "status",             "VARCHAR(20)",   "Trạng thái: active / completed",        "active"),
                ("4", "currentStepIndex",   "INT",           "Bước hiện tại (bắt đầu từ 0)",         "0"),
                ("5", "startedAt",          "DATETIME",      "Thời điểm bắt đầu",                    "2026-05-08T10:00:00Z"),
                ("6", "completedAt",        "DATETIME/null", "Thời điểm kết thúc (null nếu active)", "null"),
                ("7", "score",              "FLOAT",         "Điểm (0.0 khi mới tạo)",               "0.0"),
            ],
        },
        {
            "api_name": "Chat với AI",
            "method": "POST",
            "url": "/ai/chat",
            "fields": [
                ("1", "id",                         "VARCHAR(36)",  "UUID tin nhắn",                              "msg-uuid"),
                ("2", "role",                       "VARCHAR(20)",  "Người gửi: assistant",                       "assistant"),
                ("3", "content",                    "TEXT",         "Nội dung phản hồi của AI",                  "かしこまりました"),
                ("4", "timestamp",                  "DATETIME",     "Thời điểm tin nhắn",                         "2026-05-08T10:01:00Z"),
                ("5", "meta",                       "Object",       "Thông tin tiến độ",                          ""),
                ("6", "meta.isStepComplete",        "BOOLEAN",      "Bước hiện tại đã hoàn thành chưa",          "true"),
                ("7", "meta.nextStepIndex",         "INT / null",   "Bước tiếp theo (null = hết kịch bản)",      "1"),
            ],
        },
        {
            "api_name": "Kết quả đánh giá",
            "method": "GET",
            "url": "/evaluation/{sessionId}",
            "fields": [
                ("1",  "sessionId",     "VARCHAR(36)",  "UUID phiên học",                "550e8400-..."),
                ("2",  "steps",         "Array",        "Điểm từng bước",                ""),
                ("3",  "steps[].stepId","VARCHAR",      "ID bước",                       "step-0"),
                ("4",  "steps[].score", "FLOAT",        "Điểm bước (0–100)",             "85.0"),
                ("5",  "avgScore",      "FLOAT",        "Điểm trung bình các bước",      "87.0"),
                ("6",  "grammar",       "FLOAT",        "Điểm ngữ pháp",                 "90.0"),
                ("7",  "vocabulary",    "FLOAT",        "Điểm từ vựng",                  "85.0"),
                ("8",  "pronunciation", "FLOAT",        "Điểm phát âm",                  "80.0"),
                ("9",  "fluency",       "FLOAT",        "Điểm trôi chảy",                "88.0"),
                ("10", "overallScore",  "FLOAT",        "Điểm tổng",                     "87.0"),
                ("11", "feedback",      "TEXT",         "Nhận xét tổng hợp",             "Tốt! Cần luyện thêm..."),
            ],
        },
    ])

    make_sql_sheet(wb.create_sheet(), sql_blocks=[
        {
            "function": "Lấy danh sách kịch bản",
            "sql": (
                "SELECT id, title, title_ja, level, category, description,\n"
                "       context, background_image, ai_role, user_role,\n"
                "       objectives, duration, difficulty, steps, vocabulary, grammar\n"
                "FROM scenarios\n"
                "WHERE active_flag = 1\n"
                "ORDER BY level ASC, title ASC;"
            ),
        },
        {
            "function": "Tạo phiên học mới",
            "sql": (
                "-- Kiểm tra session active hiện có\n"
                "SELECT id FROM learning_sessions\n"
                "WHERE user_id = :user_id\n"
                "  AND scenario_id = :scenario_id\n"
                "  AND status = 'active'\n"
                "LIMIT 1;\n\n"
                "-- Tạo phiên học mới\n"
                "INSERT INTO learning_sessions\n"
                "  (id, user_id, scenario_id, status, current_step_index,\n"
                "   score, started_at, created_at, lu_datetime)\n"
                "VALUES\n"
                "  (:uuid, :user_id, :scenario_id, 'active', 0,\n"
                "   0.0, NOW(), NOW(), NOW());"
            ),
        },
        {
            "function": "Chat — Lưu tin nhắn",
            "sql": (
                "-- Lưu tin nhắn người dùng\n"
                "INSERT INTO session_messages\n"
                "  (id, session_id, role, content, step_index,\n"
                "   is_step_complete, score, created_at)\n"
                "VALUES\n"
                "  (:uuid_user, :session_id, 'user', :content, :step_idx,\n"
                "   FALSE, NULL, NOW());\n\n"
                "-- Lưu phản hồi AI\n"
                "INSERT INTO session_messages\n"
                "  (id, session_id, role, content, step_index,\n"
                "   is_step_complete, score, created_at)\n"
                "VALUES\n"
                "  (:uuid_ai, :session_id, 'assistant', :ai_content, :step_idx,\n"
                "   :is_step_complete, :score, NOW());"
            ),
        },
        {
            "function": "Kết thúc phiên học",
            "sql": (
                "UPDATE learning_sessions\n"
                "SET status = 'completed',\n"
                "    completed_at = NOW(),\n"
                "    lu_datetime = NOW()\n"
                "WHERE id = :session_id\n"
                "  AND user_id = :user_id;"
            ),
        },
        {
            "function": "Xem kết quả đánh giá",
            "sql": (
                "-- Lấy tất cả tin nhắn của phiên để tính điểm\n"
                "SELECT step_index, role, score, is_step_complete\n"
                "FROM session_messages\n"
                "WHERE session_id = :session_id\n"
                "ORDER BY created_at ASC;\n\n"
                "-- Lấy thông tin phiên học\n"
                "SELECT ls.*, s.title AS scenario_title\n"
                "FROM learning_sessions ls\n"
                "JOIN scenarios s ON s.id = ls.scenario_id\n"
                "WHERE ls.id = :session_id;"
            ),
        },
    ])

    make_question_sheet(wb.create_sheet(), questions=[
        ("1", "Điểm pronunciation trong evaluation được tính từ đâu? Hiện chỉ có score từ LLM.", "Backend Lead", "", "Chờ xác nhận"),
        ("2", "Có cần phân trang (pagination) cho /learning/sessions và /evaluation khi dữ liệu lớn?", "Backend Lead", "", "Chờ xác nhận"),
        ("3", "Có cần tính năng ôn tập lại kịch bản đã hoàn thành (xem lịch sử chat cũ)?", "Product Owner", "", "Chờ xác nhận"),
        ("4", "Thời gian timeout của session active là bao lâu? Có tự kết thúc nếu bỏ dở không?", "Product Owner", "", "Chờ xác nhận"),
    ])

    path = os.path.join(PROJECT_ROOT, "BD_DD_LuyenTapHoiThoai.xlsx")
    wb.save(path)
    print(f"✓ Đã tạo: {path}")
    return path


# ═══════════════════════════════════════════════════════════════════════════════
# FILE ID03 — Phân tích Phát âm
# ═══════════════════════════════════════════════════════════════════════════════

def build_id03() -> str:
    wb = Workbook()
    ws_table = wb.active

    FUNC_ID   = "ID03"
    FUNC_NAME = "Phân tích Phát âm và Thanh điệu Tiếng Nhật"

    make_table_sheet(ws_table, FUNC_ID, FUNC_NAME)
    make_history_sheet(wb.create_sheet())

    make_overview_sheet(
        wb.create_sheet(),
        FUNC_ID, FUNC_NAME,
        functions=[
            "Upload file âm thanh WAV và nhận kết quả phân tích đồng bộ (synchronous)",
            "Upload file âm thanh WAV bất đồng bộ — xếp hàng qua Redis worker",
            "Xem kết quả phân tích đặc trưng âm thanh: MFCC, F0, độ trôi chảy, điểm",
            "Kích hoạt phân tích thanh điệu pitch accent cho audio đã tải lên",
            "Xem điểm tổng hợp 4 thành phần: pitch, dolphin, fluency, ASR",
            "Xem kết quả phân tích thanh điệu chi tiết: H/L pattern, mora errors",
            "Xem phản hồi tự nhiên từ LLM: lỗi chính, gợi ý sửa, ví dụ, động viên",
            "Xem trực quan hóa: dạng sóng, F0 contour, mora timeline, highlight lỗi",
        ],
        db_tables=[
            ("audio_records",          "●", "●", "●", "○", "Lưu thông tin file âm thanh"),
            ("feature_records",        "●", "●", "○", "○", "Đặc trưng MFCC, F0, fluency"),
            ("pitch_analysis_records", "●", "●", "○", "○", "Kết quả phân tích thanh điệu"),
            ("scoring_breakdowns",     "●", "●", "○", "○", "Điểm 4 thành phần"),
            ("llm_feedback_records",   "●", "●", "○", "○", "Phản hồi từ LLM"),
            ("pitch_patterns",         "○", "●", "○", "○", "Từ điển thanh điệu tiếng Nhật"),
        ],
        task_flow=(
            "Người học\n"
            "  │\n"
            "  ├─► POST /upload-audio ─────────────────────────► [Đồng bộ]\n"
            "  │         │                                        ASR → Trích đặc trưng → Tính điểm\n"
            "  │         │                                        Trả AnalysisResult ngay lập tức\n"
            "  │\n"
            "  ├─► POST /upload-audio-async ───────────────────► [Bất đồng bộ]\n"
            "  │         │ Trả audio_id + status=PENDING        Redis Queue\n"
            "  │         │                                              │\n"
            "  │         │                                       feature_worker → scoring_worker\n"
            "  │         │                                              │             │\n"
            "  │         ▼                                              ▼             ▼\n"
            "  │   GET /analysis/{audio_id} ◄──────────────── COMPLETED (đặc trưng + điểm)\n"
            "  │\n"
            "  ├─► POST /api/v1/pitch/analyze ────────────────► Redis Queue → pitch_worker\n"
            "  │         │                                        Phân tích H/L pattern, mora\n"
            "  │         │                                        ML fusion (XGBoost + CNN)\n"
            "  │         │\n"
            "  │   GET /api/v1/pitch/{audio_id}/scoring ────────► Điểm 4 thành phần\n"
            "  │   GET /api/v1/pitch/{audio_id}/analysis ───────► H/L pattern, mora errors\n"
            "  │   GET /api/v1/pitch/{audio_id}/feedback ───────► Phản hồi LLM\n"
            "  └─► GET /api/v1/pitch/{analysis_id}/visualization → Waveform, F0, mora chart"
        ),
        performance=(
            "Upload đồng bộ: < 10 giây (bao gồm ASR Whisper). "
            "Upload bất đồng bộ: < 500 ms (chỉ lưu file). "
            "Pitch analysis worker: < 30 giây/audio. "
            "GET endpoints: < 500 ms."
        ),
    )

    make_screen_sheet(wb.create_sheet(), screens=[
        {
            "name": "Upload âm thanh & Kết quả phân tích",
            "type": "Cập nhật / Kết quả xử lý",
            "mockup": (
                "┌──────────────────────────────┐\n"
                "│  Phân tích phát âm           │\n"
                "│  ────────────────────────    │\n"
                "│  [📎 Chọn file WAV]         │\n"
                "│  duration: 5.2 giây         │\n"
                "│                              │\n"
                "│  [Phân tích ngay] [Async]    │\n"
                "│  ────────────────────────    │\n"
                "│  Phiên âm: おはようございます │\n"
                "│  Điểm: 78/100               │\n"
                "│  Cấp độ: N4                 │\n"
                "│  Ngôn ngữ: ja               │\n"
                "│  Thời lượng: 5.2 giây       │\n"
                "└──────────────────────────────┘"
            ),
            "desc": "Người học tải file WAV lên.\nChế độ đồng bộ: kết quả hiện ngay.\nChế độ bất đồng bộ: nhận audio_id, hỏi lại sau.\nHiển thị phiên âm, điểm, cấp độ.",
            "items": [
                ("1", "* File âm thanh", "File (WAV)", "Có", "Định dạng WAV, tối đa 50MB", ""),
                ("2", "Phiên âm (transcript)", "X", "—", "Kết quả ASR từ Whisper", ""),
                ("3", "Thời lượng", "Z,ZZ9.99 giây", "—", "Độ dài audio", ""),
                ("4", "Ngôn ngữ phát hiện", "X(10)", "—", "Mã ngôn ngữ ISO", "ja"),
                ("5", "Điểm tổng", "Z,ZZ9", "—", "0–100", ""),
                ("6", "Cấp độ phân loại", "X(5)", "—", "N5/N4/N3/N2/N1/native", ""),
            ],
            "buttons": "Phân tích ngay (POST /upload-audio) | Phân tích bất đồng bộ (POST /upload-audio-async)",
        },
        {
            "name": "Kết quả thanh điệu (Pitch Accent)",
            "type": "Kết quả xử lý",
            "mockup": (
                "┌──────────────────────────────┐\n"
                "│  Phân tích thanh điệu        │\n"
                "│  ────────────────────────    │\n"
                "│  Từ: おはよう               │\n"
                "│  Thanh điệu chuẩn: L-H-H-H  │\n"
                "│  Phát hiện:       L-H-L-H   │\n"
                "│  Khớp: 75%                  │\n"
                "│                             │\n"
                "│  Lỗi mora: [よ → kỳ vọng H] │\n"
                "│  ─────────────────────────  │\n"
                "│  [Xem trực quan hóa]        │\n"
                "└──────────────────────────────┘"
            ),
            "desc": "Hiển thị phân tích thanh điệu.\nSo sánh H/L pattern chuẩn vs phát hiện.\nChỉ ra mora sai.\nGọi GET /api/v1/pitch/{audio_id}/analysis.",
            "items": [
                ("1", "Từ", "X(100)", "—", "Từ tiếng Nhật được phân tích", ""),
                ("2", "Thanh điệu chuẩn", "X", "—", "H/L pattern từ từ điển", "L-H-H-H"),
                ("3", "Phát hiện", "X", "—", "H/L pattern từ âm thanh", ""),
                ("4", "Tỷ lệ khớp", "Z,ZZ9%", "—", "match_percent", ""),
                ("5", "Điểm pitch", "Z,ZZ9", "—", "pitch_score 0–100", ""),
                ("6", "Lỗi mora", "X", "—", "Danh sách mora sai", ""),
            ],
            "buttons": "Xem trực quan hóa (GET /visualization) | Xem phản hồi AI",
        },
        {
            "name": "Điểm tổng hợp 4 thành phần",
            "type": "Kết quả xử lý",
            "mockup": (
                "┌──────────────────────────────┐\n"
                "│  Điểm tổng hợp               │\n"
                "│  ────────────────────────    │\n"
                "│  Pitch (40%):    82 → 32.8  │\n"
                "│  Dolphin (30%):  75 → 22.5  │\n"
                "│  Fluency (20%):  90 → 18.0  │\n"
                "│  ASR (10%):      88 → 8.8   │\n"
                "│  ────────────────────────    │\n"
                "│  Điểm tổng:     82.1/100    │\n"
                "└──────────────────────────────┘"
            ),
            "desc": "Hiển thị điểm 4 thành phần và đóng góp.\nGọi GET /api/v1/pitch/{audio_id}/scoring.\nTrọng số: pitch 40%, dolphin 30%, fluency 20%, ASR 10%.",
            "items": [
                ("1", "Điểm pitch", "Z,ZZ9", "—", "Điểm thanh điệu (0–100)", ""),
                ("2", "Điểm dolphin", "Z,ZZ9", "—", "Chất lượng giọng nói (0–100)", ""),
                ("3", "Điểm fluency", "Z,ZZ9", "—", "Độ trôi chảy (0–100)", ""),
                ("4", "Điểm ASR", "Z,ZZ9", "—", "Độ chính xác nhận dạng (0–100)", ""),
                ("5", "Điểm tổng", "Z,ZZ9.99", "—", "Tổng hợp có trọng số", ""),
            ],
            "buttons": "Xem chi tiết thanh điệu | Xem phản hồi AI",
        },
        {
            "name": "Phản hồi AI (LLM Feedback)",
            "type": "Kết quả xử lý",
            "mockup": (
                "┌──────────────────────────────┐\n"
                "│  Nhận xét từ AI              │\n"
                "│  ────────────────────────    │\n"
                "│  Lỗi chính:                  │\n"
                "│  Mora 「よ」cần là H nhưng   │\n"
                "│  bạn phát âm thành L.        │\n"
                "│                              │\n"
                "│  Gợi ý sửa:                 │\n"
                "│  Nhấn mạnh vào 「よ」       │\n"
                "│                              │\n"
                "│  Ví dụ chuẩn: L-H-H-H       │\n"
                "│  Điểm cải thiện: +5          │\n"
                "│  Cố lên! Bạn đang tiến bộ!  │\n"
                "└──────────────────────────────┘"
            ),
            "desc": "Hiển thị phản hồi tự nhiên từ LLM.\nGọi GET /api/v1/pitch/{audio_id}/feedback.\nNguồn: llm (Claude) hoặc template (dự phòng).",
            "items": [
                ("1", "Lỗi chính", "X", "—", "main_error — mô tả lỗi nổi bật nhất", ""),
                ("2", "Gợi ý sửa", "X", "—", "correction_tip — hướng dẫn cụ thể", ""),
                ("3", "Ví dụ chuẩn", "X", "—", "example — ví dụ pattern đúng", ""),
                ("4", "Điểm cải thiện", "Z,ZZ9", "—", "improvement_score (0–10)", ""),
                ("5", "Động viên", "X", "—", "encouragement — câu khích lệ", ""),
                ("6", "Nguồn phản hồi", "X(10)", "—", "llm / template", ""),
            ],
            "buttons": "Luyện lại | Về trang chủ",
        },
    ])

    make_ipo_sheet(wb.create_sheet(), ipos=[
        {
            "name": "Upload đồng bộ",
            "input": "Header: Authorization Bearer\nFile: WAV audio (multipart/form-data)\n(Tùy chọn) transcript, word timestamps",
            "process": "1. Lưu file vào MinIO\n2. INSERT audio_records (status=PENDING)\n3. Gọi Whisper ASR (nếu không có transcript)\n4. Trích đặc trưng: MFCC, F0, voiced_ratio, pause_ratio\n5. Tính điểm + phân loại cấp độ\n6. INSERT feature_records, scoring_breakdowns\n7. UPDATE audio_records (status=COMPLETED)\n8. Trả AnalysisResult",
            "output": "HTTP 200: { audio_id, transcript, duration, language, features: {...}, score, level }\nHTTP 400: FILE_TOO_LARGE / INVALID_FORMAT\nHTTP 500: ASR_ERROR",
        },
        {
            "name": "Upload bất đồng bộ",
            "input": "Header: Authorization Bearer\nFile: WAV audio (multipart/form-data)",
            "process": "1. Lưu file vào MinIO\n2. INSERT audio_records (status=PENDING)\n3. Đẩy job vào Redis queue\n4. Trả audio_id ngay lập tức\n[Worker xử lý trong nền]",
            "output": "HTTP 202: { audio_id, status: 'PENDING' }\nHTTP 400: INVALID_FORMAT",
        },
        {
            "name": "Phân tích thanh điệu",
            "input": "Header: Authorization Bearer\nBody: audio_id (UUID)",
            "process": "1. Kiểm tra audio COMPLETED\n2. Load file từ MinIO\n3. Với mỗi từ trong transcript:\n   a. Tra từ điển pitch_patterns\n   b. PYIN F0 extraction\n   c. So sánh H/L pattern\n   d. Phát hiện mora errors\n   e. ML fusion (XGBoost+CNN nếu rule không chắc)\n4. Tính pitch_score\n5. INSERT pitch_analysis_records\n6. Trigger scoring_worker + feedback_worker",
            "output": "HTTP 200: { status: 'queued'/'complete'/'processing'/'skipped' }\nHTTP 404: AUDIO_NOT_FOUND",
        },
        {
            "name": "Xem phản hồi AI",
            "input": "Header: Authorization Bearer\nPath: audio_id (UUID)",
            "process": "1. Lấy pitch_analysis + scoring từ DB\n2. Nếu đã có LLM feedback → trả từ DB\n3. Nếu chưa → gọi Claude API với prompt\n4. INSERT llm_feedback_records (source=llm)\n5. Nếu Claude fail → dùng template",
            "output": "HTTP 200: { main_error, correction_tip, example, encouragement, improvement_score, source }\nHTTP 404: ANALYSIS_NOT_FOUND",
        },
    ])

    make_control_sheet(wb.create_sheet(), controls=[
        {"screen": "Upload", "item": "* File WAV", "item_id": "file_audio", "type": "File Input", "max_len": "50MB", "mandatory": "Có", "validation": "Chỉ chấp nhận .wav, kích thước ≤ 50MB"},
        {"screen": "Upload", "item": "audio_id (ẩn)", "item_id": "hidden_audio_id", "type": "Hidden", "max_len": "36", "mandatory": "—", "validation": "UUID, trả về sau upload thành công"},
    ])

    make_notification_sheet(wb.create_sheet(), notifications=[
        ("ERR_INVALID_FORMAT",  "Lỗi",       "File không đúng định dạng. Chỉ chấp nhận WAV.", "", "400"),
        ("ERR_FILE_TOO_LARGE",  "Lỗi",       "File vượt quá giới hạn 50MB.", "", "400"),
        ("ERR_AUDIO_NOT_FOUND", "Lỗi",       "Không tìm thấy bản ghi âm.", "", "404"),
        ("ERR_NOT_COMPLETED",   "Lỗi",       "File âm thanh chưa được phân tích xong.", "", "400"),
        ("ERR_WORD_NOT_FOUND",  "Lỗi",       "Từ không có trong từ điển thanh điệu.", "", ""),
        ("INFO_PENDING",        "Thông tin",  "Đang xử lý, vui lòng chờ...", "", "200"),
        ("INFO_PITCH_QUEUED",   "Thông tin",  "Phân tích thanh điệu đã được xếp hàng.", "", "200"),
        ("SUC_UPLOAD_SYNC",     "Thành công", "Phân tích hoàn tất.", "", "200"),
        ("SUC_UPLOAD_ASYNC",    "Thành công", "File đã được tải lên. Đang xử lý trong nền.", "", "202"),
    ])

    make_api_sheet(wb.create_sheet(), apis=[
        ("1", "Upload âm thanh (đồng bộ)",       "POST", "/upload-audio",                              "Tải file WAV, phân tích ngay, trả kết quả",       "Có"),
        ("2", "Upload âm thanh (bất đồng bộ)",    "POST", "/upload-audio-async",                        "Tải file WAV, xếp hàng xử lý, trả audio_id",      "Có"),
        ("3", "Xem kết quả phân tích",            "GET",  "/analysis/{audio_id}",                       "Đặc trưng âm thanh: MFCC, F0, điểm, cấp độ",     "Có"),
        ("4", "Kích hoạt phân tích thanh điệu",   "POST", "/api/v1/pitch/analyze",                      "Xếp hàng phân tích pitch accent",                  "Có"),
        ("5", "Xem điểm tổng hợp",                "GET",  "/api/v1/pitch/{audio_id}/scoring",           "Điểm 4 thành phần (pitch/dolphin/fluency/ASR)",   "Có"),
        ("6", "Xem phân tích thanh điệu chi tiết","GET",  "/api/v1/pitch/{audio_id}/analysis",          "H/L pattern, mora errors, match_percent",          "Có"),
        ("7", "Xem phản hồi AI",                  "GET",  "/api/v1/pitch/{audio_id}/feedback",          "Nhận xét từ LLM: lỗi, gợi ý, ví dụ",             "Có"),
        ("8", "Xem trực quan hóa",                "GET",  "/api/v1/pitch/{analysis_id}/visualization",  "Waveform, F0 contour, mora timeline",              "Có"),
    ])

    make_request_sheet(wb.create_sheet(), api_requests=[
        {
            "api_name": "Upload âm thanh (đồng bộ)",
            "method": "POST",
            "url": "/upload-audio",
            "params": [
                ("H", "Authorization",       "Header",       "Có",   "Bearer <accessToken>",                    "Bearer eyJ..."),
                ("1", "file",                "File (WAV)",   "Có",   "File âm thanh định dạng WAV, ≤ 50MB",    "audio.wav"),
                ("2", "transcript",          "TEXT",         "Không", "Phiên âm sẵn có (bỏ qua ASR nếu có)",  "おはようございます"),
                ("3", "word_start_ms",       "FLOAT",        "Không", "Mốc thời gian bắt đầu từ (ms)",         "0.0"),
                ("4", "word_end_ms",         "FLOAT",        "Không", "Mốc thời gian kết thúc từ (ms)",        "5200.0"),
            ],
        },
        {
            "api_name": "Kích hoạt phân tích thanh điệu",
            "method": "POST",
            "url": "/api/v1/pitch/analyze",
            "params": [
                ("H", "Authorization", "Header",      "Có", "Bearer <accessToken>",              "Bearer eyJ..."),
                ("1", "audio_id",      "VARCHAR(36)", "Có", "UUID audio đã upload và COMPLETED", "550e8400-..."),
            ],
        },
        {
            "api_name": "Xem điểm tổng hợp",
            "method": "GET",
            "url": "/api/v1/pitch/{audio_id}/scoring",
            "params": [
                ("H", "Authorization", "Header",      "Có", "Bearer <accessToken>",  "Bearer eyJ..."),
                ("P", "audio_id",      "VARCHAR(36)", "Có", "UUID audio (path param)", "550e8400-..."),
            ],
        },
        {
            "api_name": "Xem phản hồi AI",
            "method": "GET",
            "url": "/api/v1/pitch/{audio_id}/feedback",
            "params": [
                ("H", "Authorization", "Header",      "Có", "Bearer <accessToken>",  "Bearer eyJ..."),
                ("P", "audio_id",      "VARCHAR(36)", "Có", "UUID audio (path param)", "550e8400-..."),
            ],
        },
    ])

    make_response_sheet(wb.create_sheet(), api_responses=[
        {
            "api_name": "Upload âm thanh (đồng bộ)",
            "method": "POST",
            "url": "/upload-audio",
            "fields": [
                ("1", "audio_id",    "VARCHAR(36)",  "UUID của bản ghi âm vừa tạo",       "550e8400-..."),
                ("2", "transcript",  "TEXT",         "Phiên âm từ Whisper ASR",            "おはようございます"),
                ("3", "duration",    "FLOAT",        "Thời lượng audio (giây)",            "5.2"),
                ("4", "language",    "VARCHAR(10)",  "Mã ngôn ngữ phát hiện",             "ja"),
                ("5", "features",    "Object",       "Đặc trưng âm thanh đã trích xuất",  ""),
                ("6", "features.f0_mean", "FLOAT",   "Tần số F0 trung bình (Hz)",         "240.5"),
                ("7", "features.voiced_ratio", "FLOAT", "Tỷ lệ khung có giọng nói",       "0.72"),
                ("8", "features.pause_ratio",  "FLOAT", "Tỷ lệ khoảng ngừng",            "0.15"),
                ("9", "score",       "FLOAT",        "Điểm tổng hợp (0–100)",             "78.5"),
                ("10","level",       "VARCHAR(5)",   "Cấp độ phân loại",                  "N4"),
            ],
        },
        {
            "api_name": "Xem điểm tổng hợp",
            "method": "GET",
            "url": "/api/v1/pitch/{audio_id}/scoring",
            "fields": [
                ("1", "audio_id",           "VARCHAR(36)", "UUID audio",                           "550e8400-..."),
                ("2", "total_score",        "FLOAT",       "Điểm tổng (0–100)",                   "82.1"),
                ("3", "components",         "Object",      "Chi tiết 4 thành phần",               ""),
                ("4", "components.pitch",   "Object",      "Thành phần pitch",                    ""),
                ("5", "  .score",           "FLOAT",       "Điểm thô (0–100)",                   "82.0"),
                ("6", "  .weight",          "FLOAT",       "Trọng số",                            "0.40"),
                ("7", "  .contribution",    "FLOAT",       "Đóng góp = score × weight",          "32.8"),
                ("8", "components.dolphin", "Object",      "Thành phần chất lượng giọng (30%)",  ""),
                ("9", "components.fluency", "Object",      "Thành phần trôi chảy (20%)",         ""),
                ("10","components.asr",     "Object",      "Thành phần ASR (10%)",               ""),
            ],
        },
        {
            "api_name": "Xem phân tích thanh điệu chi tiết",
            "method": "GET",
            "url": "/api/v1/pitch/{audio_id}/analysis",
            "fields": [
                ("1",  "word",                    "TEXT",         "Từ được phân tích",                          "おはよう"),
                ("2",  "reading",                 "TEXT",         "Cách đọc hiragana",                          "おはよう"),
                ("3",  "detected_accent_type",    "VARCHAR(20)",  "Loại thanh điệu phát hiện",                 "nakadaka"),
                ("4",  "expected_accent_type",    "VARCHAR(20)",  "Loại thanh điệu chuẩn",                     "heiban"),
                ("5",  "detected_hl_pattern",     "Array",        "Danh sách H/L phát hiện",                   "['L','H','L','H']"),
                ("6",  "expected_hl_pattern",     "Array",        "Danh sách H/L chuẩn",                       "['L','H','H','H']"),
                ("7",  "match_percent",           "FLOAT",        "Tỷ lệ khớp H/L (%)",                       "75.0"),
                ("8",  "pitch_score",             "FLOAT/null",   "Điểm thanh điệu (0–100)",                  "65.0"),
                ("9",  "mora_errors",             "Array",        "Danh sách mora sai",                        ""),
                ("10", "mora_errors[].mora",      "TEXT",         "Ký hiệu mora sai",                         "よ"),
                ("11", "mora_errors[].expected",  "VARCHAR(1)",   "H/L kỳ vọng",                              "H"),
                ("12", "mora_errors[].detected",  "VARCHAR(1)",   "H/L phát hiện được",                       "L"),
            ],
        },
        {
            "api_name": "Xem phản hồi AI",
            "method": "GET",
            "url": "/api/v1/pitch/{audio_id}/feedback",
            "fields": [
                ("1", "main_error",        "TEXT",        "Mô tả lỗi phát âm chính",              "Mora よ cần là H nhưng phát âm thành L"),
                ("2", "correction_tip",   "TEXT",        "Gợi ý cụ thể để sửa",                  "Nhấn mạnh vào mora よ"),
                ("3", "example",          "TEXT",        "Ví dụ pattern đúng",                    "L-H-H-H"),
                ("4", "encouragement",    "TEXT",        "Câu khích lệ",                          "Bạn đang tiến bộ rõ rệt!"),
                ("5", "improvement_score","INT",         "Điểm cải thiện so với lần trước (0–10)","5"),
                ("6", "source",           "VARCHAR(10)", "Nguồn: llm / template",                "llm"),
            ],
        },
    ])

    make_sql_sheet(wb.create_sheet(), sql_blocks=[
        {
            "function": "Upload âm thanh — Tạo bản ghi",
            "sql": (
                "-- Tạo bản ghi audio\n"
                "INSERT INTO audio_records\n"
                "  (id, user_id, file_path, transcript, duration, sample_rate,\n"
                "   language, status, created_at, lu_datetime)\n"
                "VALUES\n"
                "  (:uuid, :user_id, :minio_path, :transcript, :duration, :sample_rate,\n"
                "   :language, 'PENDING', NOW(), NOW());\n\n"
                "-- Cập nhật sau khi phân tích xong\n"
                "UPDATE audio_records\n"
                "SET status = 'COMPLETED', lu_datetime = NOW()\n"
                "WHERE id = :audio_id;"
            ),
        },
        {
            "function": "Lưu đặc trưng âm thanh",
            "sql": (
                "INSERT INTO feature_records\n"
                "  (id, audio_id, f0_mean, f0_std, f0_range,\n"
                "   voiced_ratio, pause_ratio, energy_variance,\n"
                "   raw_features_json, normalized_features_json,\n"
                "   score, level, created_at)\n"
                "VALUES\n"
                "  (:uuid, :audio_id, :f0_mean, :f0_std, :f0_range,\n"
                "   :voiced_ratio, :pause_ratio, :energy_variance,\n"
                "   :raw_json::jsonb, :norm_json::jsonb,\n"
                "   :score, :level, NOW());"
            ),
        },
        {
            "function": "Lưu kết quả phân tích thanh điệu",
            "sql": (
                "INSERT INTO pitch_analysis_records\n"
                "  (id, audio_id, word, reading_kana,\n"
                "   detected_accent_type, expected_accent_type,\n"
                "   detected_hl_pattern, expected_hl_pattern,\n"
                "   match_percent, pitch_score, skip_reason,\n"
                "   error_details_json, contour_data_json, mora_segments_json,\n"
                "   rule_results_json, created_at)\n"
                "VALUES\n"
                "  (:uuid, :audio_id, :word, :reading,\n"
                "   :detected_type, :expected_type,\n"
                "   :det_hl, :exp_hl,\n"
                "   :match_pct, :pitch_score, :skip_reason,\n"
                "   :errors::jsonb, :contour::jsonb, :mora::jsonb,\n"
                "   :rules::jsonb, NOW());"
            ),
        },
        {
            "function": "Xem điểm tổng hợp",
            "sql": (
                "SELECT sb.total_score, sb.weights_json, sb.components_json,\n"
                "       ar.transcript, ar.duration\n"
                "FROM scoring_breakdowns sb\n"
                "JOIN audio_records ar ON ar.id = sb.audio_id\n"
                "WHERE sb.audio_id = :audio_id\n"
                "ORDER BY sb.created_at DESC\n"
                "LIMIT 1;"
            ),
        },
        {
            "function": "Xem phản hồi AI",
            "sql": (
                "-- Lấy feedback đã có (nếu tồn tại)\n"
                "SELECT main_error, correction_tip, example,\n"
                "       encouragement, improvement_score, source\n"
                "FROM llm_feedback_records\n"
                "WHERE audio_id = :audio_id\n"
                "ORDER BY created_at DESC\n"
                "LIMIT 1;"
            ),
        },
        {
            "function": "Truy vấn từ điển thanh điệu",
            "sql": (
                "-- Tra thanh điệu từ điển (677 entries N5/N4)\n"
                "SELECT surface_form, reading_kana, accent_type,\n"
                "       drop_position, hl_pattern, mora_count\n"
                "FROM pitch_patterns\n"
                "WHERE surface_form = :word\n"
                "   OR reading_kana = :reading\n"
                "LIMIT 1;"
            ),
        },
    ])

    make_question_sheet(wb.create_sheet(), questions=[
        ("1", "Upload đồng bộ có cần giới hạn thời lượng audio không? (hiện không giới hạn)", "Backend Lead", "", "Chờ xác nhận"),
        ("2", "Có cần WebSocket để thông báo real-time khi async job hoàn tất không?", "Backend Lead", "", "Chờ xác nhận"),
        ("3", "Visualization có cần export PNG/SVG không hay chỉ trả JSON cho FE tự render?", "Frontend Lead", "", "Chờ xác nhận"),
        ("4", "Khi LLM feedback fail, template fallback có đủ để hiển thị cho người dùng không?", "Product Owner", "", "Chờ xác nhận"),
        ("5", "Cần thêm từ điển pitch_patterns cho N3, N2, N1 hay chỉ N5/N4 trong WS hiện tại?", "Product Owner", "", "Chờ xác nhận"),
    ])

    path = os.path.join(PROJECT_ROOT, "BD_DD_PhanTichPhatAm.xlsx")
    wb.save(path)
    print(f"✓ Đã tạo: {path}")
    return path


# ═══════════════════════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=== Tạo bộ tài liệu BD/DD — AI Speaking Analytics ===\n")
    p1 = build_id01()
    p2 = build_id02()
    p3 = build_id03()
    print(f"\n✅ Hoàn thành! 3 file đã được tạo tại {PROJECT_ROOT}:")
    for p in (p1, p2, p3):
        print(f"   {os.path.basename(p)}")
