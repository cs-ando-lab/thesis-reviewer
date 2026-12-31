#!/usr/bin/env python3
"""日本語論文の表記・体裁と、引用・図表番号の対応を機械的に検査し、指摘の候補を出す。

入力は extract_text.py の出力（場所付きの行）か、.tex ファイル・ディレクトリ。
設定はプロファイル（Markdown）の最初の ```json ブロックから読む。
出力の各行: <チェックID>\t<場所>\t<該当箇所>\t<説明>
候補であって確定ではない。数式・コード・引用文の中の検出は、読んで除外すること。

usage: python lint_ja.py <extracted.txt | main.tex | tex_dir> [--profile thesis-review.profile.md]
"""
import argparse
import bisect
import json
import re
import sys
from collections import Counter
from pathlib import Path

from cross_checks import JA, LEADER, LIST_END, REF_HEADING, check_document
from extract_text import TEX_COMMENT, tex_files

ACKNOWLEDGMENT = re.compile(r"(?:第?[\dA-Z.]*章?)謝辞\d*")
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
    from_tex = src.is_dir() or src.suffix == ".tex"
    out = []
    for name, f in tex_files(src)[0] if from_tex else [(src.name, src)]:
        for i, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if from_tex:
                loc = f"{name}:{i}"
            elif "\t" in line and not line.startswith("#"):
                loc, line = line.split("\t", 1)
            else:
                continue
            is_tex = from_tex or re.search(r"\.tex:\d+$", loc) is not None
            if is_tex:
                line = TEX_COMMENT.sub("", line)
            if line.strip():
                out.append((loc, line, is_tex))
    return out


def snippet(line, m, width=18):
    s, e = max(0, m.start() - width), min(len(line), m.end() + width)
    return line[s:e].strip()


def acknowledgment(lines):
    """「です・ます」で書いてよい謝辞の行番号。見出しから、次の見出しかページの終わりまで。"""
    rows, page = set(), None
    for i, (loc, line, is_tex) in enumerate(lines):
        head = re.search(r"\\(?:chapter|section)\*?\s*\{([^{}]*)\}", line) if is_tex else None
        title = re.sub(r"\s", "", head.group(1) if head else line)
        if ACKNOWLEDGMENT.fullmatch(title):
            page = loc.rsplit(":", 1)[0]
        elif head or REF_HEADING.fullmatch(title) or loc.rsplit(":", 1)[0] != page:
            page = None
        # 見出しが main.tex にあり、中身だけを別のファイルに書いた謝辞は、ファイル名で見分ける
        if page or is_tex and re.search("acknowledg|shaji|謝辞", loc, re.I):
            rows.add(i)
    return rows


def body_of_tex(lines):
    """\\begin{document} より前の設定を除いた行。"""
    starts = {loc.rsplit(":", 1)[0]: i for i, (loc, line, is_tex) in enumerate(lines) if is_tex and "\\begin{document}" in line}
    return [row for i, row in enumerate(lines) if i >= starts.get(row[0].rsplit(":", 1)[0], 0)]


