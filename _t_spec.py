# -*- coding: utf-8 -*-
"""针对用户需求原文里每一条例子的自测。"""
import sys

from cnromhack_dialog import convert, glyphs, luaio, textutil as T

fails = []


def check(name, got, want):
    if got != want:
        fails.append((name, got, want))


# --- 正向：合并物理行 ---
def merge(lines):
    return T.merge_lines(lines)


check("补空格",
      merge(["--WARNING--", "FLOOR UNSTABLE. DO NOT", "GROUND-POUND UNDER ",
             "ANY CIRCUMSTANCES!'"]),
      ["--WARNING--",
       "FLOOR UNSTABLE. DO NOT GROUND-POUND UNDER ANY CIRCUMSTANCES!'"])

check("句末空格不重复",
      merge(["GROUND-POUND UNDER ", "ANY CIRCUMSTANCES!"]),
      ["GROUND-POUND UNDER ANY CIRCUMSTANCES!"])

check("逗号结尾不保留换行",
      merge(["this time? I'm really,", "REALLY fast now! "]),
      ["this time? I'm really, REALLY fast now!"])
check("句号结尾保留换行",
      merge(["this time?", "I'm really fast now!"]),
      ["this time?", "I'm really fast now!"])
check("逗号豁免条目", [T.commas_keep_break(x)
                   for x in ("DIALOG_020", "DIALOG_20", "DIALOG_120", "DIALOG_021")],
      [True, True, False, False])
check("信里全角逗号保留换行", T.merge_lines(["甲，", "乙"], keep_comma=True), ["甲，", "乙"])
check("信里半角逗号仍合并", T.merge_lines(["甲,", "乙"], keep_comma=True), ["甲,乙"])
check("信以外的逗号合并", T.merge_lines(["甲，", "乙"]), ["甲，乙"])

check("结尾不留换行",
      merge(["you want to race for", "real."]),
      ["you want to race for real."])

check("marker 独占",
      merge(["--WARNING--", "PIPE NOT CURRENTLY ", "SAFE TO ENTER."]),
      ["--WARNING--", "PIPE NOT CURRENTLY SAFE TO ENTER."])

# --- 反向：折行 ---
check("英文折行", T.layout("FLOOR UNSTABLE. DO NOT GROUND-POUND UNDER ANY CIRCUMSTANCES!"),
      ["FLOOR UNSTABLE. DO NOT", "GROUND-POUND UNDER ANY", "CIRCUMSTANCES!"])

check("中文折行", T.layout("地面不稳定。在任何情况下都不要使用臀部撞地！"),
      ["地面不稳定。在任", "何情况下都不要使", "用臀部撞地！"])

check("marker 分行", T.layout("--警告--\n地面不稳定。在任何情况下都不要使用臀部撞地！"),
      ["--警告--", "地面不稳定。在任", "何情况下都不要使", "用臀部撞地！"])

# 用户原文换行优先级最高：第一段不能被合并进第二段
_paras = T.layout("地面不稳\n定。在任何情况下")
if _paras[0] != "地面不稳" or "".join(_paras) != "地面不稳定性。在任何情况下".replace("性", ""):
    fails.append(("保留用户换行", _paras, "首行应为「地面不稳」且拼回等于原文"))

# `/X/X` 选项行的斜杠搭配表
check("选项斜杠 1,1", T.option_to_lua("/Go/No"), "//Go////No")
check("选项斜杠 1,2", T.option_to_lua("/Go!/不去"), "//Go!////不去")
check("选项斜杠 2,3", T.option_to_lua("/出发/放弃了"), "//出发///放弃了")
check("选项斜杠 2,4", T.option_to_lua("/出发/真的放弃"), "//出发//真的放弃")
check("选项斜杠 3,2", T.option_to_lua("/出发吧/不去"), "//出发吧/不去")
check("选项斜杠 3,4", T.option_to_lua("/出发吧/真的放弃"), "/出发吧/真的放弃")
check("选项斜杠 4,2", T.option_to_lua("/真的放弃/不去"), "/真的放弃/不去")
check("选项斜杠回退 4,4", T.option_to_lua("/真的放弃/真的放弃"),
      "//真的放弃//真的放弃")
