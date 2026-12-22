"""変更ごとの確認：会員ページの「会員になる」から、すぐ決済ページへ進む（2026-12）。

サイトでの入会（stripe）の方式のときだけ。本物の決済は動かさない：
/checkout への通信を差し替えて、呼ばれたことと、押したあとの表示だけを確かめる。
"""

import json

NAME = "「会員になる」から決済ページへ"


def checkout_stub(base, api, hits, ok=True):
    """/checkout を差し替える。成功なら、この確認用の移動先を返す。失敗なら 500。"""
    cors = {"Access-Control-Allow-Origin": base, "Access-Control-Allow-Credentials": "true",
            "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Allow-Methods": "POST, OPTIONS"}

    def handle(route):
        request = route.request
        if request.method == "OPTIONS":
            route.fulfill(status=204, headers=cors)
            return
        hits.append(request.method)
        if ok:
            route.fulfill(status=200, headers={**cors, "Content-Type": "application/json"},
                          body=json.dumps({"url": base + "/mock/sample/"}))
        else:
            route.abort()                                   # つながらなかった場合
    return handle


def check(ctx):
    html = (ctx.site / "members" / "index.html").read_text(encoding="utf-8")
    if "data-member-api" not in html:
        with ctx.item("合言葉の方式：「会員になる」は今までどおり（note へのリンク）"):
            page = ctx.open("/members/", width=390)
            join = page.locator("[data-join]").first
            if join.count():
                tool.expect(join.get_attribute("href") != "#member-status", "合言葉の方式で、決済へ進むリンクになっています")
        return
    api = html.split('data-member-api="', 1)[1].split('"', 1)[0].rstrip("/")

    with ctx.item("「会員になる」を押すと /checkout を1回呼び、決済ページ（ここでは差し替えた移動先）へ移る"):
        page = ctx.open("/members/", width=390)
        hits = []
        page.route(api + "/checkout", checkout_stub(ctx.network.base, api, hits))
        page.locator("#member-intro, #member-status").first.wait_for()
        join = page.locator("[data-join]").first
        with page.expect_navigation(url="**/mock/sample/**"):
            join.click()
        tool.expect(hits == ["POST"], f"/checkout の呼び出しが1回ではありません: {hits}")
    with ctx.item("返事を待つ間は押せない状態で、文が変わり、二度押しでも1回しか呼ばれない"):
        page = ctx.open("/members/", width=390)
        hits = []
        held = []
        cors = {"Access-Control-Allow-Origin": ctx.network.base, "Access-Control-Allow-Credentials": "true",
                "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Allow-Methods": "POST, OPTIONS"}

        def hold(route):                                   # 返事を止めておく（決済ページが開くまでの間を作る）
            if route.request.method == "OPTIONS":
                route.fulfill(status=204, headers=cors)
            else:
                hits.append("POST")
                held.append(route)
        page.route(api + "/checkout", hold)
        join = page.locator("[data-join]").first
        join.click()
        page.wait_for_function("document.querySelector('[data-join]').textContent.includes('決済ページを開いています')")
        tool.expect(join.get_attribute("aria-disabled") == "true", "押したあとも押せる状態です")
        join.click(force=True)                             # 押せない状態でも、押された場合に呼ばれないことを確かめる
        page.wait_for_timeout(300)
        tool.expect(hits == ["POST"], f"二度押しで /checkout が2回呼ばれました: {hits}")
        held[0].abort()
    with ctx.item("失敗したら、ボタンが元に戻り、エラーが出る（「サイトで入会する」と同じ文）"):
        page = ctx.open("/members/", width=390)
        hits = []
        page.route(api + "/checkout", checkout_stub(ctx.network.base, api, hits, ok=False))
        join = page.locator("[data-join]").first
        label = join.inner_text()
        join.click()
        page.locator("#join-note").filter(has_text="決済ページを開けませんでした").wait_for()
        tool.expect(join.inner_text() == label and join.get_attribute("aria-disabled") is None, "ボタンが元に戻っていません")
    if ctx.page:
        ctx.overflow("会員ページ（エラー表示）")
