#!/usr/bin/env python3
"""論文の数値を確かめる。trace は数値の出どころを探し、calc は計算をやり直す。

trace: 概要と結論に出る数値を1つずつ、それ以外の本文・図表から探す。
  出力の各行: <判定>\t<場所>\t<数値>\t<本文の場所>
    あり       同じ値と単位が本文にある
    丸め       本文のより細かい値を丸めると一致する
    単位違い   同じ値はあるが、単位が違うか、単位が付いていない
    なし       本文にない。画像の表や、本文で計算される値かどうかを確かめる
  「あり」は同じ数が書かれているというだけで、同じものを指すかは読んで確かめる。

calc: 論文の数値から計算し直し、書かれた値と合うかを調べる。入力の各行:
    <場所>\t<式>\t<論文の値>        例: 表5.3 質問1\t(2*2 + 6*4 + 9*5) / 17\t4.29
  式には + - * / ( ) と sum() mean() min() max() sqrt() abs() を使える。
  式の値は論文の値と同じ単位にする。割合を % の値と比べるときは、式に * 100 を書く。
  小数は最後の桁で丸められた値、整数は正確な値として扱う。丸められた整数には ~ を付ける（120~）。
  桁区切りのカンマは外す（1,250 は 1250）。カンマは mean(4.29, 4.41) のような引数の区切りになる。
  出力の各行: <判定>\t<場所>\t<論文の値>\t<計算した値>
    一致       丸めの範囲で合う
    端数       最後の桁の差が1より小さい（切り捨てなど）か、丸めで説明できるか判断できない。著者に元の値を確かめる
    不一致     丸めでは説明できない
    計算不可   式か値を読めない。書き直す

終了コード 0 = 確かめる項目なし、1 = 「あり」「丸め」「一致」以外があるか、概要か結論が見つからない、2 = 調べられない

usage: python check_numbers.py trace <extracted.txt | main.tex | tex_dir> [--scope p2,p28-p29]
       python check_numbers.py calc <calc.tsv>
"""
import argparse
import ast
import itertools
import math
import re
import sys
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path

from check_quotes import running_heads
from lint_ja import LEADER, read_lines

# ---- trace ----

NUMBER = re.compile(r"(?<![A-Za-z0-9_.])(?<![A-Za-z]-)((?<![\dA-Za-z)%\]])-)?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\d.]*\d)"
                    r"[ \t]?(%|つ|[一-龠々ァ-ヶー]{1,6}|[A-Za-z°/]{1,6})?")
NOT_QUANTITY = re.compile(r"https?://\S+|\d{4}[-/]\d{1,2}[-/]\d{1,2}")
LABEL_BEFORE = re.compile(r"(?:第|図|表|式|付録|節|章|項|Fig\.|Table|Eq\.)\s*\(?\s*$|\[[\d,\s\-–]*$")
LABEL_AFTER = re.compile(r"\s*(?:\.\d|章|節|項(?!目))")
TEX_NOISE = re.compile(r"\\(?:[A-Za-z]*(?:ref|cite)[A-Za-z]*|label|includegraphics|input|include|[vh]space|setlength|"
                       r"bibliography(?:style)?|url|href)\*?\s*(?:\[[^\]]*\])*\s*(?:\{[^{}]*\})*")
ABSTRACT = r"概要|要旨|あらまし|アブストラクト|Abstract"
CONCLUSION = r".{0,10}(?:おわりに|終わりに|結論|結言|まとめ|むすび|Conclusions?)(?:(?:と|および|・| and ).{1,14})?"
HEAD_NUMBER = r"(?:第?\s*\d+\s*(?:章|\.)?\s*)?"
AFTER_BODY = re.compile(rf"{HEAD_NUMBER}(?:謝辞|参考文献|引用文献|付録.*|Acknowledge?ments?|References)\s*", re.I)
INTRODUCTION = r"はじめに|序論|緒論|緒言|序章|まえがき|背景|研究の?背景.*|Introduction"
COUNTERS = "回件人名点個本枚台秒分種体頁歳倍度位組社校"
SECTION_NUMBER = re.compile(r"\d{1,2}(?:\.\d{1,2}){1,3}")
CONTENTS = re.compile(r"目次|図目次|表目次|Contents", re.I)
TEX_HEAD = re.compile(r"\\(chapter|section)\*?\s*(?:\[[^\]]*\])?\{([^{}]*)\}")
TEX_INPUT = re.compile(r"\\(?:input|include)\s*\{([^{}]*)\}")
TEX_ABSTRACT = re.compile(r"\\(begin|end)\{[a-z]*abstract\}")