def lint(lines, prof):
    lines = body_of_tex(lines)
    found = []

    def add(cid, loc, line, m, msg):
        found.append((cid, loc, snippet(line, m), msg))

    want = prof.get("punctuation", "、。")
    wrong_punct = "".join(c for c in "、。，．" if c not in want)
    polite = acknowledgment(lines)
    # 2段組では行が短いので、見出しとみなす長さを本文の行の長さに合わせる
    widths = sorted(len(line.strip()) for _, line, _ in lines)
    usual = widths[len(widths) * 3 // 4] if widths else 0
    short = 30 if usual >= 30 else max(15, usual * 3 / 4)
    first_person = prof.get("first_person_forbidden", [])
    joined_tex = [(loc, l) for loc, l, t in lines if t]

    for i, (loc, line, is_tex) in enumerate(lines):
        if not LEADER.search(line):
            for m in re.finditer(f"(?<=[ぁ-んァ-ヶー一-龠々〆A-Za-z）)」\\]])[{wrong_punct}]", line):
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
        for m in re.finditer(f"(?<![A-Za-z0-9_.={{])(?<![={{]-)\\d+(?:\\.\\d+)?{UNITS}(?![A-Za-z/])", line):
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
        for m in re.finditer(r"(?:です|ます|でした|ました)[。．]", "" if i in polite else line):
            add("W7", loc, line, m, "本文は「である」調")
        for word in first_person:
            for m in re.finditer(f"(?<![一-龠々]){word}(?=[はがのにをも達た自、])", line):
                add("W10", loc, line, m, f"一人称「{word}」は使わない")
        before = JA if is_tex else "[A-Za-z0-9ぁ-んァ-ヶー一-龠々]"  # TeX の \item[] は空の引用ではない
        for m in re.finditer(rf"\?\?|\[\?\]|(?<={before})(?<!の)(?<!配列)(?<!リスト)\s?(?:\[\]|［］)", line):
            add("B4", loc, line, m, "未解決の参照")
        for m in re.finditer(r"TODO|FIXME|後で(?:修正|直す|書く|追記)|あとで(?:修正|直す|書く)|要修正|ここに.{0,10}書く|仮置き"
                             r"|^\s*//.*[ぁ-ん]|【(?:要確認|相談|仮(?!説|定|想|名))|(?:図|表|式|節|章)\s*[○〇]{2,}", line):
            add("P1", loc, line, m, "作業メモの残り")
        following = lines[i + 1][1].strip() if i + 1 < len(lines) and lines[i + 1][0].rsplit(":", 1)[0] == loc.rsplit(":", 1)[0] else ""
        for m in re.finditer(r"(?:を|について)(?:書く|載せる)\s*$", line):
            wrapped = following and usual >= 15 and len(line.strip()) >= usual * 0.85  # 紙面の幅いっぱいで折り返した行
            if not wrapped and not re.match("[ぁ-ん、。，．]", following):  # 「感想を書く」と次の行の「よう依頼した」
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
        text = line
        if is_tex:
            text = re.sub(r"\\(?:textbf|textit|textgt|textsf|texttt|emph|underline)\{([^{}]*)\}", r"\1", text)
            text = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?(\{[^}]*\})?", "", text)
        # 見出し・キャプション・ページ替わりで文を切る（句点のない短い行は見出しとみなす）
        cur_page = loc.split(":")[0]
        if cur_page != page or is_tex and text.strip() == "" or (
                not is_tex and len(text.strip()) < short and not re.search("[。．、，]", text)):
            buf, start = "", None
        page = cur_page
        if is_tex and re.match(r"\s*\\(section|subsection|subsubsection|chapter|caption|begin|end)\b", line):
            buf, start = "", None
            continue
        if is_tex and re.match(r"\s*\\item\b", line):
            buf, start = "", None
        for ch in text:
            if start is None and not ch.isspace():
                start = loc
            buf += ch
            if ch in "。．":
                if len(buf.strip()) > limit:
                    found.append(("W3", start, buf.strip()[:40] + "…", f"一文が {len(buf.strip())} 字"))
                buf, start = "", None

    # キャプションの位置（TeX のみ）: 図は下、表は上
    env, seen = None, []
    for loc, line in joined_tex:
        m = re.search(r"\\begin\{(figure|table)\*?\}", line)
        if m:
            env, seen = m.group(1), []
        if env:
            for m in re.finditer(r"\\caption|\\includegraphics|\\begin\{(?:tabular|tblr|longtblr|tikzpicture|lstlisting|verbatim)", line):
                seen.append(("caption" if m.group(0) == "\\caption" else "body", loc))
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


CITE = re.compile(r"\\(?!setcite|citestyle|citetext|bibcite)([A-Za-z]*cite[A-Za-z]*)\*?((?:\s*(?:\[[^\]]*\]|\([^()]*\)))*\s*\{[^{}]*\}"
                  r"(?:(?:\s*\[[^\]]*\])*\s*\{[^{}]*\})*)")
BIBITEM = re.compile(r"\\bibitem\s*(?:\[[^\]]*\]\s*)?\{([^{}]*)\}")
BIB_FILE = re.compile(r"\\(?:bibliography|addbibresource)\s*(?:\[[^\]]*\]\s*)?\{([^{}]*)\}")
BIB_ENTRY = re.compile(r"@(?!string|comment|preamble)[A-Za-z]+\s*[{(]\s*([^\s,{}]+)\s*,", re.I)
NUM_CITE = re.compile(r"(?<!段階)(?<!段階評価)(?<!尺度)(?<!区間)(?<!範囲)\[(\s*\d{1,3}(?:\s*[,、\-–−]\s*\d{1,3})*\s*)(?:[,、]\s*(?:pp?\.|第|図|表|Sec|Fig|Table|Chap)[^\]]*)?\]")
NUM_RANGE = re.compile(r"\[(\d{1,3})\](\s*)[-–—−~〜～](\s*)\[(\d{1,3})\]")  # [1]–[3]
HALF = str.maketrans("［］，－０１２３４５６７８９", "[],-0123456789")


