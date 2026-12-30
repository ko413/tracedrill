# B案への移行（サイトで入会：Stripe の定期課金 ＋ Cloudflare Workers）

会員の確認を「note＋合言葉」（A案）から「サイトで入会＋メールのリンクでログイン」（B案）に移す手順です。

**今の状態（2026-12-15）**：コードとテストはできています。**公開はしていません**。`site.yaml` の `members.method` は `passphrase`（指定なし）のままで、
公開中のページから B案のコードは読み込まれません。次にやるのは、下の A〜D（サンドボックス＝テスト環境で試す）です。

> **確かめたこと・確かめていないこと**
> - 確かめた：Workers と会員ページの通し（偽物の Stripe・メール相手）、手元の起動に使う `wrangler` のコマンド（4.173.1。ログインは不要）。
> - 確かめていない：本物の Stripe・Cloudflare・Resend との接続。**管理画面のボタンや項目の名前**は、公式の説明を開ける環境がなく、
>   多くが未確認です（「※画面名は未確認」と書いた所）。違っていたら、近い名前を探してください。
> - 2026-12-16 のサンドボックス確認：決済ページの作成で `payment_method_types` が断られ（→ `allowed_payment_method_types`）、
>   Stripe CLI 1.56.4 の `listen` には `--events` の指定が必要と分かったので、直した。

## 決まったこと

| 項目 | 内容 |
|---|---|
| 会費 | 月200円（税込）。カード決済のみ、自動更新 |
| 返金：自分の都合で解約 | 初めて入会した最初の1か月分だけ返金（次の更新日の前日までに連絡）。2か月目以降は返金しない（解約すると、次の更新から請求されない） |
| 返金：サイトの不具合で使えなかった | 月にかかわらず、連絡があれば個別に対応する（返金を含む） |
| 売り方 | 月額（カード）と、あとで足す PayPay の1か月パス（200円・30日）の2つ。**模試の単品販売はやめた**（2026-12-16。仕組みは残してあるが使わない） |
| 合言葉 | 使わない。支払いが終わった端末はすぐ開く。別の端末はメールのログイン用リンク |
| note | サイトで入会できるようになったら募集を止める。note は宣伝の記事だけ |
| note の会員 | 0人（2026-12-15）。併用の期間（`both`）は置かず、`stripe` に直接切り替える |
| PayPay | 今回は作らない（`BACKLOG.md`） |
| 特商法の表記 | 販売業者・所在地・電話番号は「請求があった場合には遅滞なく開示」。運営統括責任者（本名）とメールアドレスは、**リポジトリには書かず**、GitHub の秘密の値に登録して、公開のビルドのときに差し込む（E-3） |

## しくみ

```
[サイト tracedrill.com]                  [Workers api.tracedrill.com]              [Stripe]
 入会ボタン ───────────────────────────→ POST /checkout ───────────────────────→ 決済ページ（月額・カードのみ）
 （支払い後に戻る ?joined=…）───────────→ POST /claim   … 支払い済みを確かめ、入会を始めたブラウザをログイン済みにする（60分以内）
                                          POST /webhook ←─────────────────────── 契約の変化の通知（署名つき）
 メールアドレス ────────────────────────→ POST /login   … 会員なら、15分・1回だけ使えるリンクをメールで送る
 （メールのリンク ?login=…）────────────→ POST /session … ログイン済みにする（Cookie。30日）
 模試の一覧 ────────────────────────────→ GET /keys     … 会員なら鍵の表を返す。会員でなければ返さない
 「支払い・解約」────────────────────────→ POST /portal  → Stripe の管理ページ
```

- 鍵は端末に保存しません。会員ページを開くたびに、会員かどうかを確かめます。解約した人は、支払い済みの期間が終わったあと、次に開いたときから開けません。
  （開いていた間に受け取った鍵を、技術のある人が自分で控えることは防げません。その鍵で開けるのは、受け取った時点までの回だけです。）
