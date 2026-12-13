# -*- coding: utf-8 -*-
"""文本度量 + 中文折行规则。

宽度单位 unit3：1 个全角字符 = 3，1 个西文字符 = 1
（即「3 个西文字符算一个全角字符」）。

规则：
  * 一行最多 8 个全角字符（24 unit3）
  * 每页第 6 行（页末行）最多 7 个全角字符（21 unit3）
  * 整个条目的最后一行不受页末 7 字限制
  * 先按 8 全角分行；超过一页（6 行）才按页末 7 字重排一次
  * 避头标点不落行首、避尾标点不落行尾
  * 西文单词不可拆分，放不下就整词挪到下一行
  * 破折号、省略号、颜文字（“:)”“:P”“xD”等）不可拆
  * 用户原文里的换行优先级最高
"""

import re
import unicodedata

NL = chr(10)

FULL = 3
MAX_UNIT3 = 8 * FULL          # 一行上限
PAGE_LAST_UNIT3 = 7 * FULL    # 页末行上限
PAGE_LINES = 6                # 每页行数
OPTION_MAX_UNIT3 = 6 * FULL   # 选项行（不含 /）合计上限

# 按全角处理的符号（East Asian Width 为 Ambiguous 的常见中文符号）
FULL_AMBIG = set("—…‥★☆※→←↑↓●○◆◇■□▲△▼▽·±×÷§¶†‡")

# 避头：不能出现在行首
NO_START = set("，。！？、：；）】》」』〕〉】”’…—～·%‰℃°!?,.;:)]}")
# 避尾：不能出现在行尾
NO_END = set("（【《「『〔〈“‘([{")

# 不可拆分的组合标点
COMBOS = ("——", "……", "--")

# 西文单词内允许的字符
WORD_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789[]{}_'-+#&@$^~|=*/<>")

# 允许跟在冒号后的颜文字字符
EMO_CHARS = set(")(PpDdOo3/|*+]-")

# 选项行：lua 里是 `//XX//XXX` / `//XX////XXX`，导出的文本里统一写成 `/XX/XXX`
# 判定条件：以 / 开头、至少**两段**斜杠（首段 + 分隔段），且不是缩进标记。
# 只有一段斜杠的行（`/// Cloudy Maze`、`//(Closed)`、`//提示`、`/--标签`）
# 一律视为缩进 / 标签行，原样保留斜杠串。
OPTION_LUA_RE = re.compile(r"^//[^/\s]")     # lua 一侧：双斜杠开头
OPTION_TXT_RE = re.compile(r"^/{1,2}[^/\s]")  # 文本一侧：单斜杠开头
# `/// Cloudy Maze`、`//// Underground Lake` 是缩进标记，不是选项行
INDENT_RE = re.compile(r"^/{3,}")
SLASH_RUN_RE = re.compile(r"/+")

# 换行前最后一个字符落在这里 → 判为作者有意换行，导出时保留换行
# 句末标点才保留换行；逗号（, ，）不算句子结束，会被拼回一段
BREAK_TAIL = set(".!?;:-。！？；：、…—」』”’）】》")
# 例外条目里只有全角逗号算「作者有意换行」，半角逗号仍按普通规则拼回
COMMA_TAIL = set("，")
# 行尾分页标记：`1 of 5`、`Page 5 of 10`、`(2 of 3)` 这类，后面的换行必须保留
PAGE_MARK_RE = re.compile(r"\d{1,3}\s+of\s+\d{1,3}[)\]\.]?$", re.IGNORECASE)
# 这些条目豁免逗号规则（20 = 公主的信）
COMMA_KEEP_DIGITS = frozenset((20,))


def commas_keep_break(dialog_id):
    """这个条目的逗号是否保留换行（DIALOG_020 / DIALOG_20 都算）。"""
    m = re.search(r"(\d+)$", dialog_id or "")
    return bool(m) and int(m.group(1)) in COMMA_KEEP_DIGITS