@dataclass(frozen=True)
class Number:
    value: Decimal
    unit: str
    loc: str

    def __str__(self):
        return f"{self.value}{self.unit}"


def clean(line, is_tex):
    if is_tex:
        line = TEX_NOISE.sub(" ", line)
        line = line.replace("{,}", ",").replace("\\%", "%").replace("\\,", " ").replace("~", " ").replace("$", "")
    line = unicodedata.normalize("NFKC", line).replace("−", "-")
    return NOT_QUANTITY.sub(" ", line)


def numbers_in(lines):
    out = []
    for loc, line, is_tex in lines:
        text = clean(line, is_tex)
        for m in NUMBER.finditer(text):
            if LABEL_BEFORE.search(text[:m.start()]) or LABEL_AFTER.match(text, m.end(2)):
                continue
            value, unit = Decimal((m.group(1) or "") + m.group(2).replace(",", "")), m.group(3) or ""
            if unit.startswith(("年", "月", "日")):
                continue
            out.append(Number(value, unit, loc))
    return out


def place(loc):
    return loc.rsplit(":", 1)[0]


def heading(line, is_tex):
    """見出しの行なら題名を返す。PDF では短い行を見出しの候補とみなす。"""
    if is_tex:
        m = TEX_HEAD.search(line)
        return m.group(2).strip() if m else None
    text = line.strip()
    return text if len(text) <= 24 and not re.search("[。、，．]$", text) else None


def find_scopes(lines):
    """概要・結論・目次や文献など調べない部分の、行番号の集合を返す。"""
    contents_pages = {place(loc) for loc, line, _ in lines if LEADER.search(line)}
    heads = [(i, heading(line, is_tex)) for i, (loc, line, is_tex) in enumerate(lines)]
    heads = [(i, h) for i, h in heads if h and place(lines[i][0]) not in contents_pages]

    def is_head(h, pattern):
        return re.fullmatch(HEAD_NUMBER + f"(?:{pattern})", h, re.I)

    def included(rows):
        """rows の中で \\input されたファイルの行。"""
        names = {Path(name).stem for i in rows for name in TEX_INPUT.findall(lines[i][1])}
        return {i for i, (loc, _, _) in enumerate(lines) if Path(place(loc)).stem in names}

    def until(start, stops):
        return set(range(start, min((i for i in stops if i > start), default=len(lines))))

    skipped = {i for i, (loc, _, _) in enumerate(lines) if place(loc) in contents_pages}
    abstract, conclusion = set(), set()
    if any(is_tex for _, _, is_tex in lines):
        file_ends = [i for i in range(1, len(lines)) if place(lines[i][0]) != place(lines[i - 1][0])]
        levels = {i: TEX_HEAD.search(lines[i][1]).group(1) for i, _ in heads}

        def stops_for(i):  # 章は次の章まで、節は次の章か節まで
            return file_ends + [j for j, _ in heads if levels[i] == "section" or levels[j] == "chapter"]

        opened = None
        for i, (_, line, _) in enumerate(lines):
            m = TEX_ABSTRACT.search(line)
            if m and m.group(1) == "begin":
                opened = i
            elif m and opened is not None:
                abstract |= set(range(opened, i))
                opened = None
        for i, h in heads:
            if is_head(h, ABSTRACT):
                abstract |= until(i, stops_for(i))
            elif AFTER_BODY.fullmatch(h):
                skipped |= until(i, stops_for(i))
        abstract |= included(abstract)
        if not abstract:  # 概要だけのファイル（00-abstract.tex など）
            abstract = {i for i, (loc, _, _) in enumerate(lines) if re.search("abstract|gaiyo|概要", place(loc), re.I)}
        ends = [i for i, h in heads if is_head(h, CONCLUSION)]
        if ends:
            last = next((i for i in reversed(ends) if levels[i] == "chapter"), ends[-1])
            conclusion = until(last, stops_for(last))
            conclusion |= included(conclusion)
    else:
        tail = next((i for i, h in reversed(heads) if re.fullmatch(HEAD_NUMBER + "(?:参考文献|引用文献|References)", h, re.I)
                     and place(lines[i][0]) != place(lines[0][0])), len(lines))
        ends = [i for i, h in heads if is_head(h, CONCLUSION) and i < tail]
        ends = [i for i in ends if not re.match(r"\d+\.\d", lines[i][1].strip())] or ends[-1:]  # 章の題を「5.4 まとめ」より優先する
        if ends:  # 柱にも章題が出るので、続くページの最初の出現まで戻る。両面組では1ページおきに出る
            first = ends[-1]
            for i in reversed(ends):
                if (page_no(lines[first][0]) - page_no(lines[i][0])) <= 2:
                    first = i
            stops = [i for i, h in heads if AFTER_BODY.fullmatch(h)]
            conclusion = until(first, stops)
        start = next((i for i, h in heads if is_head(h, ABSTRACT)), None)
        if start is not None:
            stops = [i for i, h in heads if CONTENTS.fullmatch(h) or is_head(h, INTRODUCTION)
                     or re.match(r"第\s*[1１]\s*章|[1１](?:\.|\s)\s*\D", h)]
            stops += [i for i, (loc, _, _) in enumerate(lines) if place(loc) in contents_pages]
            abstract = until(start, stops)
        refs = [i for i, h in heads if re.fullmatch(HEAD_NUMBER + "(?:参考文献|引用文献|References)", h, re.I)]
        for i in refs:
            skipped |= until(i, [j for j, h in heads if re.match("付録|Appendix", h, re.I)])
    return abstract, conclusion - abstract, skipped - abstract - conclusion


