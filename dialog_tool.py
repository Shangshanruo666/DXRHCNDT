# -*- coding: utf-8 -*-
"""入口：双击运行gui，带参数运行时走命令行。

    python dialog_tool.py              # 打开图形界面
    python dialog_tool.py export       # 导出 dialog/ -> en/ + table/
    python dialog_tool.py build        # cn/ -> out/ (+ warn/)
    python dialog_tool.py check        # 只检查 cn/ 文本
    python dialog_tool.py --init       # 建好全部目录后退出（Android 用）
    python dialog_tool.py -C 某目录 export
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from cnromhack_dialog import cli


def main():
    args = sys.argv[1:]
    if not args:
        try:
            from cnromhack_dialog import gui
            return gui.main(HERE)
        except Exception as exc:              # 没有 tkinter / 没有显示
            sys.stderr.write("图形界面启动失败：%s\n回退到命令行。\n\n" % exc)
            sys.stderr.write(cli.__doc__ or "")
            return 1
    return cli.main(args)


if __name__ == "__main__":
    sys.exit(main())