- 暗号化の仕組み（`tools/members.py`、模試のファイル）は変わりません。鍵の表（`private/keys.json`）を Workers に置くだけです。
- Workers が保存するのは、メールアドレスのハッシュ、Stripe の顧客の番号、契約の状態だけです。

## 秘密の値（リポジトリ・チャットに書かない）

| 名前 | 中身 | 手元（サンドボックス） | 本番 |
|---|---|---|---|
| `STRIPE_SECRET_KEY` | Stripe のキー | `worker/.dev.vars` | `npx wrangler secret put` |
| `STRIPE_WEBHOOK_SECRET` | 通知の署名を確かめる値（`whsec_…`） | `worker/.dev.vars` | `npx wrangler secret put` |
| `MAIL_API_KEY` | Resend の API キー | `worker/.dev.vars` | `npx wrangler secret put` |
| `LEGAL_OPERATOR_NAME` | 運営統括責任者の本名（表記のページに載る） | 不要（偽の名前が入る） | GitHub の Actions の秘密の値（E-3） |
| `LEGAL_CONTACT_EMAIL` | 連絡用のメールアドレス（表記とプライバシーポリシーに載る） | 不要（偽の値が入る） | GitHub の Actions の秘密の値（E-3） |

- 値は**自分で**入れます。Claude Code の画面に貼らないでください。下の手順のコマンドは、**Claude Code の `!` を使わず、自分のターミナルで**実行します
  （`!` で実行すると、表示された値が会話に残ります）。
- `.dev.vars` は `.gitignore` 済みです。`python tools/preflight.py` は、秘密の値らしいものがコミットの対象に入ると NG にします。

---

# 第1部：サンドボックスで試す（今回の目標）

所要時間の目安（合計 約1時間30分）：A 40分、B 10分、C 10分、D 30分。お金はかかりません。

## A. アカウントと値の準備

### A-1. 道具を入れる（5分）

自分のターミナルで：
```
node --version
brew install stripe/stripe-cli/stripe
```
`node` は 20 以上なら大丈夫です。

### A-2. Stripe のサンドボックス（20分）

1. https://dashboard.stripe.com でアカウントを作る（サンドボックスは、本番の申込みや本人確認の前から使えます）。
2. 画面左上の**アカウント名**を押す →「**サンドボックス**」→ 新しいサンドボックスを作って開く（※「作成」ボタンの名前は未確認）。
   以下は、すべて**サンドボックスの中で**行います（画面の上に、サンドボックスであることが表示されます）。
3. **商品と価格**：左のメニュー「商品カタログ」→「商品を追加」（※画面名は未確認）
   - 名前：`擬似言語トレースドリル 会員`
   - 料金：**継続**、金額 **200**、通貨 **JPY**、請求期間 **毎月**、税込の扱い（※「価格に税金を含める」に相当する項目）
   - 保存 → 価格を開き、**価格 ID（`price_…`）**を控える（秘密ではありません）。
4. **支払い・解約のページ**：設定（歯車）→「Billing」→「カスタマーポータル」（※画面名は未確認）
   - 「サブスクリプションのキャンセル」を許可し、キャンセルの時期は「**請求期間の終了時**」
   - 「支払い方法の更新」「請求履歴」を許可
   - **保存**を押す（一度保存しないと、会員ページの「支払い・解約」がエラーになります）。
5. **二重の契約を防ぐ**：設定 →「Checkout と Payment Links」→「顧客のサブスクリプションを1件に制限する」に相当する項目があれば、有効にする（※未確認）。
6. **キー**：「開発者」→「API キー」→ **シークレットキー**を表示して控える（B で貼ります。`sk_test_` で始まります）。

### A-3. Resend（メール送信）（5分）

1. https://resend.com でアカウントを作る。**登録したメールアドレスを覚えておきます**（テストの会員として使います）。
2. 左のメニュー「API Keys」→「Create API Key」→ 名前 `tracedrill-sandbox`、権限は送信だけ（「Sending access」）→ 作成。
   キーは**一度しか表示されません**。B で貼るまで、画面を閉じないでください。
