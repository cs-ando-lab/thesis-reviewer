#!/usr/bin/env python3
"""離れた箇所を突き合わせる検査。lint_ja.py が呼び出す。

F1  本文から参照されない図表、実在しない図表番号への参照
B1  出典のない伝聞（「〜とされている」など）
N7  同じ語の2通りの書き方
T4  文中に併記したあと一度も使わない英語名・略語
"""
import bisect
import re
import unicodedata

JA = r"[ぁ-んァ-ヶー一-龠々〆]"
LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"})  # PDF で1文字になる英字
LEADER = re.compile(r"(?:[.．・…]\s*){4,}")  # 目次の点線
CONTENTS = re.compile(r"(?:図表?|表)?目次|(?:Tableof)?Contents|Listof(?:Figures|Tables)", re.I)
REF_HEADING = re.compile(r"(?:第?[\dA-Z.]*章?)(?:参考文献|引用文献|文献|References|Bibliography)(?:一覧|リスト)?\d*", re.I)
LIST_END = re.compile(r"(?:第?[\dA-Z]+章?)?(?:付録|Appendix|謝辞).{0,40}", re.I)  # 空白を除いた行に当てる

YEAR = r"(?:19|20)\d{2}[a-z]?"
KIND = r"(図|表|Fig(?:ure|s|\.)?|Table)"
NUMBER = r"((?:[A-ZＡ-Ｚ][.．\-−－]?)?\d{1,3}(?:(?:[.．]\d{1,3})+|(?:[\-−－]\d{1,3}(?![.．]?\d))+)?)(?!\d)"
MENTION = re.compile(rf"(?<![A-Za-z]){KIND}\s{{0,3}}[:：.]?\s{{0,3}}{NUMBER}", re.I)
SUBFIGURE = r"(?:\s{0,3}[〜～–\-、,・と]?\s{0,3}[(（][a-zａ-ｚ](?:\s{0,3}[,、\-–〜～]\s{0,3}[a-zａ-ｚ])*[)）]){0,4}"
JOIN = r"\s{0,3}(、|,|，|・|と|や|および|及び|から|[〜～~–\-−－])\s{0,3}"
# 「図3.1、3.2」「図3.1〜図3.4」の続き。後ろが単位や名詞なら、図表の番号ではない
MORE = re.compile(rf"{SUBFIGURE}{JOIN}{KIND}?\s{{0,3}}{NUMBER}(?={SUBFIGURE}\s{{0,3}}(?:[はにをのとがでへやも、，。．,・〜～~–\-(（)）\]」]|および|及び|から|より|まで|参照|$))", re.I)
# 行頭の「図3.1」の後ろがこの形なら、キャプションではなく本文
PROSE = re.compile(rf"{SUBFIGURE}\s{{0,3}}(?:[はにをのとがでへやも、。，]|[．.]\s*$|および|及び|から|より|まで|参照(?:$|[。．、，のをせしす])"
                   r"|[)）]\s*(?:[はにをのとがでへやも、。，．]|および|及び|から|より|$)|\s(?:shows?|presents?|illustrates?|summarizes?|lists?|and|is|are)\b)", re.I)
OTHERS_FIGURE = re.compile(r"(?:文献|(?<!本)論文|\[[\d,\s]+\]|(?<=[A-Za-z一-龠])(?<!著者)(?<!筆者)ら)\s*の?\s*$")

VARIANTS = [
    ("全て", "すべて"), (r"(?<![一-龠\d])分か(?:[るりっ]|ら(?=[なずせ]))", r"わか(?:[るりっ]|ら(?=[なずせ]))"), (r"(?<=を)行な[いうえっわ]", r"(?<=を)行[いうえっわ]"),
    (r"(?<![ァ-ヶー])ユーザ(?![ー゙ビ])", r"(?<![ァ-ヶー])ユーザー"), (r"(?<!コン)センサ(?!ー)", "センサー"), (r"サーバ(?![ーン])", "サーバー"),
    (r"インタフェース", r"インターフェ(?:ース|イス)"), (r"(?<![ァ-ヶー])メーカ(?!ー)", r"(?<![ァ-ヶー])メーカー"),
    (r"(?<![ァ-ヶー])コンピュータ(?!ー)", r"(?<![ァ-ヶー])コンピューター"), (r"パラメータ(?!ー)", "パラメーター"),
]
CITED = re.compile(rf"[\[［]\s*\d+(?:\s*[,，、\-–−－〜～]\s*\d+)*\s*[\]］]|[A-Za-z一-龠ァ-ヶー.][,，、\s]\s*{YEAR}\s*[)）;；,，]|[A-Za-z.一-龠ァ-ヶーら]\s*[（(]{YEAR}[)）]|\\[A-Za-z]*cite")
HEARSAY = re.compile(r"と(?:言|い)われて(?:いる|おり|いた)|(?<!必要)(?<!前提)(?<!対象)とされて(?:いる|おり|いた)|ことが知られて(?:いる|おり)|(?:報告|指摘)されて(?:いる|おり|いた)")
GLOSS = re.compile(r"(?<=[ァ-ヶー一-龠々ぁ-ん])\s*[（(](?:([A-Za-z][A-Za-z\- ]{3,60}?)(?:\s*[,，、:：;；]\s*(?:以下[、，]?\s*)?([A-Z][A-Za-z\-]{1,9}))?|([A-Z]{2,4}))\s*[)）](?=\s*[はがのをにとでもやへ、。，．」])")  # 見出しや表の項目は除く


