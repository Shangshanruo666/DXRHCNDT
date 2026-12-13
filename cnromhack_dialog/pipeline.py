# -*- coding: utf-8 -*-
"""整个工作流：目录扫描、导出、回写、warn 报告。

目录约定（都相对工作目录）：
    dialog/   原始 lua          输入
    en/       导出的可翻译文本  输出  <lua文件名>.txt
    table/    翻译表            输出  <lua文件名>.txt
    cn/       用户汉化文本      输入  <lua文件名>.txt
    out/      生成的 lua        输出  <lua文件名>.lua
    warn/     非法字符报告      输出  <lua文件名>.txt（有问题才生成）

什么时候建目录：
    启动脚本         -> dialog/
    export           -> dialog/ en/ table/ cn/
    build            -> cn/ out/，出现警告时再建 warn/
    --init / init_all-> 全部
"""

import os

from . import convert, glyphs, luaio, textutil

DIR_DIALOG = "dialog"
DIR_EN = "en"
DIR_TABLE = "table"
DIR_CN = "cn"
DIR_OUT = "out"
DIR_WARN = "warn"

ALL_DIRS = (DIR_DIALOG, DIR_EN, DIR_TABLE, DIR_CN, DIR_OUT, DIR_WARN)


class Job(object):
    """一次文件转换的结果。"""

    def __init__(self, name):
        self.name = name
        self.ok = False
        self.messages = []
        self.warnings = []      # [(kind, dialog_id, line, width)]
        self.bad_chars = []     # [(dialog_id, ch, body_lines)]
        self.out_path = None

    def add(self, msg):
        self.messages.append(msg)

    def log(self):
        return "\n".join(self.messages)

    def bad_chars_for(self, dialog_id):
        return sorted(set(ch for did, ch, _b in self.bad_chars if did == dialog_id))


# ------------------------------------------------------------------ 工具
def dir_paths(root):
    """各子目录路径，不创建。"""
    return dict((name, os.path.join(root, name)) for name in ALL_DIRS)


def ensure_dirs(root, names):
    """只创建 names 里列出的子目录，返回 name -> 路径。"""
    out = {}
    for name in names:
        p = os.path.join(root, name)
        os.makedirs(p, exist_ok=True)
        out[name] = p
    return out


def ensure_dialog(root):
    """启动脚本时只建 dialog/。"""
    return ensure_dirs(root, (DIR_DIALOG,))[DIR_DIALOG]


def init_all(root):
    """一次性建好全部子目录（Android / 手动准备环境用）。"""
    return ensure_dirs(root, ALL_DIRS)


def _list(folder, ext):
    if not os.path.isdir(folder):
        return []
    return sorted(f for f in os.listdir(folder) if f.lower().endswith(ext))


def list_lua(folder):
    return _list(folder, ".lua")


def list_txt(folder):
    return _list(folder, ".txt")


def stem(filename):
    return os.path.splitext(os.path.basename(filename))[0]


def write_text(path, text, crlf=False):
    """写文本。crlf=True 时把 \\n 换成 \\r\\n（生成的 lua 与源文件保持一致）。"""
    if crlf:
        text = text.replace(chr(10), chr(13) + chr(10))
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


# ------------------------------------------------------------------ 正向
def export_lua(lua_path, en_path, table_path):
    """原始 lua -> 可翻译文本 + 翻译表。"""
    job = Job(stem(lua_path))
    lf = luaio.load_lua(lua_path)
    if not lf.entries:
        job.add("%s: 没找到 smlua_text_utils_dialog_replace 条目" % job.name)
        return job
    write_text(en_path, convert.export_blocks(lf.entries))
    write_text(table_path,
               "\n".join(convert.table_line(e) for e in lf.entries) + "\n")
    job.ok = True
    job.out_path = en_path
    job.add("%s: 导出 %d 条" % (job.name, len(lf.entries)))
    return job


def read_table(path):
    """读翻译表：`DIALOG_000 : 1, 6, 30, 200` -> {id: (a, lpp, x, y)}"""
    out = {}
    if not path or not os.path.isfile(path):
        return out
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            for sep in (":", "："):
                if sep in line:
                    head, tail = line.split(sep, 1)
                    break
            else:
                continue
            head = head.strip()
            nums = []
            for part in tail.replace("，", ",").split(","):
                part = part.strip()
                if part.lstrip("-").isdigit():
                    nums.append(int(part))
            if head.startswith("DIALOG_") and nums:
                out[head] = tuple(nums[:4])
    return out


