// test_sandbox.py から呼ぶ。引数: ビルドしたサイト（書き換えてよい写し）、Chrome の場所。
// Workers の本物のコードを手元で動かし、会員ページを画面なしの Chrome で操作する。Stripe とメールは偽物で、外へは何も送らない。
'use strict';
const fs = require('fs');
const http = require('http');
const path = require('path');
const { launch, sleep } = require('./cdp.js');
const [dist, chrome] = process.argv.slice(2);

const listen = (handler, port) => new Promise((resolve) => {
  const server = http.createServer(handler);
  server.listen(port, 'localhost', () => resolve(server));
});

const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' };

function serveFile(request, response) {
  let file = path.join(dist, decodeURIComponent(new URL(request.url, 'http://localhost').pathname));
  if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, 'index.html');
  if (!fs.existsSync(file)) { response.writeHead(404); response.end(); return; }
  response.writeHead(200, { 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream' });
  response.end(fs.readFileSync(file));
}

// 模試のファイルを、このテストの鍵で暗号化したものに置き換える（tools/members.py と同じ AES-256-GCM）
async function encryptBundles() {
  const index = JSON.parse(fs.readFileSync(path.join(dist, 'members', 'index.json'), 'utf8'));
  const table = {};
  for (const bundle of index.bundles) {
    const raw = crypto.getRandomValues(new Uint8Array(32)), iv = crypto.getRandomValues(new Uint8Array(12));
    const key = await crypto.subtle.importKey('raw', raw, { name: 'AES-GCM' }, false, ['encrypt']);
    const plain = { id: bundle.id, title: bundle.title, kind: bundle.kind, minutes: bundle.minutes, questions: [] };
    const ct = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, new TextEncoder().encode(JSON.stringify(plain)));
    const b64 = (data) => Buffer.from(data).toString('base64');
    fs.writeFileSync(path.join(dist, 'members', 'data', bundle.id + '.json'), JSON.stringify({ iv: b64(iv), ct: b64(ct) }));
    table[bundle.id] = b64(raw);
  }
  return { index, table };
}

