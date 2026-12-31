#!/usr/bin/env python3
"""論文の本文を、場所付きの行テキストにする。

PDF: 各行の先頭に `p<ページ>:<行>` を付ける。PyMuPDF（pymupdf）か pypdf が必要。
TeX: `<ファイル>:<行>` を付ける。ファイルを渡すと \\input / \\include / \\subfile の先も続けて出力する。
     ディレクトリを渡すと、中の .tex をすべて名前順に出力する。

usage: python extract_text.py <paper.pdf | main.tex | tex_dir> [-o out.txt]
"""
import argparse
import re
import sys
from pathlib import Path


TEX_CHILD = re.compile(r"\\(?:input|include|subfile)\s*\{([^{}]+)\}")
TEX_COMMENT = re.compile(r"(?<!\\)%.*")


def tex_files(path):
    """原稿の (表示名, ファイル) の一覧と、読めなかった \\input 先の名前を返す。"""
    if path.is_dir():
        return [(f.relative_to(path).as_posix(), f) for f in sorted(path.rglob("*.tex"))], []
    root, files, missing = path.parent, [(path.name, path)], []
    seen = {path.resolve()}

    def follow(f):
        text = TEX_COMMENT.sub("", f.read_text(encoding="utf-8", errors="replace"))
        for name in TEX_CHILD.findall(text):
            name = name.strip()
            options = [base / (name + ext) for base in (root, f.parent) for ext in ("", ".tex")]
            child = next((c for c in options if c.is_file()), None)
            if child is None:
                missing.append(name)
            elif child.suffix == ".tex" and child.resolve() not in seen:
                seen.add(child.resolve())
                shown = child.resolve()
                base = root.resolve()
                files.append((shown.relative_to(base).as_posix() if base in shown.parents else child.name, child))
                follow(child)

    follow(path)
    return files, missing


def pdf_pages(path):
    try:
        import pymupdf
        with pymupdf.open(path) as doc:
            return [page.get_text() for page in doc]
    except ImportError:
        pass
    try:
        from pypdf import PdfReader
        return [page.extract_text() or "" for page in PdfReader(path).pages]
    except ImportError:
        sys.exit("PDF を読むには `pip install pymupdf` または `pip install pypdf` が必要です。")


def garbled_ratio(text):
    """文字化けの目安。置換文字と私用領域の文字の割合。"""
    if not text:
        return 0.0
    bad = sum(1 for ch in text if ch == "�" or 0xE000 <= ord(ch) <= 0xF8FF)
    return bad / len(text)


def from_pdf(path):
    out, warn = [], []
    for i, text in enumerate(pdf_pages(path), 1):
        if garbled_ratio(text) > 0.05:
            warn.append(i)
        lines = [l for l in text.replace("\0", "").splitlines() if l.strip()]
        if not lines:
            warn.append(i)
        out += [f"p{i}:{j}\t{l}" for j, l in enumerate(lines, 1)]
    if warn:
        out.insert(0, f"# 注意: 文字化けまたは本文なしのページ: {','.join(map(str, sorted(set(warn))))}。"
                      "これらのページは画像で読むこと。")
    return out


def from_tex(path):
    files, missing = tex_files(path)
    out = [f"# 注意: 読めない \\input の先: {', '.join(missing)}"] if missing else []
    for name, f in files:
        for j, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if line.strip():
                out.append(f"{name}:{j}\t{line}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("-o", "--out", type=Path)
    args = ap.parse_args()
    src = args.source
    lines = from_pdf(src) if src.suffix.lower() == ".pdf" else from_tex(src)
    text = "\n".join(lines) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"{len(lines)} 行を {args.out} に書き出しました。")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
