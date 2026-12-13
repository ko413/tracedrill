# 運用手順書

会員向け（模試・先行公開）の運用と、困ったときの対処をまとめています。
ここに書いてある作業は、特別な AI がなくても、コマンドをこの順に打てば終わるようにしてあります。

- 会員の仕組み：note のメンバーシップ（月額980円）＋サイトの合言葉
- 会員が解けるもの：毎月の模試、**過去のすべての模試（バックナンバー）**、先行公開ドリル
- かかる時間：毎月30〜40分

## 1. しくみ（知っておくこと）

| もの | 置き場所 | リポジトリに入れる？ |
|---|---|---|
| 模試・ドリルの中身（平文） | `private/bundles/` | **入れない** |
| 模試ごとの鍵 | `private/keys.json` | **入れない** |
| 今月の合言葉と履歴 | `private/passphrase.json` | **入れない** |
| 先行公開中のテンプレート | `private/templates/` | **入れない** |
| 暗号化した模試・ドリル | `site/members/data/` | 入れる |
| 目次（題名と問題数だけ） | `site/members/index.json` | 入れる |
| 鍵束（合言葉で開く。中身は模試ごとの鍵） | `site/members/keyring.json` | 入れる |
| 無料のサンプル模試（平文） | `site/members/sample.json` | 入れる |

- 会員は合言葉を入力する → ブラウザの中で鍵束を開く → 模試ごとの鍵で中身を開く。合言葉はどこにも送られません。
- 合言葉を変えると、鍵束だけが作り直されます。新しい鍵束には**これまでの全部の模試の鍵**が入るので、
  新しい合言葉ひとつでバックナンバーもすべて開きます。
- 模試の中身と暗号化したファイルは、一度作ったら作り直しません（`problems/` と同じ考え方）。

### この方式の限界（正直に）

- 合言葉を会員が他人に教えることは防げません。月1回の変更で、広がる範囲を1か月に抑えるだけです。
- 退会した人も、会員だったときの合言葉と当時の鍵束（公開リポジトリの履歴に残る）があれば、
  **その時点までの模試**は開けます。退会後に追加した模試は開けません。
- どちらも、会員が20〜30人になる前に Stripe＋Workers（B案）へ移れば解消します。

## 2. `private/` の控え（最初に必ず）

`private/` はリポジトリに入らないので、パソコンが壊れると失われます。次のどちらかで控えを取ってください。

- GitHub に**非公開**のリポジトリをもう1つ作り、`private/` の中身だけを入れる（無料）。
- クラウドのドライブ（iCloud、Google ドライブなど）に `private/` フォルダを毎月コピーする。

なくしたときは「5. 困ったとき」の「private/ をなくした」を見てください。先行公開中のテンプレート以外は取り戻せます。

## 3. 会員サービスを始める日（1回だけ）

用意済みのもの：サンプル模試、第1回・第2回の模試、先行公開ドリル2本（キュー、かっこの対応）、最初の合言葉。

1. note のメンバーシップが承認されたら、プランのページの URL を `site.yaml` の `members.note_url` に入れる。
2. 確認する。
   ```
   python tools/members.py status        # 合言葉と、公開用に暗号化済みの一覧が出る
   python -m pytest -q
   python build.py --frozen
   python -m http.server -d dist         # http://localhost:8000/members/ で合言葉を入れて開けるか確かめる
   ```
3. コミットして push する（`private/` が含まれていないことを `git status` で確かめる）。
   ```
   git add -A
   git status                            # private/ が一覧に出ていないこと
   git commit -m "会員ページとサンプル模試を追加"
   git push
   ```
4. 公開されたら https://tracedrill.com/members/ で、合言葉を入れて模試が開くことを確かめる。
5. note に**会員限定**の記事「今月の合言葉」を作り、`status` に出た合言葉を貼る（文面は `publish` 実行時にも表示されます）。
   この記事は毎月書き換えて使います。**無料部分に合言葉を書かない**こと。
6. note のプラン説明に、特典（毎月の模試・バックナンバー全部・先行公開）と https://tracedrill.com/mock/sample/ を書く。

開始が12月以降にずれた場合：最初の `publish` をもう一度 `--month 2026-12` で実行すれば、12月の合言葉になります。

## 4. 毎月の作業（月初・30〜40分）

2026-11-16 に、2026-12 の分を試しの環境で最初から最後まで実行して確かめた手順です（コマンドの実行は合計3〜4分、
残りは画面の確認と note の作業）。`YYYY-MM` はその月（例 `2026-12`）、`YYYYMM` は同じ月をつなげたもの（例 `202612`）。
**上から順に、1かたまりずつ**実行します。途中でエラーが出たら先へ進まず、「4-1. 途中で止まったとき」を見ます。

