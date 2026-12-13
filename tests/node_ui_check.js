// test_ui.py から呼ぶ。引数: サイトのアドレス、Chrome の場所、α の印がある問題ページ。調べた結果を JSON で出力する。
'use strict';
const { launch, sleep } = require('./cdp.js');
const [base, chrome, markerPath] = process.argv.slice(2);

// 画面に出ている α の印の数と、そのうちプログラムの枠の外（横に送らないと見えない）にある数
const MARKERS = `(() => {
  const shown = Array.from(document.querySelectorAll('.marker')).filter((m) => m.getClientRects().length);
  const off = shown.filter((m) => {
    const range = document.createRange();
    range.selectNodeContents(m);                      // 枠ではなく、文字そのものの位置を測る
    const mark = range.getBoundingClientRect(), box = m.closest('.scroll-x').getBoundingClientRect();
    return mark.left < box.left - 1 || mark.right > Math.min(box.right, innerWidth) + 1;
  });
  return { shown: shown.length, off: off.length, display: shown.length ? getComputedStyle(shown[0]).display : null };
})()`;

const FOCUS = `(() => {
  const a = document.activeElement, box = a.getBoundingClientRect();
  const verdict = a.querySelector('.verdict');
  const v = verdict && verdict.getBoundingClientRect();
  return { result: a.classList.contains('result'), verdict: verdict ? verdict.textContent : null,
    verdictOnScreen: !!v && v.top >= 0 && v.bottom <= innerHeight + 1 };
})()`;

(async () => {
  const page = await launch(chrome);
  const out = { markers: {}, keyboard: {} };
  const open = async (url) => {
    await page.goto('about:blank');
    await page.goto(base + url);
    await page.eval('localStorage.clear()');
    await page.goto('about:blank');
    await page.goto(base + url);
  };
  const startMock = async () => {
    await open('/mock/sample/');
    for (let i = 0; i < 50 && !(await page.eval(`!!document.querySelector('.mock-start .button')`)); i++) await sleep(100);
    await page.eval(`document.querySelector('.mock-start .button').click()`);
  };

  for (const width of [360, 390, 1280]) {
    await page.viewport(width, 800);
    await open(markerPath + '#exam');
    out.markers[width] = { problem: await page.eval(MARKERS) };
    await startMock();
    out.markers[width].mock = await page.eval(MARKERS);
  }

  // キーボードだけで解く：選択肢を Space で選び、Tab で「解答する」へ移って Enter
  const solve = async (section) => {
    await page.eval(`document.querySelector('${section} input[type=radio]').focus()`);
    await page.key('Space');
    let tabs = 0;
    while (tabs < 8 && !(await page.eval(`document.activeElement.classList.contains('answer-button')`))) {
      await page.key('Tab');
      tabs += 1;
    }
    await page.key('Enter');
    await sleep(100);
    return { tabs, ...(await page.eval(FOCUS)) };
  };

  await page.viewport(360, 640);
  await open('/q/loop-sum-001/01/');
  out.keyboard.radios = await page.eval(`(() => {
    const radios = document.querySelectorAll('.question[data-kind=practice] input');
    radios[0].click(); radios[1].click();
    return Array.from(radios).filter((r) => r.checked).map((r) => r.value);
  })()`);
  await open('/q/loop-sum-001/01/');
  out.keyboard.practice = await solve('.question[data-kind=practice]');
  await page.key('Tab');
  out.keyboard.practice.nextInsideResultOrLater = await page.eval(
    `!!(document.querySelector('.question[data-kind=practice] .result').compareDocumentPosition(document.activeElement)
        & (Node.DOCUMENT_POSITION_CONTAINED_BY | Node.DOCUMENT_POSITION_FOLLOWING))`);
  await open('/q/loop-sum-001/01/#exam');
  out.keyboard.exam = await solve('.question[data-kind=exam]');
  await open('/');
  out.keyboard.daily = await solve('#daily-body');

  await page.close();
  process.stdout.write(JSON.stringify(out));
})().catch((error) => { console.error(error); process.exit(1); });
