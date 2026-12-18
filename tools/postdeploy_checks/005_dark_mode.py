"""変更ごとの確認：機器の設定に合わせて、ライトとダークが自動で切り替わる（2026-12）。"""

NAME = "ダークモード"

# style.css の :root と同じ値（地・カード・プログラムの地）。色を変えたらここも直す
LIGHT = {"body": "rgb(255, 255, 255)", "code": "rgb(245, 247, 250)"}
DARK = {"body": "rgb(17, 24, 39)", "code": "rgb(13, 20, 32)"}


def colors(page):
    return page.evaluate("""() => ({
        body: getComputedStyle(document.body).backgroundColor,
        code: getComputedStyle(document.querySelector('.giji-code')).backgroundColor,
        text: getComputedStyle(document.body).color})""")


def check(ctx):
    with ctx.item("ダークモード：機器の設定で、地の色とプログラムの地の色が変わる（切替ボタンはない）"):
        page = ctx.open(ctx.pages["problem"], width=390)
        tool.expect(page.locator('meta[name="color-scheme"][content="light dark"]').count() == 1,
                    'meta color-scheme（light dark）がありません')
        page.emulate_media(color_scheme="light")
        light = colors(page)
        tool.expect(light["body"] == LIGHT["body"] and light["code"] == LIGHT["code"], f"ライトの色が違います：{light}")
        page.emulate_media(color_scheme="dark")
        dark = colors(page)
        tool.expect(dark["body"] == DARK["body"] and dark["code"] == DARK["code"], f"ダークの色が違います：{dark}")
        tool.expect(dark["text"] != light["text"], "ダークで文字の色が変わっていません")
        tool.expect(page.locator("[data-theme-toggle], .theme-toggle").count() == 0, "切替ボタンは置かない決まりです")
