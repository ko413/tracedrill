# 運用手順書

会員向け（模試・先行公開）の運用と、困ったときの対処をまとめています。
ここに書いてある作業は、特別な AI がなくても、コマンドをこの順に打てば終わるようにしてあります。

- 会員の仕組み：サイトでの入会（Stripe の月額課金 ＋ Cloudflare Workers）。note のメンバーシップと合言葉は使いません
  （合言葉の方式に戻すときのために、`note_url` と合言葉まわりのコードは残してあります。設定は `MIGRATION_B.md`）
- 会員が解けるもの：毎月の模試、**過去のすべての模試（バックナンバー）**、先行公開ドリル
- かかる時間：毎月30〜40分

## 1. しくみ（知っておくこと）

以下は合言葉の方式（`site.yaml` の `members.method` が `passphrase`）の説明です。今の方式（`stripe`）では、会員の確認は
メールアドレスと Workers が行い、鍵の表（`private/keys.json`）を Workers に置きます（4 の D）。暗号化した模試・ドリルは同じです。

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
残りは画面の確認）。`YYYY-MM` はその月（例 `2026-12`）、`YYYYMM` は同じ月をつなげたもの（例 `202612`）。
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
- `publish`：暗号化し、鍵の表（`private/keys.json`）を更新します（合言葉の表示は、会員には使いません）。「合言葉は新しくなりました。」と出ること。
  「前回と同じです。」と出たら、`--month` の月が先月のままです。正しい月でもう一度実行します。

### 〔2026-12-21〕鍵が漏れた前提の扱い（stripe 方式の間）

今の方式（`stripe`）では、`build.py` が `site/members/keyring.json`（合言葉で開く、全部の模試の鍵の束）を公開サイトに出しません。
ただし、**2026-12 の合言葉は、漏れたものとして扱います**（運営者の確認の途中でチャットに写ったため）。
すでに公開された鍵束と git の履歴は取り消せないので、`mock-001`〜`mock-003` と先行公開4本の中身は、合言葉を知る人には開けるものとして考えます。
守れるのは、来月以降に作る模試と先行公開ドリルです。

- **来月（2027-01）以降の合言葉は、今月のものと関係のない新しい値にする。** 手順は、下の B の `publish` を次のようにする：

  ```
  python tools/members.py publish --month 2027-01 --new-passphrase
  ```

  月が変われば合言葉は自動で変わり、毎回、乱数から新しく作られます（今月のものから作りません）。`--new-passphrase` は「同じ月の中でも作り直す」ための念押しです。
  出力の合言葉を、返答・チャット・ファイル・コミットメッセージに写さないこと。
- **今月の合言葉が、来月以降の鍵束にも使われないことを確かめる。** `python tools/members.py check` が「前の合言葉 N 個では開かない」と出ること（preflight に入っています）。
  ただし stripe の間は、鍵束はサイトに出ないので、この確認は合言葉の方式に戻したときのためのものです。
- **鍵束が公開サイトにないことを、push のあとに確かめる。** `python tools/postdeploy_check.py` の「合言葉の鍵束を公開していない」が OK になること。
  NG なら、GitHub Pages の手前の置き場が最大10分ほど古いので、待ってからもう一度実行する。
- **Cloudflare のキャッシュの削除は、今は要りません。** 2026-12-21 に確かめた事実：`tracedrill.com` の応答は `server: GitHub.com`、
  `cache-control: max-age=600`、Cloudflare の印（`cf-` で始まる項目）なし、アドレスは GitHub Pages のもの（185.199.108〜111.153）。
  つまり Cloudflare はアドレスの案内（DNS）だけで、ファイルの手前には入っていません。
  将来、Cloudflare の「プロキシ」（オレンジの雲）を入れたら、そのとき「Caching」→「Configuration」→「Purge Cache」で
  `https://tracedrill.com/members/keyring.json` を指定して消す手順を、ここに足します（画面の名前は公式で確かめる）。
