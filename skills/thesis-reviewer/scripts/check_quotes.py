#!/usr/bin/env python3
"""添削の指摘に引用した原文が、論文の本文に実在するかを確かめる。

添削は、レポート（Markdown の `> ` 行）か、annotate_pdf.py に渡す JSON。
空白と改行と、英字の間のハイフン（行末の分綴と区別できない）は無視する。ページをまたぐ引用は、間にある柱とノンブルを除いて照合する。
次のページの先頭に図表が入って文が分かれた引用は、図表を飛ばして照合し、説明にそう書く。
出力の各行: <判定>\\t<添削の場所>\\t<本文の場所>\\t<説明>
  一致       本文にある
  図中       `> （図中）` で始まる、画像から読み取った文字。照合できないので、画像で確かめる
  表記違い   全角・半角などを除けば本文にある。原文どおりに直す
  場所違い   本文にあるが、指摘の見出しに書いたページやファイルにはない
  なし       本文にない。最も近い原文を示す
終了コード 0 = 直すものがない、1 = 表記違い・場所違い・なしがある、2 = 入力を読めない

usage: python check_quotes.py <extracted.txt | main.tex | tex_dir> <review.md | comments.json>
"""
import argparse
import bisect
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from cross_checks import LIGATURES
from lint_ja import read_lines

PAGE = re.compile(r"(?<![A-Za-z])p\.?\s*(\d+)(?:\s*[-–〜～]\s*p?\.?\s*(\d+))?")
TEX_FILE = re.compile(r"[\w./\-]+\.tex")
IN_FIGURE = "（図中）"
EDGE_LINES = 6  # 柱とノンブルを探す、ページの先頭と末尾の行数


@dataclass(frozen=True)
class Quote:
    where: str
    text: str
    places: frozenset  # 指摘に書かれたページ（p5）かファイル名（a.tex）。なければ空


def places_in(heading):
    """見出しの「／」より前にある場所を読む。後ろは根拠の ID（P2 など）。"""
    head = heading.rsplit("／", 1)[0]
    pages = {f"p{n}" for m in PAGE.finditer(head) for n in range(int(m.group(1)), int(m.group(2) or m.group(1)) + 1)}
    return frozenset(pages | {Path(name).name for name in TEX_FILE.findall(head)})


def report_quotes(text):
    quotes, places, block, start = [], frozenset(), [], 0

    def flush():
        if any(line.strip() for line in block):
            quotes.append(Quote(f"{start}行", "".join(block), places))
        block.clear()

    for i, line in enumerate(text.splitlines(), 1):
        if line.startswith(">"):
            if not block:
                start = i
            block.append(line[1:].strip())
            continue
        flush()
        if line.startswith("#"):
            places = places_in(line)
    flush()
    return quotes


def json_quotes(text):
    rows = json.loads(text)
    if not isinstance(rows, list) or not all(
            isinstance(r, dict) and type(r.get("page")) is int and isinstance(r.get("quote", ""), str) for r in rows):
        raise ValueError("注釈データは、整数の page と文字列の quote を持つオブジェクトの配列で書いてください。")
    return [Quote(f"{i}件目", r["quote"], frozenset([f"p{r['page']}"]))
            for i, r in enumerate(rows, 1) if r.get("quote", "").strip()]


def place_of(loc):
    return loc.rsplit(":", 1)[0]


def running_heads(lines):
    """柱とノンブルの行番号を {行番号: ノンブルか} で返す。

    ノンブルは、ページの端にある数字だけの行で、PDF のページ番号との差が別のページでも同じもの。
    柱は、ページの端から途切れずに続き、数字を除くと別のページの端にも同じ行があるもの。句点で終わる行は本文とみなす。
    """
    pages = defaultdict(list)
    for i, (loc, _, _) in enumerate(lines):
        if re.match(r"p\d+:", loc):
            pages[int(place_of(loc)[1:])].append(i)
    edges = {page: (rows[:EDGE_LINES], rows[::-1][:EDGE_LINES]) for page, rows in pages.items()}

    def key(i):
        return re.sub(r"[\s\d]", "", lines[i][1])

    seen, offsets = defaultdict(set), defaultdict(set)
    for page, (top, bottom) in edges.items():
        for i in top + bottom:
            seen[key(i)].add(page)
            if lines[i][1].strip().isdecimal():
                offsets[int(lines[i][1]) - page].add(page)

    heads = {}
    for page, both in edges.items():
        for edge in both:
            unbroken = True
            for i in edge:
                text = lines[i][1].strip()
                if text.isdecimal() and len(offsets[int(text) - page]) >= 2:
                    heads[i] = True
                    continue
                unbroken = unbroken and key(i) != "" and len(seen[key(i)]) >= 2 and text[-1] not in "。．"
                if unbroken:
                    heads[i] = False
    return heads


