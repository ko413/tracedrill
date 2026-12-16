"""変更ごとの確認：サイトで入会する方式の準備（2026-12）。

公開する方式（site.yaml の members.method）が合言葉のままか、サイトでの入会に切り替えた後かで、確かめる内容が変わる。
サイト以外への通信は止めているので、API を使う画面（入会ボタンなど）は、ここでは確かめない。
"""

NAME = "会員の方式の切り替え"


def check(ctx):
    html = (ctx.site / "members" / "index.html").read_text(encoding="utf-8")
    if "data-member-api" not in html:
        with ctx.item("合言葉の方式のまま：合言葉の欄が出て、サイトでの入会は出ない"):
            page = ctx.open("/members/")
            page.locator("#member-pass").wait_for()
            tool.expect(page.locator(".member-join").count() == 0, "サイトでの入会の欄が出ています")
        if ctx.page:
            ctx.overflow("会員ページ")
        return
    with ctx.item("表記のページがあり、検索に載せない設定で、会員ページからリンクの先が指定されている"):
        page = ctx.open("/tokushoho/")
        robots = page.locator('meta[name="robots"]').get_attribute("content") or ""
        tool.expect("noindex" in robots, f"noindex がありません: {robots!r}")
        tool.expect('data-legal-url="/tokushoho/"' in html, "会員ページに表記のページの場所がありません")
    if ctx.page:
        ctx.overflow("特定商取引法に基づく表記")
