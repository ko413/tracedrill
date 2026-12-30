"""変更ごとの確認：支払いの後に失敗しても番号を消さず、断られたらメールでのログインを案内する（2026-12）。

サイトでの入会（stripe）の方式のときだけ。本物の API は呼ばない：
API への通信はすべて差し替えて、偽の返事（通信の失敗、500、403）を返す。
"""

import json

NAME = "支払いの後の失敗の表示"
RETRY = "通信に失敗しました。このページを再読み込みすると、やり直せます。"
REFUSED = "お支払いが完了している場合は、もう一度入会せず、メールでログインしてください。"


def check(ctx):
    html = (ctx.site / "members" / "index.html").read_text(encoding="utf-8")
    if "data-member-api" not in html:
        return
    api = html.split('data-member-api="', 1)[1].split('"', 1)[0].rstrip("/")
    cors = {"Access-Control-Allow-Origin": ctx.network.base, "Access-Control-Allow-Credentials": "true",
            "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Allow-Methods": "GET, POST, OPTIONS"}
    hits = []

    def visit(search, answers):
        """API を差し替えて会員ページを開く。answers は パス → 状態の番号（None は通信の失敗）。"""
        def handle(route):
            request = route.request
            if request.method == "OPTIONS":
                route.fulfill(status=204, headers=cors)
                return
            name = request.url[len(api):].split("?")[0]
            hits.append(name)
            status = answers.get(name, 401)
            if status is None:
                route.abort()
                return
            route.fulfill(status=status, headers={**cors, "Content-Type": "application/json"}, body=json.dumps({}))

        page = ctx.open("/members/", width=390)
        page.route(api + "/**", handle)
        hits.clear()
        page.goto(ctx.network.base + "/members/" + search, wait_until="load")
        return page

    def shown(page, text):
        page.locator("#members-app").get_by_text(text).first.wait_for()
        ctx.errors[:] = [e for e in ctx.errors if " 500 " not in e and " 403 " not in e]     # この確認の返事は、想定どおり

    joined, login = "?joined=cs_test_check", "?login=" + "0" * 64
    for label, search, answers in (("支払いの後に 500", joined, {"/claim": 500}),
                                   ("支払いの後に通信が失敗", joined, {"/claim": None}),
                                   ("通信が全部失敗", joined, {"/claim": None, "/keys": None}),
                                   ("メールのリンクで 500", login, {"/session": 500})):
        with ctx.item(f"{label}：番号を URL に残し、再読み込みを案内して、入会を勧めない"):
            page = visit(search, answers)
            shown(page, RETRY)
            tool.expect(page.url.endswith(search), "URL の番号が消えています")
            tool.expect(page.locator(".member-join, #member-email").count() == 0
                        and not page.locator("#member-intro").is_visible(), "入会かログインの欄が出ています")
    with ctx.item("支払いの後に 403：メールでのログインを案内し、入力して送れる"):
        page = visit(joined, {"/claim": 403, "/login": 200})
        shown(page, REFUSED)
        box = page.locator("#member-email").bounding_box()
        tool.expect(not page.locator("#member-intro").is_visible() and box and box["y"] + box["height"] <= 800,
                    "メールの欄が最初の画面にないか、上に「会員になる」が出ています")
        page.locator("#member-email").fill("check@example.com")
        page.locator("#member-email").press("Enter")
        page.locator("#member-email-note").filter(has_text="ログイン用のリンクを送りました").wait_for()
        tool.expect(hits.count("/login") == 1, f"/login の呼び出しが1回ではありません: {hits}")
    if ctx.page:
        ctx.overflow("会員ページ（支払いの後の案内）")
