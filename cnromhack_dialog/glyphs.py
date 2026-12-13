# -*- coding: utf-8 -*-
"""cn_glyphs.h 字符表读取与越界检测。"""

import os
import re
import unicodedata

GLYPH_LINE = re.compile(r'\{\s*"(.)"\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}')

# 这些符号由原版字体 / 引擎自己画，不算非法字符（ASCII 的本来也一律放行）
SAFE_SYMBOLS = set("=*★☆$^|<>+")


class GlyphTable(object):
    """cn_glyphs.h 里登记过的全角字符集合。"""

    def __init__(self, path=None):
        self.path = path
        self.chars = set()
        self.width = {}
        if path and os.path.isfile(path):
            self.load(path)

    def load(self, path):
        self.path = path
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            for line in f:
                m = GLYPH_LINE.search(line)
                if not m:
                    continue
                ch = m.group(1)
                self.chars.add(ch)
                try:
                    self.width[ch] = int(m.group(2))
                except ValueError:
                    self.width[ch] = 32

    def __contains__(self, ch):
        return ch in self.chars

    def is_ascii_ok(self, ch):
        """ASCII 走的是原版字体（半角），一律放行。"""
        return ord(ch) < 128

    def illegal_in(self, text):
        """返回 text 里所有「占全角宽度但不在字符表内」的字符（去重保序）。"""
        bad = []
        seen = set()
        for ch in text:
            if ch in ("\n", "\r", "\t"):
                continue
            if self.is_ascii_ok(ch):
                continue
            if ch in SAFE_SYMBOLS:
                continue
            if unicodedata.east_asian_width(ch) not in ("W", "F", "A"):
                continue
            if ch in self.chars:
                continue
            if ch in seen:
                continue
            seen.add(ch)
            bad.append(ch)
        return bad


def find_glyph_file(start_dir):
    """在给定目录及上层目录里找 cn_glyphs.h。"""
    d = os.path.abspath(start_dir)
    for _ in range(6):
        p = os.path.join(d, "cn_glyphs.h")
        if os.path.isfile(p):
            return p
        nd = os.path.dirname(d)
        if nd == d:
            break
        d = nd
    return None


def describe_char(ch):
    """给报告用的字符描述。"""
    try:
        name = unicodedata.name(ch)
    except ValueError:
        name = "UNKNOWN"
    return "U+%04X %s (%s)" % (ord(ch), ch, name)