(async () => {
  const { index, table } = await encryptBundles();
  const worker = (await import('../worker/src/index.js')).default;
  const store = new Map();
  let tooMany = false;                                    // 回数制限に当たった状態
  let claimFault = null;                                  // /claim の返事が届かない（'lost'）、5xx（'500'）
  const joins = {};                                       // 決済ページごとに、Stripe に渡された番号のハッシュ
  const env = {
    RATE_LIMITER: { limit: async () => ({ success: !tooMany }) },
    MEMBERS: { get: async (k) => (store.has(k) ? store.get(k) : null), put: async (k, v) => { store.set(k, String(v)); }, delete: async (k) => { store.delete(k); } },
    KEY_TABLE: JSON.stringify(table), STRIPE_SECRET_KEY: 'fake', STRIPE_WEBHOOK_SECRET: 'fake', MAIL_API_KEY: 'fake', MAIL_FROM: 'x@example.test',
    PLANS: JSON.stringify({ member: { price: 'price_fake', mode: 'subscription' } }),
  };

  const site = await listen(serveFile, 0);
  env.SITE_URL = `http://localhost:${site.address().port}`;

  // ビルドした会員ページは http://localhost:8787 を呼ぶ。テストでは空いている番号を使うので、書き換える
  const mails = [];
  let subscription = null;
  const realFetch = globalThis.fetch;
  const reply = (body) => new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } });
  globalThis.fetch = async (input, init = {}) => {
    const url = new URL(typeof input === 'string' ? input : input.url);
    if (url.host === 'api.resend.com') { mails.push(JSON.parse(init.body)); return reply({ id: 'm' }); }
    if (url.host !== 'api.stripe.com') return realFetch(input, init);
    const now = Math.floor(Date.now() / 1000);
    if (url.pathname === '/v1/checkout/sessions' && init.method === 'POST') {
      // 決済ページの代わり：支払いが済んだことにして、すぐ戻り先へ送る
      subscription = { id: 'sub_1', customer: 'cus_1', status: 'active', created: now, current_period_end: now + 30 * 86400,
        cancel_at_period_end: false, items: { data: [{ price: { id: 'price_fake' } }] } };
      const sent = new URLSearchParams(init.body);
      joins.cs_test_1 = sent.get('metadata[join]');
      return reply({ url: sent.get('success_url').replace('{CHECKOUT_SESSION_ID}', 'cs_test_1') });
    }
    if (url.pathname === '/v1/checkout/sessions/cs_test_1') {
      return reply({ id: 'cs_test_1', mode: 'subscription', status: 'complete', payment_status: 'paid', customer: 'cus_1',
        created: now, customer_details: { email: 'taro@example.com' }, metadata: { plan: 'member', join: joins.cs_test_1 } });
    }
    if (url.pathname === '/v1/subscriptions') return reply({ data: subscription ? [subscription] : [] });
    throw new Error('想定していない Stripe の呼び出し ' + url.pathname);
  };

  const api = await listen(async (request, response) => {
    const chunks = [];
    for await (const chunk of request) chunks.push(chunk);
    const later = [];                     // 返事の後の処理（ctx.waitUntil）。テストでは、終わってから返して順番を固定する
    const answer = await worker.fetch(new Request(`http://localhost${request.url}`, {
      method: request.method, headers: { ...request.headers, 'cf-connecting-ip': '127.0.0.1' }, body: chunks.length ? Buffer.concat(chunks) : undefined }), env,
      { waitUntil: (promise) => later.push(promise) });
    await Promise.all(later);
    if (claimFault && request.method === 'POST' && request.url === '/claim') {
      const fault = claimFault;
      if (fault === 'lost') { request.socket.destroy(); return; }      // 処理は済んだが、返事が届かない
      response.writeHead(500, { 'Access-Control-Allow-Origin': env.SITE_URL, 'Access-Control-Allow-Credentials': 'true' });
      response.end();
      return;
    }
    const headers = Object.fromEntries(answer.headers);
    if (answer.headers.getSetCookie().length) headers['set-cookie'] = answer.headers.getSetCookie();   // 2つ以上でも落とさない
    response.writeHead(answer.status, headers);
    response.end(Buffer.from(await answer.arrayBuffer()));
  }, 0);
  const membersFile = path.join(dist, 'members', 'index.html');
  fs.writeFileSync(membersFile, fs.readFileSync(membersFile, 'utf8').replace('http://localhost:8787', `http://localhost:${api.address().port}`));

  const page = await launch(chrome);
  const base = env.SITE_URL;
  const until = async (expression) => {
    for (let i = 0; i < 80; i++) {
      try { if (await page.eval(expression)) return true; } catch (e) { /* ページの移動中 */ }
      await sleep(100);
    }
    return false;
  };
  const links = `document.querySelectorAll('.mock-list a[href*="?id="]').length`;
  const text = `document.getElementById('members-app').innerText`;
  const open = async (url) => { await page.goto('about:blank'); await page.goto(base + url); };
  const out = { before: {}, joined: {}, limited: {}, retry: {}, refused: {}, otherDevice: {}, cancelled: {} };
  const WAIT = `${text}.includes('1分ほど待ってから、もう一度お試しください。')`;

  await page.viewport(360, 740);
  await open('/members/');
  await until(`!!document.querySelector('.member-join .button')`);
  Object.assign(out.before, await page.eval(`(() => {
    const join = document.querySelector('.member-join');
    const terms = join.querySelector('.member-terms'), button = join.querySelector('.button');
    const words = terms.innerText;
    return {
      allItems: ['価格', '支払時期', '提供時期', '自動更新', '解約', '返金'].every((w) => words.includes(w)),
      price: words.includes('月額200円') && button.textContent.includes('200円'),
      // 返金は短い要点＋表記へのリンク。細かい条件は特定商取引法に基づく表記が持つ（test_build.py で確かめる）
      cancel: words.includes('支払い済みの期間の終わりまで使えます'),
      refund: words.includes('最初の1か月分のみ返金') && !!terms.querySelector('a[href="/tokushoho/"]'),
      termsComeFirst: !!(terms.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING),
      termsVisible: terms.getClientRects().length > 0,
      legalLink: !!join.querySelector('a[href="/tokushoho/"]') && !!join.querySelector('a[href="/privacy/"]'),
      noSideScroll: document.documentElement.scrollWidth <= innerWidth,
      noList: !document.querySelector('.mock-list'),       // 会員でない人に、一覧は出さない
      noPassphrase: !document.getElementById('member-pass') && !document.body.innerText.includes('合言葉'),
      noKaomoji: !document.querySelector('script[src*="kaomoji"]')
    };
  })()`));

  // 回数制限：入会ボタン、支払いの後（番号を残して、再読み込みでやり直す）
  tooMany = true;
  await page.eval(`document.querySelector('.member-join .button').click()`);
  out.limited.join = await until(WAIT);
  subscription = { id: 'sub_1', customer: 'cus_1', status: 'active', created: Math.floor(Date.now() / 1000),
    current_period_end: Math.floor(Date.now() / 1000) + 30 * 86400, cancel_at_period_end: false, items: { data: [{ price: { id: 'price_fake' } }] } };
  tooMany = false;
  await page.eval(`fetch(${JSON.stringify(`http://localhost:${api.address().port}/checkout`)}, { method: 'POST', credentials: 'include',
    headers: { 'Content-Type': 'application/json' }, body: '{}' }).then((r) => r.ok)`);     // 決済ページを作る（td_join を受け取る）
  tooMany = true;
  await open('/members/?joined=cs_test_1');
  out.limited.claim = await until(WAIT);
  out.limited.claimKeepsNumber = await page.eval(`location.search === '?joined=cs_test_1'`);
  // 支払った人に、もう一度の入会やメールの入力を勧めない
  out.limited.noSecondJoin = await page.eval(`!document.querySelector('.member-join') && !document.getElementById('member-email')
    && document.getElementById('member-intro').hidden`);
  tooMany = false;
  await page.goto(base + '/members/?joined=cs_test_1');
  out.limited.reloadFinishes = await until(`${links} === ${index.bundles.length}`);
  await page.send('Network.clearBrowserCookies');

  // 通信の失敗と 5xx：番号を残し、入会を勧めず、再読み込みでやり直せる
  const RETRY = `${text}.includes('通信に失敗しました。このページを再読み込みすると、やり直せます。')`;
  const noJoin = `!document.querySelector('.member-join') && !document.getElementById('member-email') && document.getElementById('member-intro').hidden`;
  for (const fault of ['lost', '500']) {
    await page.send('Network.clearBrowserCookies');
    await open('/members/');
    await until(`!!document.querySelector('.member-join .button')`);
    claimFault = fault;
    await page.eval(`document.querySelector('.member-join .button').click()`);
    out.retry['shown_' + fault] = await until(RETRY);
    out.retry['keeps_' + fault] = await page.eval(`location.search === '?joined=cs_test_1' && ${noJoin}`);
    claimFault = null;
    await page.goto(base + '/members/?joined=cs_test_1');
    out.retry['reload_' + fault] = await until(`${links} === ${index.bundles.length}`);
  }

  // /claim が 403（この端末に番号がない）：入会し直させず、メールでのログインを見せる
  await page.send('Network.clearBrowserCookies');
  await open('/members/?joined=cs_test_1');
  out.refused.message = await until(`${text}.includes('お支払いが完了している場合は、もう一度入会せず、メールでログインしてください。')`);
  out.refused.emailBeforeJoin = await page.eval(`(() => { const email = document.getElementById('member-email'), join = document.querySelector('.member-join');
    return !!email && !email.disabled && (!join || !!(email.compareDocumentPosition(join) & Node.DOCUMENT_POSITION_FOLLOWING)); })()`);

  out.refused.emailOnFirstScreen = await page.eval(`document.getElementById('member-intro').hidden
    && document.getElementById('member-email').getBoundingClientRect().bottom <= innerHeight`);

  subscription = null;
  await open('/members/');
  await until(`!!document.querySelector('.member-join .button')`);

  await page.eval(`document.querySelector('.member-join .button').click()`);
  out.joined.listOpens = await until(`${links} === ${index.bundles.length}`);
  out.joined.thanks = await page.eval(`${text}.includes('ご入会ありがとうございます')`);
  out.joined.noTokenInAddress = await page.eval(`!location.search.includes('joined')`);
  out.joined.noPassphraseInput = await page.eval(`!document.getElementById('member-pass')`);
  out.joined.keysNotStored = await page.eval(`(() => {
    const all = JSON.stringify(localStorage) + JSON.stringify(sessionStorage);
    return ${JSON.stringify(Object.values(table))}.every((k) => !all.includes(k));
  })()`);
  await open('/members/?id=' + index.bundles[0].id);
  out.joined.bundleDecrypts = await until(`${text}.includes('一覧') && ${text}.includes(${JSON.stringify(index.bundles[0].title)})`);

  await page.send('Network.clearBrowserCookies');               // 別の端末＝ログインの記録がない
  await open('/members/');
  out.otherDevice.lockedFirst = await until(`!!document.getElementById('member-email')`) && (await page.eval(links)) === 0;
  const sendMail = `(() => { document.getElementById('member-email').value = 'taro@example.com';
    document.getElementById('member-email').form.requestSubmit(); })()`;
  tooMany = true;
  await page.eval(sendMail);
  out.limited.sendLink = await until(WAIT) && mails.length === 0;
  tooMany = false;
  await page.eval(sendMail);
  for (let i = 0; i < 50 && !mails.length; i++) await sleep(100);
  out.otherDevice.mailSent = mails.length === 1 && mails[0].to[0] === 'taro@example.com';
  const link = '/members/' + mails[0].text.match(/\?login=[0-9a-f]{64}/)[0];
  tooMany = true;
  await open(link);
  out.limited.session = await until(WAIT) && await page.eval(`location.search`) === link.slice('/members/'.length);
  tooMany = false;
  await page.goto(base + link);
  out.otherDevice.opensByLink = await until(`${links} === ${index.bundles.length}`);

  Object.assign(subscription, { cancel_at_period_end: true });
  store.set([...store.keys()].find((k) => k.startsWith('member:')),
    JSON.stringify({ ...JSON.parse(store.get([...store.keys()].find((k) => k.startsWith('member:')))), checked: 0 }));
  await open('/members/');
  out.cancelled.stillOpenUntilPeriodEnd = await until(`${text}.includes('解約の手続き済みです') && ${links} === ${index.bundles.length}`);
  subscription.status = 'canceled';                             // 期間が終わった
  const memberKey = [...store.keys()].find((k) => k.startsWith('member:'));
  store.set(memberKey, JSON.stringify({ ...JSON.parse(store.get(memberKey)), checked: 0 }));
  await open('/members/');
  out.cancelled.lockedAtNextCheck = await until(`${text}.includes('会員の期間が終わっています')`) && (await page.eval(links)) === 0;
  await open('/members/?id=' + index.bundles[0].id);
  out.cancelled.directAddressDoesNotOpen = await until(`${text}.includes('会員の期間が終わっています')`)
    && await page.eval(`document.getElementById('mock-app').hidden`);

  await page.close();
  site.closeAllConnections(); site.close(); api.closeAllConnections(); api.close();
  console.log(JSON.stringify(out));
  process.exit(0);
})().catch((error) => { console.error('FAIL', error); process.exit(1); });