def page_no(loc):
    return int(re.match(r"p(\d+)", loc).group(1))


def manual_scope(spec, lines):
    wanted = set()
    for part in spec.split(","):
        m = re.fullmatch(r"\s*p(\d+)(?:\s*-\s*p?(\d+))?\s*", part)
        wanted |= {f"p{n}" for n in range(int(m.group(1)), int(m.group(2) or m.group(1)) + 1)} if m else {part.strip()}
    return {i for i, (loc, _, _) in enumerate(lines) if place(loc) in wanted or Path(place(loc)).name in wanted}


def same_unit(a, b):
    if a == b:
        return True
    if not a or not b or a.isascii() or b.isascii():  # m と ms のような英字の単位は区別する
        return False
    # 和文の単位は後ろの語までつながることがある（「件」と「件中」、「回実行」と「回計測」）
    return a.startswith(b) or b.startswith(a) or a[0] == b[0] and a[0] in COUNTERS


def rounds_to(fine, coarse):
    digits = -coarse.as_tuple().exponent
    return -fine.as_tuple().exponent > digits and fine.quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP) == coarse


def trace_one(number, body):
    same = [b for b in body[0].get(number.value, [])]
    exact = [b for b in same if same_unit(number.unit, b.unit)]
    if exact:
        return "あり", exact
    rounded = [b for b in body[1] if same_unit(number.unit, b.unit) and rounds_to(b.value, number.value)]
    if rounded:
        return "丸め", rounded
    return ("単位違い", same) if same else ("なし", [])


