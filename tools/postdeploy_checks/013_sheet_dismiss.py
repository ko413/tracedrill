"""変更ごとの確認：答えたあとの帯を閉じられる（2026-12）。

問題ページ（練習形式）と、トップの「今日の1問」。閉じ方は × ・帯の外・Esc の3つ。
閉じたあとも、選んだ選択肢と正解の色は残り、「続ける」で先へ進める。
"""

NAME = "答えたあとの帯を閉じる"

WAYS = (("×", "close"), ("帯の外", "outside"), ("Esc", "escape"))
FIRST = "#mode-practice .question[data-kind=practice]"


def close_sheet(page, way):
    if way == "close":
        box = page.locator("#sheet-close").bounding_box()
        tool.expect(box and box["width"] >= 44 and box["height"] >= 44, f"× が小さすぎます: {box}")
        tool.expect(page.locator("#sheet-close").get_attribute("aria-label") == "閉じる", "× に aria-label「閉じる」がありません")
        page.locator("#sheet-close").click()
    elif way == "outside":
        page.mouse.click(20, 100)
    else:
        page.keyboard.press("Escape")
    page.locator("#lesson-sheet").wait_for(state="hidden")


def check(ctx):
    for label, way in WAYS:
        with ctx.item(f"問題ページ：{label}で帯が閉じ、固定ボタンが「続ける」になる。色は残り、選び直せない"):
            page = ctx.open(ctx.pages["problem"], width=390)
            section = page.locator(FIRST).first
            section.locator("input[type=radio]").first.check(force=True)
            section.locator(".answer-button").click()
            page.locator("#lesson-sheet").wait_for(state="visible")
            tool.expect(page.evaluate("document.activeElement.id") == "sheet-next", "答えた直後の焦点が「続ける」にありません")
            tool.expect(section.locator("label.is-answer").count() == 1, "正解の色が付いていません")
            url = page.url
            if way == "outside":
                # 覆いが下のリンクを受け止める：帯の外にある ‹（一覧へ戻る）を押しても、1回目は移動しない
                box = page.locator(".lesson-back").bounding_box()
                page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                page.locator("#lesson-sheet").wait_for(state="hidden")
                tool.expect(page.url == url, "帯の外を押した1回で、下のリンクが反応しました")
            else:
                close_sheet(page, way)
            tool.expect(section.locator("label.is-answer").count() == 1, "閉じたあとに正解の色が消えました")
            tool.expect(section.locator("input[type=radio]").first.is_disabled(), "閉じたあとに選び直せます")
            button = section.locator(".bar-continue")
            tool.expect(button.is_visible() and button.inner_text() == "続ける", "固定ボタンが「続ける」になっていません")
            tool.expect(not section.locator(".answer-button").is_visible(), "「解答する」が残っています")
            box = button.bounding_box()
            tool.expect(box["y"] > 600 and box["y"] + box["height"] <= 800, f"「続ける」が画面の下に固定されていません: {box}")
            tool.expect(page.locator(".lesson-back").is_visible(), "‹（一覧へ戻る）がありません")
            if page.locator("#sheet-next").count() and page.locator(".question[data-kind=practice]").count() > 1:
                button.click()
                tool.expect(section.is_hidden(), "「続ける」で次の設問へ進みません")
                tool.expect(page.locator("#lesson-sheet").is_hidden(), "次の設問で帯が残っています")
                tool.expect(page.locator(".bar-continue:visible").count() == 0, "次の設問で「続ける」が残っています")
        if ctx.page and way == "close":
            ctx.overflow("問題ページ（帯を閉じたあと）")

    for label, way in WAYS:
        with ctx.item(f"トップの今日の1問：{label}で帯が閉じ、「続ける」（その問題のページ）と解説が残る"):
            page = ctx.open("/", width=390)
            page.locator("#daily-body input[type=radio]").first.check(force=True)
            page.locator("#daily-body .answer-button").click()
            page.locator("#lesson-sheet").wait_for(state="visible")
            sheet_href = page.locator("#sheet-go").get_attribute("href")
            tool.expect(page.evaluate("document.activeElement.id") == "sheet-go", "答えた直後の焦点が「続ける」にありません")
            url = page.url
            if way == "outside":
                page.mouse.click(20, 100)
                page.locator("#lesson-sheet").wait_for(state="hidden")
                tool.expect(page.url == url, "帯の外を押した1回で、下のリンクが反応しました")
            else:
                close_sheet(page, way)
            tool.expect(page.locator("#daily-body label.is-answer").count() == 1, "閉じたあとに正解の色が消えました")
            tool.expect(page.locator("#daily-body input[type=radio]").first.is_disabled(), "閉じたあとに選び直せます")
            more = page.locator("#daily-continue")
            tool.expect(more.is_visible() and more.inner_text() == "続ける", "「続ける」が残っていません")
            tool.expect(more.get_attribute("href") == sheet_href, "「続ける」の行き先が帯と違います")
            tool.expect(page.locator("#daily-explain summary").is_visible(), "解説をたどれません")
    if ctx.page:
        ctx.overflow("トップ（帯を閉じたあと）")