- **合言葉の方式に戻すとき**（`MIGRATION_B.md`「戻し方」）：`site.yaml` を戻すだけで、鍵束がまた公開されます。
  戻す前に `publish --month 戻す月 --new-passphrase` で、今月とは別の合言葉にし、新しい鍵束にします。
  漏れた今月の合言葉で、新しい鍵束が開かないことを `check` で確かめてから公開する。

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

### D. 鍵の表を置く（2分）

`publish` のあと、push の前に、鍵の表を Workers に置き直します。**忘れると、会員が新しい回を開けません**（気づいたら、この1回で直ります）。

```
cd ~/giji-trainer/worker
npx wrangler kv key put --binding=MEMBERS keytable --path=../private/keys.json --remote
cd ~/giji-trainer
```

### E. 公開する（3分）

```
git add site/members problems templates content
git commit -m "YYYY-MM の模試と先行公開"
git push
```

GitHub の Actions が緑になるまで待ちます（2〜3分）。「7. push のあとの確認」のコマンドなら、反映を待つところから自動です。

### F. 公開後の確認（5分）

1. https://tracedrill.com/members/ を開き、自分のメールアドレスでログインする。今月の模試（第N回）と、過去の回が1つ開くこと。
2. 無料公開した題材のページ（例 https://tracedrill.com/algo/queue-ring-001/ ）が開くこと。
3. `python tools/postdeploy_check.py`（7 を見る）で、公開サイトの確認が「すべて OK」になること。

月に1回、Stripe の画面で「支払いの失敗」「不審請求の申し立て」を見ます。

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
| Actions が赤い（公開されていない） | サイトは前の状態のまま動いています。会員は前の回まで使えます（鍵の表だけ先に置いていても、前の回は開きます）。手元で `python tools/preflight.py` を実行して原因を直し、もう一度コミット・push |
| 会員が新しい回を開けない | 鍵の表の置き忘れ。D のコマンドを実行する。それでも直らなければ `python tools/members.py check` の NG に従う |
| 今月の模試の中身に誤りがあった | 配布済みの模試は書き換えません。サイトの会員ページで訂正を知らせ、原因のテンプレートを直します |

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

## 4-2. 模試の単品販売（2026-12-16 にやめました。使いません）

**決定（2026-12-16）**：模試を1回分ずつ売ることはしません。売り方は、**月額（カード。サイトで入会）**と、あとで足す
**PayPay の1か月パス（200円・1回払いで30日使える。`BACKLOG.md`）**の2つにまとめます。note は宣伝の記事だけに使い、有料記事は売りません。
（以前の方針「2027年1月から、公開から1か月以上たった回を1回500〜600円で売る」は取り消しました。）

単品用の仕組みは、消さずに残してあります。**使わないので、実行しないでください。**
- `python tools/members.py single …`、`site/members/single/`、`private/singles.json`、`member.js` の単品用の合言葉の処理、`tools/members.py check` の単品の確認
- Workers の `PLANS` の `single`（買い切りの権限）。画面のボタンは作りません。
- 目次に単品の印はなく、画面にも単品の案内は出ません。
- もし再開するなら、設計を先に示して了承を得てから（`BACKLOG.md`）。以前の手順は、このファイルの履歴（git の過去の版）にあります。

## 4-3. 数字の見方（毎週・5段階）

一番の数字は**有料会員数**（目標：2027年4月に20人）。補助の数字は**初めて払った人の数**です（会員。PayPay の1か月パスを足したら、その分も）。
会員数だけでは原因が分からないので、入口から順に5段階で見ます。**上の段が目安に届いていない間は、下の段を直しても効きません。**
目安はすべて推定です。実際の数字がたまったら、`PDCA_LOG.md` に理由を書いて見直します。