3. サンドボックスではドメインの認証は不要です。送信元を `onboarding@resend.dev` にすると、**自分のアカウントのメールアドレス宛てにだけ**送れます。

### A-4. Cloudflare（10分）

サンドボックスの確認は手元のパソコンだけで動くので、**ログインも設定も要りません**。本番（第2部）に向けて、次だけ済ませます。
1. https://dash.cloudflare.com にログインできることを確かめる（`tracedrill.com` の DNS はすでに Cloudflare にあります）。
2. 右上の人のアイコン →「My Profile」→「Authentication」で、二段階認証を設定する（※画面名は未確認）。

## B. 手元の秘密の値を書く（10分）

自分のターミナルで（テキストエディットは引用符を勝手に変えることがあるので、`nano` を使います）：
```
cd ~/giji-trainer/worker
nano .dev.vars
```
次の6行を書きます。`（　）` は自分の値に置き換えます。
```
STRIPE_SECRET_KEY=（A-2 の 6 のシークレットキー）
STRIPE_WEBHOOK_SECRET=（C の2つ目のターミナルで表示される値。あとで入れる）
MAIL_API_KEY=（A-3 のキー）
MAIL_FROM=onboarding@resend.dev
SITE_URL=http://localhost:8000
PLANS='{"member": {"price": "（A-2 の 3 の price_…）", "mode": "subscription"}}'
```
保存は `Control + O` → `Enter`、終了は `Control + X`。
`.dev.vars` の値は `wrangler.toml` より優先されるので、**追跡されるファイルは何も変えません**。

## C. 起動する（10分。ターミナルを3つ使う）

**1つ目（通知の転送）**
```
stripe login
stripe listen --events checkout.session.completed,checkout.session.async_payment_succeeded,customer.subscription.created,customer.subscription.updated,customer.subscription.deleted,invoice.paid,invoice.payment_succeeded,invoice.payment_failed --forward-to localhost:8787/webhook
```
`stripe login` はブラウザが開きます。**サンドボックスを選んで**許可します（※画面は未確認）。
`listen` が表示する `whsec_…` を、別のターミナルで `nano ~/giji-trainer/worker/.dev.vars` を開いて入れます。このターミナルは開いたままにします。

**2つ目（Workers）**
```
cd ~/giji-trainer/worker
npx wrangler kv key put --binding=MEMBERS keytable --path=../private/keys.json --local
npx wrangler dev --port 8787
```
初回は「Ok to proceed?」と聞かれたら `y`。`cf` という別の道具を勧める表示は、無視してかまいません。
`wrangler.toml` の `【KV の id】` は、手元の確認ではそのままで動きます。

**3つ目（サイト）**
```
cd ~/giji-trainer
source .venv/bin/activate
python tools/sandbox_build.py
python -m http.server 8000 -d dist/sandbox
```
`sandbox_build.py` は `site.yaml` を変えずに、入会できる版を `dist/sandbox/` に作ります（表記のページは下書きを表示します）。
`preflight` などのビルドのあとは `dist/sandbox/` が消えるので、そのたびに `sandbox_build.py` からやり直します（`http.server` も起動し直し）。

ブラウザで **http://localhost:8000/members/** を開きます（`127.0.0.1` ではなく `localhost`。違うとログインが保てません）。

## D. 試す（30分）

### D-1. 入会 → 会員ページ → 解約

B案に合言葉はありません。「合言葉を受け取る」に当たるのは、支払い後に自動で開くことと、メールのログイン用リンクです。

