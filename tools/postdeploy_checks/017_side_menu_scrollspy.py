"""変更ごとの確認：トップでは、左のメニューの選択が、見ている部分に合わせて動く（2026-12）。"""

NAME = "左のメニューの選択がスクロールで動く"

ORDER = ["ホーム", "模試", "アルゴリズム", "読み方ガイド"]
# 今選ばれている項目（名前と aria-current の値）。2フレーム待って、描き直しのあとを読む
NOW = """() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done(
    Array.from(document.querySelectorAll('.side-nav a[data-nav][aria-current]'),
               a => a.textContent.trim() + ':' + a.getAttribute('aria-current'))))))"""
# 選択が変わるたびに記録する（移動の途中でほかの項目が光らないことの確認）
WATCH = """() => { window.seen = [];
    new MutationObserver(changes => changes.forEach(c => { if (c.target.hasAttribute('aria-current'))
        window.seen.push(c.target.textContent.trim()); }))
    .observe(document.querySelector('.side-nav'), { subtree: true, attributeFilter: ['aria-current'] }); }"""
BOTTOM = "document.documentElement.scrollHeight - innerHeight"


def wanted(name):
    return [f"{name}:{'page' if name == 'ホーム' else 'location'}"]


def check(ctx):
    def opened(path, width, height):
        page = ctx.open(path, width=width)
        page.set_viewport_size({"width": width, "height": height})
        page.wait_for_timeout(200)
        return page

    def walk(page, ys):
        """ys の順にスクロールして、選択の移り変わり（続けて同じものは1つ）を返す。"""
        found = []
        for y in ys:
            page.evaluate("y => window.scrollTo(0, y)", y)
            now = page.evaluate(NOW)
            tool.expect(len(now) == 1, f"y={y} で選択が1つではありません: {now}")
            if not found or found[-1] != now[0]:
                found.append(now[0])
        return found

    with ctx.item("左と上のメニューが、トップページと同じ並び"):
        page = ctx.open("/", width=1440)
        side = [t.strip() for t in page.locator(".side-nav a[data-nav]").all_inner_texts()]
        top = [t.strip() for t in page.locator(".site-header nav a").all_text_contents()]
        tool.expect(side == ORDER + ["会員"], f"左の並びが違います: {side}")
        tool.expect(top == ORDER[1:] + ["会員"], f"上の並びが違います: {top}")

    for width in (1024, 1440):
        for height in (700, 900, 1400):
            with ctx.item(f"{width}×{height}：上から下、下から上へ、順番どおりに1つずつ変わる"):
                page = opened("/", width, height)
                bottom = page.evaluate(BOTTOM)
                history = page.evaluate("history.length")
                down = list(range(0, bottom, 10)) + [bottom]
                order = [wanted(name)[0] for name in ORDER]
                tool.expect(walk(page, down) == order, f"下へ: {walk(page, [0] + down)}")
                tool.expect(walk(page, down[::-1]) == order[::-1], f"上へ: {walk(page, [bottom] + down[::-1])}")
                tool.expect(page.evaluate("[location.hash, history.length]") == ["", history],
                            "スクロールでアドレスか履歴が変わりました")

            with ctx.item(f"{width}×{height}：「アルゴリズム」を押すと、すぐ選ばれ、上へ戻ると順に変わる"):
                page = opened("/", width, height)
                page.evaluate(WATCH)
                page.locator('.side-nav a[data-nav="algo"]').click()
                page.wait_for_timeout(300)
                tool.expect(page.evaluate(NOW) == wanted("アルゴリズム"), f"選択が違います: {page.evaluate(NOW)}")
                seen = page.evaluate("window.seen")
                tool.expect(seen == ["アルゴリズム"], f"途中でほかの項目が光りました: {seen}")
                up = list(range(page.evaluate("scrollY"), 0, -10)) + [0]
                order = [wanted(name)[0] for name in ORDER[2::-1]]
                tool.expect(walk(page, up) == order, f"上へ: {walk(page, up)}")

            with ctx.item(f"{width}×{height}：/#algorithms で開くと、アルゴリズムから順に戻れる"):
                page = opened("/#algorithms", width, height)
                tool.expect(page.evaluate(NOW) == wanted("アルゴリズム"), f"選択が違います: {page.evaluate(NOW)}")
                up = list(range(page.evaluate("scrollY"), 0, -10)) + [0]
                order = [wanted(name)[0] for name in ORDER[2::-1]]
                tool.expect(walk(page, up) == order, f"上へ: {walk(page, up)}")

    with ctx.item("画面が高くて全部見えるときは、ホームのまま"):
        page = opened("/", 1440, 3000)
        tool.expect(page.evaluate(NOW) == wanted("ホーム"), f"選択が違います: {page.evaluate(NOW)}")

    with ctx.item("トップ以外のメニューの選択は、スクロールしても変わらない"):
        page = opened(ctx.pages["guide"], 1440, 700)
        before = page.evaluate(NOW)
        page.evaluate("window.scrollTo(0, 100000)")
        tool.expect(before == ["読み方ガイド:page"] and page.evaluate(NOW) == before,
                    f"選択が違います: {before} → {page.evaluate(NOW)}")