_b = convert.parse_blocks('DIALOG_004, "/真的放弃/真的放弃"' + chr(10))
_es, _ws = convert.blocks_to_entries(_b, {})
check("选项斜杠回退记警告", "option_fmt" in [w[0] for w in _ws], True)

# 编号列表项各自成行（阿拉伯 / 中文 / 英文数字）
check("S1- 列表项", merge(["Star Names:", "S1-Vanish Cap Unlocked!",
                          "S2-Deathzone Speedrun"]),
      ["Star Names:", "S1-Vanish Cap Unlocked!", "S2-Deathzone Speedrun"])
check("1. 列表项", merge(["Star Names:", "1. Shine Down Moonlight",
                         "2. Konami Counting"]),
      ["Star Names:", "1. Shine Down Moonlight", "2. Konami Counting"])
check("列表项跨行合并",
      merge(["3. Going Backwards to", "go Forwards", "4. Speedy Ascension"]),
      ["3. Going Backwards to go Forwards", "4. Speedy Ascension"])
check("中文/英文编号", [T.is_list_start(x) for x in
                   ("一、第一项", "One. First", "（3）项", "2、项目", "10) 项")],
      [True] * 5)
check("First/第 \u4e5f\u7b97\u7f16\u53f7",
      [T.is_list_start(x) for x in
       ("First, we go", "First we go", "\u7b2c\u4e00\u6b21\u53bb", "Tenth try")],
      [True] * 4)
check("Firstly/\u53e5\u4e2d first \u4e0d\u7b97",
      [T.is_list_start(x) for x in ("Firstly, we go", "The first time")],
      [False, False])
check("First \u524d\u4fdd\u7559\u6362\u884c",
      merge(["Some intro line", "First, go left"]),
      ["Some intro line", "First, go left"])

check("非编号不误判", [T.is_list_start(x) for x in
                 ("1998 was a year", "100 coins", "1.5 hours later",
                  "Yours truly--")], [False] * 4)

# 颜文字不拆
for emo in (":)", ":P", ":D", ";)", "xD", "XD", ":(", ":(( ", ">:(",
            ":)))", ":'(", ":3", ":|", "^_^", "T_T", ">_<", "=)"):
    e = emo.strip()
    s = "打得好" + e + "继续加油"
    lines = T.layout(s)
    if any(ln.rstrip().endswith(":") for ln in lines):
        fails.append(("颜文字 " + e, lines, "不应以 : 结尾"))
    # 被挤到下一行时也必须是完整的一整块
    lines = T.layout("字" * 8 + e)
    if len(lines) < 2 or not lines[-1].endswith(e):
        fails.append(("颜文字整体 " + e, lines, "末行应以完整颜文字结尾"))

# 破折号 / 省略号不拆
for unit in ("——", "……"):
    s = "前文" + unit * 5 + "后文"
    lines = T.layout(s)
    for ln in lines:
        tail = ln.rstrip()
        if tail.endswith("——"[0]) and not tail.endswith("——"):
            fails.append(("破折号被拆", lines, ""))
        if tail.endswith("…") and tail.count("…") % 2 == 1:
            fails.append(("省略号被拆", lines, ""))

# 行宽规则：页末行 7 全角，条目最后一行豁免
for txt in ("地面不稳定。在任何情况下都不要使用臀部撞地！",
            "The quick brown fox jumps over the lazy dog.",
            "Star Road 的 ★ 会在天上",
            "甲" * 8 + "乙" * 8 + "丙" * 8 + "丁" * 8 + "戊" * 8 + "己" * 8
            + "庚" * 8 + "辛" * 8):
    lines = T.layout(txt)
    last = len(lines) - 1
    for i, ln in enumerate(lines):
        w = T.text_w(ln)
        page_end = (i + 1) % T.PAGE_LINES == 0 and i != last
        cap = T.PAGE_LAST_UNIT3 if page_end else T.MAX_UNIT3
        if w > cap and not T.is_decoration(ln) and not ln.startswith("/"):
            fails.append(("超宽 " + txt, (i, ln, w), cap))