| 段 | 見る数字 | 出し方 | 目安 | 届かないときに直す所 |
|---|---|---|---|---|
| 1 | 外からの訪問（週） | Cloudflare の訪問数（自分のアクセスを除いて考える） | 12月末 100、1月末 300、3月 700 | 記事の題材（直前対策、新制度、技術記事）、検索での表示（Search Console の表示回数とクリック） |
| 2 | サンプル模試：開いた → 始めた → 採点した | `/mock/sample/` → `/mock/sample/started/` → `/mock/sample/graded/` の閲覧数 | 始めた ÷ 開いた ＝ 30%、採点した ÷ 始めた ＝ 40% | 模試ページの説明、問題数や時間の見せ方 |
| 3 | 採点した人のうち、会員ページへ進んだ割合 | `/members/` ÷ `/mock/sample/graded/` | 15% | 採点結果の画面の案内（「次に解くドリル」の下の会員ページへの案内） |
| 4 | 入会 | `/members/join/`（「note で会員になる」を押した回数）÷ `/members/`、note の入会数 ÷ `/members/` | 押した 10%、入会 3% | 会員ページの比較表・特典の見せ方 |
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
| 〔合言葉の方式のとき〕会員から「合言葉が違うと出る」 | ① note の記事の合言葉が最新か（`python tools/members.py status` と見比べる）。② サイトが新しい鍵束で公開されているか（GitHub の Actions が緑か）。③ それでもだめなら、本人に「全部大文字・ハイフンなしでも可」と伝える（全角・小文字・空白は自動で直ります）。 |
| 〔合言葉の方式のとき〕合言葉が外に漏れた・SNS に書かれた | `python tools/members.py publish --month YYYY-MM --new-passphrase` → テスト → ビルド → push → note の記事を書き換える。 |
| `publish` が「鍵が private/keys.json にありません」で止まる | `private/` が欠けています。控えから戻すか、下の「private/ をなくした」を実行。 |
| `private/` をなくした | `python tools/members.py recover 今の合言葉`（note の記事にある合言葉）。鍵と模試の中身が戻ります。先行公開中のテンプレートは控えから戻すか、書き直します。 |
| `mock` が「16問そろいませんでした」 | テンプレートが足りません。通常は起きません（今は33種類）。`templates/basic/` を消していないか確かめる。 |
| `mock` や `early` が「すでにあります」 | 作り直しはしません。もう1回分ほしいときは、もう一度 `mock` を実行すれば次の回（第N+1回）ができます。 |
| `build.py --frozen` が「保存されていない問題があります」 | `python build.py`（--frozen なし）を1回実行 → `problems/` の新しいファイルをコミット。 |
| Actions が赤い（公開されない） | Actions の画面でどの段階かを見る。テストなら手元で `python -m pytest -q`、ビルドなら `python build.py --frozen` を実行して同じエラーを出し、直す。直るまで、サイトは前の状態のまま動き続けます。 |
| 間違って `private/` をコミット・push した | すぐに合言葉を変える（上の「漏れた」と同じ）。その回までの模試の中身は公開されたものとして扱い、次の月から新しい模試で価値を保つ。履歴の書換え（force push）は自分では行わず、落ち着いて手順を調べてから。 |
| 会員から返金・解約の相談 | 解約は会員ページの「支払い・解約」から本人が行えます。返金の依頼は `MIGRATION_B.md` の「返金の依頼が来たら」に従います。 |
| 模試の問題に誤りの指摘 | 配布済みの模試は書き換えません。会員ページで訂正を知らせ、原因のテンプレートを直します（次回以降の問題に反映）。 |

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
- 会員ページは入口が開くことだけを見ます（合言葉は使いません）。会員の方式が `stripe` のときは、メールアドレスの欄を出すために、
  `api_url` の `/keys` を GET で読みます（状態は変わりません。それ以外のサイト外の通信は止めます）。アクセス計測の通信は止めるので、数字には数えられません。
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
