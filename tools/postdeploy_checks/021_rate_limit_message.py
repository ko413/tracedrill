"""変更ごとの確認：回数制限（429）のとき、待つように伝え、戻ってきた番号を消さない（2026-12）。

サイトでの入会（stripe）の方式のときだけ。本物の API は呼ばない：
API への通信はすべて差し替えて、偽の 429 を返す。
"""

import json

NAME = "回数制限の表示"
WAIT = "1分ほど待ってから、もう一度お試しください。"


def check(ctx):
    html = (ctx.site / "members" / "index.html").read_text(encoding="utf-8")
    if "data-member-api" not in html:
        return
    api = html.split('data-member-api="', 1)[1].split('"', 1)[0].rstrip("/")
    cors = {"Access-Control-Allow-Origin": ctx.network.base, "Access-Control-Allow-Credentials": "true",
            "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Allow-Methods": "GET, POST, OPTIONS"}
    hits = []

    def handle(route):
        request = route.request
        if request.method == "OPTIONS":
            route.fulfill(status=204, headers=cors)
            return
        name = request.url[len(api):].split("?")[0]
        hits.append(name)
        status, body = (401, {"error": "signed_out"}) if name == "/keys" else (429, {"error": "too_many"})
        route.fulfill(status=status, headers={**cors, "Content-Type": "application/json"}, body=json.dumps(body))

    def visit(search=""):
        """会員ページを開き、API を差し替えてから、search を付けて開き直す。"""
        page = ctx.open("/members/", width=390)
        page.route(api + "/**", handle)
        hits.clear()
        page.goto(ctx.network.base + "/members/" + search, wait_until="load")
        return page

    def shown(page):
        page.locator("#members-app").get_by_text(WAIT).first.wait_for()
        ctx.errors[:] = [e for e in ctx.errors if " 429 " not in e]          # この確認の 429 は、想定どおり

    with ctx.item("メールでログイン：429 なら、1分ほど待つように出る"):
        page = visit()
        page.locator("#member-email").fill("check@example.com")
        page.locator("#member-email").press("Enter")
        shown(page)
    with ctx.item("サイトで入会する：429 なら、1分ほど待つように出て、もう一度押せる"):
        page = visit()
        button = page.locator(".member-join .button")
        button.click()
        shown(page)
        tool.expect(button.is_enabled(), "ボタンが押せないままです")
    for label, search, path in (("支払いの後", "?joined=cs_test_check", "/claim"),
                                ("メールのリンク", "?login=" + "0" * 64, "/session")):
        with ctx.item(f"{label}：429 なら、番号を URL に残して待つように出し、入会を勧めない"):
            page = visit(search)
            shown(page)
            tool.expect(page.url.endswith(search), "URL の番号が消えています")
            tool.expect(hits.count(path) == 1, f"{path} の呼び出しが1回ではありません: {hits}")
            tool.expect(page.locator(".member-join, #member-email").count() == 0
                        and not page.locator("#member-intro").is_visible(), "入会かログインの欄が出ています")
    if ctx.page:
        ctx.overflow("会員ページ（回数制限の表示）")
