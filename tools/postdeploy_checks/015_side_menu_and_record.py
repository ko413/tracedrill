"""変更ごとの確認：広い画面の左のメニューと、トップの右の「学習の記録」（2026-12）。"""

import json

NAME = "左のメニューと学習の記録の欄"


def check(ctx):
    nav, panel = ".side-nav", "#record-panel"
    records = {"stack-basic-001/01": {"r": "ok", "t": 1}, "stack-basic-001/02": {"r": "ng", "t": 2}}

    def seeded(width):
        page = ctx.open("/", width=width)
        page.evaluate("data => localStorage.setItem('drill-progress', data)", json.dumps(records))
        page.reload()
        return page

    with ctx.item("1440px：左のメニューが出て、今いるページに aria-current が付く"):
        page = ctx.open("/", width=1440)
        tool.expect(page.locator(nav).is_visible(), "左のメニューがありません")
        tool.expect(not page.locator(".site-header").is_visible(), "上のメニューも出ています")
        current = page.locator(f"{nav} [aria-current]").all_inner_texts()
        tool.expect([t.strip() for t in current] == ["ホーム"], f"強調が違います: {current}")

    def rows():
        return ctx.page.locator(f"{panel} dl > *").all_inner_texts()

    zeros = ["解いた問題", "0", "正解", "0", "要復習", "0"]

    def no_buttons():
        return not ctx.page.locator(f"{panel} a:visible, {panel} button:visible").count()

    with ctx.item("1440px：記録がなくても右の欄が出て、0 が並び、ボタンは出ない"):
        page = ctx.open("/", width=1440)
        tool.expect(page.locator(panel).is_visible(), "右の欄がありません")
        tool.expect(rows() == zeros, f"行が違います: {rows()}")
        tool.expect(no_buttons(), "ボタンが出ています")

    with ctx.item("1440px：記録の有無で、本文の位置が変わらない"):
        place = "(() => { const r = document.querySelector('#daily-body').getBoundingClientRect(); return [r.x, r.y, r.width]; })()"
        empty = ctx.open("/", width=1440).evaluate(place)
        filled = seeded(1440).evaluate(place)
        tool.expect(empty == filled, f"位置が違います: {empty} と {filled}")

    with ctx.item("1440px：記録があると右の欄が出て、本文側の記録の行は出ない"):
        page = seeded(1440)
        tool.expect(page.locator(panel).is_visible(), "右の欄がありません")
        text = page.locator(panel).inner_text()
        for word in ("学習の記録", "解いた問題", "正解", "要復習", "続きから", "記録を消す"):
            tool.expect(word in text, f"右の欄に「{word}」がありません")
        tool.expect("サンプル模試の前回" not in text, "解いていない模試の行が出ています")
        tool.expect(not page.locator("#progress-box").is_visible(), "本文側の記録の行も出ています")
        tool.expect(page.locator(f"{panel} #resume-link").count() == 1, "「続きから」が右の欄にありません")

    with ctx.item("1440px：左のメニューと右の欄を、キーボードで操作できる"):
        page = seeded(1440)
        reached = set()
        # WebKit は初期設定の Tab がリンクとボタンに止まらない。Option（Alt）＋Tab で送る
        key = "Alt+Tab" if page.context.browser.browser_type.name == "webkit" else "Tab"
        for _ in range(20):
            page.keyboard.press(key)
            reached.add(page.evaluate(
                "document.activeElement.closest('.side-nav') ? 'nav' : "
                "document.activeElement.closest('#record-panel') ? 'panel' : ''"))
        tool.expect({"nav", "panel"} <= reached, f"Tab で届きません: {reached}")
        button = page.locator(f"{panel} button", has_text="記録を消す")
        button.press("Enter")
        page.locator(f"{panel} button", has_text="もう一度押すと").press("Enter")
        tool.expect(rows() == zeros and no_buttons(), f"記録を消しても 0 になりません: {rows()}")

    with ctx.item("390px：上のメニューのままで、左のメニューと右の欄は出ない"):
        page = seeded(390)
        tool.expect(page.locator(".site-header nav").is_visible(), "上のメニューがありません")
        tool.expect(not page.locator(nav).is_visible() and not page.locator(panel).is_visible(), "広い画面の部品が出ています")
        tool.expect(page.locator("main #resume-link").is_visible(), "本文の「続きから」がありません")
        tool.expect(page.locator("#progress-box").count() == 1, "本文の記録の行がありません")

    with ctx.item("1440px：問題ページ（練習・本番形式）には左のメニューがない"):
        for path in (ctx.pages["problem"], ctx.pages["problem"] + "#exam"):
            page = ctx.open(path, width=1440)
            tool.expect(page.locator(nav).count() == 0, f"左のメニューがあります: {path}")

    with ctx.item("1440px：模試を解いている間は、左のメニューが出ない"):
        page = ctx.open("/mock/sample/", width=1440)
        tool.expect(page.locator(nav).is_visible(), "始める前にメニューがありません")
        page.get_by_role("button", name="始める").click()
        tool.expect(not page.locator(nav).is_visible(), "解いている間にメニューが出ています")
        page.get_by_role("button", name="採点する").click()
        page.locator(".mock-score").wait_for()
        tool.expect(page.locator(nav).is_visible(), "採点したあとにメニューが戻りません")

    for width in (360, 1440):
        with ctx.item(f"{width}px：問題ページ（本番形式）の上のメニューはボタンの形"):
            page = ctx.open(ctx.pages["problem"] + "#exam", width=width)
            links = page.locator(".site-header nav a")
            links.first.wait_for(state="visible")
            shapes = links.evaluate_all("els => els.map(e => getComputedStyle(e).borderBottomWidth)")
            tool.expect(set(shapes) == {"4px"}, f"ボタンの形ではありません: {shapes}")