- [ ] 会員ページ：入会ボタンの上に、価格200円・支払時期・提供時期・自動更新・解約・返金と、表記へのリンクが出ている
- [ ] 「サイトで入会する」→ Stripe の決済ページ：**¥200/月**、毎月の自動更新・解約の方法・返金の条件の文が読める。支払い方法はカードだけ
- [ ] メールアドレスは **Resend に登録したアドレス**、カードは `4242 4242 4242 4242`（期限は未来、CVC は任意の3桁）で支払う
- [ ] 会員ページに戻り、何も入力せずに模試の一覧が開く。1つ開いて問題が表示される
- [ ] **別の端末の代わり**に、シークレットウィンドウで会員ページを開く（開いていない状態）→ メールアドレスを入力 → 届いたメールのリンクを、**同じシークレットウィンドウ**に貼る → 開く
- [ ] 同じリンクをもう一度開くと、使えない
- [ ] 「支払い・解約」→ Stripe のページで解約 → 会員ページに戻ると「○月○日まで解けます」と出て、まだ開く
- [ ] Stripe の画面で、その顧客のサブスクリプションを**今すぐキャンセル** → 会員ページを読み込み直すと、開かない

### D-2. 追加の確認

- [ ] 会員でないアドレスを入力 → 画面の返事は同じ。メールは届かない
- [ ] 返金の練習：もう一度入会 → Stripe の画面で支払いを返金し、サブスクリプションを今すぐキャンセル → 開かない
- [ ] 決済ページの文に、返金の2区分（初月だけ／サイトの不具合は個別に対応）が読める
- [ ] スマホの幅（ブラウザの開発者ツールで 360px）で、横にはみ出さない。会員ページに顔文字がない

（支払いの失敗で閉じることは、自動テストで確かめてあります。画面で試すには更新日を進める必要があるので、必須にしません。）

### うまくいかないとき

| 起きたこと | 見るところ |
|---|---|
| 決済ページが開かない | 2つ目のターミナル。`.dev.vars` の `PLANS` の価格 ID と引用符、キー |
| 戻っても開かない | `.dev.vars` の `whsec_…`（入れたあと、2つ目を `Control + C` で止めて起動し直す）。1つ目のターミナルで通知が `200` か |
| メールが届かない | 宛先が Resend の登録アドレスか。Resend の「Emails」の記録。同じ宛先には2分に1通まで |
| 「読み込みに失敗しました」 | 2つ目のターミナルが動いているか。`localhost:8000` で開いているか |

終わったら3つとも `Control + C` で止めます。`worker/.dev.vars` は残してかまいません（コミットされません）。

---

# 第2部：公開（本番への切り替え）

やると決めてから。所要時間の目安（合計 約3時間＋Stripe の審査待ち）。

## E. 申込みと、表記のページ

### E-1. 連絡用のメールアドレス（15分）

`tracedrill.com` には、まだ受信の設定がありません。Cloudflare → `tracedrill.com` →「Email」→「Email Routing」で、
たとえば `info@tracedrill.com` を作り、自分の受信箱に転送する（※画面名は未確認）。自分宛てに送って届くことを確かめます。

### E-2. Resend のドメイン認証（20分＋反映待ち）

Resend →「Domains」→「Add Domain」→ `tracedrill.com` → 表示された DNS の行を、Cloudflare →「DNS」→「Records」→「Add record」に**そのまま**足す →
Resend の画面で「Verified」になるのを待つ。Resend の無料枠は、公式の料金ページで確かめる（月3,000通・1日100通とする第三者の情報があります。未確認）。

### E-3. 特商法の表記とプライバシーポリシーを公開する（30分）

本名とメールアドレスは、**リポジトリに書きません**（public で、履歴に残るため）。ファイルには `%%OPERATOR_NAME%%`、`%%CONTACT_EMAIL%%` の印だけを置き、
公開のビルド（GitHub Actions）のときに、GitHub の秘密の値から差し込みます。秘密の値が未設定なら、公開のビルドが止まります。

**1. GitHub に秘密の値を登録する**（ブラウザ。※画面名は未確認）

1. リポジトリのページ → 上の「Settings」
2. 左のメニュー「Secrets and variables」→「Actions」
3. 「New repository secret」を押す
4. Name に `LEGAL_OPERATOR_NAME`、Secret に本名 →「Add secret」
5. もう一度「New repository secret」→ Name に `LEGAL_CONTACT_EMAIL`、Secret に E-1 のメールアドレス →「Add secret」

