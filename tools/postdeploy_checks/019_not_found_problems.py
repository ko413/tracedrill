"""変更ごとの確認：探索の3題材の「見つからない」場合を含む 31〜40 番（2026-12）。"""

NAME = "探索の31〜40番（見つからない場合）"

TOPICS = ("linear-search-001", "binary-search-001", "substring-search-001")


def check(ctx):
    for topic in TOPICS:
        # 問題数は、手元のビルドから数える（足した問題は、最後の10問）
        last = len(list((ctx.site / "q" / topic).glob("*/index.html")))
        with ctx.item(f"{topic}：解説のリンクから「見つからない」問題が開き、戻り値の正解が 0"):
            page = ctx.open(f"/algo/{topic}/", width=360)
            page.get_by_role("link", name="見つからない場合の問題を解く").click()
            page.wait_for_url(f"**/q/{topic}/*/")
            text = page.locator("#mode-practice").text_content()
            tool.expect("戻り値はどれか" in text, "戻り値を聞く設問がありません")
            tool.expect("正解：ア　0" in text, "戻り値の正解が 0 ではありません")
            title = page.title() + page.locator("h1").inner_text()
            tool.expect("見つからない" not in title, "題名・見出しに「見つからない」が出ています")

        with ctx.item(f"{topic}：足した問題の手前から次へ進め、最後の問題の次はない"):
            before = last - 10
            page = ctx.open(f"/q/{topic}/{before:02d}/", width=360)
            tool.expect(page.locator(f"a[href$='/q/{topic}/{before + 1:02d}/']").count(), "次の問題へのリンクがありません")
            page = ctx.open(f"/q/{topic}/{last:02d}/", width=360)
            tool.expect(not page.locator(f"a[href$='/q/{topic}/{last + 1:02d}/']").count(), "最後の先へのリンクがあります")
