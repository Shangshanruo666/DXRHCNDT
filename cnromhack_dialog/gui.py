# -*- coding: utf-8 -*-
"""图形界面（tkinter）。没有图形环境时请用 cli.py。"""

import os
import queue
import threading
import traceback

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import glyphs, pipeline

APP_TITLE = "CN RomHack Dialog Workflow"


class App(object):
    def __init__(self, root_dir="."):
        self.root_dir = os.path.abspath(root_dir)
        self.q = queue.Queue()
        self.worker = None

        self.win = tk.Tk()
        self.win.title(APP_TITLE)
        self.win.geometry("880x620")
        self.win.minsize(720, 480)

        pipeline.ensure_dialog(self.root_dir)
        self._build_ui()
        self._refresh_status()
        self.win.after(120, self._drain)

    # ------------------------------------------------------------ UI
    def _build_ui(self):
        pad = {"padx": 8, "pady": 4}

        top = ttk.LabelFrame(self.win, text="工作目录")
        top.pack(fill="x", **pad)
        self.var_root = tk.StringVar(value=self.root_dir)
        e = ttk.Entry(top, textvariable=self.var_root)
        e.pack(side="left", fill="x", expand=True, padx=(8, 4), pady=8)
        ttk.Button(top, text="选择…", command=self._pick_root).pack(
            side="left", padx=(0, 4), pady=8)
        ttk.Button(top, text="重新扫描", command=self._refresh_status).pack(
            side="left", padx=(0, 8), pady=8)

        info = ttk.LabelFrame(self.win, text="状态")
        info.pack(fill="x", **pad)
        self.var_status = tk.StringVar(value="")
        ttk.Label(info, textvariable=self.var_status, justify="left",
                  anchor="w").pack(fill="x", padx=8, pady=6)

        btns = ttk.Frame(self.win)
        btns.pack(fill="x", **pad)
        self.btn_export = ttk.Button(
            btns, text="① 导出 dialog → en/ + table/", command=self._do_export)
        self.btn_export.pack(side="left", padx=4)
        self.btn_build = ttk.Button(
            btns, text="② 生成 cn/ → out/ (+ warn/)", command=self._do_build)
        self.btn_build.pack(side="left", padx=4)
        self.btn_check = ttk.Button(btns, text="仅检查", command=self._do_check)
        self.btn_check.pack(side="left", padx=4)
        ttk.Button(btns, text="清空日志", command=self._clear).pack(
            side="right", padx=4)
        ttk.Button(btns, text="打开目录", command=self._open_dir).pack(
            side="right", padx=4)

        self.pb = ttk.Progressbar(self.win, mode="determinate")
        self.pb.pack(fill="x", padx=12, pady=(0, 4))

        box = ttk.LabelFrame(self.win, text="日志")
        box.pack(fill="both", expand=True, **pad)
        self.txt = tk.Text(box, wrap="none", height=20,
                           font=("Consolas", 10), undo=False)
        vs = ttk.Scrollbar(box, orient="vertical", command=self.txt.yview)
        hs = ttk.Scrollbar(box, orient="horizontal", command=self.txt.xview)
        self.txt.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        self.txt.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")

    # ------------------------------------------------------------ helpers
    def _pick_root(self):
        d = filedialog.askdirectory(initialdir=self.var_root.get() or ".")
        if d:
            self.var_root.set(d)
            self.root_dir = os.path.abspath(d)
            pipeline.ensure_dialog(self.root_dir)
            self._refresh_status()

    def _open_dir(self):
        d = self.var_root.get() or "."
        try:
            if os.name == "nt":
                os.startfile(d)
            else:
                import subprocess
                subprocess.Popen(["xdg-open", d])
        except Exception as exc:
            messagebox.showerror(APP_TITLE, "打不开：%s" % exc)

    def _clear(self):
        self.txt.delete("1.0", "end")

    def _log(self, msg):
        self.q.put(("log", msg))

    def _progress(self, i, total, msg):
        self.q.put(("progress", (i, total, msg)))

    def _drain(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.txt.insert("end", payload + "\n")
                    self.txt.see("end")
                elif kind == "progress":
                    i, total, msg = payload
                    self.pb["maximum"] = max(total, 1)
                    self.pb["value"] = i
                elif kind == "done":
                    self._enable(True)
                    self._refresh_status()
                    if payload:
                        messagebox.showinfo(APP_TITLE, payload)
        except queue.Empty:
            pass
        self.win.after(120, self._drain)

    def _enable(self, flag):
        state = "normal" if flag else "disabled"
        for b in (self.btn_export, self.btn_build, self.btn_check):
            b["state"] = state

    def _refresh_status(self):
        root = self.var_root.get() or "."
        dirs = pipeline.dir_paths(root)
        n_dialog = len(pipeline.list_lua(dirs[pipeline.DIR_DIALOG]))
        n_en = len(pipeline.list_txt(dirs[pipeline.DIR_EN]))
        n_table = len(pipeline.list_txt(dirs[pipeline.DIR_TABLE]))
        n_cn = len(pipeline.list_txt(dirs[pipeline.DIR_CN]))
        n_out = len(pipeline.list_lua(dirs[pipeline.DIR_OUT]))
        n_warn = len(pipeline.list_txt(dirs[pipeline.DIR_WARN]))
        gpath = glyphs.find_glyph_file(root)
        gn = len(glyphs.GlyphTable(gpath).chars) if gpath else 0
        self.var_status.set(
            "dialog/ %d 个 lua      en/ %d 个 txt      table/ %d 个 txt\n"
            "cn/ %d 个 txt          out/ %d 个 lua     warn/ %d 份报告\n"
            "字形表：%s（%d 字符）"
            % (n_dialog, n_en, n_table, n_cn, n_out, n_warn,
               gpath or "未找到", gn))

    # ------------------------------------------------------------ 任务
    def _run(self, name, fn):
        if self.worker and self.worker.is_alive():
            messagebox.showwarning(APP_TITLE, "上一个任务还没结束")
            return
        self._enable(False)
        self.pb["value"] = 0
        self._log("")
        self._log("=== %s ===" % name)

        def body():
            try:
                msg = fn()
            except Exception:
                self._log(traceback.format_exc())
                msg = "出错了，详见日志"
            self.q.put(("done", msg))

        self.worker = threading.Thread(target=body, daemon=True)
        self.worker.start()

    def _root(self):
        r = self.var_root.get() or "."
        self.root_dir = os.path.abspath(r)
        return self.root_dir

    def _do_export(self):
        def fn():
            jobs = pipeline.run_export(self._root(), self._progress)
            if not jobs:
                self._log("dialog/ 里没有 .lua 文件")
                return "dialog/ 是空的"
            for job in jobs:
                for line in job.messages:
                    self._log("  " + line)
            ok = sum(1 for j in jobs if j.ok)
            self._log("导出完成：%d/%d" % (ok, len(jobs)))
            return "已导出 %d 个文件到 en/ 和 table/" % ok
        self._run("导出", fn)

    def _do_build(self):
        def fn():
            jobs, reports = pipeline.run_build(self._root(), self._progress)
            if not jobs:
                self._log("cn/ 里没有 .txt 文件")
                return "cn/ 是空的"
            for job in jobs:
                for line in job.messages:
                    self._log("  " + line)
                for kind, did, ln, w in job.warnings:
                    self._log("  ! %s %s (%s): %s"
                              % ("选项行合计 %.2f 全角（上限 6，不含 /）" % (w / 3.0)
                                 if kind == "option"
                                 else "行宽 %.2f 全角（上限 8）" % (w / 3.0),
                                 did, ln))
                for did, ch, _body in job.bad_chars:
                    self._log("  ! 非法字符 %s: %s"
                              % (did, glyphs.describe_char(ch)))
            self._log("生成完成：%d 个文件" % len(jobs))
            if reports:
                for p in reports:
                    self._log("  报告 -> " + os.path.basename(p))
                return ("已生成 %d 个 lua 到 out/；%d 个文件有问题，"
                        "见 warn/" % (len(jobs), len(reports)))
            return "已生成 %d 个 lua 到 out/，未发现问题" % len(jobs)
        self._run("生成", fn)

    def _do_check(self):
        def fn():
            from . import convert
            root = self._root()
            dirs = pipeline.dir_paths(root)
            names = pipeline.list_txt(dirs[pipeline.DIR_CN])
            if not names:
                return "cn/ 里没有 .txt 文件"
            gpath = glyphs.find_glyph_file(root)
            gtable = glyphs.GlyphTable(gpath)
            total = 0
            for k, name in enumerate(names):
                self._progress(k, len(names), name)
                with open(os.path.join(dirs[pipeline.DIR_CN], name),
                          "r", encoding="utf-8-sig", errors="replace") as f:
                    blocks = convert.parse_blocks(f.read())
                entries, warns = convert.blocks_to_entries(blocks, {})
                self._log("%s：%d 条" % (name, len(entries)))
                for kind, did, ln, w in warns:
                    self._log("  %s %s (%s): %s"
                              % ("选项行合计 %.2f 全角（上限 6，不含 /）" % (w / 3.0)
                                 if kind == "option"
                                 else "行宽 %.2f 全角（上限 8）" % (w / 3.0),
                                 did, ln))
                    total += 1
                for e in entries:
                    for ch in gtable.illegal_in("\n".join(e.body_lines)):
                        self._log("  非法字符 %s: %s"
                                  % (e.dialog_id, glyphs.describe_char(ch)))
                        total += 1
            self._log("合计问题 %d 处" % total)
            return "检查完成，问题 %d 处" % total
        self._run("仅检查", fn)

    def run(self):
        self.win.mainloop()


def main(root_dir="."):
    App(root_dir).run()
    return 0


if __name__ == "__main__":
    main()
