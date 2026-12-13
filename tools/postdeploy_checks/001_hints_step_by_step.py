"""変更ごとの確認：問題ページのヒントを1つずつ開く形にした（2026-12）。

足し方：このフォルダに、NAME と check(ctx) を持つ .py を1つ足す（ファイル名の順に実行される）。
ctx の使い方は tools/postdeploy_check.py の Context を参照。tool は、読み込むときに渡される。
"""

NAME = "ヒントの開き方"


def check(ctx):
    with ctx.item("ヒントはキーボードでも1つずつ開き、はじめは閉じている"):
        page = ctx.open(ctx.pages["problem"])
        state = """() => [document.querySelector('.hints details.hint').open,
                          document.querySelector('.hints details.hint-more').open]"""
        tool.expect(page.evaluate(state) == [False, False], "はじめから開いています")
        page.locator(".hints details.hint > summary").press("Enter")
        tool.expect(page.evaluate(state) == [True, False], "1回目で2つ目まで開くか、開きません")
        page.locator(".hints details.hint-more > summary").press("Enter")
        tool.expect(page.evaluate(state) == [True, True], "2つ目が開きません")

    with ctx.item("ヒントが1つの問題では「もう1つヒントを見る」が出ない"):
        tool.expect(ctx.pages["single"], "ヒントが1つの問題が、手元のビルドに見つかりません")
        page = ctx.open(ctx.pages["single"])
        page.locator(".hints details.hint > summary").click()
        tool.expect(page.locator(".hints summary").count() == 1, "開閉が2つあります")
        tool.expect("もう1つヒントを見る" not in page.inner_text(".hints"), "「もう1つヒントを見る」が出ています")
