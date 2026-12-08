#!/usr/bin/env python3
"""Add review comments to a copy of a PDF."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from itertools import groupby
import json
from pathlib import Path
import sys


RED = (0.8, 0, 0)
REVIEW_AUTHOR = "thesis-reviewer"


@dataclass(frozen=True)
class Comment:
    page: int
    quote: str
    comment: str


def read_comments(path, page_count):
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list):
        raise ValueError("注釈データは JSON 配列で指定してください。")
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"注釈 {i}: JSON オブジェクトが必要です。")
        page = row.get("page")
        quote = row.get("quote", "")
        comment = row.get("comment")
        if type(page) is not int or not 1 <= page <= page_count:
            raise ValueError(f"注釈 {i}: page は 1〜{page_count} の整数で指定してください。")
        if not isinstance(quote, str) or not isinstance(comment, str) or not comment.strip():
            raise ValueError(f"注釈 {i}: quote と comment は文字列で指定してください。comment は必須です。")
        yield Comment(page, quote, comment.strip())


def text_blocks(page, pdf):
    """Keep each character alongside the span and direction needed for its quad."""
    flags = pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES
    for block in page.get_text("rawdict", flags=flags)["blocks"]:
        chars = []
        for line in block.get("lines", []):
            for span in line["spans"]:
                for char in span["chars"]:
                    if not char["c"].isspace():
                        chars.append((line["dir"], span, char))
        if chars:
            yield "".join(char["c"] for _, _, char in chars), chars


def find_quads(blocks, quote, pdf):
    target = "".join(quote.split())
    if not target:
        return []

    match = None
    for text, chars in blocks:
        start = text.find(target)
        if start < 0:
            continue
        if match is not None or text.find(target, start + 1) >= 0:
            return []
        match = chars[start:start + len(target)]

    quads = []
    for _, group in groupby(match or [], key=lambda item: id(item[1])):
        span_chars = list(group)
        direction, span, _ = span_chars[0]
        quad = pdf.recover_span_quad(direction, span, [char for _, _, char in span_chars])
        if quad.is_empty or not quad.is_convex:
            return []
        quads.append(quad)
    return quads


def annotate(document, comments_by_page, pdf):
    page_notes = []
    for number, comments in sorted(comments_by_page.items()):
        page = document[number - 1]
        blocks = list(text_blocks(page, pdf)) if any(item.quote.strip() for item in comments) else []
        notes = []
        for item in comments:
            quads = find_quads(blocks, item.quote, pdf)
            if quads:
                annotation = page.add_underline_annot(quads)
                annotation.set_info(title=REVIEW_AUTHOR, content=item.comment)
                annotation.set_colors(stroke=RED)
                annotation.update()
            else:
                notes.append(item.comment if not item.quote.strip() else f"引用：{item.quote}\n{item.comment}")

        if notes:
            corner = pdf.Rect(8, 8, 26, 26) * page.derotation_matrix
            point = corner.tl
            annotation = page.add_text_annot(point, "\n\n".join(notes), icon="Comment")
            annotation.set_info(title=REVIEW_AUTHOR)
            annotation.set_colors(stroke=RED)
            annotation.update()
            page_notes.append(number)
    return page_notes


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="PDF に赤い下線と添削コメントを付けて別保存します。")
    parser.add_argument("source", type=Path, help="元の PDF")
    parser.add_argument("comments", type=Path, help="page、quote、comment を持つ JSON 配列")
    parser.add_argument("-o", "--output", type=Path, help="出力 PDF。既定は元のファイル名に _添削済み を付けたもの")
    args = parser.parse_args()
    output = args.output or args.source.with_name(f"{args.source.stem}_添削済み.pdf")

    try:
        import pymupdf as pdf
    except ImportError:
        parser.exit(1, "PDF の注釈には PyMuPDF が必要です。python -m pip install pymupdf\n")

    try:
        with pdf.open(args.source) as document:
            if not document.is_pdf or document.needs_pass:
                raise ValueError("パスワードなしで開ける PDF を指定してください。")
            comments_by_page = defaultdict(list)
            for comment in read_comments(args.comments, len(document)):
                comments_by_page[comment.page].append(comment)
            page_notes = annotate(document, comments_by_page, pdf)
            annotated_pdf = document.tobytes()
        file = output.open("xb")
        try:
            with file:
                file.write(annotated_pdf)
        except BaseException:
            output.unlink(missing_ok=True)
            raise
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"PDF を保存できませんでした。{error}\n")

    print(f"添削PDFを保存しました。{output}")
    if page_notes:
        print("ページ注釈を付けたページ " + ", ".join(map(str, page_notes)))


if __name__ == "__main__":
    main()
