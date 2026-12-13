# CoopDX RomHack Chinese Dialog Tool

把 Coopdx RomHack 的 `smlua_text_utils_dialog_replace(...)`
对话脚本，和「方便翻译 / 方便校对」的纯文本互相转换。

```
dialog/dialog.lua  ──①export──▶  en/dialog.txt      （可翻译文本）
                                  table/dialog.txt   （翻译表：参数对照）

cn/dialog.txt      ──②build───▶  out/dialog.lua     （可直接进游戏的 lua）
                                  warn/dialog.txt    （非法字符报告，有问题才生成）
```

## 快速开始

两种用法，任选其一。

### 图形界面（Windows / macOS / 有桌面的 Linux）

双击 `dialog_tool.py`，或者：

```bash
python dialog_tool.py
```

界面里依次点 **① 导出** → 把 `en/dialog.txt` 翻译好、另存到 `cn/dialog.txt` → 点 **② 生成**。

### 命令行（Android / Termux / 批处理）

```bash
python dialog_tool.py export      # dialog/*.lua  -> en/*.txt + table/*.txt
python dialog_tool.py build       #  cn/*.txt     -> out/*.lua (+ warn/)
python dialog_tool.py check       # 只检查 cn/ 里的文本，不写 lua
python dialog_tool.py -C 某目录 build # 指定工作目录
python dialog_tool.py init        # 生成所有所需目录
```

`check` 有问题时返回码是 2，方便写进 CI / 批处理。

## 目录约定

| 目录 | 含义 | 方向 |
| --- | --- | --- |
| `dialog/` | 原始 lua（`smlua_text_utils_dialog_replace` 格式） | 输入 |
| `en/` | 导出的可翻译文本，文件名同 lua | 输出 |
| `table/` | 翻译表 `DIALOG_000 : 1, 6, 30, 200` | 输出 |
| `cn/` | **你放汉化文本的地方**，文件名必须和 `en/` 里的一致 | 输入 |
| `out/` | 生成的 lua，可以直接替换进 mod | 输出 |
| `warn/` | 非法字符 / 排版问题的报告（有问题才生成） | 输出 |

`cn_glyphs.h` 放在工作目录里（和 `dialog_tool.py` 同级），用来判断哪些字符游戏里无法显示。找不到就会跳过字形检查。

目录会在运行脚本时自动生成，也可使用 `python dialog_tool.py init` 生成（Android推荐使用此方式）。

## 可翻译文本长什么样

只有 `dialog_id` 和正文，正文里的逗号/引号都是行内内容；a / lpp / x / y 都记在 `table/` 里，build 时取回，正文里不写：

```
DIALOG_000, "--WARNING--
FLOOR UNSTABLE. DO NOT GROUND-POUND UNDER ANY CIRCUMSTANCES!'"

DIALOG_001, "Hey, you! You better be pretty careful unless you want to be blasted by a water bomb from our enemy! We are peaceful Bob-ombs who love the ocean and sky, but these other guys are completely war-hungry! Their leader is Big Bob-omb, he stole a ★ from us and is using it to win this battle.
Say, you look pretty tough. Do you think you could do us a favor and get our ★ back?
Good luck!"
```

几个细节：

* 只有句末标点（`. ! ? ; :`）引起的换行才保留；行末是逗号（`,` / `，`）会和
  下一行拼回同一段（`DIALOG_020` 公主的信例外，全角逗号照样保留换行），纯硬折行同理
  （上面 DIALOG_001 的三段就是原文里的三个句号断点），拼回时缺的空格会自动补。
* 行尾是分页标记（`1 of 5`、`Page 5 of 10`、`(2 of 3)`）时也保留换行。
* `--WARNING--` 这类标记自己占一行；`Circle: Shelter` 这类列表项、`★★★★` 装饰行、 `/// Cloudy Maze` 这类缩进标记、作者手工居中留出的缩进，导出时都原样保留。
* 所有选项行（至少两段斜杠，如 `//Go!////Don't Go`、`//Yes////No`）导出时只留单斜杠：
  `/Go!/Don't Go`、`/Yes/No`。
