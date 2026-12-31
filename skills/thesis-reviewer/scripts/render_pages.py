#!/usr/bin/env python3
"""論文 PDF のページを、図表を目で確かめるための PNG 画像にする。

ページを指定しなければ、図表のキャプションか画像があるページだけを書き出す。
出力の各行: p<ページ>\\t<画像のパス>\\t<そのページのキャプション>
本文に番号が出るのにキャプションが見つからない図表は、最後に番号を示す。
PyMuPDF（pymupdf）が必要。

usage: python render_pages.py <paper.pdf> [-o pages] [--pages 3,5-8]
       python render_pages.py <paper.pdf> --pages 12 --clip 0,50,100,100   # 下半分を拡大
"""
import argparse
import re
import sys
from pathlib import Path

from cross_checks import LEADER, MENTION, caption, label

PAGE_DPI, CLIP_DPI = 130, 300


def page_numbers(spec, page_count):
    numbers = set()
    for part in spec.split(","):
        m = re.fullmatch(r"\s*(\d+)(?:-(\d+))?\s*", part)
        if not m:
            raise ValueError(f"--pages は 3,5-8 の形で指定してください: {spec}")
        first, last = int(m.group(1)), int(m.group(2) or m.group(1))
        if not 1 <= first <= last <= page_count:
            raise ValueError(f"--pages は 1〜{page_count} の範囲で指定してください: {part.strip()}")
        numbers.update(range(first, last + 1))
    return sorted(numbers)


def clip_percent(spec):
    try:
        x0, y0, x1, y1 = (int(v) for v in spec.split(","))
    except ValueError:
        raise ValueError(f"--clip は 左,上,右,下 を整数の百分率で指定してください: {spec}") from None
    if not (0 <= x0 < x1 <= 100 and 0 <= y0 < y1 <= 100):
        raise ValueError(f"--clip は 0〜100 で、左<右、上<下 にしてください: {spec}")
    return x0, y0, x1, y1


def captions(page):
    """行頭に図表番号がある行。本文と紛らわしい行も残し、図のあるページを落とさない。"""
    prose = re.compile(r"\s*(?:[はにをのとがでへやも、。，](?!\S*[:：])|および|及び|\s(?:shows?|presents?|illustrates?|summarizes?|lists?|and|is|are)\b)", re.I)
    found = []
    for line in map(str.strip, page.get_text().splitlines()):
        m = MENTION.match(line)
        if m and not LEADER.search(line) and not prose.match(line, m.end()):
            found.append(line)
    return found


def without_caption(document):
    """本文に出てくるのに、キャプションが見つからない図表の番号。"""
    mentioned, found = {}, set()
    for page in document:
        text = page.get_text()
        for m in MENTION.finditer(text):
            mentioned.setdefault(label(m.group(1), m.group(2)), "".join(m.group().split()))
        found.update(filter(None, map(caption, text.splitlines())))
    return [name for key, name in mentioned.items() if key not in found]


def render(document, numbers, clip, dpi, out_dir, pdf):
    for index, page in enumerate(document, 1):
        found = captions(page)
        if numbers is None:
            if not found and not page.get_image_info():
                continue
        elif index not in numbers:
            continue
        area, suffix = page.rect, ""
        if clip:
            x0, y0, x1, y1 = clip
            w, h = area.width / 100, area.height / 100
            area = pdf.Rect(x0 * w, y0 * h, x1 * w, y1 * h)
            suffix = "_" + "-".join(map(str, clip))
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"page-{index:03d}{suffix}.png"
        page.get_pixmap(dpi=dpi, clip=area).save(path)
        yield index, path, found


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="PDF のページを PNG 画像にします。")
    ap.add_argument("source", type=Path)
    ap.add_argument("-o", "--out", type=Path, default=Path("pages"), help="出力フォルダ。既定は pages")
    ap.add_argument("--pages", help="書き出すページ（例: 3,5-8）。省略すると図表のあるページ")
    ap.add_argument("--clip", help="切り出す範囲。左,上,右,下 をページに対する百分率で（例: 0,50,100,100）")
    ap.add_argument("--dpi", type=int, help=f"解像度。既定は {PAGE_DPI}、--clip のときは {CLIP_DPI}")
    args = ap.parse_args()
    if args.dpi is not None and args.dpi <= 0:
        ap.error("--dpi は正の整数で指定してください。")
    if args.clip and not args.pages:
        ap.error("--clip は --pages と一緒に指定してください。")

    try:
        import pymupdf as pdf
    except ImportError:
        ap.exit(1, "ページの画像化には PyMuPDF が必要です。python -m pip install pymupdf\n")

    try:
        with pdf.open(args.source) as document:
            numbers = page_numbers(args.pages, len(document)) if args.pages else None
            clip = clip_percent(args.clip) if args.clip else None
            dpi = args.dpi or (CLIP_DPI if clip else PAGE_DPI)
            count = 0
            for index, path, found in render(document, numbers, clip, dpi, args.out, pdf):
                print(f"p{index}\t{path}\t{' / '.join(found)}")
                count += 1
            print(f"# 全 {len(document)} ページ中 {count} ページを書き出しました。")
            if numbers is None and (names := without_caption(document)):
                print(f"# キャプションが見つからない図表: {'、'.join(names)}。--pages でページを指定して確かめる")
    except (OSError, RuntimeError, ValueError) as error:
        ap.exit(1, f"ページを画像にできませんでした。{error}\n")


if __name__ == "__main__":
    main()