def trace(source, scope):
    lines = read_lines(source)
    if not lines:
        raise ValueError("本文を読み取れません。extract_text.py の出力か TeX を渡してください。")
    abstract, conclusion, skipped = find_scopes(lines)
    parts = [("指定範囲", manual_scope(scope, lines))] if scope else [("概要", abstract), ("結論", conclusion)]
    for name, rows in parts:
        if not rows:
            print(f"# {name}: 見つからない。--scope でページかファイル名を指定する（例: --scope p2,p28-p29）")
    page_numbers = {i for i, digits_only in running_heads(lines).items() if digits_only}
    chosen = set().union(*(rows for _, rows in parts))
    # 概要と結論が互いの根拠にならないよう、範囲を指定したときも両方を探す先から外す
    outside = chosen | abstract | conclusion | skipped | page_numbers
    if not chosen:
        return 2
    body_numbers = numbers_in([line for i, line in enumerate(lines) if i not in outside])
    by_value = defaultdict(list)
    for b in body_numbers:
        by_value[b.value].append(b)
    worst = not all(rows for _, rows in parts)
    for name, rows in parts:
        if not rows:
            continue
        # 節番号だけの行は数値として拾わない。指定範囲には表が入りうるので、そのまま調べる
        found = numbers_in([lines[i] for i in sorted(rows) if i not in page_numbers
                            and (scope or not SECTION_NUMBER.fullmatch(lines[i][1].strip()))])
        print(f"# {name}: {lines[min(rows)][0]}〜{lines[max(rows)][0]}、数値 {len(found)} 個")
        for number in found:
            status, hits = trace_one(number, (by_value, body_numbers))
            worst |= status in ("なし", "単位違い")
            where = "、".join(f"{h.loc}（{h}）" for h in hits[:3]) + (f" ほか計{len(hits)}か所" if len(hits) > 3 else "")
            print(f"{status}\t{number.loc}\t{number}\t{where or '-'}")
    return int(worst)


# ---- calc ----

MAX_CORNERS = 10  # 丸めの端の組み合わせを試す値の数の上限
LITERAL = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(~?)")


@dataclass(frozen=True)
class Range:
    """丸められた値が取りうる範囲。"""
    lo: Fraction
    hi: Fraction

    def __add__(self, o):
        return Range(self.lo + o.lo, self.hi + o.hi)

    def __sub__(self, o):
        return Range(self.lo - o.hi, self.hi - o.lo)

    def __mul__(self, o):
        ends = [a * b for a in (self.lo, self.hi) for b in (o.lo, o.hi)]
        return Range(min(ends), max(ends))

    def __truediv__(self, o):
        if o.lo <= 0 <= o.hi:
            raise ValueError("0 になりうる数で割っている")
        return self * Range(1 / o.hi, 1 / o.lo)


def ulp(text):
    """書かれた値の最後の桁の大きさ。"""
    return Fraction(1, 10 ** (len(text.split(".")[1]) if "." in text else 0))


def as_range(text, rounded):
    value = Fraction(text)
    half = ulp(text) / 2 if rounded or "." in text else 0
    return Range(value - half, value + half)


def add_all(args):
    total = Range(Fraction(0), Fraction(0))
    for a in args:
        total += a
    return total


def absolute(a):
    ends = sorted((abs(a.lo), abs(a.hi)))
    return Range(Fraction(0) if a.lo <= 0 <= a.hi else ends[0], ends[1])


def extreme(pick):
    return lambda *a: Range(pick(r.lo for r in a), pick(r.hi for r in a))


def root(a):
    if a.lo < 0:
        raise ValueError("負の数の平方根")
    return Range(Fraction(math.sqrt(a.lo)), Fraction(math.sqrt(a.hi)))


FUNCTIONS = {
    "sum": lambda *a: add_all(a),
    "mean": lambda *a: add_all(a) / Range(Fraction(len(a)), Fraction(len(a))),
    "min": extreme(min),
    "max": extreme(max),
    "sqrt": root,
    "abs": absolute,
}
OPERATORS = {ast.Add: Range.__add__, ast.Sub: Range.__sub__, ast.Mult: Range.__mul__, ast.Div: Range.__truediv__}


