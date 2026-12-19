"""変更ごとの確認：各桁の和の余りを、公式の書き方の mod にした（2026-12）。"""

NAME = "各桁の和の余りの書き方"


def check(ctx):
    with ctx.item("問題ページに「の余り」がなく、「mod 10」がある"):
        page = ctx.open("/algo/digit-sum-001/", width=390)
        paths = sorted(set(page.locator("a[href*='/q/digit-sum-001/']").evaluate_all(
            "els => els.map(e => e.getAttribute('href').match(/\\/q\\/digit-sum-001\\/\\d+\\//)[0])")))
        tool.expect(paths, "問題ページへのリンクがありません")
        wrong = []
        for path in paths:
            text = ctx.open(path, width=390).content()
            if "の余り" in text or "mod 10" not in text:
                wrong.append(path)
        tool.expect(not wrong, f"直っていないページがあります: {wrong}")
