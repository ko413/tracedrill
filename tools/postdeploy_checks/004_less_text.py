"""変更ごとの確認：文を減らして、1ページ1目的にする（2026-12）。"""

NAME = "文を減らしたページ"


def check(ctx):
    with ctx.item("トップ：記録がないと「今日の1問」だけで、「続きから」は出ない"):
        page = ctx.open("/", width=390)
        tool.expect(not page.locator("#resume-link").is_visible(), "記録がないのに「続きから」が出ています")
        tool.expect(page.locator("#daily-body .answer-button").is_visible(), "今日の1問がありません")
    with ctx.item("一覧：「標準」の印と、標準・じっくりの説明はない。「じっくり」の印はある"):
        page = ctx.open("/", width=390)
        text = page.locator("#algorithms").inner_text()
        tool.expect("じっくり" in text and "標準" not in text and "本試験くらい" not in text, "印か説明が違います")
    if ctx.page:
        ctx.overflow("一覧")

    with ctx.item("サンプル模試：「始める」が最初の画面にあり、説明の重複がない"):
        page = ctx.open("/mock/sample/", width=390)
        button = page.get_by_role("button", name="始める")
        button.wait_for()
        tool.expect(button.bounding_box()["y"] < 800, "「始める」が最初の画面にありません")
        text = page.locator("main").inner_text()
        tool.expect("この模試について" not in text and page.locator(".mock-intro h2").count() == 0,
                    "削ったはずの説明が出ています")

    with ctx.item("会員ページ：入会のボタンが最初の画面にあり、「使い方」の手順がない"):
        page = ctx.open("/members/", width=390)
        text = page.locator("main").inner_text()
        tool.expect("使い方" not in text, "「使い方」が残っています")
        tool.expect("会員が解ける模試・ドリル" not in text, "会員でない人に、一覧が出ています")
        join = page.locator("[data-join]").first
        if join.count():                       # 入会先が未設定の間は、ボタンがない
            tool.expect(join.bounding_box()["y"] < 800, "入会のボタンが最初の画面にありません")

    with ctx.item("研修・スクール：問い合わせの入口が最初の画面にある"):
        page = ctx.open("/for-teams/", width=390)
        link = page.locator("main .lead + p")
        tool.expect(link.is_visible() and link.bounding_box()["y"] < 800, "問い合わせの入口が最初の画面にありません")
    if ctx.page:
        ctx.overflow("研修・スクールでのご利用")
