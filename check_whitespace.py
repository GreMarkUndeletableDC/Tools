#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
检查文件中的空白字符是否全部为空格（space, U+0020），支持彩色输出、自动修复、
多个输入、目录扫描与通配符。

用法:
    python check_whitespace.py <输入...> [选项]

输入可以是:
    - 文件路径        python check_whitespace.py src/a.py
    - 目录路径        python check_whitespace.py src
    - 通配符模式      python check_whitespace.py "src/**/*.py" "*.txt"

选项:
    --fix               自动修复：将制表符替换为空格并写回文件
    --tab-width N       制表符宽度（默认 4，配合 --fix 使用）
    --all               检查所有非空格空白字符（默认仅检查制表符）
    --no-align          修复时每个制表符固定替换为 N 个空格（默认按制表位对齐）
    --no-recursive      目录只扫描顶层文件（默认递归扫描所有子目录）
    --no-color          禁用彩色输出

退出码:
    0 - 所有输入中的空白全部是空格
    1 - 存在非空格的空白字符（如制表符等）
    2 - 参数错误
"""

import glob
import os
import sys
from collections import defaultdict
from pathlib import Path

# 所有可能出现在文本中的空白字符（除了普通空格）
NON_SPACE_WHITESPACE = {
    "\t": "制表符 (TAB)",
    "\f": "换页符 (FF)",
    "\v": "垂直制表符 (VT)",
    "\x1c": "文件分隔符 (FS)",
    "\x1d": "组分隔符 (GS)",
    "\x1e": "记录分隔符 (RS)",
    "\x1f": "单元分隔符 (US)",
    "\x85": "下一行 (NEL)",
    "\xa0": "不换行空格 (NBSP)",
    "\u1680": "奥甘文空格",
    "\u2000": "EN QUAD",
    "\u2001": "EM QUAD",
    "\u2002": "EN SPACE",
    "\u2003": "EM SPACE",
    "\u2004": "THREE-PER-EM SPACE",
    "\u2005": "FOUR-PER-EM SPACE",
    "\u2006": "SIX-PER-EM SPACE",
    "\u2007": "图元空格",
    "\u2008": "标点空格",
    "\u2009": "窄空格 (THIN SPACE)",
    "\u200a": "Hair SPACE",
    "\u2028": "行分隔符 (LS)",
    "\u2029": "段分隔符 (PS)",
    "\u202f": "窄不换行空格",
    "\u205f": "数学窄空格",
    "\u3000": "全角空格 (IDEOGRAPHIC SPACE)",
}

# ---- 彩色输出 ----
class _Color:
    RED = "\033[91m"
    YELLOW = "\033[93m"
    GREEN = "\033[92m"
    CYAN = "\033[96m"
    BOLD = "\033[1m"
    RESET = "\033[0m"


use_color = True


def _enable_ansi_windows() -> None:
    """在 Windows 控制台上启用 ANSI 转义序列（VT 处理）。"""
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


def paint(text: str, color: str) -> str:
    if use_color:
        return f"{color}{text}{_Color.RESET}"
    return text


def _to_console(s: str) -> str:
    """将字符串转换为可安全输出到当前控制台编码的文本（不可编码字符替换为 ?）。"""
    enc = sys.stdout.encoding or "utf-8"
    try:
        return s.encode(enc, errors="replace").decode(enc)
    except Exception:
        return s


def _disp_width(ch: str) -> int:
    """估算字符在等宽终端中的显示列数（CJK 全角字符按 2 列计，近似 wcwidth）。"""
    o = ord(ch)
    if (
        0x1100 <= o <= 0x115F
        or 0x2E80 <= o <= 0xA4CF
        or 0xAC00 <= o <= 0xD7A3
        or 0xF900 <= o <= 0xFAFF
        or 0xFE30 <= o <= 0xFE4F
        or 0xFF00 <= o <= 0xFF60
        or 0xFFE0 <= o <= 0xFFE6
        or 0x20000 <= o <= 0x3FFFD
    ):
        return 2
    return 1


def read_file(path: Path):
    """读取文件，返回 (内容, 编码)。

    编码用于写回时保持 BOM 状态：原文件有 BOM 则返回 "utf-8-sig"（写回保留 BOM），
    无 BOM 则返回 "utf-8"（写回不添加 BOM）。
    """
    data = path.read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        try:
            return data.decode(), None
        except Exception as exc:
            raise ValueError(f"无法解码文件内容: {exc}") from exc


def find_problems(content: str, check_all: bool = False):
    """返回问题列表 [(行号, 列号, 字符, 整行内容), ...]

    check_all 为 False（默认）时仅检查制表符；为 True 时检查所有非空格空白字符。
    """
    problems = []
    for line_no, line in enumerate(content.splitlines(), start=1):
        for col, ch in enumerate(line, start=1):
            if ch == "\t" or (check_all and ch.isspace() and ch != " "):
                problems.append((line_no, col, ch, line))
    return problems


def render_char(ch: str) -> str:
    """将非空格空白字符渲染为可见标记（制表符 →、其他空白 ·）。"""
    if ch == "\t":
        return "→"
    if ch == " ":
        return " "
    return "·"


def print_problems(problems) -> int:
    """彩色打印问题详情（含错误行内容与指示符），返回问题总数。"""
    if not problems:
        return 0

    by_line = defaultdict(list)
    for p in problems:
        by_line[p[0]].append(p)

    total = len(problems)
    for line_no in sorted(by_line):
        line_problems = by_line[line_no]
        line = line_problems[0][3]
        print(paint(f"第 {line_no} 行: 发现 {len(line_problems)} 处非空格空白字符", _Color.BOLD))

        bad_cols = set()
        by_char = defaultdict(list)
        for _ln, col, ch, _line in line_problems:
            bad_cols.add(col)
            by_char[ch].append(col)

        # 按空白字符类型分组，同一类型合并列号
        for ch, cols in by_char.items():
            name = NON_SPACE_WHITESPACE.get(ch, f"{ch!r}")
            col_str = ", ".join(str(c) for c in sorted(cols))
            print(paint(f"  {name} ({ch!r}): {col_str}", _Color.YELLOW))

        # 整行内容，突出显示所有问题字符（同时记录每个字符的显示宽度）
        visible = []
        for i, c in enumerate(line):
            if (i + 1) in bad_cols:
                visible.append((paint(render_char(c), _Color.RED), 1))
            else:
                visible.append((c, _disp_width(c)))

        content_line = "".join(v for v, _ in visible)
        print(f'  {paint("内容", _Color.CYAN)}: "{_to_console(content_line)}"')

        # 按显示宽度生成 ^ 指示符，保证与内容逐列对齐
        caret = "".join(
            ("^" if (i + 1) in bad_cols else " ") * w
            for i, (_, w) in enumerate(visible)
        )
        # 内容前缀 "  内容: \"" 比位置前缀 "  位置: " 多一个引号，补一个空格对齐
        content_prefix = "  " + "内容" + ': "'
        pos_prefix = "  " + "位置" + ": "
        pad = " " * (len(content_prefix) - len(pos_prefix))
        print(f'  {paint("位置", _Color.CYAN)}: {pad}{_to_console(caret)}')

    return total


def fix_tabs(content: str, tab_width: int, align: bool = True):
    """将制表符替换为空格（保持行尾不变）。返回 (新内容, 替换数量)。

    align=True（默认）：按制表位对齐，每个制表符推进到下一个 tab_width 的倍数列，
    与编辑器行为一致——等效空格数取决于当前列位置，而非固定为 tab_width。
    align=False：每个制表符固定替换为 tab_width 个空格。
    """
    count = 0
    new_lines = []
    for line in content.splitlines(keepends=True):
        body, trailing = line, ""
        if line.endswith("\r\n"):
            body, trailing = line[:-2], "\r\n"
        elif line.endswith("\n"):
            body, trailing = line[:-1], "\n"
        elif line.endswith("\r"):
            body, trailing = line[:-1], "\r"

        if "\t" not in body:
            new_lines.append(body + trailing)
            continue

        if not align:
            count += body.count("\t")
            new_lines.append(body.replace("\t", " " * tab_width) + trailing)
            continue

        # 制表位对齐：按显示列推进到下一个 tab_width 的倍数
        out = []
        col = 0  # 当前显示列（0 基）
        for ch in body:
            if ch == "\t":
                count += 1
                step = tab_width - (col % tab_width)
                out.append(" " * step)
                col += step
            else:
                out.append(ch)
                col += _disp_width(ch)
        new_lines.append("".join(out) + trailing)
    return "".join(new_lines), count


def expand_inputs(inputs, recursive):
    """将输入（文件 / 目录 / 通配符）展开为去重、排序后的文件路径列表。"""
    files = set()

    def add(path_str):
        if os.path.isfile(path_str):
            files.add(os.path.normpath(path_str))

    for item in inputs:
        # 通配符模式
        if any(ch in item for ch in "*?["):
            matches = glob.glob(item, recursive=True)
            if not matches:
                print(f"警告: 通配符未匹配任何文件: {item}")
            for m in matches:
                add(m)
            continue

        p = Path(item)
        if p.is_file():
            add(item)
        elif p.is_dir():
            iterator = p.rglob("*") if recursive else p.glob("*")
            found = False
            for f in iterator:
                if f.is_file():
                    add(str(f))
                    found = True
            if not found:
                print(f"警告: 目录中未找到文件: {item}")
        else:
            print(f"警告: 输入不存在: {item}")

    return sorted(files)


def process_file(file_path, fix, tab_width, check_all=False, align=True):
    """处理单个文件。返回 (剩余问题数, 修复制表符数, 状态)。"""
    status = "ok"
    path = Path(file_path)

    try:
        content, encoding = read_file(path)
    except Exception as exc:
        print(paint(f"[错误] {file_path}: 无法读取 - {exc}", _Color.RED))
        return 1, 0, "error"

    # 二进制检测：内容包含 NUL 字节则跳过
    if "\x00" in content:
        print(f"[跳过] {file_path}: 疑似二进制文件")
        return 0, 0, "skip"

    problems = find_problems(content, check_all)
    total = len(problems)
    if total == 0:
        print(paint(f"[通过] {file_path}", _Color.GREEN))
        return 0, 0, "ok"

    unit = "非空格空白字符" if check_all else "制表符"
    print(paint(f"[问题] {file_path}: {total} 处{unit}", _Color.BOLD))
    print_problems(problems)

    if not fix:
        return total, 0, "ok"

    fixed_content, fixed_count = fix_tabs(content, tab_width, align)
    if fixed_count == 0:
        print(paint("  无可修复的制表符（残留为非制表符空白，需手动处理）。", _Color.YELLOW))
        return total, 0, "ok"

    try:
        # 用二进制写入，避免 Windows 文本模式下把 \n 翻译成 \r\n，
        # 从而严格保留原始文件的行尾
        if encoding:
            path.write_bytes(fixed_content.encode(encoding))
        else:
            path.write_bytes(fixed_content.encode())
    except Exception as exc:
        print(paint(f"  错误: 写入文件失败: {exc}", _Color.RED))
        return total, 0, "error"

    mode_desc = "按制表位对齐" if align else f"每处 {tab_width} 个空格"
    print(paint(f"  已修复: 替换 {fixed_count} 个制表符（{mode_desc}）。", _Color.GREEN))

    remaining = find_problems(fixed_content, check_all)
    if remaining:
        print(paint(f"  修复后仍残留 {len(remaining)} 处非制表符空白。", _Color.YELLOW))
        return len(remaining), fixed_count, "ok"

    print(paint("  修复完成: 该文件空白全部为空格。", _Color.GREEN))
    return 0, fixed_count, "ok"


def main() -> None:
    global use_color

    # 手动解析命令行参数
    args = sys.argv[1:]
    inputs = []
    fix = False
    tab_width = 4
    recursive = True
    no_color = False
    check_all = False
    align = True

    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--fix":
            fix = True
        elif arg == "--all":
            check_all = True
        elif arg == "--no-align":
            align = False
        elif arg == "--no-color":
            no_color = True
        elif arg == "--no-recursive":
            recursive = False
        elif arg == "--tab-width":
            i += 1
            if i >= len(args):
                print("错误: --tab-width 缺少数值")
                sys.exit(2)
            try:
                tab_width = int(args[i])
            except ValueError:
                print(f"错误: --tab-width 需要整数，得到: {args[i]!r}")
                sys.exit(2)
            if tab_width < 1:
                print("错误: --tab-width 必须大于 0")
                sys.exit(2)
        elif arg in ("-h", "--help"):
            print(__doc__)
            sys.exit(0)
        elif arg.startswith("-"):
            print(f"错误: 未知选项: {arg}")
            sys.exit(2)
        else:
            inputs.append(arg)
        i += 1

    if not inputs:
        print("用法: python check_whitespace.py <输入...> [--fix] [--tab-width N] [--all] [--no-align] [--no-recursive] [--no-color]")
        sys.exit(2)

    use_color = (not no_color) and sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
    if use_color:
        _enable_ansi_windows()

    files = expand_inputs(inputs, recursive)
    if not files:
        print(paint("错误: 没有找到任何可检查的文件。", _Color.RED))
        sys.exit(2)

    total_problems = 0
    total_fixed = 0
    passed = 0
    skipped = 0
    for f in files:
        problems, fixed, status = process_file(f, fix, tab_width, check_all, align)
        total_problems += problems
        total_fixed += fixed
        if status == "skip":
            skipped += 1
        elif problems == 0:
            passed += 1

    checked = len(files) - skipped
    print()
    if total_problems == 0:
        print(paint(f"汇总: 共检查 {checked} 个文件，全部通过。", _Color.GREEN))
        if total_fixed:
            print(paint(f"      共修复 {total_fixed} 个制表符。", _Color.GREEN))
        if skipped:
            print(f"      跳过 {skipped} 个二进制/不可读文件。")
        sys.exit(0)

    unit = "制表符" if not check_all else "非空格空白"
    print(
        paint(
            f"汇总: 共检查 {checked} 个文件，{passed} 个通过，{checked - passed} 个存在问题，"
            f"共 {total_problems} 处{unit}。",
            _Color.RED,
        )
    )
    if total_fixed:
        print(paint(f"      已修复 {total_fixed} 个制表符。", _Color.GREEN))
    if skipped:
        print(f"      跳过 {skipped} 个二进制/不可读文件。")
    if not fix:
        print("提示: 使用 --fix 可将制表符自动替换为空格。")
    sys.exit(1)


if __name__ == "__main__":
    main()
