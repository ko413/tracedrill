"""変更ごとの確認：表記のページの表を、項目名の列・緑の縦線・内容の列にした（2026-12）。"""

NAME = "表記のページの表"


def check(ctx):
    with ctx.item("項目名と内容のあいだに緑の縦線がある（ライト・ダーク）"):
        page = ctx.open("/tokushoho/", width=390)
        for scheme, green in (("light", "rgb(28, 154, 69)"), ("dark", "rgb(74, 222, 128)")):
            page.emulate_media(color_scheme=scheme)
            lines = page.locator("main table tr > :nth-child(2)").evaluate_all(
                "els => els.map(e => { const s = getComputedStyle(e); "
                "return [s.borderLeftStyle, s.borderLeftWidth, s.borderLeftColor].join(' '); })")
            tool.expect(lines and set(lines) == {f"solid 3px {green}"}, f"{scheme} の縦線が違います: {set(lines)}")

    with ctx.item("360pxで表が横にはみ出さず、2列のまま"):
        page = ctx.open("/tokushoho/", width=360)
        over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        tool.expect(over <= 0, f"ページが {over}px はみ出しています")
        left, right = (page.locator(f"main table tbody tr:first-child td:nth-child({n})").bounding_box() for n in (1, 2))
        tool.expect(abs(left["y"] - right["y"]) < 1 and right["x"] + right["width"] <= 360, "2列が横に並んでいません")
    if ctx.page:
        ctx.overflow("表記のページ")