def evaluate(expression):
    """(書かれた値のままの計算結果, 確かに取りうる範囲, 広めに見積もった範囲) を返す。"""
    literals = []

    def keep(m):
        literals.append((m.group(1), bool(m.group(2))))
        return f"_{len(literals) - 1}"

    text = unicodedata.normalize("NFKC", expression).replace("×", "*").replace("÷", "/").replace("−", "-")
    if "_" in text:
        raise ValueError("使えない書き方")
    tree = ast.parse(LITERAL.sub(keep, text).strip(), mode="eval").body

    def walk(node, leaf):
        if isinstance(node, ast.Name) and re.fullmatch(r"_\d+", node.id):
            return leaf(*literals[int(node.id[1:])])
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](walk(node.left, leaf), walk(node.right, leaf))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = walk(node.operand, leaf)
            return Range(-value.hi, -value.lo) if isinstance(node.op, ast.USub) else value
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS
                and node.args and not node.keywords):
            try:
                return FUNCTIONS[node.func.id](*(walk(a, leaf) for a in node.args))
            except TypeError:
                raise ValueError(f"{node.func.id} の引数の数が違う") from None
        raise ValueError("使えない書き方")

    def at(values):
        return walk(tree, lambda t, rounded: Range(values[t, rounded], values[t, rounded]))

    exact = at({key: Fraction(key[0]) for key in literals}).lo
    wide = walk(tree, as_range)
    # 式に2度出る同じ値は、同じ量とみなして端の値をそろえて動かす
    ends = {key: as_range(*key) for key in literals}
    moving = [key for key, r in ends.items() if r.lo != r.hi]
    if len(moving) > MAX_CORNERS or len(moving) == sum(ends[key].lo != ends[key].hi for key in literals):
        return exact, wide, wide
    fixed = {key: r.lo for key, r in ends.items()}
    results = [at({**fixed, **dict(zip(moving, corner))})
               for corner in itertools.product(*((ends[key].lo, ends[key].hi) for key in moving))]
    return exact, Range(min(r.lo for r in results), max(r.hi for r in results)), wide


def recheck(expression, reported):
    """(判定, 計算した値) を返す。"""
    text = unicodedata.normalize("NFKC", reported).replace(",", "").replace("−", "-").strip()
    m = re.fullmatch(r"([+-]?)(\d+(?:\.\d+)?)\s*(%?)", text)
    if not m:
        raise ValueError(f"論文の値を読めない: {reported}")
    exact, sure, wide = evaluate(expression)
    value = Fraction(m.group(2)) * (-1 if m.group(1) == "-" else 1)
    step = ulp(m.group(2))
    digits = len(m.group(2).split(".")[1]) if "." in m.group(2) else 0
    shown = f"{float(exact):.{digits + 2}f}{m.group(3)}"
    if wide.lo == wide.hi and wide.lo.denominator == 1 and step == 1:  # 整数どうしの計算に丸めはない
        return ("一致" if value == wide.lo else "不一致"), shown

    if value - step / 2 <= sure.hi and sure.lo <= value + step / 2:
        return "一致", shown
    return ("端数" if value - step < wide.hi and wide.lo < value + step else "不一致"), shown


def calc(source):
    worst = checked = 0
    for i, line in enumerate(source.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        cells = [c.strip() for c in line.split("\t")]
        if len(cells) != 3:
            raise ValueError(f"{i}行: 場所・式・論文の値の3つをタブで区切ってください。")
        where, expression, reported = cells
        try:
            status, value = recheck(expression, reported)
        except (ValueError, SyntaxError) as error:
            status, value = "計算不可", f"{expression}: {error.args[0]}"
        checked += 1
        worst |= status != "一致"
        print(f"{status}\t{where}\t{reported}\t{value}")
    if not checked:
        raise ValueError("計算する行がありません。")
    return int(worst)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="論文の数値の出どころと計算を確かめます。")
    sub = ap.add_subparsers(dest="command", required=True)
    t = sub.add_parser("trace", help="概要と結論の数値を本文から探す")
    t.add_argument("source", type=Path)
    t.add_argument("--scope", help="概要と結論の代わりに調べるページかファイル名（例: p2,p28-p29）")
    c = sub.add_parser("calc", help="数値を計算し直す")
    c.add_argument("source", type=Path)
    args = ap.parse_args()
    try:
        code = trace(args.source, args.scope) if args.command == "trace" else calc(args.source)
    except (OSError, ValueError) as error:
        ap.exit(2, f"確かめられませんでした。{error}\n")
    sys.exit(code)


if __name__ == "__main__":
    main()