class Text:
    """行をつないだ本文。文字の位置から元の行の場所を引ける。"""

    def __init__(self, lines):
        self.locs, self.starts, parts, size, page = [], [], [], 0, None
        for loc, line, _ in lines:
            here = loc.rsplit(":", 1)[0]
            part = line.strip().translate(LIGATURES)
            if parts and here != page:
                part = "\f" + part
            elif parts and parts[-1][-1:].isascii() and part[:1].isascii():
                part = " " + part
            page = here
            self.locs.append(loc)
            self.starts.append(size)
            parts.append(part)
            size += len(part)
        self.text = "".join(parts)

    def loc(self, pos):
        return self.locs[bisect.bisect_right(self.starts, pos) - 1]

    def around(self, start, end, width=18):
        return self.text[max(0, start - width):end + width].replace("\f", "").replace("\t", " ").strip()

    def sentences(self):
        start = 0
        for m in re.finditer(r"。|．(?!\d)|\f", self.text):
            yield start, self.text[start:m.end()]
            start = m.end()
        yield start, self.text[start:]


def body_lines(lines):
    """目次、文献リスト、TeX の verbatim などを除いた行。"""
    pages, out, in_list, skip = {}, [], False, None
    for loc, line, is_tex in lines:
        if not is_tex:
            page = pages.setdefault(loc.rsplit(":", 1)[0], [0, False])
            page[0] += bool(LEADER.search(line))
            page[1] |= bool(CONTENTS.fullmatch(re.sub(r"\s", "", line)))
    contents = {name for name, (leaders, heading) in pages.items() if leaders >= 3 or heading}
    for i, (loc, line, is_tex) in enumerate(lines):
        if is_tex:
            line = re.sub(r"\\verb\*?([^A-Za-z\s*])(.*?)\1", " ", line)
            begin = re.search(r"\\begin\{(thebibliography|verbatim|lstlisting|minted|comment)\*?\}", line)
            skip = skip or begin and begin.group(1)
            if not skip or re.search(r"\blabel\s*=", line):  # lstlisting の label= は残す
                out.append((loc, line, is_tex))
            if skip and re.search(rf"\\end\{{{skip}\*?\}}", line):
                skip = None
            continue
        if loc.rsplit(":", 1)[0] in contents or re.search(r"(?:[.．・…]\s*){4}\d*$", line.strip()):
            continue
        title = re.sub(r"\s", "", line)
        # 番号は [1] か「1. 著者」。節の「1.1」とは区別する。著者年方式は年で見分ける
        if REF_HEADING.fullmatch(title) and any(re.match(r"\s*[\[［(（]?[1１][\]］)）.．](?!\d)", l) or re.search(rf"[（(,，.．\s]{YEAR}[)）.．,，]", l) for _, l, _ in lines[i + 1:i + 4]):
            in_list = True
        elif in_list and LIST_END.fullmatch(title):
            in_list = False
        if not in_list:
            out.append((loc, line, is_tex))
    return out


def label(kind, number):
    """「Fig. ３−１」も「図3-1」も ("図", "3.1") にする。"""
    number = re.sub("[−\\-]", ".", unicodedata.normalize("NFKC", number)).upper()
    return "図" if kind[0] in "図Ff" else "表", re.sub(r"^([A-Z])\.?", r"\1.", number)


