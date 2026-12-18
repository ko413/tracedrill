// test_ui.py から呼ぶ。引数: サイトのアドレス、Chrome の場所、α の印がある問題ページ。調べた結果を JSON で出力する。
'use strict';
const { launch, sleep } = require('./cdp.js');
const [base, chrome, markerPath, singlePath] = process.argv.slice(2);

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

// 練習形式：答えると下の帯の見出しに焦点が移る（role="status" の帯）。次の Tab は「続ける」
const SHEET = `(() => {
  const a = document.activeElement, v = a.getBoundingClientRect(), sheet = document.getElementById('lesson-sheet');
  return { result: a.id === 'sheet-title' && !!sheet && sheet.getAttribute('role') === 'status',
    verdict: a.textContent, verdictOnScreen: v.top >= 0 && v.bottom <= innerHeight + 1 };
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
  const solve = async (section, focus = FOCUS) => {
    await page.eval(`document.querySelector('${section} input[type=radio]').focus()`);
    await page.key('Space');
    let tabs = 0;
    while (tabs < 8 && !(await page.eval(`document.activeElement.classList.contains('answer-button')`))) {
      await page.key('Tab');
      tabs += 1;
    }
    await page.key('Enter');
    await sleep(100);
    return { tabs, ...(await page.eval(focus)) };
  };

  await page.viewport(360, 640);
  await open('/q/loop-sum-001/01/');
  out.keyboard.radios = await page.eval(`(() => {
    const radios = document.querySelectorAll('.question[data-kind=practice] input');
    radios[0].click(); radios[1].click();
    return Array.from(radios).filter((r) => r.checked).map((r) => r.value);
  })()`);
  await open('/q/loop-sum-001/01/');
  out.keyboard.practice = await solve('.question[data-kind=practice]', SHEET);
  await page.key('Tab');
  out.keyboard.practice.nextIsContinue = await page.eval(`document.activeElement.id === 'sheet-next'`);
  await open('/q/loop-sum-001/01/#exam');
  out.keyboard.exam = await solve('.question[data-kind=exam]');
  await open('/');
  out.keyboard.daily = await solve('#daily-body');

  // ヒント：Tab と Enter・Space だけで1つずつ開く
  const summaryState = async (name) => {
    const tree = await page.send('Accessibility.getFullAXTree');
    const node = tree.nodes.find((n) => !n.ignored && n.name && String(n.name.value).startsWith(name));
    const property = node && (node.properties || []).find((p) => p.name === 'expanded');
    return property ? property.value.value : null;
  };
  // 見えている（開いている）ヒントの表ごとに、はみ出しているかと、案内が付いているか
  const NOTICES = `Array.from(document.querySelectorAll('.hints .giji-trace-wrap'))
    .filter((w) => w.checkVisibility())
    .map((w) => ({ overflow: w.scrollWidth > w.clientWidth + 4,
      notice: !!w.previousElementSibling && w.previousElementSibling.classList.contains('scroll-hint') }))`;
  out.hints = {};
  for (const width of [360, 390, 1280]) {
    await page.viewport(width, 800);
    await open('/q/loop-sum-001/01/');
    const state = () => page.eval(`(() => {
      const first = document.querySelector('.hints details.hint'), second = first.querySelector('details.hint-more');
      return { first: first.open, second: !!second && second.open,
        secondShown: !!second && second.querySelector('.giji-trace-wrap').checkVisibility() };
    })()`);
    const found = { closed: await state(), notices: {} };
    await page.eval(`document.querySelector('.hints summary').focus()`);
    const before = await summaryState('ヒントを見る');
    await page.key('Enter');
    await sleep(100);
    found.opened = await state();
    found.notices.opened = await page.eval(NOTICES);
    found.expanded = { first: [before, await summaryState('ヒントを見る')] };
    let tabs = 0;                                       // 表が横に送れる枠なら、そこにも Tab が止まる
    const atSecond = () => page.eval(`document.activeElement.matches('.hints .hint-more > summary')`);
    while (tabs < 4 && !(await atSecond())) { await page.key('Tab'); tabs += 1; }
    found.tabbedToSecond = await atSecond();
    const closedSecond = await summaryState('もう1つヒントを見る');
    await page.key('Space');
    await sleep(100);
    found.both = await state();
    found.notices.both = await page.eval(NOTICES);
    found.expanded.second = [closedSecond, await summaryState('もう1つヒントを見る')];
    found.sideways = await page.eval('document.documentElement.scrollWidth - document.documentElement.clientWidth');
    await page.key('Space');
    await sleep(100);
    found.reclosed = await state();
    out.hints[width] = found;
  }
  // 閉じた開閉の中身の幅を測れないブラウザを、まねる（Chrome は閉じていても測れるので、そのままでは確かめられない）
  const { identifier } = await page.send('Page.addScriptToEvaluateOnNewDocument', { source: `
    new MutationObserver((changes, observer) => {
      if (!document.head) return;
      const style = document.createElement('style');
      style.textContent = '.hints details:not([open]) > :not(summary) { display: none !important; }';
      document.head.appendChild(style);
      observer.disconnect();
    }).observe(document, { childList: true, subtree: true });` });
  await page.viewport(360, 800);
  await open('/q/loop-sum-001/01/');
  for (const selector of ['.hints .hint > summary', '.hints .hint-more > summary']) {
    await page.eval(`document.querySelector('${selector}').click()`);
    await sleep(100);
  }
  out.lazyNotices = await page.eval(NOTICES);
  await page.send('Page.removeScriptToEvaluateOnNewDocument', { identifier });

  await open(singlePath);
  out.singleHint = await page.eval(
    `Array.from(document.querySelectorAll('.hints summary')).map((s) => s.firstChild.textContent)`);

  await page.close();
  process.stdout.write(JSON.stringify(out));
})().catch((error) => { console.error(error); process.exit(1); });
