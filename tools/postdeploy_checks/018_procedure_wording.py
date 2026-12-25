"""変更ごとの確認：値を返さないものは「手続」と書く（2026-12）。"""

NAME = "手続と関数の書き分け"


def check(ctx):
    with ctx.item("再帰（2進数）の問題ページ 02 の本番形式が「手続 toBinary を」になっている"):
        page = ctx.open("/q/recursion-binary-001/02/#exam", width=390)
        text = page.locator("#mode-exam").text_content()
        tool.expect("手続 toBinary を" in text and "関数 toBinary" not in text, "直っていません")

    with ctx.item("サンプル模試の問14が「手続 toBinary を」になっている"):
        page = ctx.open("/mock/sample/", width=390)
        page.get_by_role("button", name="始める").click()
        text = page.locator("#mock-q14").text_content()
        tool.expect("手続 toBinary を" in text and "関数 toBinary" not in text, "直っていません")
