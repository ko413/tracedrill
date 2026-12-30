/* 模試・先行公開ドリルの画面。

   会員かどうかの確認は member.js（MemberAuth）に任せ、このファイルは
   「目次を出す」「中身を開く」「解く・採点する」だけを受け持つ。
   無料のサンプル模試も同じ画面で動く（暗号化していないファイルを読むだけ）。 */
(function () {
  'use strict';

  // 組合せ表（空欄が2つある問題）：行のどこを押しても、その行の選択肢を選ぶ。
  // 丸やラベルを直接押したときはブラウザに任せる（キーボードの Tab・矢印・Space もそのまま）。
  function pickComboRow(event) {
    if (event.comboRowDone || !event.target || !event.target.closest) return;
    var row = event.target.closest('.combo tbody tr');
    if (!row || event.target.closest('input, label, a')) return;
    var input = row.querySelector('input[type="radio"]');
    if (!input || input.disabled) return;
    event.comboRowDone = true;                  // 同じクリックを2回処理しない（mock.js と app.js の両方にあるため）
    if (!input.checked) {
      input.checked = true;
      input.dispatchEvent(new Event('change', { bubbles: true }));     // 解答の保存や「解答する」ボタンの有効化を動かす
    }
    input.focus({ preventScroll: true });
  }


  var root = document.getElementById('members-app');
  if (!root) return;
  var base = root.getAttribute('data-members-base');
  var samplePath = root.getAttribute('data-sample');
  var noteUrl = root.getAttribute('data-note-url') || '';
  var app = document.getElementById('mock-app');

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (name) {
      if (name === 'text') node.textContent = attrs[name];
      else if (name === 'html') node.innerHTML = attrs[name];      // 自分のビルドが作った HTML だけを渡す
      else node.setAttribute(name, attrs[name]);
    });
    (children || []).forEach(function (child) { if (child) node.appendChild(child); });
    return node;
  }

  // 端末の中への保存。store(key) で読む、store(key, 値) で書く、store(key, null) で消す
  function store(key, value) {
    try {
      if (value === undefined) return JSON.parse(window.localStorage.getItem(key));
      if (value === null) window.localStorage.removeItem(key);
      else window.localStorage.setItem(key, JSON.stringify(value));
    } catch (e) { /* 保存できなくても解ける */ }
    return null;
  }

  function fetchJson(path) {
    return fetch(path, { cache: 'no-cache' }).then(function (response) {
      if (!response.ok) throw new Error(path);
      return response.json();
    });
  }

  function clock(seconds) {
    var m = Math.floor(seconds / 60), s = seconds % 60;
    return m + ':' + (s < 10 ? '0' : '') + s;
  }

  // ---- 解く画面 ----

  function questionNode(q, index) {
    var name = 'q' + index;
    var choices;
    if (q.blanks.length > 1) {
      var head = el('tr', {}, [el('th')].concat(q.blanks.map(function (b) { return el('th', { text: b }); })));
      var rows = q.choices.map(function (c) {
        var input = el('input', { type: 'radio', name: name, value: c.label });
        var label = el('label', {}, [input, document.createTextNode(' ' + c.label)]);
        return el('tr', { 'data-label': c.label },
          [el('th', {}, [label])].concat(c.texts.map(function (t) { return el('td', { text: t }); })));
      });
      choices = el('div', { 'class': 'scroll-x' }, [
        el('table', { 'class': 'combo' }, [el('thead', {}, [head]), el('tbody', {}, rows)])]);
    } else {
      choices = el('fieldset', { 'class': 'exam-choices' }, q.choices.map(function (c) {
        return el('label', { 'data-label': c.label }, [
          el('input', { type: 'radio', name: name, value: c.label }),
          document.createTextNode(' '), el('b', { text: c.label }), document.createTextNode('　'),
          el('span', { text: c.texts[0] })]);
      }));
    }
    return el('section', { 'class': 'question mock-question', id: 'mock-q' + (index + 1) }, [
      el('h2', { text: '問' + (index + 1) }),
      el('p', { 'class': 'exam-lead', text: q.lead }),
      el('div', {}, q.body.map(function (p) { return el('p', { text: p }); })),
      el('p', { 'class': 'exam-heading', text: '〔プログラム〕' }),
      el('div', { 'class': 'program scroll-x', html: q.program_html }),
      el('p', { 'class': 'exam-heading', text: '解答群' }),
      choices,
      el('div', { 'class': 'result', 'aria-live': 'polite' })
    ]);
  }

  function showReview(section, q, chosen) {
    var ok = chosen === q.answer;
    section.classList.add(ok ? 'is-correct' : 'is-wrong');
    Array.prototype.forEach.call(section.querySelectorAll('input'), function (input) { input.disabled = true; });
    var right = section.querySelector('[data-label="' + q.answer + '"]');
    if (right) right.classList.add('is-answer');
    if (chosen && !ok) {
      var wrong = section.querySelector('[data-label="' + chosen + '"]');
      if (wrong) wrong.classList.add('is-chosen-wrong');
    }
    var result = section.querySelector('.result');
    result.appendChild(el('p', { 'class': 'verdict', text: ok ? '正解です。' : (chosen ? '不正解です。' : '未解答です。') }));
    result.appendChild(el('p', {}, [el('strong', { text: '正解：' + q.answer + '　' + q.answer_text })]));
    result.appendChild(el('p', { 'class': 'note', text: q.title + '（' + q.level + '）' }));
    result.appendChild(el('ul', {}, q.explain.map(function (line) { return el('li', { text: line }); })));
    result.appendChild(el('p', { text: q.explanation }));
    var note = q.marker_line ? 'α の行は，行番号つきのプログラムでは ' + q.marker_line + ' 行目です。' : '';
    result.appendChild(el('details', { 'class': 'hint' }, [
      el('summary', { text: '行番号つきのプログラムとトレース表（全ステップ）を見る' }),
      note ? el('p', { 'class': 'note', text: note }) : null,
      el('div', { 'class': 'scroll-x', html: q.review_html })]));
    if (window.TraceFold) window.TraceFold.setup(result);     // 狭い画面では、値がずっと同じ列をたたむ
  }

  // 計測用。アクセス計測（Cloudflare Web Analytics）は「ページの閲覧」しか数えられないので、
  // 模試を始めた・採点したときに、アドレスだけを専用のものに切り替えて1回の閲覧として数えさせる。
  // 切り替え先（…/started/、…/graded/）には、開き直したときのために元のページへ戻すだけのページを置いてある。
  function countStep(step) {
    var stepBase = root.getAttribute('data-step-base');
    if (!stepBase || !window.history || !window.history.pushState) return;
    try { window.history.pushState({ step: step }, '', stepBase + step + '/'); } catch (e) { /* 数えられなくても解ける */ }
  }

  // ---- 採点結果 ----
  // 見直しは「1問1行」。行を押すと、その場に正解・解説・トレース表（採点後の問題そのもの）が開く。

  function practiceId(q) { return q.template_id.replace(/-00[2-9]$/, '-001'); }

  function reviewRow(q, index, ok, section) {
    var row = el('details', { 'class': 'review-row ' + (ok ? 'is-correct' : 'is-wrong') }, [
      el('summary', {}, [
        el('span', { 'class': 'sr-only', text: ok ? '正解、' : '不正解、' }),
        el('span', { 'class': 'rv-mark', 'aria-hidden': 'true', text: ok ? '○' : '×' }),
        el('span', { 'class': 'rv-no', text: '問' + (index + 1) }),
        el('span', { 'class': 'rv-title', text: q.title }),
        el('span', { 'class': 'badge', text: q.level })]),
      el('div', { 'class': 'rv-body' }, [section])]);
    return row;
  }

  // #mock-q2 のような移動：閉じている行（と、それを包む「正解した問題」）を開いてから、その位置へ移る
  function openReviewFromHash() {
    var found = /^#mock-q(\d+)$/.exec(window.location.hash);
    var target = found && document.getElementById('mock-q' + found[1]);
    if (!target || !target.closest('.review-row')) return;
    var node = target.parentNode;
    while (node && node !== app) {
      if (node.tagName === 'DETAILS') node.open = true;
      node = node.parentNode;
    }
    target.scrollIntoView();
  }

  // 点数の下：次の一歩（主ボタン）。間違えた最初の題材の練習へ。全問正解なら、一覧へ
  function nextStepNode(bundle, correct, linkBase) {
    var first = -1;
    correct.forEach(function (ok, i) { if (!ok && first < 0) first = i; });
    if (first >= 0 && linkBase) {
      var q = bundle.questions[first];
      return el('p', { 'class': 'mock-next' }, [
        el('a', { 'class': 'button', href: linkBase + encodeURIComponent(practiceId(q)) + '/', text: '「' + q.title + '」の練習へ' })]);
    }
    var list = root.getAttribute('data-list-url');
    if (first < 0 && list) return el('p', { 'class': 'mock-next' }, [el('a', { 'class': 'button', href: list, text: '練習問題の一覧へ' })]);
    return null;
  }

  function play(bundle, options) {
    var isMock = bundle.kind === 'mock' && bundle.minutes > 0;
    var total = bundle.questions.length;
    var resultKey = 'mock-result:' + bundle.id;
    var progressKey = 'mock-progress:' + bundle.id;      // 途中の解答と開始時刻（開き直しても続けられるように）
    var timer = null, deadline = 0, startedAt = 0, graded = false, left = 0;

    app.textContent = '';
    app.hidden = false;
    document.body.classList.remove('solving');
    var summary = el('div', { 'class': 'mock-summary', 'aria-live': 'polite', tabindex: '-1' });
    var timerBar = el('div', { 'class': 'mock-timer', hidden: '' });
    var paper = el('div', { id: 'mode-exam', hidden: '' }, bundle.questions.map(questionNode));
    var gradeButton = el('button', { type: 'button', 'class': 'button', text: '採点する' });
    var pending = el('span', { 'class': 'mock-pending', 'aria-live': 'polite' });
    var footer = el('div', { 'class': 'mock-actions', hidden: '' }, [pending, el('p', {}, [gradeButton])]);

    // サンプル模試は、題名と説明がページの上にあるので、ここには始めるボタンだけを置く
    var sample = !!options;
    var intro = el('div', { 'class': sample ? 'mock-intro is-sample' : 'mock-intro' }, sample ? [] : [
      el('h2', { text: bundle.title }),
      el('p', { text: isMock
        ? total + '問・' + bundle.minutes + '分。本番と同じく、行番号のないプログラムを読んで解答群から選びます。'
          + '「始める」を押すと時間を計り始めます。途中でページを閉じても、同じ端末なら続きから再開できます。'
        : total + '問。時間は計りません。すべて選んでから「採点する」を押してください。' })
    ]);
    var last = store(resultKey);
    if (last) intro.appendChild(el('p', { 'class': 'note', text: '前回の結果：' + last.score + ' / ' + last.total + ' 問正解（' + last.date + '）' }));

    // 途中まで解いた記録があれば、続きから再開できる（模試は、制限時間が残っているときだけ）
    var saved = store(progressKey);
    var savedCount = saved && saved.answers ? Object.keys(saved.answers).length : 0;
    var canResume = saved && (!isMock || (saved.startedAt && saved.startedAt + bundle.minutes * 60000 > Date.now()));
    var startButton = el('button', { type: 'button', 'class': 'button', text: isMock ? '始める' : '問題を表示する' });
    var resumeButton = null;
    if (canResume && (savedCount || isMock)) {
      var remain = isMock ? '・残り ' + clock(Math.round((saved.startedAt + bundle.minutes * 60000 - Date.now()) / 1000)) : '';
      resumeButton = el('button', { type: 'button', 'class': 'button', text: '続きから再開する' });
      intro.appendChild(el('p', { 'class': 'note', text: '途中まで解いた記録があります（解答済み ' + savedCount + '問' + remain + '）。' }));
      startButton.className = 'chip';
      startButton.textContent = '最初からやり直す';
    }
    // ボタンは説明文より前に置く（スマホの最初の画面に入るように）
    intro.insertBefore(el('p', { 'class': 'mock-start' }, [resumeButton, startButton]), sample ? intro.firstChild : intro.children[1]);

    [intro, summary, timerBar, paper, footer].forEach(function (node) { app.appendChild(node); });

    function answers() {
      var map = {};
      bundle.questions.forEach(function (q, index) {
        var checked = document.querySelector('#mock-q' + (index + 1) + ' input:checked');
        if (checked) map[index] = checked.value;
      });
      return map;
    }

    // 上に固定する帯（残り時間と解答済みの数）と、採点ボタンの上の「未解答」の案内
    function refresh() {
      var done = Object.keys(answers()).length;
      timerBar.textContent = (isMock ? '残り ' + clock(left) + '　' : '') + '解答 ' + done + ' / ' + total;
      pending.textContent = '';
      var missing = bundle.questions.map(function (q, i) { return i; })
        .filter(function (i) { return !document.querySelector('#mock-q' + (i + 1) + ' input:checked'); });
      if (missing.length) {
        pending.appendChild(document.createTextNode('未解答：'));
        missing.slice(0, 8).forEach(function (i) {
          pending.appendChild(el('a', { href: '#mock-q' + (i + 1), 'class': 'chip', text: '問' + (i + 1) }));
        });
        if (missing.length > 8) pending.appendChild(document.createTextNode(' ほか' + (missing.length - 8) + '問'));
      } else {
        pending.textContent = 'すべて解答済みです。';
      }
    }

    function tick() {
      left = Math.max(0, Math.round((deadline - Date.now()) / 1000));
      refresh();
      if (left <= 0) grade(true);
    }

    function grade(timeUp) {
      if (graded) return;
      graded = true;
      if (timer) window.clearInterval(timer);
      var score = 0, blank = 0, correct = [];
      bundle.questions.forEach(function (q, index) {
        var section = document.getElementById('mock-q' + (index + 1));
        var checked = section.querySelector('input:checked');
        var chosen = checked ? checked.value : '';
        if (!chosen) blank += 1;
        if (chosen === q.answer) score += 1;
        correct.push(chosen === q.answer);
        showReview(section, q, chosen);
      });
      var used = startedAt ? Math.round((Date.now() - startedAt) / 1000) : 0;
      var today = new Date();
      store(resultKey, { score: score, total: total,
        date: today.getFullYear() + '/' + (today.getMonth() + 1) + '/' + today.getDate() });
      store(progressKey, null);                      // 採点したら、途中の記録は消す
      timerBar.hidden = true;
      footer.hidden = true;
      document.body.classList.remove('solving');     // 左のメニューを戻す
      summary.textContent = '';
      // 顔文字はサンプル模試だけ（会員ページは kaomoji.js を読み込まないので、何も出ない）
      if (window.Kaomoji) {
        var cheer = el('p', { 'class': 'mock-cheer' });
        window.Kaomoji.say(cheer, 'done');
        summary.appendChild(cheer);
      }
      summary.appendChild(el('h2', { 'class': 'mock-score' }, [
        el('span', { 'class': 'mock-score-num', text: String(score) }),
        document.createTextNode(' / ' + total + ' 問正解')]));
      function stat(label, value) {
        return el('li', {}, [el('span', { 'class': 'mock-stat-label', text: label }), el('strong', { text: value })]);
      }
      summary.appendChild(el('ul', { 'class': 'mock-stats' }, [
        stat('正答率', Math.round(score * 100 / total) + '%'),
        stat('間違い', (total - score) + '問'),
        stat('時間', startedAt ? clock(used) : '—')]));
      var parts = [];
      if (timeUp) parts.push('時間切れのため、その時点の解答で採点しました。');
      if (blank) parts.push('未解答：' + blank + '問。');
      if (parts.length) summary.appendChild(el('p', { 'class': 'note', text: parts.join(' ') }));
      var next = nextStepNode(bundle, correct, options && options.linkBase);
      if (next) summary.appendChild(next);

      // 見直し：間違えた問題を1問1行で。正解した問題は、閉じた「正解した○問も見る」の中に同じ形で並べる
      var wrongRows = [], rightRows = [];
      bundle.questions.forEach(function (q, i) {
        var row = reviewRow(q, i, correct[i], document.getElementById('mock-q' + (i + 1)));
        (correct[i] ? rightRows : wrongRows).push(row);
      });
      paper.hidden = true;                           // 問題は、行の中へ移した
      if (wrongRows.length) {
        summary.appendChild(el('h3', { text: '間違えた問題' }));
        summary.appendChild(el('div', { 'class': 'review-list' }, wrongRows));
      } else {
        summary.appendChild(el('p', { text: '全問正解です。' }));
      }
      if (rightRows.length) {
        summary.appendChild(el('details', { 'class': 'review-more' }, [
          el('summary', { text: '正解した' + rightRows.length + '問も見る' }),
          el('div', { 'class': 'review-list' }, rightRows)]));
      }
      // サンプル模試だけ：会員への案内
      if (options && options.after) summary.appendChild(options.after());
      // 共有ボタンは無料のサンプル模試だけ（会員向けの模試には出さない）。押したときだけ X の投稿画面が開く
      if (options && options.share && window.ShareX) {
        summary.appendChild(el('p', { 'class': 'share-row' }, [window.ShareX.link(
          '擬似言語トレースドリルの無料サンプル模試（基本情報 科目B）：' + total + '問中' + score + '問正解', options.share)]));
      }
      window.addEventListener('hashchange', openReviewFromHash);
      countStep('graded');
      summary.scrollIntoView();
      summary.focus({ preventScroll: true });        // キーボード・読み上げの人が、結果から読み始められるように
    }

    function begin(resume) {
      document.body.classList.add('solving');        // 解いている間は、左のメニューを出さない
      intro.hidden = true;
      paper.hidden = false;
      footer.hidden = false;
      timerBar.hidden = false;
      // 説明文をたたんで、問題をすぐ見せる
      Array.prototype.forEach.call(document.querySelectorAll('[data-hide-on-start]'), function (node) { node.hidden = true; });
      if (resume && saved) {
        Object.keys(saved.answers || {}).forEach(function (index) {
          var input = document.querySelector('#mock-q' + (Number(index) + 1) + ' input[value="' + saved.answers[index] + '"]');
          if (input) input.checked = true;
        });
        startedAt = saved.startedAt || Date.now();
      } else {
        startedAt = Date.now();
        countStep('started');                        // 再開は、もう一度数えない
      }
      store(progressKey, { startedAt: startedAt, answers: answers() });
      if (window.LineMarks) window.LineMarks.setup(paper);     // プログラムの行に印を付けられるようにする（キーボードでも）
      if (isMock) {
        deadline = startedAt + bundle.minutes * 60 * 1000;
        tick();
        timer = window.setInterval(tick, 1000);
      } else {
        refresh();
      }
      var first = document.getElementById('mock-q1');
      first.setAttribute('tabindex', '-1');
      first.focus({ preventScroll: true });
      (isMock ? timerBar : first).scrollIntoView();
    }

    paper.addEventListener('click', pickComboRow);
    paper.addEventListener('change', function () {
      if (graded) return;
      store(progressKey, { startedAt: startedAt, answers: answers() });
      refresh();
    });
    startButton.addEventListener('click', function () { begin(false); });
    if (resumeButton) resumeButton.addEventListener('click', function () { begin(true); });
    gradeButton.addEventListener('click', function () { grade(false); });
  }

  // ---- 会員ページ（目次と合言葉） ----

  function joinLink(text) {
    if (!noteUrl) return el('span', { 'class': 'note', text: '入会ページは準備中です。' });
    // 押した回数を数える（…/join/ への切り替え）。数え終わる前にページを離れないよう、note は新しいタブで開く
    var link = el('a', { 'class': 'button', href: noteUrl, target: '_blank', rel: 'noopener', text: text });
    link.addEventListener('click', function () { countStep('join'); });
    return link;
  }

  function listNode(index, keys) {
    var kinds = { mock: '模試', drill: '先行公開ドリル' };
    var items = index.bundles.map(function (b) {
      var meta = kinds[b.kind] + '・' + b.count + '問' + (b.minutes ? '・' + b.minutes + '分' : '') + '・' + b.issued.replace('-', '年') + '月';
      var last = store('mock-result:' + b.id);
      if (last) meta += '　前回 ' + last.score + ' / ' + last.total;
      var open = keys && keys[b.id];
      var title = open
        ? el('a', { href: base + '?id=' + encodeURIComponent(b.id), text: b.title })
        : el('span', { text: b.title });
      var extra = b.public_path ? el('span', { 'class': 'note', text: '（無料公開済み）' }) : null;
      // 単品で買える回：まだ開けていない人にだけ、販売ページへのリンクを出す （使わない。2026-12-16 に単品販売をやめた。仕組みだけ残してある）。目次に単品の印がなければ出ない
      var single = !open && b.single && b.single_url
        ? el('a', { 'class': 'mock-single', href: b.single_url, rel: 'noopener', text: 'この回だけ購入する（note）' })
        : null;
      return el('li', {}, [title, extra, el('span', { 'class': 'mock-meta', text: meta }), single]);
    });
    return el('ul', { 'class': 'mock-list' }, items);
  }

  function loginNode(message, onDone, singleIds) {
    var hasSingles = singleIds && singleIds.length > 0;
    var input = el('input', { type: 'text', id: 'member-pass', autocomplete: 'off', autocapitalize: 'characters',
      placeholder: '例：ABCD-EFGH-JKMN-PQRS', 'aria-describedby': 'member-pass-note' });
    var button = el('button', { type: 'submit', 'class': 'button', text: '開く' });
    var note = el('p', { 'class': 'note', id: 'member-pass-note', 'aria-live': 'polite', text: message || 'note の会員限定記事でお知らせしています（毎月変わります）。' });
    var form = el('form', { 'class': 'member-login' }, [
      el('label', { 'for': 'member-pass', text: hasSingles ? '合言葉（会員の方は今月の合言葉、単品で購入した方はその回の合言葉）' : '今月の合言葉' }),
      input, button, note]);
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      button.disabled = true;
      note.textContent = '確認しています…';
      window.MemberAuth.login(input.value, singleIds || []).then(function (ok) {
        if (ok) return onDone();
        button.disabled = false;
        note.textContent = '合言葉が違います。会員の合言葉は毎月変わります。note の会員限定記事で、今月の合言葉を確認してください。';
      }).catch(function () {
        button.disabled = false;
        note.textContent = '読み込みに失敗しました。通信の状態を確かめて、もう一度お試しください。';
      });
    });
    return form;
  }

  // ---- B案（サイトで入会・メールでログイン）。member-b.js が読み込まれているときだけ使う ----

  // 申込みの前に読めるようにする内容（特定商取引法 12条の6 の最終確認の画面に準じる）。変えたら特商法の表記も直す
  function billingTerms(price) {
    var rows = [
      ['内容', '模試と先行公開ドリル'],
      ['価格', '月額' + price + '円（税込）'],
      ['支払方法', 'クレジットカード（Stripe）'],
      ['支払時期', '申込み時と、毎月の更新日'],
      ['提供時期', '支払い完了後すぐ'],
      ['自動更新', '解約するまで毎月更新'],
      ['解約', '更新日の前日まで、会員ページで', '支払い済みの期間の終わりまで使えます'],
      ['返金', '初めての入会の最初の1か月分のみ返金できます。詳しくは']
    ];
    return el('dl', { 'class': 'member-terms' }, rows.reduce(function (nodes, row) {
      var value = el('dd', { text: row[1] });
      if (row[2]) value.appendChild(el('span', { 'class': 'term-more', text: row[2] }));
      if (row[0] === '返金') {
        value.appendChild(el('a', { href: root.getAttribute('data-legal-url') || '', text: '特定商取引法に基づく表記' }));
        value.appendChild(document.createTextNode('へ'));
      }
      return nodes.concat([el('dt', { text: row[0] }), value]);
    }, []));
  }

  var CHECKOUT_FAILED = '決済ページを開けませんでした。少し待って、もう一度お試しください。';
  var WAIT = '1分ほど待ってから、もう一度お試しください。';          // 回数制限（429）
  // 戻ってきた番号をまだ使えていないときの文（番号は URL に残っている）
  var HOLD = { wait: WAIT + 'このページを再読み込みすると、やり直せます。',
    retry: '通信に失敗しました。このページを再読み込みすると、やり直せます。' };

  function billingJoinNode(price) {
    var button = el('button', { type: 'button', 'class': 'button', text: 'サイトで入会する（月額' + price + '円）' });
    var note = el('p', { 'class': 'note', 'aria-live': 'polite', text: '' });
    var links = el('p', { 'class': 'note' }, [
      el('a', { href: root.getAttribute('data-legal-url') || '', text: '特定商取引法に基づく表記' }),
      document.createTextNode('　'),
      el('a', { href: root.getAttribute('data-privacy-url') || '', text: 'プライバシーポリシー' })]);
    button.addEventListener('click', function () {
      button.disabled = true;
      countStep('join');
      window.MemberBilling.checkout().catch(function (error) {
        button.disabled = false;
        note.textContent = error && error.wait ? WAIT : CHECKOUT_FAILED;
      });
    });
    return el('div', { 'class': 'member-join' }, [billingTerms(price), links, button, note]);
  }

  function emailLoginNode() {
    var input = el('input', { type: 'email', id: 'member-email', autocomplete: 'email', inputmode: 'email',
      placeholder: '入会したときのメールアドレス', 'aria-describedby': 'member-email-note' });
    var button = el('button', { type: 'submit', 'class': 'button', text: 'ログイン用のリンクを送る' });
    var note = el('p', { 'class': 'note', id: 'member-email-note', 'aria-live': 'polite', text: 'メールで届くリンクからログインします。' });
    var form = el('form', { 'class': 'member-login' }, [
      el('label', { 'for': 'member-email', text: (window.MemberAuth.method === 'email' ? '会員の方' : 'サイトで入会した方') + '：メールアドレス' }), input, button, note]);
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      button.disabled = true;
      note.textContent = '送っています…';
      window.MemberBilling.sendLink(input.value).then(function (result) {
        button.disabled = false;
        note.textContent = result === 'wait' ? WAIT
          : result === 'bad_email' ? 'メールアドレスの形を確かめてください。'
          : '会員のメールアドレスであれば、ログイン用のリンクを送りました。15分以内に、メールのリンクを開いてください。届かないときは、迷惑メールの中と、アドレスの打ち間違いを確かめてください。';
      }).catch(function () {
        button.disabled = false;
        note.textContent = '送れませんでした。通信の状態を確かめて、もう一度お試しください。';
      });
    });
    return form;
  }

  function billingAccountNode(billing) {
    var state = billing.status();
    var text = !state.member && state.state === 'past_due' ? 'お支払いを確認できませんでした。「支払い・解約」からカードを確かめてください。'
      : !state.member ? '会員の期間が終わっています。もう一度入会すると、すべての模試を解けます。'
      : state.cancels && state.period_end ? '解約の手続き済みです。' + new Date(state.period_end * 1000).toLocaleDateString('ja-JP') + ' まで解けます。'
      : '';
    var manage = el('button', { type: 'button', 'class': 'chip', text: '支払い・解約' });
    var note = el('span', { 'class': 'note', 'aria-live': 'polite', text: '' });
    manage.addEventListener('click', function () {
      manage.disabled = true;
      billing.portal().catch(function () { manage.disabled = false; note.textContent = '　開けませんでした。もう一度お試しください。'; });
    });
    var out = el('button', { type: 'button', 'class': 'chip', text: 'ログアウト' });
    out.addEventListener('click', function () {
      Promise.resolve(window.MemberAuth.logout()).then(function () { window.location.reload(); });
    });
    return el('div', { 'class': 'member-account' }, [text ? el('p', { text: text }) : null, el('p', {}, [manage, document.createTextNode(' '), out, note])]);
  }

  function membersPage() {
    var billing = window.MemberBilling || null;
    // 決済のあと・メールのリンクで戻ってきたときは、先にログインを済ませる
    var ready = billing ? billing.finish().catch(function () { return 'failed'; }) : Promise.resolve(null);
    ready.then(function (arrived) { membersList(billing, arrived); });
  }

  function membersList(billing, arrived) {
    var id = new URLSearchParams(window.location.search).get('id');
    var status = document.getElementById('member-status');
    status.textContent = '読み込んでいます…';

    Promise.all([fetchJson(base + 'index.json'), window.MemberAuth.keys(), window.MemberAuth.expired()])
      .then(function (values) {
        var index = values[0], keys = values[1], expired = values[2];
        status.textContent = '';
        var passphraseOn = window.MemberAuth.method !== 'email';        // 合言葉の欄を出すか（B案だけのときは出さない）
        var signedIn = billing ? billing.status().signedIn : false;
        if (arrived === 'joined') status.appendChild(el('p', { 'class': 'member-notice', text: 'ご入会ありがとうございます。下の一覧から、模試を始められます。' }));
        // 戻ってきた番号をまだ使えていない人には、もう一度の入会やログインを勧めない（二重の支払いを防ぐ）
        var waiting = !!HOLD[arrived] && !signedIn;
        if (HOLD[arrived]) status.appendChild(el('p', { 'class': 'member-notice', text: HOLD[arrived] }));
        var refused = arrived === 'check' && !signedIn;       // 支払い済みかもしれない人には、メールの欄を先に見せる
        if (waiting || refused) document.getElementById('member-intro').hidden = true;   // 上の「会員になる」を出さない
        if (refused) status.appendChild(el('p', { 'class': 'member-notice', text: 'お支払いが完了している場合は、もう一度入会せず、メールでログインしてください。' }));
        if (arrived === 'failed' && !signedIn) status.appendChild(el('p', { 'class': 'member-notice', text: 'ログインできませんでした。リンクは15分間、1回だけ使えます。もう一度、メールアドレスを入力してリンクを受け取ってください。' }));

        // 開ける模試を指定して来た → そのまま解く画面へ
        if (id && keys && keys[id]) {
          return fetchJson(base + 'data/' + encodeURIComponent(id) + '.json')
            .then(function (box) { return window.MemberAuth.open(keys[id], box); })
            .then(function (bundle) {
              document.getElementById('member-intro').hidden = true;
              status.appendChild(el('p', {}, [el('a', { href: base, text: '← 模試・ドリルの一覧' })]));
              play(bundle, null);
            });
        }

        // 単品用の合言葉を試す順番：指定された回があれば、それを先に
        var singleIds = index.bundles.filter(function (b) { return b.single; }).map(function (b) { return b.id; });
        if (id && singleIds.indexOf(id) > 0) { singleIds.splice(singleIds.indexOf(id), 1); singleIds.unshift(id); }
        var openAll = keys && index.bundles.every(function (b) { return keys[b.id]; });

        if (keys) document.getElementById('member-intro').hidden = true;      // 確認済みなら、一覧をすぐ見せる
        if (id && !index.bundles.some(function (b) { return b.id === id; })) {
          status.appendChild(el('p', { text: 'この模試は見つかりませんでした。' }));
        }
        if (billing && signedIn) status.appendChild(billingAccountNode(billing));
        // 支払いの確認待ち（past_due など）の人には、入会ボタンを出さない（二重の契約を防ぐ。「支払い・解約」から直してもらう）
        var unpaid = signedIn && ['past_due', 'unpaid', 'incomplete'].indexOf(billing.status().state) >= 0;
        if (billing && !openAll && !waiting && !(signedIn && billing.status().member)) {
          if (refused) status.appendChild(emailLoginNode());
          if (!unpaid) status.appendChild(billingJoinNode(root.getAttribute('data-price') || ''));
          if (!signedIn && !refused) status.appendChild(emailLoginNode());
        }
        if (!openAll && passphraseOn) {
          var message = expired ? '会員の合言葉が新しくなりました。note の会員限定記事で、今月の合言葉を確認してください。' : '';
          status.appendChild(loginNode(message, function () { window.location.reload(); }, singleIds));
          if (!billing && !noteUrl) status.appendChild(el('p', {}, [joinLink('note で会員になる')]));
        }
        // 一覧は、開けるものがある人にだけ出す（会員でない人には、上の特典の行で件数を伝える）
        if (keys) {
          status.appendChild(el('h2', { text: '模試・ドリルを選ぶ' }));
          if (openAll) {
            status.appendChild(el('p', { 'class': 'note', text: '過去の回（バックナンバー）も、すべて解けます。結果はこの端末に記録されます。' }));
          }
          status.appendChild(listNode(index, keys));
        }
        if (keys && passphraseOn && !signedIn) {
          var out = el('button', { type: 'button', 'class': 'chip', text: 'この端末の合言葉を消す' });
          out.addEventListener('click', function () { window.MemberAuth.logout(); window.location.reload(); });
          status.appendChild(el('p', {}, [out]));
        }
        return null;
      })
      .catch(function () {
        if (HOLD[arrived]) document.getElementById('member-intro').hidden = true;     // 一覧も読めないときも、入会を勧めない
        status.textContent = HOLD[arrived] || '読み込みに失敗しました。通信の状態を確かめて、ページを開き直してください。';
      });
  }

  function samplePage() {
    fetchJson(samplePath).then(function (bundle) {
      play(bundle, { linkBase: root.getAttribute('data-algo-base'),
        share: (document.querySelector('link[rel="canonical"]') || {}).href || window.location.href.split('?')[0],
        after: function () {
        return el('div', { 'class': 'mock-upsell' }, [
          el('p', { text: '会員になると、毎月追加される模試と、これまでのすべての回を解けます。新しいアルゴリズムのドリルも先に解けます。' }),
          el('p', {}, [el('a', { 'class': 'chip', href: base, text: '会員ページを見る' })])]);
      } });
    }).catch(function () {
      app.hidden = false;
      app.textContent = '読み込みに失敗しました。ページを開き直してください。';
    });
  }

  if (!window.crypto || !window.crypto.subtle) {
    var warn = document.getElementById('member-status') || app;
    warn.hidden = false;
    if (!samplePath) { warn.textContent = 'このブラウザでは会員ページを開けません。新しいブラウザで、https のアドレスから開いてください。'; return; }
  }
  // HTML に書いてある入会ボタン（会員ページの上部）も、押した回数を数える
  Array.prototype.forEach.call(document.querySelectorAll('[data-join]'), function (link) {
    link.addEventListener('click', function (event) {
      countStep('join');
      // サイトでの入会（Stripe）のときは、上の「会員になる」からそのまま決済ページへ進む
      var billing = window.MemberBilling;
      if (!billing || link.getAttribute('href') !== '#member-status' || link.getAttribute('aria-disabled') === 'true') {
        if (link.getAttribute('aria-disabled') === 'true') event.preventDefault();
        return;
      }
      var st = billing.status();
      if (st.signedIn && ['past_due', 'unpaid', 'incomplete'].indexOf(st.state) >= 0) return;   // 支払いの確認待ちの人は、下の案内へ（二重の契約を防ぐ）
      event.preventDefault();
      var label = link.textContent, note = document.getElementById('join-note');
      link.setAttribute('aria-disabled', 'true');
      link.textContent = '決済ページを開いています…';
      if (note) note.textContent = '';
      billing.checkout().catch(function (error) {
        link.removeAttribute('aria-disabled');
        link.textContent = label;
        if (note) note.textContent = error && error.wait ? WAIT : CHECKOUT_FAILED;
      });
    });
  });
  if (samplePath) samplePage(); else membersPage();
})();
