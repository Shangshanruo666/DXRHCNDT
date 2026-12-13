# -*- coding: utf-8 -*-
# lua 解析 / 生成
#
# 原始格式（两种写法都支持）：
#   smlua_text_utils_dialog_replace(DIALOG_000, 1, 6, 30, 200, "--WARNING--\
#   FLOOR UNSTABLE. DO NOT\
#   ANY CIRCUMSTANCES!'")
#
#   smlua_text_utils_dialog_replace(DIALOG_000,1,6,30,200, ("--WARNING--\
#   FLOOR UNSTABLE.\
#   ANY CIRCUMSTANCES!"))
#
# 续行符是行尾反斜杠；最后一行以 引号（+ 包裹用的右括号）+ 右括号 结束。

import re

BS = chr(92)
QUOTE = '"'

# 函数名可以是别名：`local DEFINE_DIALOG = smlua_text_utils_dialog_replace`
# 之后写成 `DEFINE_DIALOG(DIALOG_000, ...)` 也认；写回时沿用原来的名字。
START_RE = re.compile(
    '^(?P<ind>[ \\t]*)(?P<fn>[A-Za-z_][A-Za-z0-9_.]*)\\('
    '(?P<id>DIALOG_\\d+)\\s*,\\s*(?P<a>\\d+)\\s*,\\s*(?P<lpp>\\d+)\\s*,'
    '\\s*(?P<x>\\d+)\\s*,\\s*(?P<y>\\d+)\\s*,\\s*(?P<paren>\\(?)\\s*"'
)


class Entry(object):
    """一条 dialog_replace 调用。"""

    __slots__ = ('indent', 'dialog_id', 'a', 'lpp', 'x', 'y',
                 'body_lines', 'start_lineno', 'end_lineno', 'crlf', 'paren',
                 'fn')

    def __init__(self, indent, dialog_id, a, lpp, x, y, body_lines,
                 start_lineno, end_lineno):
        self.indent = indent
        self.dialog_id = dialog_id
        self.a = a
        self.lpp = lpp
        self.x = x
        self.y = y
        self.body_lines = body_lines
        self.start_lineno = start_lineno
        self.end_lineno = end_lineno
        self.crlf = False
        self.paren = False
        self.fn = 'smlua_text_utils_dialog_replace'

    @property
    def params(self):
        return (self.dialog_id, self.a, self.lpp, self.x, self.y)

    @property
    def text(self):
        """原始正文（保留作者换行，行尾空白已去掉）。"""
        return chr(10).join(self.body_lines)

    def __repr__(self):
        return '<Entry %s %s>' % (self.dialog_id, self.params[1:])


class LuaFile(object):
    def __init__(self, path, text, crlf):
        self.path = path
        self.text = text
        self.crlf = crlf
        self.lines = text.split(chr(10))
        self.entries = []
        # blocks: ('raw', [lines]) 或 ('entry', Entry)
        self.blocks = []

    def raw_text(self):
        out = []
        for kind, val in self.blocks:
            if kind == 'raw':
                out.extend(val)
            else:
                out.extend(render_entry(val))
        text = chr(10).join(out)
        if self.crlf:
            text = text.replace(chr(10), chr(13) + chr(10))
        return text


def split_trailing(line, suffix):
    """若 line 以 suffix 结尾则去掉，返回 (去掉后缀的行, 是否命中)。"""
    if line.endswith(suffix):
        return line[:-len(suffix)], True
    return line, False


def parse_lua(path, text, crlf=False):
    lf = LuaFile(path, text, crlf)
    lines = lf.lines
    i = 0
    raw_buf = []
    while i < len(lines):
        m = START_RE.match(lines[i])
        if not m:
            raw_buf.append(lines[i])
            i += 1
            continue
        start = i
        body = []
        cur = lines[i][m.end():]
        while True:
            if cur.endswith(BS):
                body.append(cur[:-1])
                i += 1
                cur = lines[i]
                continue
            break
        # 尾行以 右引号（+ 包裹右括号）+ 右括号 结尾
        if cur.endswith(QUOTE + '))'):
            tail = cur[:-3]
        elif cur.endswith(QUOTE + ')'):
            tail = cur[:-2]
        elif cur.endswith(')'):
            tail = cur[:-1]
            if tail.endswith(QUOTE):
                tail = tail[:-1]
        else:
            tail = cur
        body.append(tail)
        entry = Entry(m.group('ind'), m.group('id'), int(m.group('a')),
                      int(m.group('lpp')), int(m.group('x')), int(m.group('y')),
                      body, start, i)
        entry.crlf = crlf
        entry.paren = bool(m.group('paren'))
        entry.fn = m.group('fn')
        if raw_buf:
            lf.blocks.append(('raw', raw_buf))
            raw_buf = []
        lf.blocks.append(('entry', entry))
        lf.entries.append(entry)
        i += 1
    if raw_buf:
        lf.blocks.append(('raw', raw_buf))
    return lf


def load_lua(path):
    with open(path, 'rb') as f:
        raw = f.read()
    crlf = b'\r\n' in raw
    if raw.startswith(b'\xef\xbb\xbf'):
        raw = raw[3:]
    text = raw.decode('utf-8', errors='replace')
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    return parse_lua(path, text, crlf)


def render_entry(entry):
    """把 Entry 渲染成 lua 行列表（换行符由调用方统一处理）。"""
    out = []
    op = '(' if entry.paren else ''
    close = '))' if entry.paren else ')'
    head = '%s%s(%s, %d, %d, %d, %d, %s"%s' % (
        entry.indent, entry.fn, entry.dialog_id, entry.a, entry.lpp,
        entry.x, entry.y, op,
        entry.body_lines[0] if entry.body_lines else '')
    if len(entry.body_lines) <= 1:
        out.append(head + QUOTE + close)
        return out
    out.append(head + BS)
    for ln in entry.body_lines[1:-1]:
        out.append(ln + BS)
    out.append(entry.body_lines[-1] + QUOTE + close)
    return out