class Body:
    """空白を除いた本文。文字の位置から元の行の場所を引ける。"""

    def __init__(self, lines, normalize=False):
        self.normalize = normalize
        self.locs, self.starts, parts, size = [], [], [], 0
        for i, (loc, line, _) in enumerate(lines):
            part = self.squeeze(line)
            if re.search("[A-Za-z]-$", part) and i + 1 < len(lines) and re.match(r"\s*[A-Za-zﬀ-ﬄ]", lines[i + 1][1]):
                part = part[:-1]
            self.locs.append(loc)
            self.starts.append(size)
            parts.append(part)
            size += len(part)
        self.text = "".join(parts)

    def squeeze(self, text):
        if self.normalize:
            text = unicodedata.normalize("NFKC", text)
        return re.sub("(?<=[A-Za-z])-(?=[A-Za-z])", "", "".join(text.translate(LIGATURES).split()))

    def loc(self, pos):
        return self.locs[bisect.bisect_right(self.starts, pos) - 1]

    def find(self, quote):
        target, found, pos = self.squeeze(quote), [], -1
        while target and (pos := self.text.find(target, pos + 1)) >= 0:
            found.append((self.loc(pos), self.loc(pos + len(target) - 1)))
        return found

    def find_over_float(self, quote):
        """ページの末尾で切れ、次のページの途中の行頭から続く引用。間の図表を飛ばす。"""
        target, found = self.squeeze(quote), []
        pages = [i for i in range(1, len(self.locs)) if place_of(self.locs[i]) != place_of(self.locs[i - 1])]
        for first, last in zip(pages, pages[1:] + [len(self.locs)]):
            for k in range(2, len(target) - 1):
                if self.text.endswith(target[:k], 0, self.starts[first]):
                    found += [(self.locs[first - 1], self.locs[i]) for i in range(first + 1, last)
                              if self.text.startswith(target[k:], self.starts[i])]
        return found


def nearest(body, quote):
    target = body.squeeze(quote)
    m = SequenceMatcher(None, body.text, target, autojunk=False).find_longest_match(
        0, len(body.text), 0, len(target))
    if m.size < 4:
        return "-", "近い原文も見つからない"
    start = max(0, m.a - m.b)
    return body.loc(m.a), f"近い原文: {body.text[start:start + len(target)]}"


def covers(span, places):
    first, last = (place_of(loc) for loc in span)
    if re.fullmatch(r"p\d+", first) and re.fullmatch(r"p\d+", last):
        return any(f"p{n}" in places for n in range(int(first[1:]), int(last[1:]) + 1))
    return Path(first).name in places or Path(last).name in places


def judge(quote, full, joined):
    """full は本文そのまま、joined は柱を除いた本文。どちらも (そのまま, 文字の種類をそろえたもの) の組。"""
    if quote.text.startswith(IN_FIGURE):
        return "図中", "-", "画像で確かめる"
    for i, status in enumerate(("一致", "表記違い")):
        spans = full[i].find(quote.text)
        # 柱を除いた本文での一致は、ページをまたぐ引用だけ認める
        spans += [s for s in joined[i].find(quote.text) if place_of(s[0]) != place_of(s[1]) and s not in spans]
        if not spans:
            continue
        where = "、".join(first for first, _ in spans[:3]) + (f" ほか計{len(spans)}か所" if len(spans) > 3 else "")
        if status == "表記違い":
            return status, where, "全角・半角や文字の種類が原文と違う"
        if quote.places and not any(covers(s, quote.places) for s in spans):
            return "場所違い", where, f"指摘に書いた場所は {'、'.join(sorted(quote.places))}"
        return status, where, ""
    spans = [s for s in joined[0].find_over_float(quote.text) if not quote.places or covers(s, quote.places)]
    if spans:
        return "一致", spans[0][0], f"{spans[0][1]} に続く。間に図表がある。文がつながるかを読んで確かめる"
    return ("なし", *nearest(full[0], quote.text))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="添削に引用した原文が論文にあるかを確かめます。")
    ap.add_argument("source", type=Path, help="extract_text.py の出力か TeX")
    ap.add_argument("review", type=Path, help="添削レポート（.md）か注釈データ（.json）")
    args = ap.parse_args()
    try:
        text = args.review.read_text(encoding="utf-8-sig")
        quotes = json_quotes(text) if args.review.suffix.lower() == ".json" else report_quotes(text)
        lines = read_lines(args.source)
        if not lines:
            raise ValueError("本文がありません。extract_text.py の出力か TeX を渡してください。")
    except (OSError, ValueError) as error:
        ap.exit(2, f"入力を読めませんでした。{error}\n")
    heads = running_heads(lines)
    body = [line for i, line in enumerate(lines) if i not in heads]
    full, joined = ([Body(view), Body(view, normalize=True)] for view in (lines, body))
    rows = [(quote, *judge(quote, full, joined)) for quote in quotes]
    counts = Counter(status for _, status, _, _ in rows)
    print(f"# 引用 {len(rows)} 件: " + ("、".join(f"{k} {v} 件" for k, v in counts.items()) or "行頭が「> 」の引用がない"))
    for quote, status, where, note in rows:
        head = "".join(quote.text.split())[:30]
        print(f"{status}\t{quote.where}\t{where}\t「{head}」{note and ' ' + note}")
    sys.exit(1 if set(counts) - {"一致", "図中"} else 0)


if __name__ == "__main__":
    main()