# 最后一页的最后一行不套用页末 7 字规则（第 12 行正好落在页末位置）
_t = "甲" * 40 + "乙" * 7 + "丙" * 48
_l = T.layout(_t)
if len(_l) != 12 or T.text_w(_l[-1]) != T.MAX_UNIT3:
    fails.append(("末行豁免页末规则", [(i + 1, T.text_w(x)) for i, x in enumerate(_l)],
                  "12 行且末行 8 全角"))
if T.text_w(_l[5]) > T.PAGE_LAST_UNIT3:
    fails.append(("第 6 行页末限制", _l[5], "<= 7 全角"))

# 选项行：导出 / 生成 双向归一
check("选项导出 //XX//XXX", T.option_to_text("//Go!////Don't Go"), "/Go!/Don't Go")
check("选项导出 //XX////XXX", T.option_to_text("//Yes////No"), "/Yes/No")
check("选项生成 //XX//XXX", T.option_to_lua("/Go!/Don't Go"), "//Go!////Don't Go")
check("选项斜杠按字数重算", T.option_to_lua("//Go!//Don't Go"), "//Go!////Don't Go")
check("单斜杠标签不动", T.option_to_lua("/--Cabin Proprietor"), "/--Cabin Proprietor")
check("缩进标记不动", T.option_to_lua("/// Cloudy Maze"), "/// Cloudy Maze")
# 只有一段斜杠的缩进 / 标签行：斜杠串原样保留，不算选项行
check("单串保留导出", T.option_to_text("//(Closed)"), "//(Closed)")
check("单串保留生成", T.option_to_lua("//(Closed)"), "//(Closed)")
check("单串保留缩进导出", T.option_to_text("/// Cloudy Maze"), "/// Cloudy Maze")
check("单串保留标签导出", T.option_to_text("/--Cabin Proprietor"), "/--Cabin Proprietor")
check("单串保留标签生成", T.option_to_lua("/--Cabin Proprietor"), "/--Cabin Proprietor")
check("单串不是选项", T.is_lua_option("//提示"), False)
check("两串才是选项", T.is_lua_option("//Go!//Don't Go"), True)

# 这些符号不算非法字符
check("符号放行", glyphs.GlyphTable().illegal_in("=*★☆$^|<>+"), [])
check("生僻字仍报", glyphs.GlyphTable().illegal_in("龘"), ["龘"])

# 选项行全角合计超 6 记警告（不含 /）
_opt = "//一二三//四五六七"
check("选项宽度", T.option_w(_opt) > T.OPTION_MAX_UNIT3, True)
check("选项宽度未超", T.option_w("//出发//不去") <= T.OPTION_MAX_UNIT3, True)
_blocks = convert.parse_blocks('DIALOG_001, "%s"' % _opt)
_ents, _warns = convert.blocks_to_entries(_blocks, {})
check("选项超长警告", [w[0] for w in _warns], ["option"])

# 另一种 lua 写法：字符串外面套一层括号、逗号后无空格
_src = ('smlua_text_utils_dialog_replace(DIALOG_009,5,2,95,150, ("甲'
        + chr(92) + chr(10) + '乙"))')
_lf = luaio.parse_lua('x.lua', _src)
check("括号写法可解析",
      [(e.dialog_id, e.a, e.lpp, e.x, e.y, e.paren, e.body_lines)
       for e in _lf.entries],
      [("DIALOG_009", 5, 2, 95, 150, True, ["甲", "乙"])])
check("括号写法可回写", luaio.render_entry(_lf.entries[0]),
      ['smlua_text_utils_dialog_replace(DIALOG_009, 5, 2, 95, 150, ("甲'
       + chr(92), '乙"))'])