# 「Frauber - xxx」这种孤立符号，合并时要保留它后面的空格
LOOSE_SYMS = set("-–—~/^&+=|")


def char_w(ch):
    """单字符宽度（unit3）。"""
    if unicodedata.combining(ch):
        return 0
    if ch in FULL_AMBIG:
        return FULL
    return FULL if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def text_w(s):
    return sum(char_w(c) for c in s)


class Token(object):
    __slots__ = ("text", "w", "kind")

    def __init__(self, text, w, kind):
        self.text = text
        self.w = w
        self.kind = kind      # word / sp / char / emo

    def __repr__(self):
        return "Token(%r,%d,%s)" % (self.text, self.w, self.kind)


# 颜文字：:) :( :(( :))) :D ;P :'( >:( xD xDD O_O ^_^ T_T >_< =_= 之类。
# 规则：可选的前缀 >/<，眼睛 : 或 ;，可选鼻子 -/'，后面跟任意组合的“嘴”字符；
# 再加上整词型的 xD / O_O / ^_^ / T_T / >_< / =_= / '-'
EMO_RE = re.compile(
    r"(?:"
    r"[<>]?[:;][-']?[)(\[\]dDpPoO03/\\|*+<>]+"
    r"|[xX][dD]+"
    r"|[Oo]_[Oo]|[Oo]_o"
    r"|\^_?\^"
    r"|[tT]_[tT]"
    r"|>_<|=_=|'-'"
    r")")


def tokenize(s):
    """切成不可再分的原子 token。西文单词整词一个 token，不会从中间断。"""
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c in (" ", chr(9)):
            j = i + 1
            while j < n and s[j] in (" ", chr(9)):
                j += 1
            out.append(Token(" ", 1, "sp"))
            i = j
            continue
        hit = None
        for cb in COMBOS:
            if s.startswith(cb, i):
                hit = cb
                break
        if hit:
            out.append(Token(hit, text_w(hit), "char"))
            i += len(hit)
            continue
        m = EMO_RE.match(s, i)
        if m:
            t = m.group(0)
            out.append(Token(t, text_w(t), "emo"))
            i = m.end()
            continue
        if c in WORD_CHARS:
            j = i + 1
            while j < n and s[j] in WORD_CHARS:
                j += 1
            t = s[i:j]
            out.append(Token(t, len(t), "word"))
            i = j
            continue
        out.append(Token(c, char_w(c), "char"))
        i += 1
    return out


def is_no_start(tok):
    return tok.kind == "char" and tok.text[:1] in NO_START


def is_no_end(tok):
    return tok.kind == "char" and tok.text[-1:] in NO_END


def cap_for_line(idx, page_lines=PAGE_LINES, page_rule=True, exempt=-1):
    """第 idx 行（0 起）的宽度上限。"""
    if idx == exempt or not page_rule:
        return MAX_UNIT3
    if (idx + 1) % page_lines == 0:
        return PAGE_LAST_UNIT3
    return MAX_UNIT3


def is_marker(s):
    """--WARNING-- 之类的独立标记。"""
    t = s.strip()
    return len(t) >= 4 and t.startswith("--") and t.endswith("--")


def is_standalone(s):
    """自带前缀的行：选项行、标签行、缩进标记行。

    这类行是排版/标签语义，导出时独占一行，折行时原样输出。
    """
    t = s.strip()
    return t.startswith("/") or t.startswith("--")


def is_label(s):
    """`--小屋主人` 这类以两个连字符开头的标签行（区别于 `--WARNING--` 标记）。"""
    t = (s or "").strip()
    return t.startswith("--") and not is_marker(t)


