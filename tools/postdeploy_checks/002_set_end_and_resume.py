"""変更ごとの確認：セットの最後からの行き先と、トップの「ここから始める／続きから」（2026-12）。"""

import json
import re

NAME = "セットの最後とトップのボタン"


def check(ctx):
    home = (ctx.site / "index.html").read_text(encoding="utf-8")
    route = json.loads(re.search(r'id="route-data">(.*?)</script>', home, re.S).group(1))
    (first, count), following = route[0], route[1][0]
    button = """() => { const a = document.getElementById('resume-link');
                        return [a.textContent, a.getAttribute('href').replace(/^.*(?=\\/q\\/)/, '')]; }"""

    with ctx.item("記録がないと「ここから始める」で、キーボードで最初の問題へ進める"):
        page = ctx.open("/")
        tool.expect(page.evaluate(button) == ["ここから始める", f"/q/{first}/01/"],
                    f"ボタンが違います: {page.evaluate(button)}")
        page.locator("#resume-link").press("Enter")
        page.wait_for_url(f"**/q/{first}/01/")

    with ctx.item("記録があると「続きから」で、次の問題を指す"):
        page = ctx.open("/")
        page.evaluate("id => localStorage.setItem('drill-progress', JSON.stringify({[id]: {r: 'ok', t: 1}}))",
                      f"{first}/01")
        page.reload()
        tool.expect(page.evaluate(button) == ["続きから", f"/q/{first}/02/"],
                    f"ボタンが違います: {page.evaluate(button)}")
    if ctx.page:
        ctx.overflow("トップ（続きから）")

    with ctx.item("セットの最後の問題から、次のセットへ進める"):
        page = ctx.open(f"/q/{first}/{count:02d}/")
        sections = page.locator(".question[data-kind=practice]")
        for index in range(sections.count()):
            section = sections.nth(index)
            section.locator("input[type=radio]").first.check()
            section.locator(".answer-button").click()
        link = page.locator("#mode-practice .next-near a")
        tool.expect(link.get_attribute("href").endswith(f"/q/{following}/01/"),
                    f"行き先が違います: {link.get_attribute('href')}")
        link.press("Enter")
        page.wait_for_url(f"**/q/{following}/01/")
    if ctx.page:
        ctx.overflow("次のセットの最初の問題")