def caption(line):
    """行がキャプションなら ("図", "3.1")、本文や目次の行なら None。"""
    m = MENTION.match(line.strip())
    if not m or LEADER.search(line):
        return None
    rest = line.strip()[m.end():]
    more = MORE.match(rest)
    # 「図3.1–3.4 に」は範囲、「図3.1 – 3つの条件」は題名。桁の形が同じときだけ範囲とみなす
    if more and (more.group(2) or label("図", more.group(3))[1].count(".") == label("図", m.group(2))[1].count(".")):
        return None
    return None if PROSE.match(rest) else label(m.group(1), m.group(2))


def mentions(text):
    """本文の図表番号を (種類と番号, 開始, 終了, 範囲の途中か) で返す。「図3.1、3.3〜3.5」は4つになる。"""
    pos = 0
    while m := MENTION.search(text, pos):
        pos = m.end()
        if OTHERS_FIGURE.search(text[max(0, m.start() - 12):m.start()]):
            continue
        key, end = label(m.group(1), m.group(2)), m.end()
        yield key, m.start(), end, False
        while more := MORE.match(text, end):
            last = label(more.group(2) or key[0], more.group(3))
            stem, first_n = re.fullmatch(r"(.*?)(\d+)", key[1]).groups()
            last_stem, last_n = re.fullmatch(r"(.*?)(\d+)", last[1]).groups()
            to = re.match("から|[〜～~–\\-−－]", more.group(1))
            ranged = (key[0], stem) == (last[0], last_stem) and 0 < int(last_n) - int(first_n) < 30
            if not more.group(2) and (stem.count(".") != last_stem.count(".") or to and not ranged
                                      or more.group(1) == "から" and not re.match(r"\s*まで", text[more.end():more.end() + 5])):  # 「図1から3に増えた」
                break
            if to and ranged:
                for n in range(int(first_n) + 1, int(last_n)):
                    yield (key[0], f"{stem}{n}"), m.start(), more.end(), True
            key, end = last, more.end()
            pos = end
            yield key, m.start(), end, False


def pdf_floats(lines):
    """PDF の図表番号の照合。(指摘の候補, 図表の数) を返す。"""
    captions, prose = {}, []
    for i, (loc, line, is_tex) in enumerate(lines):
        key = caption(line)
        alone = MENTION.fullmatch(line.strip()) and i + 1 < len(lines) and re.match("\\s*[はにをのとがでへやも、。，]", lines[i + 1][1])
        if key and not alone:  # 「図3.1」で行が切れ、次の行が「に示す」
            captions.setdefault(key, (loc, line.strip()))
        else:
            prose.append((loc, line, is_tex))
    text = Text(prose)
    named, listed = {}, set()
    for key, start, end, inside in mentions(text.text):
        listed.add(key)
        before = text.text[max(0, start - 1):start]
        split = text.loc(start) != text.loc(end - 1) and (re.search("[ァ-ヶー]", before) or re.match(r"\s+[^\sはにをのとがでへやも、。，]", text.text[end:end + 5]))
        if not inside and not re.search("[一-龠]", before) and not split:  # 「ブロック図」と次の行の「2.1 節の題」
            named.setdefault(key, (start, end))
    found = [("F1", loc, line[:40], "本文から番号で参照されていない") for key, (loc, line) in captions.items() if key not in listed]
    shape = {kind: {n.count(".") for k, n in captions if k == kind} for kind in "図表"}
    for (kind, n), (start, end) in named.items():
        other = "表" if kind == "図" else "図", n
        if (kind, n) in captions or n.count(".") not in shape[kind] and other not in captions:
            continue
        hint = f"。{other[0]}{n} ならある" if other in captions else ""
        found.append(("F1", text.loc(start), text.around(start, end), f"{kind}{n} が見つからない{hint}"))
    return found, len(captions)


LABEL = re.compile(r"\\label\s*\{([^{}]*)\}")
REFERENCE = re.compile(r"(?!include|caption|begin|end|input)(?=[a-z]*(?:ref|fig|tab|zu|hyou?))[a-z]+", re.I)  # \\figref、\\Fig など独自の命令も含む


