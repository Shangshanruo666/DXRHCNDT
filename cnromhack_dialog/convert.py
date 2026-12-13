# -*- coding: utf-8 -*-
"""双向转换：lua <-> 可翻译文本。

可翻译文本（en/ 和 cn/ 下的 *.txt）格式：

    DIALOG_000, "--WARNING--
    FLOOR UNSTABLE. DO NOT GROUND-POUND UNDER ANY CIRCUMSTANCES!'"

    DIALOG_001, "Hey, you! ..."

即 `DIALOG_XXX, "<多行正文>"`，只留 id 和正文。a / lpp / x / y 都在
`table/<文件名>.txt` 里，build 时从那里取回（旧文件写成
`DIALOG_XXX, <a>, "..."` 也照样能读）。
"""

import re

from . import textutil
from .luaio import Entry

NL = chr(10)
QUOTE = '"'

LUA_PREFIX = "smlua_text_utils_dialog_replace"
ID_RE = re.compile(r'DIALOG_\d+')
SEPS = ",，:："          # 允许的逗号/冒号（含全角）


def parse_head(line):
    """把一行解析成块头，返回 (dialog_id, a, 剩余正文) 或 None。

    兼容这些写法：
        DIALOG_000, 1, "--WARNING--
        DIALOG_000, "--警告--
        DIALOG_000 : 1, "--警告--
        DIALOG_000, 1, 6, 30, 200, "--警告--
        smlua_text_utils_dialog_replace(DIALOG_000, 1, 6, 30, 200, "--警告--
    第一个数字当作 a，多余的参数忽略（lpp/x/y 由翻译表决定）。
    """
    s = line.strip()
    k = s.find(LUA_PREFIX)
    if k >= 0:
        s = s[k + len(LUA_PREFIX):].lstrip()
        if s.startswith("("):
            s = s[1:]
    m = ID_RE.match(s)
    if not m:
        return None
    did = m.group(0)
    s = s[m.end():]
    m = re.compile(r'\s*[' + SEPS + r']\s*').match(s)
    if not m:
        return None
    s = s[m.end():]
    nums = []
    while True:
        m = re.compile(r'(\d+)\s*[' + SEPS + r']').match(s)
        if not m:
            break
        nums.append(int(m.group(1)))
        s = s[m.end():].lstrip()
    a = nums[0] if nums else None
    if s.startswith(QUOTE):
        s = s[1:]
    return did, a, s


# ------------------------------------------------------------------ 导出
def entry_to_text(entry):
    """Entry -> 可翻译文本块（不含结尾空行）。"""
    logical = textutil.merge_lines(
        entry.body_lines, keep_comma=textutil.commas_keep_break(entry.dialog_id))
    head = '%s, "' % entry.dialog_id
    if not logical:
        return head + QUOTE
    body = NL.join(logical)
    return head + body + QUOTE


def export_blocks(entries):
    # 条目之间空一行，方便阅读和逐条翻译
    if not entries:
        return ""
    return (NL + NL).join(entry_to_text(e) for e in entries) + NL


def table_line(entry):
    """翻译表一行：DIALOG_000 : 1, 6, 30, 200"""
    return '%s : %d, %d, %d, %d' % (
        entry.dialog_id, entry.a, entry.lpp, entry.x, entry.y)


# ------------------------------------------------------------------ 导入
class Block(object):
    __slots__ = ('dialog_id', 'a', 'text', 'lineno')

    def __init__(self, dialog_id, a, text, lineno):
        self.dialog_id = dialog_id
        self.a = a
        self.text = text
        self.lineno = lineno

    def __repr__(self):
        return '<Block %s %d %r>' % (self.dialog_id, self.a, self.text[:30])


def parse_blocks(text):
    """解析可翻译文本，返回 Block 列表。

    语法：以 DIALOG_ 开头的行开启一个块，块内所有行（含换行）都属于正文，
    直到遇到下一个以 DIALOG_ 开头的行。首尾的引号会被剥掉。
    """
    lines = text.replace(chr(13), "").split(NL)
    blocks = []
    cur = None
    buf = []

    def finish():
        if cur is None:
            return
        body = NL.join(buf).strip(NL)
        # 只剥首尾引号，不 strip 空格（作者的手工居中排版靠行首空格表达）
        if body.startswith(QUOTE):
            body = body[1:]
        body = body.rstrip()
        if body.endswith(QUOTE):
            body = body[:-1]
        blocks.append(Block(cur[0], cur[1], body, cur[2]))

    for idx, line in enumerate(lines, 1):
        head = parse_head(line) if "DIALOG_" in line else None
        if head is not None:
            finish()
            cur = (head[0], head[1], idx)
            buf = [head[2]]
            continue
        if cur is not None:
            buf.append(line)
    finish()
    return blocks


def blocks_to_entries(blocks, template_by_id, page_lines=textutil.PAGE_LINES):
    """Block -> Entry（lpp 按实际折行结果重算）。

    template_by_id: DIALOG_XXX -> (a, x, y)（a 可为 None）；缺省用 (30, 200)。
    返回 (entries, warnings)，warnings 是 [(kind, id, 行文本, 宽度)]：
      kind = "wide"   行本身超过 8 全角（单词太长拆不动时才会出现）
      kind = "option" 选项行去掉 / 之后合计超过 6 全角
    """
    out = []
    warnings = []
    for b in blocks:
        lines = textutil.layout(b.text, page_lines)
        lpp = min(len(lines), 6) if lines else 1
        ta, x, y = template_by_id.get(b.dialog_id, (None, 30, 200))
        a = b.a if b.a is not None else (ta if ta is not None else 1)
        e = Entry("", b.dialog_id, a, lpp, x, y, lines, 0, 0)
        out.append(e)
        # `/X/X` 选项行：两个选项的字数必须能对上斜杠搭配表，否则 build 回退 //X//X
        for raw in b.text.split(NL):
            t = raw.strip()
            if not textutil.is_txt_option(t):
                continue
            parts = textutil.option_parts(t)
            if len(parts) != 2:
                warnings.append(("option_fmt", b.dialog_id, t,
                                 "%d 个选项" % len(parts)))
                continue
            pair = (textutil.option_units(parts[0]), textutil.option_units(parts[1]))
            if pair not in textutil.OPTION_SLASH:
                warnings.append(("option_fmt", b.dialog_id, t,
                                 "第一项 %d 字、第二项 %d 字" % pair))
        for ln in lines:
            if textutil.is_deco_line(ln) or textutil.is_decoration(ln):
                # 装饰行不折行，但整行宽度不能超过对话框（1.0）
                w = textutil.deco_width(ln)
                if w >= 1.0:
                    warnings.append(("deco", b.dialog_id, ln, w))
                continue
            if textutil.is_lua_option(ln) or textutil.is_txt_option(ln):
                w = textutil.option_w(ln)
                if w > textutil.OPTION_MAX_UNIT3:
                    warnings.append(("option", b.dialog_id, ln, w))
                continue
            w = textutil.text_w(ln)
            if w > textutil.MAX_UNIT3 and not ln.strip().startswith("/"):
                warnings.append(("wide", b.dialog_id, ln, w))
    return out, warnings

