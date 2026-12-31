# 参考にした公開資料

チェックリストと手順の設計で参照した、公開されている資料。

## 日本語

- 木下是雄『理科系の作文技術』中公新書, 1981.
- 本多勝一『日本語の作文技術』朝日文庫.
- 酒井聡樹『これから論文を書く若者のために』共立出版.
- 戸田山和久『論文の教室』NHK ブックス.
- 文化審議会「公用文作成の考え方」(2022). https://www.bunka.go.jp/seisaku/bunkashingikai/kokugo/hokoku/pdf/93731901_01.pdf
- 金森由博「論文執筆のためのチェックリスト」. http://kanamori.cs.tsukuba.ac.jp/docs/writing_paper_checklist.pdf
- 垂水浩幸「卒業論文、修士論文 執筆上の注意事項メモ」. http://stwww.eng.kagawa-u.ac.jp/~tarumi/sotsuron/howto.html
- 垂水浩幸「論文のイロハ」. https://stwww.eng.kagawa-u.ac.jp/~tarumi/sotsuron/Ronbun-Iroha.pdf
- 島川博光「卒業論文の書き方」. https://www.de.is.ritsumei.ac.jp/paper/Howto.pdf
- 奥村曉「添削者を困らせることのない修士論文の書き方の研究」. https://github.com/akira-okumura/MasterThesisTemplate
- 森畑明昌「卒業論文・修士論文の書き方」. https://www.graco.c.u-tokyo.ac.jp/labs/morihata/thesis_memo.htm
- 電子情報通信学会・情報処理学会・人工知能学会の論文誌 執筆案内.
- 科学技術振興機構「SIST 02 参照文献の書き方」.
- textlint-rule-preset-ja-technical-writing. https://github.com/textlint-ja/textlint-rule-preset-ja-technical-writing
- textlint-rule-preset-ja-engineering-paper. https://github.com/kn1cht/textlint-rule-preset-ja-engineering-paper

## 英語

- G. M. Whitesides, "Whitesides' Group: Writing a Paper," Adv. Mater., 2004.
- G. D. Gopen and J. A. Swan, "The Science of Scientific Writing," American Scientist, 1990.
- S. Peyton Jones, "How to write a great research paper."
- J. Widom, "Tips for Writing Technical Papers." https://cs.stanford.edu/people/widom/paper-writing.html
- M. Ernst, "How to write a technical paper." https://homes.cs.washington.edu/~mernst/advice/write-technical-paper.html
- B. Mensh and K. Kording, "Ten simple rules for structuring papers," PLOS Comput. Biol., 2017.
- N. P. Rougier et al., "Ten Simple Rules for Better Figures," PLOS Comput. Biol., 2014.
- NeurIPS Reviewer Guidelines / Paper Checklist, ACL Rolling Review Reviewer Guidelines, CVPR Reviewer Guidelines.

## 論文の点検に使う Agent Skill

- PaperDoctor. https://github.com/QinghongLin/paperdoctor （ページ画像による図表の点検、主張の分解）
- Scholarly Agent Skills. https://github.com/hideshi/scholarly-agent-skills （引用と文献リストの照合）
- Kalaris Labs, statistical-consistency-check. https://github.com/KalarisLabs/research-agent-skills （丸めを考慮した再計算）
- hyperresearch. https://github.com/jordan-gibbs/hyperresearch （引用文の実在確認、数値の出どころ、文献が主張を支えているかの判定）
- hungdn1701/bachelor-thesis-skill. https://github.com/hungdn1701/bachelor-thesis-skill （題目と中身の対応、アンケートの設問、同意と個人情報、グラフの軸）
- cs-thesis-skill. https://github.com/SiweiPro/cs-thesis-skill （式と説明の一致、データの混入、最良値の印）
- codex-thesis-review-skills. https://github.com/YeyeQian/codex-thesis-review-skills （比較条件の違い）
- Thesis-check-score. https://github.com/Kevinornot/Thesis-check-score （比較条件の違い）
- zh-tw-thesis-review-skills. https://github.com/vvvvvitalin/zh-tw-thesis-review-skills （検定の単位）
- nju-se-thesis-self-check. https://github.com/dongshao/nju-se-thesis-self-check （使わない技術の解説）
- reviewing_thesis_skill. https://github.com/kyo0221/reviewing_thesis_skill （挙げた問題の回収、参照先の内容、定義の位置）
- wild_animals_system. https://github.com/KapiSK/wild_animals_system （しきい値の選び方、他の論文の値との比較）
- academic-writing-skills. https://github.com/WenyuChiou/academic-writing-skills （比較の公平さ、採点者の信頼性、有意差の読み方）
- academic-writing-skills. https://github.com/bahayonghang/academic-writing-skills （比較の公平さ、改善率の書き方）
- econ-paper-review-skill. https://github.com/hanlulong/econ-paper-review-skill （表の全行との照合、反論による検証）
- Best-Paper-Review-Skill. https://github.com/gulucaptain/Best-Paper-Review-Skill （評価データの独立性、誤った指摘の除外）
- paper-sharpener. https://github.com/borgr/paper-sharpener （著者しか知らない事実を修正案で決めない）
- claude-skills. https://github.com/lcrawfurd/claude-skills （有意差の読み方、ポイントと割合）
- speech-paper-writing-skill. https://github.com/sayonari/speech-paper-writing-skill （図表番号の照合、程度と向きのない結果）
- kirei. https://github.com/on6848/kirei （表記ゆれ、図の傾向と本文の対応）
- natural-japanese-writing. https://github.com/kojikojikojikoji/natural-japanese-writing （出典のない伝聞）
- academic-ja. https://github.com/flap1/dotfiles （後で使わない英語名の併記）
- 卒業論文・修士論文の自己チェックリスト. https://github.com/yuichigoto/checklists （記号の重複、題目）

## LLM による査読の研究

- W. Liang et al., "Can large language models provide useful feedback on research papers?" arXiv:2310.01783.
- R. Liu and N. B. Shah, "ReviewerGPT?" arXiv:2306.00622.
- C. Lu et al., "The AI Scientist," arXiv:2408.06292.
- M. D'Arcy et al., "MARG: Multi-Agent Review Generation for Scientific Papers," arXiv:2401.04259.
- N. Thakkar et al., "Can LLM feedback enhance review quality?" arXiv:2504.09737.
- M. Sharma et al., "Towards Understanding Sycophancy in Language Models," arXiv:2310.13548.
- Z. Lin, "Hidden Prompts in Manuscripts Exploit AI-Assisted Peer Review," arXiv:2507.06185.