# 「键：值」式的短标签行，如 `Circle: Shelter`、`Red Circle: Elevator 2`、`右：工作电梯`
# 键只允许：1 个西文词，或 2 个首字母大写的西文词，或 1~2 个汉字。
# 这样 `Take my advice: When you`、`关的玩法了：走通`、`了。:P` 都不会误判。
LABEL_RE = re.compile(
    r"^(?:"
    r"[A-Za-z][A-Za-z0-9.'\-]*(?:\s[A-Z][A-Za-z0-9.'\-]*)?"
    r"|[\u4e00-\u9fff]{1,2}"
    r")[:：]\s*\S"
)


def is_label_line(s):
    """短小的「键：值」行 —— 列表项，导出时应各自独占一行。

    只认「一整行就是 `键：值`」且宽度不超过一行的情况；
    `Take my advice: When you` 这种句中冒号不算（键里有空格）。
    """
    t = (s or "").strip()
    if not t or text_w(t) > MAX_UNIT3:
        return False
    return bool(LABEL_RE.match(t))


def split_marker(s):
    """把 `--警告--水管目前不安全` 拆成 (`--警告--`, `水管目前不安全`)。

    没有独立标记（如 `--小屋主人`）时返回 `("", s)`。
    """
    t = (s or "").strip()
    if not t.startswith("--"):
        return "", t
    end = t.find("--", 2)
    if end < 0:
        return "", t
    return t[:end + 2], t[end + 2:].strip()


def is_decoration(s):
    """整行由同一个非字母数字符号重复构成（如 ★★★★★）。"""
    t = s.strip()
    if len(t) < 3:
        return False
    return all(ch == t[0] for ch in t) and not t[0].isalnum()


STAR_MAX = 13


def is_star_line(s):
    """整行都是 ★（原版用来做分隔装饰）。"""
    t = (s or "").strip()
    return bool(t) and all(ch == "★" for ch in t)


# `--WARNING--`、`-小红帽-`、`---标题---`：被破折号夹住的一段话
DASH_WRAP_RE = re.compile(r"^-{1,3}[^-\s](?:.*[^-\s])?-{1,3}$")
# 装饰行：首尾都是破折号或星号（`---中文---`、`★★★★中文★★★★`）
DECO_EDGE = "-★☆"


def is_dash_wrapped(s):
    """整行就是 `-XXX-` / `--XXX--` / `---XXX---`。"""
    return bool(DASH_WRAP_RE.match((s or "").strip()))


# 列表编号：`1.`、`S1-`、`(1)`、`一、`、`One.`、`First`、`第一` 都算一项的开头
# （圈号游戏里显示不了，不算）
LIST_MARK_RE = re.compile(
    r"(?:"
    r"[A-Za-z]?\d{1,3}[.)]\s+\S"
    r"|[A-Za-z]?\d{1,3}[、．,，:：\-]\s*\S"
    r"|[（(]\d{1,3}[)）]\s*\S"
    r"|[一二三四五六七八九十百]+[、.．)）:：\-]\s*\S"
    r"|(?:One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten)[.):、]\s*\S"
    r"|(?:First|Second|Third|Fourth|Fifth|Sixth|Seventh|Eighth|Ninth|Tenth)\b"
    r"|第[一二三四五六七八九十]"
    r")"
)


def is_list_start(s):
    """`1. xxx`、`S1-xxx`、`一、xxx`、`One. xxx`、`First xxx`、`第1项` 这类编号项。"""
    return bool(LIST_MARK_RE.match((s or "").strip()))


def is_deco_line(s):
    """整行首尾都是 `-` / `★` / `☆` 的装饰行。"""
    t = (s or "").strip()
    return len(t) >= 3 and t[0] in DECO_EDGE and t[-1] in DECO_EDGE


# 装饰行宽度：全角 2/17、`-` 1/23、`★☆` 2/27，加起来 >= 1 就超出对话框
DECO_FULL = 2.0 / 17
DECO_DASH = 1.0 / 23
DECO_STAR = 2.0 / 27


