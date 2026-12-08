#!/usr/bin/env python3
"""日本語論文の表記・体裁を機械的に検査し、指摘の候補を出す。

入力は extract_text.py の出力（場所付きの行）か、.tex ファイル・ディレクトリ。
設定はプロファイル（Markdown）の最初の ```json ブロックから読む。
出力の各行: <チェックID>\t<場所>\t<該当箇所>\t<説明>
候補であって確定ではない。数式・コード・引用文の中の検出は、読んで除外すること。

usage: python lint_ja.py <extracted.txt | main.tex | tex_dir> [--profile thesis-review.profile.md]
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

JA = r"[ぁ-んァ-ヶー一-龠々〆]"
DEFAULT_PROFILE = Path(__file__).resolve().parent.parent / "references" / "default-profile.md"
COUNTERS = r"(?:つ|点|個|種類|名|人|回|章|節|段階|項目|件|台|通り|手法|条件|変数)"
UNITS = r"(?:ms|s|min|h|Hz|kHz|MHz|GHz|mm|cm|m|km|g|kg|KB|MB|GB|TB|px|fps|W|kW|V|A|dB|km/h|m/s)"


def load_profile(path):
    text = path.read_text(encoding="utf-8")
    m = re.search(r"```json\s*(\{.*?\})\s*```", text, re.S)
    if not m:
        sys.exit(f"{path} に json ブロックがありません。")
    return json.loads(m.group(1))


def read_lines(src):
    """(場所, 本文, TeXか) のリストを返す。"""
    if src.is_dir():
        files = sorted(src.rglob("*.tex"))
    else:
        files = [src]
    out = []
    for f in files:
        is_tex = f.suffix == ".tex"
        for i, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if is_tex:
                line = re.sub(r"(?<!\\)%.*", "", line)
                loc = f"{f.name}:{i}"
            elif "\t" in line and not line.startswith("#"):
                loc, line = line.split("\t", 1)
            else:
                continue
            if line.strip():
                out.append((loc, line, is_tex))
    return out


def snippet(line, m, width=18):
    s, e = max(0, m.start() - width), min(len(line), m.end() + width)
    return line[s:e].strip()


def lint(lines, prof):
    found = []

    def add(cid, loc, line, m, msg):
        found.append((cid, loc, snippet(line, m), msg))

    wrong_punct = "，．" if prof.get("punctuation") == "、。" else "、。"
    want = prof.get("punctuation", "、。")
    first_person = prof.get("first_person_forbidden", [])
    joined_tex = [(loc, l) for loc, l, t in lines if t]

    for loc, line, is_tex in lines:
        for m in re.finditer(f"(?<={JA})[{wrong_punct}]", line):
            add("N1", loc, line, m, f"句読点は「{want}」に統一")
        for m in re.finditer(f"(?<={JA})[,.](?![0-9A-Za-z])", line):
            add("N1", loc, line, m, f"和文中の半角の句読点。「{want}」に統一")
        if prof.get("colon") == "full":
            for m in re.finditer(f"{JA}\\s*:(?!//)", line):
                add("N2", loc, line, m, "和文中のコロンは全角「：」")
        if prof.get("paren_in_japanese") == "full":
            for m in re.finditer(f"\\((?=[^()]*{JA})[^()]*\\)", line):
                add("N2", loc, line, m, "和文中の括弧は全角「（）」")
        if prof.get("check_kanji_numerals"):
            for m in re.finditer(f"(?<![一-龠])[二三四五六七八九十]+{COUNTERS}", line):
                add("N3", loc, line, m, "数えられるものの数は算用数字")
        for m in re.finditer(f"(?<![A-Za-z0-9_.])\\d+(?:\\.\\d+)?{UNITS}(?![A-Za-z/])", line):
            add("N4", loc, line, m, "数値と単位の間に空白")
        for m in re.finditer(f"{JA} +{JA}", line):
            add("N5", loc, line, m, "和文中の余計な空白")
        if prof.get("section_ref") == "N節":
            for m in re.finditer(r"節\s*\d+(?:\.\d+)+", line):
                add("N6", loc, line, m, "節の参照は「3.2節」の形")
        else:
            for m in re.finditer(r"\d+(?:\.\d+)+\s*節", line):
                add("N6", loc, line, m, "節の参照は「節3.2」の形")
        for m in re.finditer(r"\d+\s*[～〜]\s*\d+", line):
            add("N8", loc, line, m, "数値の範囲は「--」（en dash）")
        if is_tex:
            for m in re.finditer(f"\"(?=[^\"]*{JA})[^\"]*\"", line):
                add("N8", loc, line, m, "TeX の引用符は ``…''")
        for m in re.finditer(r"(?:です|ます|でした|ました)[。．]", line):
            add("W7", loc, line, m, "本文は「である」調")
        for word in first_person:
            for m in re.finditer(f"{word}(?=[はがのにをも達たち])", line):
                add("W10", loc, line, m, f"一人称「{word}」は使わない")
        for m in re.finditer(r"\?\?|\[\?\]", line):
            add("B4", loc, line, m, "未解決の参照")
        for m in re.finditer(r"TODO|FIXME|後で(?:修正|直す|書く|追記)|あとで(?:修正|直す|書く)|要修正|ここに.{0,10}書く|仮置き", line):
            add("P1", loc, line, m, "作業メモの残り")
        for m in re.finditer(r"\*\*[^*]+\*\*|^\s*#{1,4} ", line):
            add("P2", loc, line, m, "Markdown の記法")
        if is_tex and prof.get("float_forbid_h"):
            for m in re.finditer(r"\\begin\{(?:figure|table)\*?\}\[([^\]]*)\]", line):
                if "h" in m.group(1).lower():
                    add("F6", loc, line, m, "図表の配置指定に h を使わず [tbp]")

    # 長い文（TeX はコマンドを除いて数える）
    limit = prof.get("max_sentence_chars", 120)
    buf, start, page = "", None, None
    for loc, line, is_tex in lines:
        text = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?(\{[^}]*\})?", "", line) if is_tex else line
        # 見出し・キャプション・ページ替わりで文を切る（句点のない短い行は見出しとみなす）
        cur_page = loc.split(":")[0]
        if cur_page != page or is_tex and text.strip() == "" or (
                not is_tex and len(text.strip()) < 30 and not re.search("[。．、，]", text)):
            buf, start = "", None
        page = cur_page
        if is_tex and re.match(r"\s*\\(section|subsection|subsubsection|chapter|caption|item|begin|end)", line):
            buf, start = "", None
            continue
        if start is None:
            start = loc
        for ch in text:
            buf += ch
            if ch in "。．":
                if len(buf.strip()) > limit:
                    found.append(("W3", start, buf.strip()[:40] + "…", f"一文が {len(buf.strip())} 字"))
                buf, start = "", loc

    # キャプションの位置（TeX のみ）: 図は下、表は上
    env, seen = None, []
    for loc, line in joined_tex:
        m = re.search(r"\\begin\{(figure|table)\*?\}", line)
        if m:
            env, seen = m.group(1), []
        if env:
            if re.search(r"\\caption", line):
                seen.append(("caption", loc))
            if re.search(r"\\includegraphics|\\begin\{tabular|\\begin\{tabularx", line):
                seen.append(("body", loc))
            if re.search(r"\\end\{(figure|table)\*?\}", line):
                order = [k for k, _ in seen]
                if "caption" in order and "body" in order:
                    cap_first = order.index("caption") < order.index("body")
                    cap_loc = dict(seen)["caption"]
                    if env == "figure" and cap_first:
                        found.append(("F3", cap_loc, "\\caption", "figure のキャプションは下に置く"))
                    if env == "table" and not cap_first:
                        found.append(("F3", cap_loc, "\\caption", "table のキャプションは上に置く"))
                env = None
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source", type=Path)
    ap.add_argument("--profile", type=Path)
    args = ap.parse_args()
    profile = args.profile
    if profile is None:
        local = Path.cwd() / "thesis-review.profile.md"
        profile = local if local.exists() else DEFAULT_PROFILE
    prof = load_profile(profile)
    found = lint(read_lines(args.source), prof)
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"# profile: {profile}")
    print("# 件数: " + ", ".join(f"{k}={v}" for k, v in sorted(Counter(f[0] for f in found).items())))
    for row in found:
        print("\t".join(row))


if __name__ == "__main__":
    main()