def tex_floats(lines):
    """TeX の図表の \\label と、それを使う箇所の照合。"""
    text = "\n".join(line for _, line, _ in lines)
    starts = [0]
    for _, line, _ in lines[:-1]:
        starts.append(starts[-1] + len(line) + 1)

    def loc(pos):
        return lines[bisect.bisect_right(starts, pos) - 1][0]

    used, missing = set(), {}
    labels = {key.strip() for key in LABEL.findall(text)} | set(re.findall(r"label\s*=\s*\{?\s*([^,\]}\s]+)", text))
    for m in re.finditer(r"\\([A-Za-z]+)\*?\s*((?:\[[^\]]*\]\s*)*(?:\{[^{}]*\})+)", text):
        if m.group(1) == "hyperref":
            keys = re.findall(r"\[([^\]]*)\]", m.group(2))
        elif not REFERENCE.fullmatch(m.group(1)):
            continue
        else:
            groups = re.findall(r"\{([^{}]*)\}", m.group(2))
            keys = [key.strip() for group in (groups[:1] if m.group(1).endswith("ref") else groups) for key in group.split(",")]
        used.update(keys)
        # 独自の命令の引数は、図表の番号とは限らない。標準の参照だけ、行き先の有無まで調べる
        if re.fullmatch(r"(?:page|auto|name|eq|[cCvV])?ref|[cC](?:page)?refrange", m.group(1)):
            for key in keys:
                if key and key not in labels and "#" not in key:
                    missing.setdefault(key, m.start())
    whole = "\\begin{document}" in text  # 章だけのファイルでは、行き先がほかの章にありうる
    found = [("F1", loc(pos), key, "\\ref の行き先の \\label がない") for key, pos in missing.items() if whole]
    count = 0
    for env in re.finditer(r"\\begin\{(figure|table|longtable)\*?\}.*?\\end\{\1\*?\}", text, re.S):
        body = re.sub(r"\\begin\{(sub(?:figure|table))\}.*?\\end\{\1\}", lambda m: re.sub(r"\\caption\b", " " * 8, m.group()), env.group(), flags=re.S)
        if "\\caption" not in body:
            body = env.group()
        caps = [cap.start() for cap in re.finditer(r"\\caption\b(?!\*|\s*\[\s*\])", body)]
        before = caps and LABEL.search(body[:caps[0]])  # \\label を \\caption の前に書く流儀
        for i, start in enumerate(caps):
            count += 1
            after = caps[i + 1] if i + 1 < len(caps) else None
            own = LABEL.findall(body if len(caps) == 1 else body[caps[i - 1] if i else 0:start] if before else body[start:after])
            if not any(key.strip() in used for key in own):
                found.append(("F1", loc(env.start() + start), own[0] if own else "\\caption", "本文から番号で参照されていない"))
    return found, count


def hearsay(text):
    sentences = list(text.sentences())
    for i, (start, sentence) in enumerate(sentences):
        m = HEARSAY.search(sentence)
        if m and not any(CITED.search(s) for _, s in sentences[max(0, i - 1):i + 2]):
            pos = start + m.start()
            yield "B1", text.loc(pos), text.around(pos, start + m.end(), 24), "伝聞の形だが、前後の文に出典がない"


def variants(text):
    for a, b in VARIANTS:
        hits = [list(re.finditer(p, text.text)) for p in (a, b)]
        if all(hits):
            fewer, more = sorted(hits, key=len)
            m = fewer[0]
            yield ("N7", text.loc(m.start()), text.around(m.start(), m.end()),
                   f"「{m.group()}」{len(fewer)} か所と「{more[0].group()}」{len(more)} か所が混在")


def unused_glosses(text):
    def uses(word, flags=0):
        pattern = r"\s+".join(map(re.escape, word.split()))
        return len(re.findall(rf"(?<![A-Za-z]){pattern}(?![A-Za-z])", text.text, flags))

    for m in GLOSS.finditer(text.text):
        name, short = (m.group(1) or "").strip(), m.group(2) or m.group(3)
        if re.search("[a-z][A-Z]", name):  # クラス名など
            continue
        if (not name or uses(name, re.I) <= 1) and (not short or uses(short) <= 1):
            yield "T4", text.loc(m.start()), text.around(m.start(), m.end(), 12), "併記した英語名・略語を後で使っていない"


def check_document(lines):
    """(指摘の候補, 図表の照合の結果の1行) を返す。"""
    if not lines:
        return [], "図表番号: 照合できず（本文なし）"
    body = body_lines(lines)
    found, count = (tex_floats if lines[0][2] else pdf_floats)(body)
    text = Text(body)
    for check in (hearsay, variants, unused_glosses):
        found += check(text)
    status = f"図表番号: 図表 {count} 件を本文の参照と照合" if count else "図表番号: 照合できず（キャプションを読み取れない）。F1 は目で確かめる"
    return found, status
