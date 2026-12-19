"""変更ごとの確認：トップの「今日の1問」も問題ページと同じ下からの帯にし、見出しの線を緑にした（2026-12）。"""

NAME = "トップの「今日の1問」の帯と見出し"


def check(ctx):
    with ctx.item("見出しの左の線が緑"):
        page = ctx.open("/", width=390)
        for scheme, green in (("light", "rgb(28, 154, 69)"), ("dark", "rgb(74, 222, 128)")):
            page.emulate_media(color_scheme=scheme)
            color = page.locator("#daily-label").evaluate("el => getComputedStyle(el).borderLeftColor")
            tool.expect(color == green, f"{scheme} の線の色が違います: {color}")

    for right, kind, word in ((True, "is-correct", "正解！"), (False, "is-wrong", "おしい！")):
        with ctx.item(f"答えると下から帯が出る（{word}）。「続ける」はその問題のページ"):
            page = ctx.open("/", width=390)
            item = page.evaluate("""(() => {
                const items = JSON.parse(document.getElementById('daily-data').textContent);
                return items[Math.floor((Date.now() + 9 * 3600000) / 86400000) % items.length]; })()""")
            values = page.locator("#daily-body input[type=radio]").evaluate_all("els => els.map(e => e.value)")
            value = item["answer"] if right else next(v for v in values if v != item["answer"])
            page.locator(f"#daily-body input[value='{value}']").check()
            page.locator("#daily-body .answer-button").click()
            sheet = page.locator("#lesson-sheet")
            sheet.wait_for(state="visible")
            tool.expect(kind in sheet.get_attribute("class"), "帯の色が違います")
            tool.expect(page.locator("#sheet-title").inner_text().startswith(word), "帯の見出しが違います")
            tool.expect(page.locator("#sheet-answer").inner_text().startswith("正解："), "正解が帯にありません")
            tool.expect(page.locator("#sheet-go").get_attribute("href").endswith(item["path"]), "「続ける」の行き先が違います")
            tool.expect(page.evaluate("document.activeElement.id") == "sheet-go", "焦点が「続ける」にありません")
            page.locator("#sheet-explain").click()
            tool.expect(page.locator("#daily-explain ul").is_visible(), "「解説を見る」で解説が開きません")
    if ctx.page:
        ctx.overflow("トップ（帯が出た状態）")
