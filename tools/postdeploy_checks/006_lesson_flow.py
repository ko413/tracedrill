"""変更ごとの確認：問題ページ（練習形式）を、1画面に設問1つの流れにした（2026-12）。

上の帯、いまの設問だけ表示、「解答する」を下に固定、答えると下から正誤の帯、「続ける」で次へ。
"""

NAME = "問題ページの流れ（1画面に設問1つ）"

QUESTIONS = ".question[data-kind=practice]"
RED = ("rgb(168, 34, 30)", "rgb(252, 165, 165)")      # #a8221e、ダークは #fca5a5
GREEN = ("rgb(19, 114, 47)", "rgb(74, 222, 128)")     # #13722f、ダークは #4ade80


def answers(page):
    return page.evaluate("JSON.parse(document.getElementById('quiz-data').textContent).practice.map(q => q.answer)")


def pick(page, index, right, mouse=False):
    """index 番目の設問で、正しい選択肢（right が真）か、まちがいの選択肢を選ぶ。"""
    section = page.locator(QUESTIONS).nth(index)
    answer = answers(page)[index]
    values = section.locator("input[type=radio]").evaluate_all("els => els.map(e => e.value)")
    value = answer if right else next(v for v in values if v != answer)
    radio = section.locator(f"input[type=radio][value='{value}']")
    if mouse:
        radio.locator("xpath=..").click()
    else:
        radio.check()
    return section


def ring(page):
    """いま焦点のある要素の枠（outline）の色。枠がなければ "none"。"""
    return page.evaluate("""(() => { const s = getComputedStyle(document.activeElement);
        return s.outlineStyle === 'none' || parseFloat(s.outlineWidth) === 0 ? 'none' : s.outlineColor; })()""")


