// test_route.py から呼ぶ。引数: サイトのアドレス、Chrome の場所、学習順（JSON）。調べた結果を JSON で出力する。
'use strict';
const { launch, sleep } = require('./cdp.js');
const [base, chrome, routeJson] = process.argv.slice(2);
const ids = JSON.parse(routeJson).flatMap(([set, count]) =>
  Array.from({ length: count }, (_, i) => `${set}/${String(i + 1).padStart(2, '0')}`));

const BUTTON = `(() => { const a = document.getElementById('resume-link');
  return { shown: a.getClientRects().length > 0, href: a.getAttribute('href') }; })()`;
const [firstSet, firstCount] = JSON.parse(routeJson)[0];
const setLast = `${firstSet}/${String(firstCount).padStart(2, '0')}`;        // 最初のセットの最後の問題

const SIDEWAYS = 'document.documentElement.scrollWidth - document.documentElement.clientWidth';

(async () => {
  const page = await launch(chrome);
  const out = { layout: {}, setEnd: {} };
  const open = async (url, record) => {
    await page.goto('about:blank');
    await page.goto(base + '/about/');
    await page.eval(record === undefined ? 'localStorage.clear()'
      : `localStorage.clear(); localStorage.setItem('drill-progress', ${JSON.stringify(record)})`);
    await page.goto('about:blank');
    await page.goto(base + url);
  };
  // entries: [識別子, 結果, 日時]
  const button = async (entries) => {
    await open('/', JSON.stringify(Object.fromEntries(entries.map(([id, r, t]) => [id, { r, t }]))));
    return page.eval(BUTTON);
  };

  await open('/');
  out.noRecord = await page.eval(BUTTON);
  await open('/', '{oops');
  out.brokenRecord = await page.eval(BUTTON);
  out.afterFirst = await button([['loop-sum-002/01', 'ok', 10]]);
  out.acrossSets = await button([[setLast, 'ng', 10]]);
  out.skipsSolved = await button([['loop-sum-002/02', 'ok', 10], ['loop-sum-002/01', 'ng', 20]]);
  out.newestWins = await button([['loop-sum-001/01', 'ok', 30], [ids[ids.length - 2], 'ok', 20]]);
  out.wrapsAround = await button([[ids[ids.length - 1], 'ok', 10]]);
  out.allSolvedWithReview = await button(ids.map((id) => [id, id === 'loop-sum-001/02' ? 'ng' : 'ok', 10]));
  out.allCorrect = await button(ids.map((id) => [id, 'ok', 10]));

  await button([['loop-sum-002/01', 'ok', 10]]);
  await page.eval(`(() => {
    const clear = () => Array.from(document.querySelectorAll('#progress-box button'))
      .find((b) => /消|記録/.test(b.textContent));
    clear().click(); clear().click();
  })()`);
  out.cleared = await page.eval(BUTTON);

  const tabTo = async (selector) => {
    for (let i = 0; i < 60; i++) {
      if (await page.eval(`document.activeElement.matches(${JSON.stringify(selector)})`)) return true;
      await page.key('Tab');
    }
    return false;
  };
  const enter = async () => {
    await page.key('Enter');
    await sleep(600);
    return page.eval('location.pathname');
  };

  for (const width of [360, 390, 1280, 1440]) {
    const height = width >= 1200 ? 800 : 640;
    await page.viewport(width, height);
    await button([['loop-sum-002/01', 'ok', 10]]);        // 「続きから」は、記録があるときだけ出る
    const found = await page.eval(`({ bottom: document.getElementById('resume-link').getBoundingClientRect().bottom,
      screen: innerHeight, sideways: ${SIDEWAYS} })`);
    found.tabbed = await tabTo('#resume-link');
    found.arrived = await enter();
    out.layout[width] = found;

    // 標準のセットの最後の問題を、キーボードだけで解いて、じっくりのセットへ進む
    await open(`/q/${setLast}/`);
    const total = await page.eval(`document.querySelectorAll('.question[data-kind=practice]').length`);
    for (let i = 0; i < total; i++) {
      const section = `.question[data-kind=practice][data-index="${i}"]`;     // 見えているのは1問だけ
      await page.eval(`document.querySelector('${section} input[type=radio]').focus()`);
      await page.key('Space');
      await tabTo(`${section} .answer-button`);
      await page.key('Enter');
      await sleep(100);
      if (i < total - 1) { await page.key('Enter'); await sleep(100); }     // 帯の「続ける」で次の設問へ
    }
    const end = { sideways: await page.eval(SIDEWAYS), focused: await page.eval(`document.activeElement.id === 'sheet-go'`) };
    end.arrived = await enter();
    out.setEnd[width] = end;
  }

  await page.close();
  process.stdout.write(JSON.stringify(out));
})().catch((error) => { console.error(error); process.exit(1); });
