# thesis-reviewer

日本語の卒業論文・修士論文を添削する Agent Skill。構成と論証から表記・LaTeX の体裁まで、原文の引用付きで指摘を返す。Markdown の添削レポートと、赤い下線・コメント付きの PDF を出力できる。

## 導入

`skills/thesis-reviewer/` フォルダを、使うツールのスキル用ディレクトリにコピーする。コピー先の `thesis-reviewer/` 直下に `SKILL.md`、`references/`、`scripts/` があればよい。

| ツール | プロジェクトで使う場合 | 個人で使う場合 |
|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/skills#choose-where-skills-load) | `<プロジェクト>/.claude/skills/thesis-reviewer/` | `~/.claude/skills/thesis-reviewer/` |
| [Codex](https://developers.openai.com/api/reference/cli#installation) | `<プロジェクト>/.agents/skills/thesis-reviewer/` | `~/.agents/skills/thesis-reviewer/` |
| [Antigravity](https://antigravity.google/docs/skills/) | `<ワークスペース>/.agents/skills/thesis-reviewer/` | `~/.gemini/config/skills/thesis-reviewer/` |
| [Mistral Vibe CLI](https://docs.mistral.ai/vibe/code/cli/skills#skill-locations) | `<プロジェクト>/.vibe/skills/thesis-reviewer/` | `~/.vibe/skills/thesis-reviewer/` |

Mistral Vibe CLI でプロジェクトに置く場合は、その作業ディレクトリを信頼済みにする。スキルを読み込めないツールでは、`SKILL.md` の内容をプロンプトとして渡し、`references/` のファイルを一緒に読ませる。

## 必要なもの

- Python 3.9 以上
- PDF を扱う場合: `python -m pip install pymupdf`（本文の読み取りだけなら `pypdf` でもよい。図表の画像化と注釈付き PDF には `pymupdf` が要る）

## 使い方

原稿のあるプロジェクトで新しいセッションを開き、スキルを指定して頼む。

```
thesis-reviewer スキルでこの論文を添削して: thesis/main.tex
```

PDF 上で読みたい場合は、元の PDF を渡して「注釈付きPDFも出力して」と添える。原文を特定できた箇所には赤い下線が付き、PDF ビューアのコメント欄で指摘を読める。位置を特定できない指摘は、該当ページの左上にコメントが付く。

引用した文献の PDF も渡すと、その文献が本文の主張を支えているかを確かめる。

## 書式の規定に合わせる

`skills/thesis-reviewer/references/default-profile.md` を、原稿の作業ディレクトリに `thesis-review.profile.md` としてコピーし、値を書き換える。句読点（「、。」か「，．」）、節の参照形式、一文の長さの目安などを変えられる。機械チェック（`scripts/lint_ja.py`）も同じファイルの設定を読む。

## 構成

```
skills/thesis-reviewer/
  SKILL.md                       手順
  references/checklist.md        観点ごとのチェック項目
  references/default-profile.md  書式の既定値
  references/comment-style.md    指摘の形式と口調
  references/pdf-annotations.md  注釈付き PDF の出力手順
  references/citation-check.md   引用文献の PDF で主張の裏付けを確かめる手順
  references/sources.md          参考にした公開資料
  scripts/extract_text.py        PDF / TeX から場所付きの本文を作る
  scripts/lint_ja.py             表記・体裁、引用と図表番号の対応の機械チェック
  scripts/cross_checks.py        図表番号、伝聞の出典、表記ゆれなど、離れた箇所を突き合わせる（lint_ja.py が呼ぶ）
  scripts/render_pages.py        図表のあるページを画像にする
  scripts/check_numbers.py       概要と結論の数値の出どころを探し、計算をやり直す
  scripts/check_quotes.py        指摘に引用した原文が論文にあるかを確かめる
  scripts/annotate_pdf.py        元の PDF に下線とコメントを付けて別保存する
  LICENSE                        コピー先でもライセンスが分かるよう同梱
```

## 制限

- 指摘は候補であり、採否は著者が判断する。
- 図の中身は、画像を読めるモデルでだけ確認できる。
- スキャンした PDF や文字化けする PDF は、ページを画像として読ませる必要がある。

## ライセンス

個人利用に限り、利用と改変を許可する。再配布、商用利用、改変版の公開は、事前の書面による許可なしには禁止する。詳細は [LICENSE](LICENSE) を参照。
