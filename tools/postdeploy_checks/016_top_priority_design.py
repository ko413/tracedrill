"""変更ごとの確認：トップを、することの順（今日の1問・続きから・模試・題材・ガイド）が分かる形にした（2026-12）。"""

import json
import re

NAME = "トップのデザイン（第2案）"

GREEN = "rgb(28, 154, 69)"      # --primary。この色で塗るボタンは「解答する」だけ


def check(ctx):
    home = (ctx.site / "index.html").read_text(encoding="utf-8")
    cards = re.findall(r'data-progress-set="([^"]+)" data-progress-total="(\d+)"', home)
    (partial, total), (full, full_total) = cards[0], cards[1]
    records = {f"{partial}/01": {"r": "ok", "t": 1}, f"{partial}/02": {"r": "ng", "t": 2}}
    records.update({f"{full}/{n:02d}": {"r": "ok", "t": 3} for n in range(1, int(full_total) + 1)})
    solved = 2 + int(full_total)

    def seeded(width):
        page = ctx.open("/", width=width)
        page.evaluate("data => { localStorage.setItem('drill-progress', data);"
                      "localStorage.setItem('mock-result:sample', JSON.stringify({score: 11, total: 16})); }",
                      json.dumps(records))
        page.reload()
        return page

    def card(page, set_id):
        return page.locator(f'[data-progress-set="{set_id}"]')

    with ctx.item("記録がない人：はじめてのセリフ。記録の行も「続きから」もなく、カードは問題数だけ"):
        page = ctx.open("/", width=390)
        tool.expect(page.locator("#speech").inner_text() == "基本情報 科目Bの擬似言語をれんしゅ〜", "セリフが違います")
        tool.expect(page.locator(".greeting-face .kaomoji").is_visible(), "顔文字のアイコンがありません")
        tool.expect(not page.locator(".record-inline").is_visible(), "記録がないのに記録の部分が出ています")
        tool.expect(card(page, partial).inner_text().strip().endswith(f"{total}問"), "問題数が出ていません")
        tool.expect(page.locator(".card-progress, .card-review, .card-clear").count() == 0, "進み具合が出ています")
        tool.expect(not page.locator("#mock-last").is_visible(), "前回の点数が出ています")

    with ctx.item("緑に塗るボタンは「解答する」だけ"):
        page = seeded(1440)
        page.locator("#daily-body input[type=radio]").first.check()
        painted = page.evaluate("""green => Array.from(document.querySelectorAll('a, button'))
            .filter(e => e.checkVisibility() && getComputedStyle(e).backgroundColor === green)
            .map(e => e.textContent.trim())""", GREEN)
        tool.expect(painted == ["解答する"], f"緑のボタンが違います: {painted}")

    with ctx.item("記録がある人：セリフが変わり、題材の進み具合・要復習・クリアと、模試の前回の点数が出る"):
        page = seeded(390)
        tool.expect(page.locator("#speech").inner_text() == "おかえり！今日の1問はこちら〜", "セリフが違います")
        line = page.locator(".record-text").inner_text()
        tool.expect(line == f"{solved}問解いた・要復習 1", f"記録の行が違います: {line}")
        for part in ("#resume-link", ".record-review", ".record-clear"):
            tool.expect(page.locator(f".record-inline {part}").is_visible(), f"{part} がありません")
        tool.expect(card(page, partial).locator(".card-progress").inner_text().strip() == f"2 / {total}", "「n / N」が違います")
        tool.expect(card(page, partial).locator(".card-review").inner_text() == "要復習 1", "要復習の数が違います")
        tool.expect(card(page, full).locator(".card-clear").inner_text() == "クリア", "「クリア」がありません")
        tool.expect(card(page, full).locator(".card-progress").count() == 0, "クリアの題材にバーがあります")
        tool.expect(page.locator(".home-mock #mock-last").inner_text().strip() == "前回 11 / 16", "前回の点数がありません")
        tool.expect(not card(page, partial).locator(".card-desc").is_visible(), "スマホで説明文が出ています")

    with ctx.item("記録を消すと、はじめての表示に戻る"):
        page = seeded(390)
        page.locator(".record-inline .record-clear").press("Enter")
        page.locator(".record-inline .record-clear", has_text="もう一度押すと").press("Enter")
        tool.expect(not page.locator(".record-inline").is_visible(), "記録の部分が残っています")
        tool.expect(page.locator("#speech").inner_text().startswith("基本情報"), "セリフが戻りません")
        tool.expect(page.locator(".card-progress, .card-review, .card-clear").count() == 0, "進み具合が残っています")

    with ctx.item("タブ：はじめは入門。矢印キーで移り、選択中が aria-selected で分かる"):
        page = ctx.open("/", width=390)
        tabs = page.get_by_role("tab")
        chosen = "els => els.map(e => e.getAttribute('aria-selected'))"
        tool.expect(tabs.all_inner_texts() == ["入門", "基礎", "中級"], f"タブが違います: {tabs.all_inner_texts()}")
        tool.expect(tabs.evaluate_all(chosen) == ["true", "false", "false"], "はじめが入門ではありません")
        tabs.first.press("ArrowRight")
        tool.expect(tabs.evaluate_all(chosen) == ["false", "true", "false"], "矢印キーで移りません")
        tool.expect(page.evaluate("document.activeElement.textContent") == "基礎", "焦点が移りません")
        tool.expect(page.locator("#level-2").is_visible() and not page.locator("#level-1").is_visible(),
                    "一覧が切り替わりません")
        page.evaluate("location.hash = '#level-3'")
        page.wait_for_function("!document.getElementById('level-3').hidden")

    with ctx.item("/#algorithms で来ると、一覧が画面の上のほうに出る"):
        page = ctx.open("/#algorithms", width=390)
        top = page.locator("#algorithms").bounding_box()["y"]
        tool.expect(-2 <= top < 200, f"一覧の位置が違います: {top}")

    with ctx.item("JavaScript が動かないときは、全部の題材が見えて、タブは出ない"):
        ctx.close()
        context = ctx.browser.new_context(viewport={"width": 390, "height": 800}, java_script_enabled=False,
                                          service_workers="block")
        try:
            context.route("**/*", ctx.network.handle)
            page = context.new_page()
            page.goto(ctx.network.base + "/")
            links = page.locator(".algo-cards a")
            shown = sum(links.nth(i).is_visible() for i in range(links.count()))
            tool.expect(shown == len(cards) > 0, f"見える題材が {shown}/{len(cards)} です")
            tool.expect(not page.locator(".level-tabs").is_visible(), "タブが出ています")
        finally:
            context.close()

    # 選択肢の長さは日によって違うので、今日の1問の中身を差し替えて、短い日と長い日の両方を確かめる
    arrays = ["{3, 5, 14, 17, 19, 27}", "{3, 5, 14, 17, 27, 19}", "{3, 5, 17, 14, 19, 27}", "{5, 3, 14, 17, 19, 27}"]
    days = (("短い日（4つとも8文字以内）は2列", ["12345678", "{1, 2}", "-1", "100"], 2),
            ("長い日（配列）は1列", arrays, 1),
            ("1つだけ長い日は1列", ["1", "2", "3", "123456789"], 1))
    items = json.loads(re.search(r'id="daily-data">(.*?)</script>', home, re.S).group(1))
    for label, texts, columns in days:
        item = dict(items[0], choices=[{"label": k, "text": t} for k, t in zip("アイウエ", texts)], answer="ア")
        data = json.dumps([item], ensure_ascii=False).replace("</", "<\\/")
        body = re.sub(r'(id="daily-data">).*?(</script>)', lambda m: m.group(1) + data + m.group(2), home, flags=re.S)
        for width in (360, 390):
            with ctx.item(f"{width}px：{label}で、選択肢が折り返さない"):
                page = ctx.open("/", width=width)
                page.route(ctx.network.base + "/",
                           lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body))
                page.reload()
                found = page.locator(".daily-choices label").evaluate_all("""els => els.map(e => {
                    const s = e.querySelector('span'), range = document.createRange();
                    range.selectNodeContents(s);
                    return [Math.round(e.getBoundingClientRect().x), range.getClientRects().length, s.textContent]; })""")
                tool.expect([t for _, _, t in found] == texts, f"差し替えた選択肢が出ていません: {found}")
                tool.expect(len({x for x, _, _ in found}) == columns, f"{columns}列ではありません: {found}")
                tool.expect(all(lines == 1 for _, lines, _ in found), f"折り返しています: {found}")

    for width in (768, 1024, 1200):
        with ctx.item(f"{width}px：記録がある状態で横にはみ出さない"):
            page = seeded(width)
            extra = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            tool.expect(extra <= 0, f"{extra}px はみ出しています")
    with ctx.item("記録がある状態"):
        seeded(390)
    if ctx.page:
        ctx.overflow("トップ（記録あり）")
