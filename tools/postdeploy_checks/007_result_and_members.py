"""変更ごとの確認：模試の結果を「点数・主ボタン・間違えた問題の1問1行」に、会員ページを入会中心に（2026-12）。"""

NAME = "模試の結果と会員ページ"


def solve_sample(page, wrong=(2, 5)):
    """サンプル模試を始めて、wrong の番号（0始まり）だけ間違えて採点する。"""
    page.get_by_role("button", name="始める").click()
    answers = page.evaluate("fetch('/members/sample.json').then(r => r.json()).then(j => j.questions.map(q => q.answer))")
    for index, answer in enumerate(answers):
        section = page.locator(f"#mock-q{index + 1}")
        values = section.locator("input[type=radio]").evaluate_all("els => els.map(e => e.value)")
        value = next(v for v in values if v != answer) if index in wrong else answer
        section.locator(f"input[type=radio][value='{value}']").check(force=True)
    page.get_by_role("button", name="採点する").click()
    page.locator(".mock-score").wait_for()
    return len(answers)


def check(ctx):
    with ctx.item("模試の結果：最初の画面に点数と主ボタンがあり、題材別の表と16個のチップはない"):
        page = ctx.open("/mock/sample/", width=390)
        total = solve_sample(page)
        score = page.locator(".mock-score").inner_text()
        tool.expect(f"{total - 2} / {total} 問正解" in score.replace("\n", " "), f"点数が違います：{score!r}")
        button = page.locator(".mock-next .button")
        tool.expect(button.is_visible() and button.bounding_box()["y"] < 800, "主ボタンが最初の画面にありません")
        tool.expect(button.inner_text().endswith("の練習へ"), "主ボタンの文が違います")
        tool.expect(page.locator(".mock-stats li").count() == 3, "正答率・間違い・時間の枠が3つありません")
        tool.expect(page.locator("table.mock-breakdown, .mock-wrong").count() == 0, "題材別の表か見直しのチップが残っています")

    with ctx.item("模試の結果：間違えた問題の行を押すと、正解と解説が開く。正解した問題は閉じている"):
        page = ctx.open("/mock/sample/", width=390)
        solve_sample(page)
        rows = page.locator(".review-row.is-wrong")
        tool.expect(rows.count() == 2, f"間違えた問題の行が2つではありません（{rows.count()}）")
        tool.expect(page.locator(".review-more").get_attribute("open") is None, "正解した問題が開いています")
        first = rows.first
        tool.expect(not first.locator(".verdict").is_visible(), "押す前から解説が出ています")
        first.locator("> summary").click()
        tool.expect(first.locator(".verdict").is_visible() and "正解：" in first.locator(".result").inner_text(),
                    "行を押しても、正解と解説が出ません")

    with ctx.item("模試の結果：#mock-q の移動で、閉じた行が開く"):
        page = ctx.open("/mock/sample/", width=390)
        solve_sample(page)
        page.evaluate("window.location.hash = '#mock-q1'")
        page.wait_for_timeout(300)
        tool.expect(page.locator("#mock-q1 .verdict").is_visible(), "移動しても行が開きません")
    if ctx.page:
        ctx.overflow("サンプル模試の結果")

    with ctx.item("「横にスクロールできます」がどのページにもない"):
        for path in ("/mock/sample/", ctx.pages["problem"], "/members/"):
            page = ctx.open(path, width=360)
            tool.expect("横にスクロールできます" not in page.locator("body").inner_text(), f"{path} に案内が残っています")

    with ctx.item("会員ページ：料金・特典3行・「会員になる」が最初の画面にあり、表の「新しいアルゴリズムのドリル」は 1か月後／すぐ"):
        page = ctx.open("/members/", width=390)
        tool.expect(page.locator(".member-price").is_visible(), "料金が出ていません")
        tool.expect(page.locator(".benefits li").count() == 3, "特典が3行ではありません")
        join = page.locator("[data-join]").first
        if join.count():
            tool.expect(join.bounding_box()["y"] < 800, "「会員になる」が最初の画面にありません")
        row = page.locator(".compare tbody tr", has_text="新しいアルゴリズムのドリル")
        tool.expect(row.locator("td").all_inner_texts() == ["1か月後", "すぐ"], "ドリルの行が「1か月後／すぐ」ではありません")
        tool.expect("解約すると、支払った期間の終わりまで使えます。" in page.locator("main").inner_text(), "解約の文がありません")
    if ctx.page:
        ctx.overflow("会員ページ")