登録した値は、あとから画面で読めません（上書きはできます）。本名とメールアドレスを、Claude Code やチャットに貼らないでください。
名前は一字も違わないように（違うと、秘密の値が見つからず、公開のビルドが止まります）。

**2. 下書きを `content/` に置く**
```
cd ~/giji-trainer
source .venv/bin/activate
git pull
cp drafts/legal/tokushoho.md content/tokushoho.md
cp drafts/legal/privacy.md content/privacy.md
```
1. 2つの下の「公開前に確かめること」を読む。
2. 2つのファイルの、`<!-- ---8<---` の行から下を消す。
3. `content/privacy.md` の「制定日：（公開前に記入）」に公開する日を書き、二段階認証を設定したら【二段階認証を設定したら、この印を消す】を消す。
4. **`%%OPERATOR_NAME%%` と `%%CONTACT_EMAIL%%` は、そのままにします**（本名やメールアドレスに書き換えない）。

**3. 手元で、偽の名前で動くことを確かめる**（本物の値は使いません）
```
LEGAL_OPERATOR_NAME=試験用の偽の名前 LEGAL_CONTACT_EMAIL=fake@example.invalid python build.py --frozen --require-legal --no-ogp --out /tmp/legal-check
grep -c "試験用の偽の名前" /tmp/legal-check/tokushoho/index.html
```
`1` と出れば差し込まれています。秘密の値の環境変数を付けずに同じコマンドを実行すると、「公開のビルドには、GitHub の秘密の値 … が必要です」で止まります（止まるのが正しい動きです）。
手元の `python build.py` や `python tools/preflight.py` は、`--require-legal` なしなので止まらず、ページには「（公開時に GitHub の秘密の値から入ります）」と出ます。

**4. 公開する**
```
python tools/preflight.py
git add content/tokushoho.md content/privacy.md
git commit -m "特定商取引法に基づく表記とプライバシーポリシーを追加"
git push
```
`preflight` は、「（公開前に記入）」や【　】が残っていたり、`content/` に本名・メールアドレスらしいものがあると NG にします。

**5. 公開後に確かめる**：Actions の実行が成功していること。`https://tracedrill.com/tokushoho/` に、本名とメールアドレスが載っていること
（実行が「公開のビルドには…が必要です」で止まったら、1 の名前と値を確かめ、Actions の画面の「Re-run all jobs」で実行し直す）。
本名やメールアドレスを変えるときは、秘密の値を上書きしてから、Actions の「Run workflow」で実行し直します（ファイルの変更は要りません）。

### E-4. Stripe の本番の申込み（30分＋審査待ち）

Stripe の画面の「本番環境の利用を申請」（※画面名は未確認）で、事業の内容、本名・住所・電話番号、入金口座を登録する。
ウェブサイトには `https://tracedrill.com` を入れ、表記のページが開けることを確かめてから送ります。二段階認証も設定します。
売ってよい商品か（デジタルコンテンツの月額制）は、Stripe の禁止・制限業種の一覧で確かめます。

## F. 本番に置いて、切り替える

### F-1. Workers（40分）

```
cd ~/giji-trainer/worker
npx wrangler login
npx wrangler kv namespace create MEMBERS
```
1. 表示された `id` を `worker/wrangler.toml` の `【KV の id】` に入れる。
2. Stripe の**本番環境**で A-2 の 3〜5 と同じ設定をし、本番の価格 ID を `worker/wrangler.toml` の `【Stripe の価格 ID（price_…）】` に入れる。
3. `worker/wrangler.toml` の最後の3行（`[[routes]]`、`pattern`、`custom_domain`）の「# 」を外す。
4. Stripe の本番で**制限付きキー**を作る：「開発者」→「API キー」→「Create a secret key」→「Building your own integration」→「Custom permissions」。
   権限は「Checkout Sessions（Write）」「Customer Portal（Write）」「Customers（Read）」「Subscriptions（Read）」の4つ（足りないと決済ページが開きません）。