### A. 準備（3分）

```
cd ~/giji-trainer
source .venv/bin/activate
git pull
git status
python tools/members.py status
cp -R private ~/private-before-YYYYMM
```

- `git status` が「nothing to commit」であること。変更が残っていたら、先に片付けます。
- `status` に、先月の合言葉と、暗号化済みの模試の一覧が出ること。
- 最後の行は、失敗したときに戻すための一時的な控えです（G で消します）。

### B. 作る（5分）

その月の内容は、下の「先行公開の予定」の表で確かめます。2026-12 の場合：

```
python tools/members.py mock --month YYYY-MM
python tools/members.py release queue-ring-001
python tools/members.py release bracket-match-001
python build.py
python tools/members.py early list-traverse-001 --month YYYY-MM
python tools/members.py early list-insert-001 --month YYYY-MM
python tools/members.py publish --month YYYY-MM
```

- `mock`：今月の模試を1回分作ります（第N回の番号は自動）。**1回だけ**実行します。2回実行すると次の回までできてしまいます
  （その場合は、`publish` の前なら `private/bundles/` の余分な `mock-00N.json` を消せば元に戻ります）。
- `release`：先行公開から1か月たったテンプレートを無料公開に切り替えます。解説の下書き
  （`private/drafts/content/algo/<id>.md`）があれば、自動で `content/algo/` へ移ります。「解説 … がありません」と出たら、
  ほかの解説を写して書きます（先頭に `topic:` と `summary:`）。
- `python build.py`：無料公開した題材の問題が作られ、`problems/` に固定されます（「新しく作って保存した問題: 60 問」のように出ます）。
- `early`：今月の先行公開ドリルを作ります（月2本まで。題材がない月は飛ばしてかまいません）。
- `publish`：暗号化し、**新しい合言葉**と note に貼る文面を表示します。「合言葉は新しくなりました。」と出ること。
  「前回と同じです。」と出たら、`--month` の月が先月のままです。正しい月でもう一度実行します。

### C. 確かめる（5分）

```
python tools/preflight.py
git status
```

- `preflight` は、テスト、ビルド、会員向けファイルの確認（今の合言葉で全部開く・前の合言葉では開かない）、
  公開済みの問題を変えていないこと、合言葉が公開用のファイルに入っていないことを、まとめて確かめます。
  **「すべて OK です。」と出るまで先へ進みません。**
- `git status` に `private/` と `site.yaml` が出ていないこと。増えているのは `site/members/`、`problems/` の新しいフォルダ、
  `templates/basic/` の2本、`content/algo/` の2本だけであること。

### D. note の記事を用意する（5分・まだ公開しない）

note で、今月の合言葉の記事（会員限定）を**下書きのまま**用意します。B の `publish` が表示した文面を、有料（会員限定）の部分に貼ります。
無料で見える部分には合言葉を書きません。文面を見失ったら `python tools/members.py status` で合言葉を表示できます。

### E. 公開する（3分）

```
git add site/members problems templates content
git commit -m "YYYY-MM の模試と先行公開"
git push
```

GitHub の Actions が緑になるまで待ちます（2〜3分）。「7. push のあとの確認」のコマンドなら、反映を待つところから自動です。

### F. 公開後の確認と、note の公開（5分・続けて行う）

1. https://tracedrill.com/members/ を開き、**新しい合言葉**を入れる。今月の模試（第N回）と、過去の回が1つ開くこと。
2. 開いたら**すぐに**、D で用意した note の記事を公開する（先月の記事には「合言葉は新しい記事に移りました」と書き足す）。
3. 先月の合言葉を入れて、「合言葉が違います」と出ることを確かめる。
4. 無料公開した題材のページ（例 https://tracedrill.com/algo/queue-ring-001/ ）が開くこと。

**会員が入れない時間**：サイトが新しくなった瞬間から、note の記事を公開するまでの間、先月の合言葉は使えず、新しい合言葉はまだ誰も知りません。
D で記事を用意しておけば、この時間は F の 1 と 2 にかかる1〜3分です。先月の合言葉を端末に保存している会員には、
会員ページに「合言葉が新しくなりました。note の会員限定記事で確認してください」と表示されます。
作業は、利用の少ない時間帯（午前中など）に行います。

### G. 片付け（5分）