def deco_width(s):
    """装饰行的总宽度（以对话框宽度为 1）。"""
    w = 0.0
    for ch in (s or ""):
        if ch in "★☆":
            w += DECO_STAR
        elif ch == "-":
            w += DECO_DASH
        elif char_w(ch) == FULL:
            w += DECO_FULL
        else:
            w += DECO_DASH
    return w


def split_stars(s, cap=STAR_MAX):
    """全 ★ 行按 13 个一行切，不受 8 全角 / 页末 7 全角规则约束。"""
    t = (s or "").strip()
    return [t[i:i + cap] for i in range(0, len(t), cap)]


# ------------------------------------------------------------ 选项行
def _is_option(s):
    """以 / 开头、不是缩进标记、且至少两段斜杠。"""
    t = (s or "").strip()
    if not t.startswith("/") or INDENT_RE.match(t):
        return False
    return len(SLASH_RUN_RE.findall(t)) >= 2


def is_lua_option(s):
    """lua 里的选项行：`//XX//XXX`、`//XX////XXX`（两段以上斜杠）。"""
    t = (s or "").strip()
    return bool(OPTION_LUA_RE.match(t)) and _is_option(t)


def is_txt_option(s):
    """文本里的选项行：`/XX/XXX`（两段以上斜杠）。"""
    t = (s or "").strip()
    return bool(OPTION_TXT_RE.match(t)) and _is_option(t)


def option_to_text(s):
    """lua 选项行 -> 文本选项行：`//Go!////Don't Go` -> `/Go!/Don't Go`。"""
    t = (s or "").strip()
    if not is_lua_option(t):
        return t
    parts = [p for p in re.split(r"/+", t) if p]
    return "/" + "/".join(parts)


# `/X/X` 选项行：斜杠数量按两个选项的全角字数选（第一项, 第二项）-> (前导, 分隔)
OPTION_SLASH = {
    (1, 1): ("//", "////"), (1, 2): ("//", "////"),
    (1, 3): ("//", "////"), (1, 4): ("//", "///"),
    (2, 1): ("//", "///"), (2, 2): ("//", "///"),
    (2, 3): ("//", "///"), (2, 4): ("//", "//"),
    (3, 1): ("//", "/"), (3, 2): ("//", "/"),
    (3, 3): ("//", "/"), (3, 4): ("/", "/"),
    (4, 1): ("/", "/"), (4, 2): ("/", "/"),
    (4, 3): ("/", "/"),
}


def option_parts(s):
    """把选项行拆成各个选项文本（去掉斜杠段）。"""
    return [p for p in SLASH_RUN_RE.split((s or "").strip()) if p]


def option_units(s):
    """选项文字折算成全角字数（西文 3 个算 1 个，四舍五入，最少 1）。"""
    return max(1, int(option_w(s) / float(FULL) + 0.5))


def option_to_lua(s):
    """文本选项行 -> lua 选项行，斜杠数量按两个选项的字数选。

    `/Go/No` 两个选项各 1、2 字 -> `//Go////No`；分类不了的回退 `//X//X`。
    只有一个选项（`/--小屋主人` 这种标签）时保持原样。
    """
    t = (s or "").strip()
    if not is_txt_option(t):
        return t
    parts = option_parts(t)
    if len(parts) != 2:
        return ("//" + "//".join(parts)) if parts else t
    pre, sep = OPTION_SLASH.get((option_units(parts[0]), option_units(parts[1])),
                                ("//", "//"))
    return pre + parts[0] + sep + parts[1]


def option_w(s):
    """选项行里除 `/` 以外的宽度（unit3）。"""
    return text_w((s or "").replace("/", ""))