5. 置いて、秘密の値を入れる。**1行ずつ**実行し、値は聞かれてから貼ります（コマンドの中に書かない）。
```
npx wrangler deploy
```
```
npx wrangler secret put STRIPE_SECRET_KEY
```
```
npx wrangler secret put MAIL_API_KEY
```
`MAIL_API_KEY` は、本番用のキーを Resend で作り直して入れます。
6. Stripe 本番の「開発者」→「Webhook」→「Add destination」→「Your account」→ Snapshot →（API version を選ぶ）→ イベントを検索して選ぶ。URL は `https://api.tracedrill.com/webhook`。イベント：
   `checkout.session.completed`、`checkout.session.async_payment_succeeded`、`customer.subscription.created`、`customer.subscription.updated`、
   `customer.subscription.deleted`、`invoice.paid`、`invoice.payment_succeeded`、`invoice.payment_failed`。表示された署名の値を登録します。
```
npx wrangler secret put STRIPE_WEBHOOK_SECRET
```
7. 鍵の表を置く。
```
npx wrangler kv key put --binding=MEMBERS keytable --path=../private/keys.json --remote
```
8. `https://api.tracedrill.com/keys` をブラウザで開き、`{"error":"signed_out"}` と出れば動いています。
9. `wrangler.toml`（秘密の値はありません）をコミットして push。

### F-2. サイトを切り替える（20分）

`site.yaml` の `members:` に2行を足す（この変更は運営者が行います。価格200円は指定しなくても反映されます）。
```
  method: stripe
  api_url: https://api.tracedrill.com
```
```
cd ~/giji-trainer
python tools/preflight.py --allow-site-yaml
git add site.yaml
git commit -m "会員ページ：サイトでの入会に切り替え"
git push
python tools/postdeploy_check.py
```

### F-3. 本番で自分が入会して確かめる（20分）

本物のカードで入会 → D-1 の上から確かめる → 「支払い・解約」で解約 → Stripe の画面で返金。
（返金しても、決済の手数料は戻らないことがあります。）

## G. 切り替えたあと（30分）

1. note のメンバーシップの**募集を止める**（切り替えた日に。手順は note のヘルプで確かめる。※未確認）。
2. `OPERATIONS.md` の毎月の作業から、note の会員向けの記事と合言葉の連絡を外し、下の「毎月の作業」を足す（Claude Code に頼めます）。

---

## 毎月の作業（切り替えたあと）

`publish` のあと、push の前に、鍵の表を置き直します。忘れると、会員が新しい回を開けません（気づいたら、この1行で直ります）。
```
cd ~/giji-trainer/worker
npx wrangler kv key put --binding=MEMBERS keytable --path=../private/keys.json --remote
cd ~/giji-trainer
```
月に1回、Stripe の画面で「支払いの失敗」「不審請求の申し立て」を見ます。

## 返金の依頼が来たら

1. Stripe の「顧客」でメールアドレスを検索し、**初めての入会の、最初の支払い**であること、次の更新日の前であることを確かめる。
2. 同じ顧客の「Subscriptions」で、そのサブスクリプションの「Cancel subscription」→「Immediately」を選び、「Refund last payment」にチェックを入れて確定する。
   解約と返金が1回で済みます（返金だけでは、利用も次の請求も止まらないので、必ず解約と一緒に行います）。

2か月目以降の支払いの返金依頼は、自分の都合の場合はお断りします（解約すれば次の更新から請求されないことを案内する）。

### サイトの不具合で使えなかったと連絡が来たら

月にかかわらず、個別に対応します（返金を含みます）。会員ページが開かない・模試が表示されないなどを、まず `npx wrangler tail`、Stripe の「Webhook」、
鍵の表の置き忘れ（「毎月の作業」）で確かめ、使えなかった期間を確認して、Stripe で該当の支払いの全額または一部を返金します。必要なら契約も止めます。

## 情報の削除を頼まれたら

Stripe で契約を止めたうえで、Workers の保存領域から消します。メールアドレスは、小文字にしてから照合用の値にします。
```
printf '%s' 'メールアドレス' | shasum -a 256
cd ~/giji-trainer/worker
npx wrangler kv key delete --binding=MEMBERS "member:（上の64文字）" --remote
npx wrangler kv key delete --binding=MEMBERS "customer:（cus_…）" --remote
```

