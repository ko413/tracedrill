"""変更ごとの確認：比較の記号と末尾への追加を、公式の書き方にした（2026-12）。"""

NAME = "比較の記号と末尾への追加の書き方"

#: 直した題材（比較の記号、末尾への追加）
TOPICS = ("binary-search-001", "bubble-pass-001", "merge-sorted-001", "matrix-rowsum-001")


def check(ctx):
    for topic in TOPICS:
        with ctx.item(f"{topic} の問題ページのコードに、半角の < > と「の末尾に」がない"):
            page = ctx.open(f"/algo/{topic}/", width=390)
            paths = sorted(set(page.locator(f"a[href*='/q/{topic}/']").evaluate_all(
                "els => els.map(e => new URL(e.href).pathname.match(/\\/q\\/.*$/)[0])")))
            tool.expect(paths, "問題ページへのリンクがありません")
            wrong = []
            for path in paths:
                code = ctx.open(path, width=390).locator("table.giji-code").all_text_contents()
                tool.expect(code, f"コードがありません: {path}")
                if any("<" in text or ">" in text or "の末尾に" in text for text in code):
                    wrong.append(path)
            tool.expect(not wrong, f"直っていないページがあります: {wrong}")