`PDCA_LOG.md` に1行足し、`private/` の控え（暗号化した dmg）を取り直します（控えのコマンドは、パスワードを聞かれるので1行だけで実行します）。
控えが開けることを確かめてから、A で作った一時的な控えを消します。

```
rm -rf ~/private-before-YYYYMM
```

### 4-1. 途中で止まったとき（戻し方）

**push の前**なら、いつでも A の直後の状態に戻せます（試しの環境で確認済み）。

```
git reset
git checkout -- .
git clean -fd problems templates content site/members
rm -rf private
cp -R ~/private-before-YYYYMM private
python tools/members.py status
git status
```

- `status` に先月の合言葉が出て、`git status` が「nothing to commit」なら、元に戻っています。原因を直して A からやり直します。
- `git clean` は、今回増えたファイル（新しい問題、暗号化した模試など）だけを消します。**この4つのフォルダ以外には使いません。**

**push のあと**に問題が見つかったときは、戻さずに直して進めます。

| 起きたこと | 対処 |
|---|---|
| Actions が赤い（公開されていない） | サイトは前の状態のまま動いています。会員は先月の合言葉で入れます。手元で `python tools/preflight.py` を実行して原因を直し、もう一度コミット・push |
| 新しい合言葉で開かない | `python tools/members.py check` を実行。NG の内容に従う。直らなければ `python tools/members.py publish --month YYYY-MM --new-passphrase` → C からやり直し |
| note に貼る合言葉を間違えた | note の記事を直すだけ（サイトは変えなくてよい）。正しい合言葉は `python tools/members.py status` |
| 今月の模試の中身に誤りがあった | 配布済みの模試は書き換えません。note の記事に訂正を書き、原因のテンプレートを直します |

### 先行公開の予定

月2本を会員に先に出し、1か月後に無料公開します。

| 月 | 会員に先行公開（`early`） | 無料公開に切り替え（`release`） | 解説の下書き |
|---|---|---|---|
| 2026-11（開始月） | queue-ring-001、bracket-match-001 | — | — |
| 2026-12 | list-traverse-001、list-insert-001 | queue-ring-001、bracket-match-001 | あり |
| 2027-01 | tree-inorder-001、graph-reach-001 | list-traverse-001、list-insert-001 | あり |
| 2027-02 | hash-probe-001、heap-insert-001 | tree-inorder-001、graph-reach-001 | あり |
| 2027-03 | quick-partition-001、list-delete-001 | hash-probe-001、heap-insert-001 | あり |
| 2027-04 | tree-height-001、sieve-001 | quick-partition-001、list-delete-001 | あり |
| 2027-05 | 新しく作ったテンプレート | tree-height-001、sieve-001 | あり |
| その後 | 新しく作ったテンプレート（`private/templates/` に置く） | 前月の2本 | そのつど書く |

- 12本とも、解説の下書きは `private/drafts/content/algo/` にあります。`release` のときに自動で `content/algo/` へ移ります。
- 無料公開したときの問題数は、ふつう1本あたり30問です。tree-inorder-001 と tree-height-001 は20問、sieve-001 は7問です
  （入力の種類が少なく、30問を作れないため。テンプレートの `publish:` で指定済み。2026-11-16 に、12本すべてを無料公開まで試して確認）。
- 2027-01 以降の月の B は、上の表の id に読み替えます。

- 新しい会員向けテンプレートは、まず `private/templates/` に置きます（`access: member`）。
  検査は `python tools/validate_templates.py private/templates/ファイル.yaml -n 200`。
- 先行公開する題材がない月は、B の `early` を飛ばしてかまいません。模試だけでも成立します。

### 模試の中身について

- 1回＝16問・80分。アルゴリズムが重ならないように選び、やさしい順に並べます。半分近くは中級以上から選びます。
- 公開中の無料問題や、過去の模試と同じ問題（同じプログラム・同じ値）は出ません。
- テンプレートが増えるほど、模試の題材も自動で増えます。

## 4-2. 模試を1回分だけ売る（単品用の合言葉）

**方針（2026-11-15 に決定）**

- 始めるのは **2027年1月から**。
- 売るのは、**発行から1か月以上たった回だけ**。新しい回がすぐ解けるのは会員だけにする。
- 値段は **1回500〜600円**。2回買うと会員（月額980円）より高くなるようにする。
- 有料記事の最後に、**会員への案内**を入れる（例：「会員なら、これまでの全◯回と毎月の新しい回が月額980円で解けます」＋会員ページのURL）。
- 無料で配る2回目の模試は、会員の模試が4回以上たまってから改めて考える。

**手順**

