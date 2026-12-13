# -*- coding: utf-8 -*-
"""命令行入口：无 GUI 平台（Android/Termux 等）用这个。"""

import argparse
import os
import sys

from . import pipeline


def _print_warn(kind, did, ln, w):
    if kind == "deco":
        print("  ! %s 装饰行宽度 %.2f（上限 1.00）：%s" % (did, w, ln))
    elif kind == "option_fmt":
        print("  ! %s 选项行字数无法分类（%s），已回退 //X//X：%s"
              % (did, w, ln))
    elif kind == "option":
        print("  ! %s 选项行合计 %.2f 全角（上限 6，不含 /）：%s"
              % (did, w / 3.0, ln))
    else:
        print("  ! %s 行宽 %.2f 全角（上限 8）：%s" % (did, w / 3.0, ln))


def _print_jobs(jobs):
    for job in jobs:
        for line in job.messages:
            print("  " + line)
        for kind, did, ln, w in job.warnings:
            _print_warn(kind, did, ln, w)


def cmd_export(args):
    jobs = pipeline.run_export(
        args.root, progress=lambda i, n, m: print("[%d/%d] %s" % (i + 1, n, m)))
    if not jobs:
        print("dialog/ 里没有 .lua 文件")
        return 1
    _print_jobs(jobs)
    ok = sum(1 for j in jobs if j.ok)
    print("导出完成：%d/%d 个文件 -> en/ 与 table/" % (ok, len(jobs)))
    return 0


def cmd_build(args):
    jobs, reports = pipeline.run_build(
        args.root, progress=lambda i, n, m: print("[%d/%d] %s" % (i + 1, n, m)))
    if not jobs:
        print("cn/ 里没有 .txt 文件")
        return 1
    _print_jobs(jobs)
    print("生成完成：%d 个文件 -> out/" % len(jobs))
    if reports:
        print("有 %d 个文件有不合法字符或排版问题，报告在 warn/：" % len(reports))
        for p in reports:
            print("  " + os.path.basename(p))
    else:
        print("未发现非法字符或排版问题")
    return 0


def cmd_init(args):
    """建好全部子目录（Android 上没法手动建目录时用）。"""
    dirs = pipeline.init_all(args.root)
    print("已创建：")
    for name in pipeline.ALL_DIRS:
        print("  " + dirs[name])
    return 0


def cmd_check(args):
    """只检查 cn/ 文本的排版与字形，不写 lua。"""
    from . import convert, glyphs
    dirs = pipeline.dir_paths(args.root)
    names = pipeline.list_txt(dirs[pipeline.DIR_CN])
    if not names:
        print("cn/ 里没有 .txt 文件")
        return 1
    gpath = glyphs.find_glyph_file(args.root)
    gtable = glyphs.GlyphTable(gpath)
    print("字形表：%s（%d 个字符）" % (gpath or "未找到", len(gtable.chars)))
    total_bad = 0
    for name in names:
        path = os.path.join(dirs[pipeline.DIR_CN], name)
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            blocks = convert.parse_blocks(f.read())
        entries, warns = convert.blocks_to_entries(blocks, {})
        bad = []
        for e in entries:
            for ch in gtable.illegal_in("\n".join(e.body_lines)):
                bad.append((e.dialog_id, ch))
        print("%s：%d 条" % (name, len(entries)))
        for kind, did, ln, w in warns:
            _print_warn(kind, did, ln, w)
        for did, ch in bad:
            print("  非法字符 %s: %s" % (did, glyphs.describe_char(ch)))
        total_bad += len(warns) + len(bad)
    print("合计问题 %d 处" % total_bad)
    return 0 if total_bad == 0 else 2


def main(argv=None):
    p = argparse.ArgumentParser(
        prog="dialog_tool",
        description="smlua dialog.lua <-> 可翻译文本 双向转换工具")
    p.add_argument("-C", "--root", default=".",
                   help="工作目录（含 dialog/ cn/ en/ 等子目录），默认当前目录")
    p.add_argument("-i", "--init", action="store_true",
                   help="先建好 dialog/ en/ table/ cn/ out/ warn/ 再退出"
                        "（Android 上没法手动建目录时用）")
    sub = p.add_subparsers(dest="cmd")

    sp = sub.add_parser("export", help="dialog/*.lua -> en/*.txt + table/*.txt")
    sp.set_defaults(func=cmd_export)

    sp = sub.add_parser("build", help="cn/*.txt -> out/*.lua (+ warn/)")
    sp.set_defaults(func=cmd_build)

    sp = sub.add_parser("check", help="只检查 cn/ 里的文本")
    sp.set_defaults(func=cmd_check)

    sp = sub.add_parser("init", help="建好 dialog/ en/ table/ cn/ out/ warn/")
    sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("gui", help="启动图形界面")
    sp.set_defaults(func=lambda a: __import__(
        "cnromhack_dialog.gui", fromlist=["main"]).main(a.root))

    args = p.parse_args(argv)
    pipeline.ensure_dialog(args.root)
    if args.init:
        dirs = pipeline.init_all(args.root)
        print("已创建：")
        for name in pipeline.ALL_DIRS:
            print("  " + dirs[name])
        return 0
    if not getattr(args, "cmd", None):
        p.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