# 全 ★ 行：13 个一行，不受 8 全角 / 页末 7 全角限制
check("★ 13 个一行", [len(x) for x in T.layout("★" * 30)], [13, 13, 4])
check("★ 不满 13 不拆", [len(x) for x in T.layout("★" * 13)], [13])
check("★ 页末也是 13",
      [len(x) for x in T.layout("\n".join(["★" * 13] * 8))], [13] * 8)
check("★ 不参与普通折行", T.layout("★ 你好 ★"), ["★ 你好 ★"])

# 函数别名（local DEFINE_DIALOG = ...）+ 单行条目
_src2 = ('local DEFINE_DIALOG = smlua_text_utils_dialog_replace\n'
         'DEFINE_DIALOG(DIALOG_169, 1, 1, 30, 200, ("Super Teto!"))')
_lf2 = luaio.parse_lua('y.lua', _src2)
check("别名函数可解析",
      [(e.dialog_id, e.fn, e.paren, e.body_lines) for e in _lf2.entries],
      [("DIALOG_169", "DEFINE_DIALOG", True, ["Super Teto!"])])
check("别名函数可回写", luaio.render_entry(_lf2.entries[0]),
      ['DEFINE_DIALOG(DIALOG_169, 1, 1, 30, 200, ("Super Teto!"))'])

# 连续空行是两行间距，导出和折行都不能吞
check("连续空行合并保留", T.merge_lines(["甲", "", "", "乙"]), ["甲", "", "", "乙"])
check("连续空行折行保留", T.layout("甲\n\n\n乙"), ["甲", "", "", "乙"])

# 「键：值」标签行：英文键（1 词或 2 个大写词）和 1~2 字中文键，其余不算
check("标签行：英文", T.is_label_line("Circle: Shelter"), True)
check("标签行：两词键", T.is_label_line("Red Circle: Elevator 2"), True)
check("标签行：中文", T.is_label_line("\u53f3\uff1a\u5de5\u4f5c\u7535\u68af"), True)
check("标签行：句中冒号", T.is_label_line("Take my advice: When you"), False)
check("标签行：中文长键", T.is_label_line("\u5173\u7684\u73a9\u6cd5\u4e86\uff1a\u8d70\u901a"), False)
check("标签行：小写两词", T.is_label_line("This level: run both"), False)
check("标签行：颜文字", T.is_label_line("\u4e86\u3002:P"), False)

# 行尾分页标记（1 of 5）
check("分页标记保留换行", merge(["Page 1 of 5", "Next line"]),
      ["Page 1 of 5", "Next line"])
check("分页标记带括号", merge(["(2 of 3)", "\u7ee7\u7eed"]), ["(2 of 3)", "\u7ee7\u7eed"])
check("分页标记不误判", merge(["This is one of 5 things", "and more"]),
      ["This is one of 5 things and more"])

# 行末是破折号也保留换行（Yours truly-- / Princess Toadstool）
check("破折号结尾保留换行",
      merge(["Yours truly--", "Princess Toadstool"]),
      ["Yours truly--", "Princess Toadstool"])
# -XXX- / --XXX-- / ---XXX--- 独占一行
check("行内 -XXX- 不拆", merge(["Yours truly -the floating princess-"]),
      ["Yours truly -the floating princess-"])
check("整行 -XXX- 独立成行", merge(["Yours truly", "-the floating princess-"]),
      ["Yours truly", "-the floating princess-"])
check("行内破折号不拆", merge(["我给了他-五块钱-"]), ["我给了他-五块钱-"])
check("装饰行不折行", T.layout("---" + "中" * 14 + "---"),
      ["---" + "中" * 14 + "---"])
check("星号包边不折行", T.layout("★" * 4 + "中文" * 6 + "★" * 4),
      ["★" * 4 + "中文" * 6 + "★" * 4])
check("装饰行宽度：13 星", round(T.deco_width("★" * 13), 3), 0.963)
check("装饰行宽度：23 横线", round(T.deco_width("-" * 23), 3), 1.0)
check("装饰行超宽", T.deco_width("---" + "中" * 9 + "---") >= 1.0, True)
_blocks = convert.parse_blocks('DIALOG_003, "' + "---" + "中" * 9 + "---" + '"' + chr(10))
_es, _ws = convert.blocks_to_entries(_blocks, {})
check("装饰行超宽记警告", [w[0] for w in _ws], ["deco"])
check("整行 -XXX- 不被合并", merge(["-飘浮公主-", "下一行"]),
      ["-飘浮公主-", "下一行"])