```
python tools/members.py single mock-001 --url https://note.com/…（有料記事のURL）
python -m pytest -q
python build.py --frozen
git add site/members && git status && git commit -m "第1回の単品販売" && git push
```

- 表示された合言葉を、有料記事の**有料部分**に貼ります（文面も表示されます）。URL がまだないときは `--url` なしで作り、
  記事を作ってからもう一度 `--url` を付けて実行します（合言葉は変わりません）。
- この合言葉で開けるのは、その回だけです。月が替わっても変わりません。買った人は、記事を読み返せばいつでも開けます。
- 足されるのは `site/members/single/<名前>.json` と目次の印だけです。暗号化済みの模試と会員用の鍵束は変わりません。
- 会員ページの一覧では、まだ開けていない人に「この回だけ購入する（note）」のリンクが出ます。
- 合言葉が漏れたとき：`python tools/members.py single mock-001 --new-passphrase` → 公開 → 有料記事の合言葉を書き換える。
- 単品用の合言葉は `private/singles.json` にあります（`status` でも表示）。`recover` では戻らないので、控えに含めてください。

## 4-3. 数字の見方（毎週・5段階）

一番の数字は**有料会員数**（目標：2027年4月に20人）。補助の数字は**初めて払った人の数**（会員＋単品の合計）です。
会員数だけでは原因が分からないので、入口から順に5段階で見ます。**上の段が目安に届いていない間は、下の段を直しても効きません。**
目安はすべて推定です。実際の数字がたまったら、`PDCA_LOG.md` に理由を書いて見直します。

| 段 | 見る数字 | 出し方 | 目安 | 届かないときに直す所 |
|---|---|---|---|---|
| 1 | 外からの訪問（週） | Cloudflare の訪問数（自分のアクセスを除いて考える） | 12月末 100、1月末 300、3月 700 | 記事の題材（直前対策、新制度、技術記事）、検索での表示（Search Console の表示回数とクリック） |
| 2 | サンプル模試：開いた → 始めた → 採点した | `/mock/sample/` → `/mock/sample/started/` → `/mock/sample/graded/` の閲覧数 | 始めた ÷ 開いた ＝ 30%、採点した ÷ 始めた ＝ 40% | 模試ページの説明、問題数や時間の見せ方 |
| 3 | 採点した人のうち、会員ページへ進んだ割合 | `/members/` ÷ `/mock/sample/graded/` | 15% | 採点結果の画面の案内（「次に解くドリル」の下の会員ページへの案内） |
| 4 | 入会 | `/members/join/`（「note で会員になる」を押した回数）÷ `/members/`、note の入会数 ÷ `/members/` | 押した 10%、入会 3% | 会員ページの比較表・特典の見せ方、単品（1月から） |
| 5 | 翌月も残った会員の割合 | note の会員数と退会数 | 60% | 集客より、毎月の模試・先行公開の中身を優先する |

20人に必要な量の見積もり（推定）：月の解約を30%とすると、4月までの入会は累計35人ほど。訪問者の0.5〜1%が入会するとして、
累計3,500〜7,000の訪問、1月以降は週250〜500の訪問が目安です。

**計測のしくみ**

アクセス計測（Cloudflare Web Analytics）はページの閲覧しか数えられないので、ボタンを押したときに
アドレスを切り替えて、1回の閲覧として数えています。Cloudflare の画面の「パス」で見ます。

| パス | 意味 |
|---|---|
| `/mock/sample/` | サンプル模試のページを開いた |
| `/mock/sample/started/` | 「始める」を押した |
| `/mock/sample/graded/` | 「採点する」を押した（時間切れを含む） |
| `/members/` | 会員ページを開いた |
| `/members/join/` | 「note で会員になる」を押した（note は新しいタブで開く） |
| `/members/started/`、`/members/graded/` | 会員の模試・ドリルを始めた・採点した |

- 同じ人が開き直すと、もう一度数えられます。おおよその傾向として読みます。
- 模試を途中で閉じた人が「続きから再開する」を押したときは、`started` をもう一度は数えません（「最初からやり直す」は数えます）。
- `/members/` には、会員が模試を解きに来た閲覧も含まれます。会員が増えたら、段3・段4の割合は低めに出ます。
- `/members/join/` は「押した回数」で、入会した数ではありません。入会数は note の画面で見ます。
- 数えられているかは、公開後に自分で1回ずつ押して、5〜10分後に Cloudflare の画面で確かめます。
- やめたいとき：`site/templates/mock.html` と `members.html` の `data-step-base="…"` を消します。

## 5. 困ったとき