# ------------------------------------------------------------ 折行
def _wrap_tokens(toks, start_idx, indent, page_lines, page_rule, exempt):
    """把 token 序列折行，返回行列表。

    start_idx: 这批行在整段文本中的起始行号（用于判断页末行）。
    indent:    首行缩进的空格数（保留作者的手工居中排版）。
    """
    while toks and toks[-1].kind == "sp":
        toks.pop()

    lines = []
    cur = []
    cw = [indent]
    guard = -1
    pending_indent = indent

    def cap():
        return cap_for_line(start_idx + len(lines), page_lines, page_rule, exempt)

    def emit():
        nonlocal pending_indent
        while cur and cur[-1].kind == "sp":
            cur.pop()
        s = "".join(t.text for t in cur)
        if s:
            lines.append(" " * pending_indent + s)
        else:
            pending_indent = 0
            return
        del cur[:]
        cw[0] = 0
        pending_indent = 0

    i = 0
    n = len(toks)
    while i < n:
        tok = toks[i]
        if tok.kind == "sp" and not cur:
            i += 1
            continue
        # 给紧跟其后的避头标点预留位置
        need = tok.w
        j = i + 1
        while j < n and toks[j].kind != "sp" and is_no_start(toks[j]):
            need += toks[j].w
            j += 1
        if not cur or cw[0] + need <= cap():
            cur.append(tok)
            cw[0] += tok.w
            guard = -1
            i += 1
            continue
        if guard == i or is_no_start(tok):
            # 整词（或标点）比整行还宽：只能硬塞，绝不从中间拆
            cur.append(tok)
            cw[0] += tok.w
            i += 1
            continue
        # 避尾：把行末的开引号 / 开括号带到下一行
        carry = []
        while cur and (cur[-1].kind == "sp" or is_no_end(cur[-1])):
            t = cur.pop()
            if t.kind != "sp":
                carry.insert(0, t)
        emit()
        for t in carry:
            cur.append(t)
            cw[0] += t.w
        guard = i
    emit()
    return lines


def _render(blocks, page_lines, page_rule, exempt=-1):
    """把预处理好的块渲染成行。blocks 元素：('raw', 行) / ('blank',) / ('wrap', 文本, 缩进)。"""
    out = []
    for item in blocks:
        kind = item[0]
        if kind == "blank":
            out.append("")                  # 连续空行 = 两行间距，不合并
            continue
        if kind == "raw":
            out.append(item[1])
            continue
        out.extend(_wrap_tokens(tokenize(item[1]), len(out), item[2],
                                page_lines, page_rule, exempt))
    while out and out[-1] == "":
        out.pop()
    return out


def _to_blocks(text):
    """把文本预处理成块：标记行 / 选项行 / 装饰行原样，其余交给折行器。"""
    blocks = []
    for para in text.replace(chr(13), "").split(NL):
        s = para.strip()
        if not s:
            blocks.append(("blank",))
            continue
        if is_star_line(s):
            for chunk in split_stars(s):
                blocks.append(("raw", chunk))   # 全 ★ 行：13 个一行
            continue
        if is_decoration(s):
            blocks.append(("raw", s))       # 其它装饰行（====）不限宽度
            continue
        if is_dash_wrapped(s) or is_deco_line(s):
            blocks.append(("raw", s))       # ---中文--- / ★★★★中文★★★★ 不折行
            continue
        if is_lua_option(s) or is_txt_option(s):
            blocks.append(("raw", option_to_lua(option_to_text(s))))
            continue
        if is_standalone(s) and text_w(s) <= MAX_UNIT3:
            blocks.append(("raw", s))       # 标记行 / 标签行原样独占一行
            continue
        if is_standalone(s):
            head, rest = split_marker(s)
            if head and rest:
                blocks.append(("raw", head))
                s = rest
            elif not rest:
                blocks.append(("raw", s))
                continue
        lead = len(para) - len(para.lstrip(" "))
        if lead < 2:
            lead = 0                        # 1 个空格只是手滑，不算排版
        blocks.append(("wrap", s, lead))
    while blocks and blocks[-1] == ("blank",):
        blocks.pop()
    return blocks