_e1 = luaio.Entry("", "DIALOG_001", 1, 1, 30, 200, ["\u4e00"], 0, 0)
_e2 = luaio.Entry("", "DIALOG_002", 1, 1, 30, 200, ["\u4e8c"], 0, 0)
check("条目之间空一行", convert.export_blocks([_e1, _e2]).split(chr(10)),
      ['DIALOG_001, "' + "\u4e00" + '"', "", 'DIALOG_002, "' + "\u4e8c" + '"', ""])

# 导出文本只带 id 和正文，参数不进正文
_e = luaio.Entry("", "DIALOG_009", 5, 3, 30, 200, ["一行"], 0, 0)
check("导出不带参数", convert.entry_to_text(_e), 'DIALOG_009, "一行"')
check("新格式块头", convert.parse_head('DIALOG_009, "一行"')[:2], ("DIALOG_009", None))
check("旧格式块头仍可读", convert.parse_head('DIALOG_009, 2, "一行"')[:2],
      ("DIALOG_009", 2))
_b = convert.parse_blocks('DIALOG_009, "一二三四五六七八九十"\n')
_es, _ws = convert.blocks_to_entries(_b, {"DIALOG_009": (5, 95, 150)})
check("参数从翻译表取回", (_es[0].a, _es[0].x, _es[0].y), (5, 95, 150))

# 作者的列表式断行（标题 + `键: 值` + `///` 行）不许被合并
check("127 不合并列表",
      merge(["Underground Lake", "Right: Metal Cave", "Left: Abandoned Mine",
             "///(Closed)",
             "A gentle sea dragon lives", "here. Pound on his back to",
             "make him lower his head.", "Don't become his lunch."]),
      ["Underground Lake", "Right: Metal Cave", "Left: Abandoned Mine",
       "///(Closed)",
       "A gentle sea dragon lives here. Pound on his back to make him lower his head.",
       "Don't become his lunch."])

# --- 列表项 / 标签行独占 ---
check("列表项各自独占",
      merge(["Circle: Shelter", "Arrow: Entrance-Exit"]),
      ["Circle: Shelter", "Arrow: Entrance-Exit"])
check("句中冒号不拆",
      merge(["Take my advice: When you", "need to recover from"]),
      ["Take my advice: When you need to recover from"])
check("中文列表项各自独占",
      merge(["右：工作电梯", "左：黑洞"]),
      ["右：工作电梯", "左：黑洞"])

# --- 反向：cn 文本 -> lua 参数 ---
txt = 'DIALOG_000, 1, "--警告--\n地面不稳定。在任何情况下都不要使用臀部撞地！"'
blocks = convert.parse_blocks(txt)
check("块数", len(blocks), 1)
check("块 id", blocks[0].dialog_id, "DIALOG_000")
entries, _ = convert.blocks_to_entries(blocks, {})
check("折行条数", len(entries[0].body_lines), 4)
check("lpp 上限", entries[0].lpp, 4)

# 不写行数参数的写法也要认
for head in ('DIALOG_007, "--警告--', 'DIALOG_007 : 1, "--警告--',
             'DIALOG_007, 1, 6, 95, 200, "--警告--',
             '    smlua_text_utils_dialog_replace(DIALOG_007, 1, 2, 30, 200, "--警告--',
             'DIALOG_007:"--警告--'):
    got = convert.parse_blocks(head + '\n正文"')
    ok = len(got) == 1 and got[0].dialog_id == "DIALOG_007" and got[0].text.startswith("--警告--")
    if not ok:
        fails.append(("头部写法 " + head, got, ""))


print("失败 %d 项" % len(fails))
for f in fails:
    print(" ", f[0])
    print("    got :", f[1])
    print("    want:", f[2])
sys.exit(1 if fails else 0)