## 戻し方

`site.yaml` の `method` と `api_url` の2行を消して公開すれば A案に戻ります。サイトで入会した人がいる場合は、戻す前に Stripe で契約を止めて返金し、連絡します。

`site.yaml` を戻したら、`python tools/members.py publish --month YYYY-MM --new-passphrase` を実行して、`site/members/keyring.json` を作り直してから公開します
（`stripe` の間、鍵束は `private/` にあります。戻すと、全部の回の鍵が入った鍵束がまた公開されます）。

## 本番で起きたときの見るところ

| 起きたこと | 見るところ・対処 |
|---|---|
| 入会したのに開かない | Stripe の「Webhook」の失敗。`STRIPE_WEBHOOK_SECRET` が本番の値か。鍵の表を置いたか |
| ログインのメールが届かない | 下の「送れなかった記録」、Resend の記録、ドメインの認証、迷惑メール。同じ宛先には2分に1通まで |
| 送れなかった記録を見る（画面には出ないので、ここで確かめる） | `cd worker` のあと `npx wrangler kv key list --binding=MEMBERS --prefix=loginfail: --remote`。`[]` なら失敗なし。日付（UTC）があれば `npx wrangler kv key get --binding=MEMBERS "loginfail:YYYY-MM-DD" --remote` で回数と理由（30日で消える）。KV に書けないときの失敗は、管理画面の Workers のログにだけ残る |
| 決済ページが開かない | `PLANS` の価格 ID が本番のものか。キーの権限 |
| Workers の記録を見たい | `cd worker` のあと `npx wrangler tail`（秘密の値とメールアドレスは記録に出さない作りです） |

## 運営者が確認すること（法律・規約。専門家の確認は受けていません）

| 確かめること | 根拠 |
|---|---|
| 氏名・住所・電話番号の省略は、請求があれば遅滞なく開示することが条件 | 消費者庁 通信販売広告Q&A https://www.no-trouble.caa.go.jp/qa/advertising.html |
| 表記の項目の漏れ | Stripe ヘルプ https://support.stripe.com/questions/how-to-create-and-display-a-commerce-disclosure-page?locale=ja-JP |
| 申込みの最終確認の画面（Stripe の決済ページを自分の目で見る） | 消費者庁 https://www.no-trouble.caa.go.jp/what/mailorder/ 、Stripe ヘルプ https://support.stripe.com/questions/guidelines-under-the-revised-specified-commercial-transactions-act-to-be-enforced-in-june-2022?locale=ja-JP |
| 返金の条件の書き方（自分の都合の解約と、サイトの不具合の2区分。「個別に対応」という書き方で足りるか） | 心配なら消費生活の相談窓口か専門家へ |
| プライバシーポリシー（国外の会社への提供） | 個人情報保護委員会 https://www.ppc.go.jp/personalinfo/legal/ |
| 利用規約を作るか（作れば、`TERMS_URL` を設定すると決済で同意が必須になる） | — |

## 手数料の目安（推定。公式で確認）

- Stripe：カード決済 3.6% ＋ 定期課金 0.7% なら、200円あたり約9円 → 手取り約191円。
- 不審請求の申し立てには、1件ごとに会費の何か月分もの手数料がかかることがあります（金額は未確認）。
- Cloudflare Workers・KV と Resend は、会員が数百人までなら無料枠に収まる見込みです。

## テストで確かめてあること・いないこと

| 確かめてある（偽物の Stripe・メールで） | 確かめていない（本物が必要） |
|---|---|
| 入会してすぐ開く、メールのリンクで別の端末、解約の予約、期間の終わり、支払い失敗、Webhook の署名と重複 | 本物の決済と通知の中身、メールが届くこと、Safari・スマホ実機の Cookie |
| 会員ページ（360px）の通し（画面なしの Chrome）、切り替え後の設定でのテストとビルド | Cloudflare への配置 |