def layout(text, page_lines=PAGE_LINES):
    """按中文排版规则折行，返回行列表（空串代表用户留的空行）。

    两趟：先按 8 全角分行；超过一页才按页末 7 字重排，
    并且整个条目的最后一行始终豁免页末规则。
    """
    blocks = _to_blocks(text)
    lines = _render(blocks, page_lines, page_rule=False)
    if len(lines) <= page_lines:
        return lines
    for _ in range(8):
        exempt = len(lines) - 1
        new = _render(blocks, page_lines, page_rule=True, exempt=exempt)
        if new == lines:
            return new
        lines = new
    return lines


def _is_cjk(ch):
    """汉字或中文标点 —— 这些之间断行不加空格。"""
    if unicodedata.east_asian_width(ch) not in ("W", "F"):
        return False
    if ch in FULL_AMBIG:            # ★ ※ — … 之类，算符号不算汉字
        return False
    return True


def needs_space(prev_ch, next_ch):
    """合并两行时是否需要在中间补一个空格。

    西文之间、西文与符号（如 `★ from`）之间要空格；
    中文之间、中西之间不要，否则会变成 `地面不稳 定。`、`1-up 方块`。
    """
    return not _is_cjk(prev_ch) and not _is_cjk(next_ch)


def merge_lines(body_lines, keep_comma=False):
    """把 lua 里的物理行合并成逻辑行（用于导出 en 文本）。

    * --WARNING-- 这类标记独占一行
    * 选项行（以 / 开头）导出成 `/XX/XXX`
    * 上一行以标点结尾 → 作者有意换行，保留（逗号默认不算，
      keep_comma=True 时全角逗号 ， 才算，用于公主的信；半角 , 仍按普通规则）
    * 空行、缩进排版（≥2 空格）、装饰符号行 → 保留
    * 其余合并，并在需要处补一个空格
    """
    tail = BREAK_TAIL | COMMA_TAIL if keep_comma else BREAK_TAIL
    logical = []
    buf = ""

    def flush():
        if buf != "":
            logical.append(buf.rstrip())

    prev = None

    def indent_of(s):
        return len(s) - len(s.lstrip(" "))

    for raw in body_lines:
        s = raw.rstrip()
        stripped = s.strip()
        if stripped == "":
            flush()
            buf = ""
            if logical:
                logical.append("")
            prev = ""
            continue
        brk = (
            prev is None
            or prev == ""
            or stripped.startswith("/")
            or prev.strip().startswith("/")
            or is_marker(stripped)
            or is_marker(prev)
            or is_label(stripped)
            or is_label(prev)
            # 「Circle: Shelter」这类列表项各自独占一行
            or is_label_line(stripped)
            or is_label_line(prev)
            # 上一行以标点结尾：作者有意换行，保留
            or prev.rstrip()[-1] in tail
            or is_decoration(prev)
            or is_decoration(stripped)
            or is_dash_wrapped(stripped)
            or is_dash_wrapped(prev)
            or is_list_start(stripped)
            or PAGE_MARK_RE.search(prev.rstrip())
            or indent_of(s) >= 2
            or indent_of(prev) >= 2
        )
        if brk:
            flush()
            buf = s if indent_of(s) >= 2 else stripped
        elif buf == "":
            buf = stripped
        elif buf.endswith(" "):
            buf = buf + stripped
        elif len(buf) >= 2 and buf[-2] == " " and buf[-1] in LOOSE_SYMS:
            # 「Frauber -」这种孤立符号后本来就有空格，恢复它
            buf = buf + " " + stripped
        elif needs_space(buf[-1], stripped[0]):
            buf = buf + " " + stripped
        else:
            buf = buf + stripped
        prev = s
    flush()
    while logical and logical[-1] == "":
        logical.pop()
    while logical and logical[0] == "":
        logical.pop(0)
    return [option_to_text(x) if is_lua_option(x) else x for x in logical]