def tex_references(text, src):
    """TeX の (引用 [(キー, 位置)], 文献 {キー: 位置}, 未引用を調べられるキー) を返す。文献を読めなければ文献は空。"""
    cites, listed_only = [], {}
    for m in CITE.finditer(text):
        groups = re.findall(r"\{([^{}]*)\}", m.group(2))
        for group in groups if m.group(1).lower().endswith("cites") else groups[:1]:
            for key in (k.strip() for k in group.split(",")):
                if not key or "#" in key:
                    continue
                if m.group(1) == "nocite":
                    listed_only.setdefault(key, m.start())
                else:
                    cites.append((key, m.start()))
    items = {m.group(1).strip(): m.start() for m in BIBITEM.finditer(text)}
    root = src if src.is_dir() else src.parent
    names = {n.strip() for m in BIB_FILE.finditer(text) for n in m.group(1).split(",")}
    bibs = [next(iter(sorted(root.rglob(Path(n).name if n.endswith(".bib") else Path(n).name + ".bib"))), None)
            if src.is_dir() else root / (n if n.endswith(".bib") else n + ".bib") for n in sorted(names)]
    if not all(b and b.is_file() for b in bibs):
        return cites, {}, set()
    entries = dict(items)
    for b in bibs:
        for m in BIB_ENTRY.finditer(b.read_text(encoding="utf-8", errors="replace")):
            entries.setdefault(m.group(1), listed_only.get(m.group(1), listed_only.get("*")))
    # .bib の項目は、引用するか \\nocite しなければ文献リストに印刷されない
    printed = set(entries) if "*" in listed_only else set(items) | (set(listed_only) & set(entries))
    missing_nocite = [(k, pos) for k, pos in listed_only.items() if k != "*" and k not in entries]
    return cites + missing_nocite, entries, printed


def pdf_references(text, starts):
    """番号式の PDF の (引用, 文献, 未引用を調べられる番号) を返す。リストは見出しの直後が [1] で始まる所。"""
    text = text.translate(HALF)
    lines = text.split("\n")
    first = next((i + 1 for i, line in enumerate(lines)
                  if REF_HEADING.fullmatch(re.sub(r"\s", "", line))
                  and any(re.match(r"\s*\[1\]", l) for l in lines[i + 1:i + 4])), None)
    if first is None:
        return [], {}, set()
    entries, entry_pos, last = {}, set(), 0
    for pos, line in zip(starts[first:], lines[first:]):
        if LIST_END.fullmatch(re.sub(r"\s", "", line)):
            break
        m = re.match(r"\s*\[(\d{1,3})\]", line)
        if m and last < int(m.group(1)) <= last + 5:
            last = int(m.group(1))
            entries[str(last)] = pos
            entry_pos.add(pos + m.group(0).index("["))
    cites = []
    # 位置を変えずに [1]–[3] を [1-3] の形にそろえる
    text = NUM_RANGE.sub(lambda m: f"[{m.group(1)} {m.group(2)}-{m.group(3)} {m.group(4)}]", text)
    for m in NUM_CITE.finditer(text):
        if m.start() in entry_pos:
            continue
        numbers = []
        for part in re.split("[,、]", m.group(1)):
            ends = [int(n) for n in re.findall(r"\d+", part)]
            numbers += range(ends[0], ends[-1] + 1)
        if 0 not in numbers:  # [0, 1] は区間や添字
            cites += [(str(n), m.start()) for n in numbers]
    return cites, entries, set(entries)


def check_references(lines, src):
    """本文の引用と文献リストを両方向に照合し、(指摘の候補, 照合の結果の1行) を返す。"""
    if not lines:
        return [], "引用と文献リスト: 照合できず（本文なし）"
    text = "\n".join(line for _, line, _ in lines)
    starts = [0]
    for _, line, _ in lines[:-1]:
        starts.append(starts[-1] + len(line) + 1)
    if lines[0][2]:
        cites, entries, printed = tex_references(text, src)
    else:
        cites, entries, printed = pdf_references(text, starts)
    if not entries:
        return [], "引用と文献リスト: 照合できず（文献リストを読み取れない）。B4 は目で確かめる"

    def loc(pos):
        return lines[bisect.bisect_right(starts, pos) - 1][0]

    found = []
    missing = {}
    for key, pos in cites:
        if key not in entries:
            missing.setdefault(key, []).append(pos)
    for key, where in missing.items():
        found.append(("B4", loc(where[0]), f"[{key}]", f"引用 {len(where)} か所に対応する文献がリストにない"))
    cited = {key for key, _ in cites}
    for key in entries:
        if key in printed and key not in cited:
            found.append(("B4", loc(entries[key]), f"[{key}]", "リストの文献が本文で引用されていない"))
    return found, f"引用と文献リスト: 引用 {len(cited)} 種と文献 {len(entries)} 件を照合"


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
    lines = read_lines(args.source)
    ref_found, ref_status = check_references(lines, args.source)
    doc_found, float_status = check_document(body_of_tex(lines))
    found = lint(lines, prof) + ref_found + doc_found
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"# profile: {profile}")
    print("# 件数: " + ", ".join(f"{k}={v}" for k, v in sorted(Counter(f[0] for f in found).items())))
    print(f"# {ref_status}")
    print(f"# {float_status}")
    for row in found:
        print("\t".join(row))


if __name__ == "__main__":
    main()