| 起きたこと | 対処 |
|---|---|
| 会員から「合言葉が違うと出る」 | ① note の記事の合言葉が最新か（`python tools/members.py status` と見比べる）。② サイトが新しい鍵束で公開されているか（GitHub の Actions が緑か）。③ それでもだめなら、本人に「全部大文字・ハイフンなしでも可」と伝える（全角・小文字・空白は自動で直ります）。 |
| 合言葉が外に漏れた・SNS に書かれた | `python tools/members.py publish --month YYYY-MM --new-passphrase` → テスト → ビルド → push → note の記事を書き換える。 |
| `publish` が「鍵が private/keys.json にありません」で止まる | `private/` が欠けています。控えから戻すか、下の「private/ をなくした」を実行。 |
| `private/` をなくした | `python tools/members.py recover 今の合言葉`（note の記事にある合言葉）。鍵と模試の中身が戻ります。先行公開中のテンプレートは控えから戻すか、書き直します。 |
| `mock` が「16問そろいませんでした」 | テンプレートが足りません。通常は起きません（今は33種類）。`templates/basic/` を消していないか確かめる。 |
| `mock` や `early` が「すでにあります」 | 作り直しはしません。もう1回分ほしいときは、もう一度 `mock` を実行すれば次の回（第N+1回）ができます。 |
| `build.py --frozen` が「保存されていない問題があります」 | `python build.py`（--frozen なし）を1回実行 → `problems/` の新しいファイルをコミット。 |
| Actions が赤い（公開されない） | Actions の画面でどの段階かを見る。テストなら手元で `python -m pytest -q`、ビルドなら `python build.py --frozen` を実行して同じエラーを出し、直す。直るまで、サイトは前の状態のまま動き続けます。 |
| 間違って `private/` をコミット・push した | すぐに合言葉を変える（上の「漏れた」と同じ）。その回までの模試の中身は公開されたものとして扱い、次の月から新しい模試で価値を保つ。履歴の書換え（force push）は自分では行わず、落ち着いて手順を調べてから。 |
| 会員から返金・解約の相談 | 支払いと解約は note の中で行われます。note のヘルプの手順を案内します。 |
| 模試の問題に誤りの指摘 | 配布済みの模試は書き換えません。note の会員限定記事に訂正を書き、原因のテンプレートを直します（次回以降の問題に反映）。 |

## 6. 確認方法を B案（Stripe＋Cloudflare Workers）に移すとき

会員が20〜30人になる前が目安です。変えるのは「鍵束の渡し方」だけで、模試の中身・暗号化・画面はそのまま使います。

- 今：`site/static/member.js` が、合言葉で `keyring.json` を開いて鍵の表を得る。
- B案：`member.js` の `keys()` と `login()` を、「Workers にログイン状態を問い合わせ、会員なら鍵の表を受け取る」に差し替える。
  `keyring.json` は公開をやめ、鍵の表は Workers のシークレットに置く。
- `mock.js`、`tools/members.py` の `mock`・`early`、`site/members/data/` は変更不要。

詳しい手順は `MIGRATION_B.md` にあります。

## 7. push のあとの確認（毎回）

push したら、次の1行を実行します（Claude Code には「公開後の確認をして」と頼めます）。反映されていれば1分ほどです。

```
python tools/postdeploy_check.py
```

- 手元のビルドと公開中のファイルが一致するまで待ち（30秒おき、最大10分）、GitHub Actions の結果を表示してから、
  Chrome と WebKit（Safari に近い仕組み）で公開サイトを確かめます。最後に OK・NG の一覧が出ます。
- NG の画面は `/tmp/tracedrill-postdeploy-日時/` に保存され、場所が一覧に出ます。
- 会員ページは入口が開くことだけを見ます（合言葉は使いません）。アクセス計測の通信は止めるので、数字には数えられません。
  模試を開いたり採点したりした後の画面は、この確認には含まれません。月初の「F. 公開後の確認」は、これまでどおり手で行います。
- 「一致しない」が出たら：push したか、Actions が緑か、手元にコミットしていない変更がないかを確かめます。
  直前に確認したばかりでなければ、時間をおいてもう一度実行します。
- すぐに今の公開サイトだけを確かめたいときは `python tools/postdeploy_check.py --wait 0`。
- 変更ごとの確認は `tools/postdeploy_checks/` にファイルを足します（書き方は、中の `001_hints_step_by_step.py` を参照）。

**準備（パソコンごとに1回）**

```
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m playwright install webkit
```

Chrome は、パソコンに入っている Google Chrome を使います。WebKit が入っていないときは、入れ方を表示して Chrome だけで確かめます。
