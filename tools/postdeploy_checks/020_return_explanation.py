"""変更ごとの確認：戻り値の解説は、返していない変数を「戻り値になる」と書かない（2026-12）。"""

NAME = "戻り値の解説"


def check(ctx):
    # 問題数の少ない手元のビルド（テスト）には 04 がないので、あるときに確かめる
    if (ctx.site / "q" / "bracket-match-001" / "04").is_dir():
        with ctx.item("かっこの対応 04：0 を返す解説に top を出さない（練習形式・本番形式）"):
            page = ctx.open("/q/bracket-match-001/04/", width=390)
            for mode in ("practice", "exam"):
                text = page.locator(f"#mode-{mode}").text_content()
                tool.expect("23行目で 0 を返します。" in text, f"{mode}：解説の文がありません")
                tool.expect("戻り値になる top" not in text, f"{mode}：top の説明が残っています")

    with ctx.item("二分探索の解説ページの例題：戻り値の解説が middle の変化になっている"):
        page = ctx.open("/algo/binary-search-001/", width=390)
        text = page.locator("main").text_content()
        tool.expect("戻り値になる middle は、" in text, "middle の説明がありません")
        tool.expect("戻り値になる low" not in text, "low の説明が残っています")