def check(ctx):
    with ctx.item("設問2・3の文は HTML の中にあり、hidden で隠れている。見えている設問は1つ"):
        page = ctx.open(ctx.pages["problem"], width=390)
        total = page.locator(QUESTIONS).count()
        tool.expect(total >= 2, "設問が2つ以上ありません")
        source = page.evaluate("document.documentElement.outerHTML")
        for index in range(1, total):
            section = page.locator(QUESTIONS).nth(index)
            tool.expect(section.get_attribute("hidden") is not None, f"設問{index + 1}が hidden になっていません")
            prompt = section.locator(".prompt").text_content().strip()
            tool.expect(prompt and prompt in source, f"設問{index + 1}の文が HTML の中にありません")
        tool.expect(page.locator(QUESTIONS + ":visible").count() == 1, "見えている設問が1つではありません")

    with ctx.item("上の帯：‹ が一覧へ、進み具合と「設問 1/N」。サイト全体のメニューは出ない"):
        page = ctx.open(ctx.pages["problem"], width=390)
        total = page.locator(QUESTIONS).count()
        tool.expect(page.locator("#lesson-bar").is_visible(), "上の帯がありません")
        tool.expect(page.locator("#lesson-count").inner_text().strip() == f"設問 1/{total}", "「設問 1/N」が違います")
        tool.expect("/algo/" in page.locator(".lesson-back").get_attribute("href"), "‹ の行き先が一覧ではありません")
        tool.expect(not page.locator(".site-header").is_visible(), "サイト全体のメニューが出ています")

    with ctx.item("高さ700pxでも「解答する」が見える。選ぶまでは押せず、選ぶと押せる"):
        page = ctx.open(ctx.pages["problem"], width=390)
        page.set_viewport_size({"width": 390, "height": 700})
        button = page.locator(QUESTIONS + ":visible .answer-button")
        box = button.bounding_box()
        tool.expect(button.is_visible() and box and 0 <= box["y"] and box["y"] + box["height"] <= 700,
                    f"画面の中にありません: {box}")
        tool.expect(button.is_disabled(), "選ぶ前から押せます")
        pick(page, 0, True)
        tool.expect(button.is_enabled(), "選んでも押せません")

    with ctx.item("答えると帯が出て、続けるで次の設問へ進む（不正解は赤、正解は緑）"):
        page = ctx.open(ctx.pages["problem"], width=390)
        total = page.locator(QUESTIONS).count()
        section = pick(page, 0, False, mouse=True)
        section.locator(".answer-button").click()
        sheet = page.locator("#lesson-sheet")
        sheet.wait_for(state="visible")
        tool.expect("is-wrong" in sheet.get_attribute("class") and sheet.get_attribute("role") == "status",
                    "不正解の帯（赤・role=status）になっていません")
        tool.expect(page.locator("#sheet-title").inner_text().startswith("おしい！"), "不正解の言葉が違います")
        tool.expect(page.locator("#sheet-answer").inner_text().startswith("正解："), "正解が帯にありません")
        # 答えた直後は「続ける」に焦点がある（Tab も Option＋Tab も使わない）。マウスで解答したので、枠は出ない
        tool.expect(page.evaluate("document.activeElement.id") == "sheet-next", "焦点が「続ける」にありません")
        tool.expect(ring(page) == "none", "マウスで解答したのに、焦点の枠が出ています")
        page.wait_for_timeout(400)                       # 帯がせり上がる動きが終わるのを待つ
        shown = page.locator("#lesson-sheet").bounding_box()
        tool.expect(shown["y"] + shown["height"] <= page.viewport_size["height"] + 1, "帯が画面の下に収まっていません")
        if ctx.page:
            ctx.overflow("問題（練習・不正解の帯）")
            page.set_viewport_size({"width": 390, "height": 800})
        page.keyboard.press("Enter")                     # キーボードだけで「続ける」を押す
        tool.expect(not sheet.is_visible(), "続けたのに帯が残っています")
        tool.expect(page.locator(QUESTIONS + ":visible").count() == 1
                    and page.locator(QUESTIONS).nth(1).is_visible(), "設問2に進んでいません")
        tool.expect(page.locator("#lesson-count").inner_text().strip() == f"設問 2/{total}", "「設問 2/N」になっていません")
        section = pick(page, 1, True)
        radio = section.locator("input[type=radio]:checked")
        radio.focus()
        page.keyboard.press("Space")                     # キーボードで解答する（選ぶ → 解答する を Enter）
        section.locator(".answer-button").focus()
        page.keyboard.press("Enter")
        sheet.wait_for(state="visible")
        tool.expect(page.evaluate("document.activeElement.id") == "sheet-next", "キーボードで解答したあと、焦点が「続ける」にありません")
        tool.expect(ring(page) != "none", "キーボードで解答したのに、焦点の枠が出ていません")
        tool.expect(ring(page) in GREEN, f"正解の帯の枠が濃い緑ではありません: {ring(page)}")
        tool.expect("is-correct" in sheet.get_attribute("class") and
                    page.locator("#sheet-title").inner_text().startswith("正解！"), "正解の帯（緑）になっていません")

    with ctx.item("最後の設問のあとの「続ける」は、今までの「次の問題」と同じ行き先"):
        page = ctx.open(ctx.pages["problem"], width=390)
        tool.solve_practice(page)
        goal = page.locator(".pager a.button").get_attribute("href")
        tool.expect(page.locator("#sheet-go").get_attribute("href") == goal,
                    f"行き先が違います: {page.locator('#sheet-go').get_attribute('href')}（下の「次の問題」は {goal}）")
        tool.expect(page.locator("#sheet-next").is_hidden(), "最後なのに、次の設問へ進むボタンが出ています")
        tool.expect(page.evaluate("document.activeElement.id") == "sheet-go", "最後の設問のあと、焦点が「続ける」（次の問題）にありません")

    with ctx.item("キーボードで不正解にすると、「続ける」に焦点があり、枠は濃い赤"):
        page = ctx.open(ctx.pages["problem"], width=390)
        section = pick(page, 0, False)
        section.locator("input[type=radio]:checked").focus()
        page.keyboard.press("Space")
        section.locator(".answer-button").focus()
        page.keyboard.press("Enter")
        page.locator("#lesson-sheet").wait_for(state="visible")
        tool.expect(page.evaluate("document.activeElement.id") == "sheet-next", "焦点が「続ける」にありません")
        tool.expect(ring(page) in RED, f"不正解の帯の枠が濃い赤ではありません: {ring(page)}")

    with ctx.item("本番形式では、上の帯もサイト全体のメニューも今までどおり"):
        page = ctx.open(ctx.pages["problem"] + "#exam", width=390)
        tool.expect(not page.locator("#lesson-bar").is_visible() and not page.locator("#lesson-sheet").is_visible(),
                    "本番形式に練習形式の帯が出ています")
        tool.expect(page.locator(".site-header").is_visible(), "サイト全体のメニューが消えています")