* `build` 时 `/A/B` 的斜杠数按两个选项的全角字数（西文 3 个算 1 个）选：

  | 第一项 | 第二项 | 结果 |
  |---|---|---|
  | 1 字 | 1~3 字 | `//A////B` |
  | 1 字 | 4 字 | `//A///B` |
  | 2 字 | 1~3 字 | `//A///B` |
  | 2 字 | 4 字 | `//A//B` |
  | 3 字 | 1~3 字 | `//A/B` |
  | 3 字 | 4 字 | `/A/B` |
  | 4 字 | 1~3 字 | `/A/B` |

  其余情况（两个都 4 字、任一项超过 4 字、选项数不是 2）回退 `//A//B` 并写进 warn 报告。
* 只有一段斜杠的行是小节缩进 / 标签（`/// Cloudy Maze`、`//// Underground Lake`、
  `//(Closed)`、`/--Cabin Proprietor`），斜杠串原样保留，不参与选项归一。
* 列表编号（`1.`、`S1-`、`（1）`、`一、`、`One.`、`First`、`第一`）开头的行各自成行；编号项自己折行时
  仍按普通规则拼回（`3. Going Backwards to` + `go Forwards` → 一行）。`1998 was...`、
  `1.5 hours` 这类不误判。
* 整行都是 `-XXX-` / `--XXX--` / `---XXX---` 的行将单独成行；
  行内出现的-（`我给了他-五块钱-`）不会拆，原样留着。
* 其余断行会被合并，西文之间自动补一个空格，中文之间不补。

翻译时**不用**管折行，整段写下来就行，`build` 会按规则重新排。

## 折行规则（build 方向）

* 一行最多 8 个全角字符（西文算 1/3，即 3 个西文字符 = 1 个全角）。
* 一页的页末行最多 7 个全角字符；**最后一页的最后一行不受这条限制**。
* 先按 8 全角分行；折出来超过一页（6 行）时，才按页末 7 字规则重排一次。
* 避头标点不落行首、避尾标点不落行尾；`——`、`……` 不可被截断。
* 西文单词整词换行，不拆开；单个单词就超过一行时宁可超宽。
* 整行都是 `★` 的装饰行 **13 个一行**。
* `---中文---`、`★★★★中文★★★★` 这类装饰行（`cn/` 里单独成行时）**不折行**，
  整行原样输出；但会算宽度：全角 `2/17`、`-` `1/23`、`★☆` `2/27`，
  合计 **≥ 1** 就写进 warn 报告（其它行不算这个）。
* 颜文字 `:)` `:P` `xD` 之类即使被当成西文也整体换行，不会被截断。
* 在 `cn/` 里自己敲的换行优先级最高，不满也照样断。
* 第二个参数（每页行数）按实际折出来的行数自动重写，最多写 6。
* `a`、`x`、`y` 从 `table/` 回填；没有翻译表时取自 `dialog/` 里的原 lua。
* 输出沿用源 lua 的换行符（CRLF 进 CRLF 出）。

## warn 报告

`build` 之后会逐条比对 `cn_glyphs.h`。ASCII 和 `★ ☆ $` 一律放行，
其余非 ASCII 且不在字形表里的字符算非法。

检测出问题时会在 `warn/` 里生成文件名与 lua 一致的报告。

同一个报告里还会列出排版问题：

* 选项行去掉 `/` 之后合计超过 6 个全角字符（会把选项挤出对话框）；
* 某一行超过 8 个全角字符（一般是单个西文单词太长，拆不动）；
* 装饰行（`---中文---`、`★★★★中文★★★★`）总宽度 ≥ 1，超出对话框。

报告分节：涉及条目与非法字符、含非法字符的原文、排版警告、处理建议。

某次检查没发现问题时，之前的旧报告会被自动删掉。

## 代码结构

```
dialog_tool.py          入口：无参数 -> GUI，有参数 -> 命令行
cnromhack_dialog/
    luaio.py            读写 dialog.lua（保留缩进、空行、函数体等非条目代码）
    textutil.py         宽度计算、token 化、折行与合并规则
    convert.py          条目 <-> 纯文本块
    glyphs.py           cn_glyphs.h 解析与非法字符检测
    pipeline.py         目录级批量流程、warn 报告
    cli.py              命令行子命令
    gui.py              tkinter 界面
_t_spec.py              回归自测：python -X utf8 _t_spec.py
```

Windows 控制台看中文请加 `-X utf8`，否则可能乱码。