# ------------------------------------------------------------------ 反向
def chinese_to_lua(txt_path, out_path, skeleton_lua=None, table_path=None,
                   crlf=None):
    """汉化文本 -> lua。

    skeleton_lua: 原始 lua，用于保留缩进、条目顺序与非条目代码。
    table_path:   翻译表，用于取回 a / x / y。
    crlf:         输出换行符；None 表示跟随 skeleton_lua（没有则用 CRLF）。
    """
    job = Job(stem(txt_path))
    with open(txt_path, "r", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    blocks = convert.parse_blocks(text)
    if not blocks:
        job.add("%s: 没找到 DIALOG_ 开头的条目" % job.name)
        return job

    src = None
    if skeleton_lua and os.path.isfile(skeleton_lua):
        src = luaio.load_lua(skeleton_lua)
    table = read_table(table_path)

    entries, warns = convert.blocks_to_entries(blocks, {}, textutil.PAGE_LINES)
    job.warnings = warns

    # 套回 a / x / y / 缩进
    src_entries = src.entries if src is not None else []
    by_id = {}
    for e in src_entries:
        by_id.setdefault(e.dialog_id, []).append(e)
    seen = {}
    for idx, ent in enumerate(entries):
        info = table.get(ent.dialog_id)
        if info and len(info) >= 4:
            ent.a, ent.x, ent.y = info[0], info[2], info[3]
        # 缩进：优先按 ID 找到原始条目（同 ID 多次出现时按出现顺序取）
        cand = by_id.get(ent.dialog_id) or []
        n = seen.get(ent.dialog_id, 0)
        if n < len(cand):
            o = cand[n]
            seen[ent.dialog_id] = n + 1
            ent.indent = o.indent
            ent.paren = o.paren
            ent.fn = o.fn
            if not (info and len(info) >= 4):
                ent.a, ent.x, ent.y = o.a, o.x, o.y
        elif idx < len(src_entries) and src_entries[idx].dialog_id == ent.dialog_id:
            o = src_entries[idx]
            ent.indent = o.indent
            ent.paren = o.paren
            ent.fn = o.fn
            if not (info and len(info) >= 4):
                ent.a, ent.x, ent.y = o.a, o.x, o.y
        else:
            ent.indent = ""

    if crlf is None:
        crlf = src.crlf if src is not None else True
    write_text(out_path, render_lua(entries, src), crlf=crlf)
    job.ok = True
    job.out_path = out_path
    job.add("%s: 生成 %d 条" % (job.name, len(entries)))
    if not table:
        job.add("%s: 没有翻译表，参数取自原始 lua" % job.name)

    # 非法字符检测
    gpath = glyphs.find_glyph_file(os.path.dirname(os.path.abspath(txt_path)))
    gtable = glyphs.GlyphTable(gpath)
    if gtable.chars:
        for ent in entries:
            bad = gtable.illegal_in("\n".join(ent.body_lines))
            for ch in bad:
                job.bad_chars.append((ent.dialog_id, ch, list(ent.body_lines)))
    return job


def render_lua(entries, src=None):
    """按原始文件的块顺序渲染；没有原始文件时顺序拼接。"""
    nl = chr(10)
    if src is not None:
        by_id = {}
        for e in entries:
            by_id.setdefault(e.dialog_id, []).append(e)
        used = {}
        out = []
        for kind, val in src.blocks:
            if kind == "raw":
                out.extend(val)
                continue
            key = val.dialog_id
            lst = by_id.get(key) or []
            n = used.get(key, 0)
            if n < len(lst):
                out.extend(luaio.render_entry(lst[n]))
                used[key] = n + 1
            else:
                out.extend(luaio.render_entry(val))
        extra = []
        for key, lst in by_id.items():
            for e in lst[used.get(key, 0):]:
                extra.extend(luaio.render_entry(e))
                extra.append("")
        if extra:
            if out and out[-1] != "":
                out.append("")
            out.extend(extra)
        while out and out[-1] == "":
            out.pop()
        return nl.join(out) + nl

    out = []
    for e in entries:
        out.extend(luaio.render_entry(e))
        out.append("")
    while out and out[-1] == "":
        out.pop()
    return nl.join(out) + nl


# ------------------------------------------------------------------ warn
CN_NUM = "零一二三四五六七八九十"


def write_warn_report(path, txt_name, jobs):
    """把非法字符 / 排版警告报告写进 warn/，返回是否真的写入了。"""
    lines = []
    title = "%s 转换警告报告" % txt_name
    lines.append(title)
    lines.append("=" * len(title))
    lines.append("")

    sec = [0]

    def head(text):
        sec[0] += 1
        lines.append("%s、%s" % (CN_NUM[sec[0]] if sec[0] <= 10
                                 else "第%d节" % sec[0], text))
        lines.append("")

    notes = []
    bodies = []
    layout = []
    kinds = set()
    for job in jobs:
        grouped = {}
        order = []
        for did, ch, body in job.bad_chars:
            if did not in grouped:
                grouped[did] = []
                order.append(did)
                bodies.append((did, body))
            if ch not in grouped[did]:
                grouped[did].append(ch)
        for did in order:
            chs = " ".join(glyphs.describe_char(c) for c in grouped[did])
            notes.append("  %s  条目 %s" % (job.name, did))
            notes.append("      非法字符：%s" % chs)
        for kind, did, ln, w in job.warnings:
            if kind == "deco":
                what = "装饰行宽度 %.2f，超过对话框宽度 1.00" % w
            elif kind == "option_fmt":
                what = "选项行字数无法分类（%s），已回退 //X//X" % w
            elif kind == "option":
                what = "选项行合计 %.2f 全角，超过 6（不含 /）" % (w / 3.0)
            else:
                what = "行宽 %.2f 全角，超过 8" % (w / 3.0)
            kinds.add(kind)
            layout.append("  %s  %s  %s" % (job.name, did, what))
            layout.append("      %s" % ln)

    if not notes and not layout:
        return False

    if notes:
        head("涉及条目与非法字符")
        lines.extend(notes)
        lines.append("")
        head("含非法字符的原文")
        seen = set()
        for did, body in bodies:
            if did in seen:
                continue
            seen.add(did)
            lines.append("  --- %s ---" % did)
            for ln in body:
                lines.append("  " + ln)
            lines.append("")
    if layout:
        head("排版警告（选项行过长 / 行超宽 / 装饰行过宽 / 选项斜杠回退）")
        lines.extend(layout)
        lines.append("")
    head("处理建议")
    if notes:
        lines.append("  非法字符不在 cn_glyphs.h 里，游戏内会显示为空白或乱码。")
        lines.append("  请把它们替换成字符表里已有的字形，或在 cn_glyphs.h 中补充。")
    if "option" in kinds or "wide" in kinds:
        lines.append("  选项行太长会把选项挤出对话框；行超宽通常是西文单词太长，")
        lines.append("  改用更短的译名或在该处手动换行。")
    if "deco" in kinds:
        lines.append("  装饰行（---中文--- / ★★★★中文★★★★）宽度按全角 2/17、")
        lines.append("  - 1/23、★☆ 2/27 累加，到 1 就会伸出对话框，去掉几个字符即可。")
    if "option_fmt" in kinds:
        lines.append("  选项行斜杠写法能自动分类的字数（全角，西文 3 个算 1 个）：")
        lines.append("      第一项 1 字：第二项 1~3 字 -> //X////X，第二项 4 字 -> //X///X")
        lines.append("      第一项 2 字：第二项 1~3 字 -> //X///X，第二项 4 字 -> //X//X")
        lines.append("      第一项 3 字：第二项 1~3 字 -> //X/X，  第二项 4 字 -> /X/X")
        lines.append("      第一项 4 字：第二项 1~3 字 -> /X/X")
        lines.append("  其余（两个都 4 字 / 任一项超过 4 字 / 选项数不是 2）会回退 //X//X。")
    write_text(path, "\n".join(lines) + "\n")
    return True


# ------------------------------------------------------------------ 批量
def run_export(root, progress=None):
    """dialog/ -> en/ + table/"""
    dirs = ensure_dirs(root, (DIR_DIALOG, DIR_EN, DIR_TABLE, DIR_CN))
    jobs = []
    names = list_lua(dirs[DIR_DIALOG])
    if not names:
        return jobs
    for i, name in enumerate(names):
        s = stem(name)
        if progress:
            progress(i, len(names), "导出 %s" % name)
        job = export_lua(
            os.path.join(dirs[DIR_DIALOG], name),
            os.path.join(dirs[DIR_EN], s + ".txt"),
            os.path.join(dirs[DIR_TABLE], s + ".txt"),
        )
        jobs.append(job)
    return jobs


def run_build(root, progress=None):
    """cn/ -> out/ (+ warn/)"""
    dirs = ensure_dirs(root, (DIR_CN, DIR_OUT))
    paths = dir_paths(root)
    jobs = []
    reports = []
    warn_dir = None
    names = list_txt(dirs[DIR_CN])
    if not names:
        return jobs, reports
    for i, name in enumerate(names):
        s = stem(name)
        if progress:
            progress(i, len(names), "生成 %s" % name)
        job = chinese_to_lua(
            os.path.join(dirs[DIR_CN], name),
            os.path.join(dirs[DIR_OUT], s + ".lua"),
            skeleton_lua=os.path.join(paths[DIR_DIALOG], s + ".lua"),
            table_path=os.path.join(paths[DIR_TABLE], s + ".txt"),
        )
        jobs.append(job)
        p = os.path.join(paths[DIR_WARN], s + ".txt")
        if job.bad_chars or job.warnings:
            if warn_dir is None:
                warn_dir = ensure_dirs(root, (DIR_WARN,))[DIR_WARN]
            p = os.path.join(warn_dir, s + ".txt")
            if write_warn_report(p, s, [job]):
                reports.append(p)
                job.add("%s: 警告报告 -> warn/%s.txt" % (job.name, s))
        elif os.path.isfile(p):
            # 上一次的报告已过期（这次没有问题了），删掉免得误导
            try:
                os.remove(p)
                job.add("%s: 已清除过期的 warn/%s.txt" % (job.name, s))
            except OSError:
                pass
    return jobs, reports
