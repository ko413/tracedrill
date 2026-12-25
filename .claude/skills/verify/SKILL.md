---
name: verify
description: Use when テンプレート・処理系・build.py・問題ページ（site/）を変えたあとや、push の前に、問題の答えとページの動きが壊れていないか確かめるとき
---

# verify

手元のサイトを確かめて報告する。**公開・commit・push はしない。`problems/` は読むだけ。**
リポジトリのルートで、下の順に実行する。途中で NG が出ても最後まで実行し、直すのは報告して了承を得てから。
出力は毎回新しい一時フォルダに作る（`dist/` は触らない）。消さなくてよい。

```bash
export PYTHONDONTWRITEBYTECODE=1
PY=.venv/bin/python
WORK=$(mktemp -d); echo "$WORK"
```

シェルが分かれて変数が消える場合は、1〜4 を1回のコマンドで実行するか、表示された場所を `WORK` に入れ直す。

## 1. 保存済みの問題 JSON が変わっていないか

```bash
git status --porcelain --untracked-files=all -- problems site/members/data
git diff --name-status origin/main -- problems site/members/data
```

`M`・`D`・`R` が1行でもあれば NG。`A`・`??`（新規）は、意図した追加かを報告する。
`origin/main` は最後に取得した時点のもの（fetch はしない）。

## 2. ビルドと問題数

```bash
$PY build.py --frozen --no-ogp --out "$WORK/dist" 2>&1 | tee "$WORK/build.log"; echo "exit ${pipestatus[1]:-${PIPESTATUS[0]}}"
grep -E '^(注意|リンク切れ|エラー|\[NG\])' "$WORK/build.log" || echo "警告なし"
$PY - "$WORK/dist" <<'PY'
import sys
from pathlib import Path
sys.path[:0] = [".", "tools"]
import build
from giji.generator import load_templates
cfg = build.load_config(Path("site.yaml"))["problems"]
dist, ng, total = Path(sys.argv[1]), [], 0
templates = load_templates("templates/basic")
for t in templates:
    c = {**cfg, **t.publish}
    want = int(c["indexed"]) + int(c["extra"]) + len(t.append.get("order", ""))
    for n in range(1, want + 1):
        total += 1
        if not Path(f"problems/{t.id}/{n:02d}.json").exists():
            ng.append(f"{t.id}/{n:02d}.json がない")
        if not (dist / "q" / t.id / f"{n:02d}" / "index.html").exists():
            ng.append(f"{t.id}/{n:02d} のページがない")
extra = {p.name for p in Path("problems").iterdir() if p.is_dir()} - {t.id for t in templates}
ng += [f"problems/{name} に対応するテンプレートがない" for name in sorted(extra)]
print(f"テンプレート {len(templates)} 本、必要な問題 {total} 問、NG {len(ng)} 件", *ng[:20], sep="\n")
PY
```

## 3. 答えをインタプリタの実行結果と照合する

保存された答えを読み込んで信じるのではなく、プログラムを実行し直して比べる。
練習形式の全設問と、本番形式が対象。

```bash
cat > "$WORK/solve.py" <<'PY'
import json, os, re, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
from giji.generator import load_templates, _exec_count
from giji.interpreter import Interpreter, Options, format_value
from giji.parser import parse_program, parse_expression
from giji.errors import GijiError

templates = {t.id: t for t in load_templates("templates/basic")}
root = Path(os.environ.get("PROBLEMS", "problems"))
ng, checked = [], {"practice": 0, "exam": 0}

def run(t, source, call):
    opt = Options(array_base=t.array_base, int_div=t.int_div, max_steps=t.max_steps)
    try:
        return Interpreter(parse_program(source), opt).run(parse_expression(call) if call else None)
    except GijiError as e:
        return e

def outcome(r):
    if isinstance(r, Exception):
        return ("error", type(r).__name__)
    return (format_value(r.return_value), [format_value(v) for v in r.outputs])

def returned(r):
    if r.return_value is not None:
        return format_value(r.return_value)
    v = r.outputs if len(r.outputs) > 1 else r.outputs[0]
    return format_value(v)

def check_blank(where, t, snap, source, blanks, choices, answer):
    want = outcome(run(t, snap["source"], snap["call"]))
    for label, texts in choices.items():
        filled = source
        for blank, text in zip(blanks, texts):
            filled = filled.replace(f"［　{blank}　］", text)
        same = outcome(run(t, filled, snap["call"])) == want
        if same != (label == answer):
            ng.append(f"{where}: 選択肢 {label} は{'正解と同じ結果' if same else '正解なのに結果が違う'}")

for path in sorted(root.glob("*/[0-9]*.json")):
    snap, where = json.loads(path.read_text(encoding="utf-8")), f"{path.parent.name}/{path.name}"
    t = templates[snap["template_id"]]
    result = run(t, snap["source"], snap["call"])
    if isinstance(result, Exception):
        ng.append(f"{where}: 実行できない {result}")
        continue
    for i, q in enumerate(snap["practice"]["questions"], 1):
        checked["practice"] += 1
        at = f"{where} 設問{i}"
        choices = {c["label"]: c["text"] for c in q["choices"]}
        if choices.get(q["answer_label"]) != q["answer"]:
            ng.append(f"{at}: 正解の記号と値が合わない")
        if len(set(choices.values())) != len(choices):
            ng.append(f"{at}: 同じ選択肢がある")
        if q["type"] == "fill_blank":
            check_blank(at, t, snap, snap["practice"]["source"], ["ａ"],
                        {k: [v] for k, v in choices.items()}, q["answer_label"])
            continue
        if q["type"] == "return_value":
            got = returned(result)
        elif q["type"] == "exec_count":
            got = str(_exec_count(result, q["focus"]["line"]))
        else:
            nth = re.search(r"(\d+)回目", q["prompt"])
            var = re.search(r"変数 (\S+) の値", q["prompt"]).group(1)
            line = int(re.match(r"(\d+)行目", q["prompt"]).group(1))
            got = format_value(result.values_at(line, var)[int(nth.group(1)) - 1 if nth else 0])
        if got != q["answer"]:
            ng.append(f"{at}: 保存された答え {q['answer']} / 実行結果 {got}")
    exam = snap.get("exam")
    if not exam:
        continue
    checked["exam"] += 1
    at = f"{where} 本番形式"
    choices = {c["label"]: c["texts"] for c in exam["choices"]}
    if exam["form"] == "program_blank":
        check_blank(at, t, snap, exam["source"], exam["blanks"], choices, exam["answer_label"])
        continue
    text, got = exam["body"][-1], []
    line = next((int(n) for n in exam["markers"]), None)
    for blank in exam["blanks"]:
        before, after = text.split(f"［　{blank}　］", 1)
        clause = re.split("［　.　］", before)[-1]
        var = re.search(r"変数 (\S+) の値は$", clause)
        if clause.endswith("戻り値は"):
            got.append(returned(result))
        elif var:
            nth = re.search(r"(\d+)回目", clause)
            got.append(format_value(result.values_at(line, var.group(1))[int(nth.group(1)) - 1 if nth else 0]))
        elif after.startswith("回"):
            got.append(str(_exec_count(result, line)))
        else:
            got.append(f"（読めない記述: {clause}）")
    if choices[exam["answer_label"]] != got:
        ng.append(f"{at}: 保存された答え {choices[exam['answer_label']]} / 実行結果 {got}")

print(f"練習形式 {checked['practice']} 設問、本番形式 {checked['exam']} 問を照合、NG {len(ng)} 件", *ng[:30], sep="\n")
sys.exit(1 if ng or not checked["practice"] else 0)
PY
$PY "$WORK/solve.py"; echo "exit $?"
```

## 4. 問題ページを実際に開く

WebKit で、空欄補充のある問題とない問題を開く（対象を変えた場合は、その問題を引数に足す）。
外部への通信は止める。

```bash
cat > "$WORK/pages.py" <<'PY'
import functools, json, sys, threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

dist = Path(sys.argv[1])
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(dist)))
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_port}"

def load(i): return json.loads(Path(f"problems/{i}.json").read_text(encoding="utf-8"))
ids = sys.argv[2:]
if not ids:
    every = [f"{p.parent.name}/{p.stem}" for p in sorted(Path("problems").glob("*/[0-9]*.json"))]
    has = lambda i: any(q["type"] == "fill_blank" for q in load(i)["practice"]["questions"])
    ids = [next(i for i in every if has(i)), next(i for i in every if not has(i))]
results = []
def ok(name, cond): results.append((name, bool(cond)))

with sync_playwright() as p:
    browser = p.webkit.launch()
    def open_page(i, width=1280):
        ctx = browser.new_context(viewport={"width": width, "height": 740})
        ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
        page, errors = ctx.new_page(), []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{base}/q/{i}/")
        return page, errors
    def tap(loc):
        # 固定の帯やプログラム欄がある画面では、Playwright の click が失敗することがある。
        # 人がスクロールするように位置を変え、その場所の一番上が目的の要素になったらマウスで押す
        loc.wait_for(state="visible", timeout=5000)
        for at in (0.5, 0.7, 0.8, 0.3, 0.2):
            loc.evaluate("(e, at) => window.scrollBy({top: e.getBoundingClientRect().top - innerHeight * at, behavior: 'instant'})", at)
            loc.element_handle().wait_for_element_state("stable")
            box = loc.bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            if loc.evaluate("(e, p) => { const t = document.elementFromPoint(p[0], p[1]); return !!t && (e === t || e.contains(t) || !!(e.labels && [...e.labels].some(l => l.contains(t)))) }", [x, y]):
                loc.page.mouse.click(x, y)
                return
        raise RuntimeError(f"NG: ほかの要素に隠れていて押せない {loc.page.url} {loc}")
    def mash(loc):
        # 人の連打：同じ座標を10回押す（消えたボタンは押せない）
        page = loc.page
        box = loc.bounding_box()
        for _ in range(10):
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    def choose(section, label):
        tap(section.locator(f'input[value="{label}"]'))
        tap(section.locator(".answer-button"))
    def proceed(page):
        # 「続ける」は、下から出る帯か、画面下の解答欄のどちらかに出る
        nxt = page.locator("#sheet-next:visible, .bar-continue:visible")
        if nxt.count(): tap(nxt.first)
    for i in ids:
        snap = load(i); questions = snap["practice"]["questions"]
        for width in (1280, 360):
            for right in (True, False):
                tag = f"{i} 幅{width} {'正解' if right else '誤答'}"
                page, errors = open_page(i, width)
                for n, q in enumerate(questions):
                    s = page.locator('section[data-kind="practice"]').nth(n)
                    ok(f"{tag} 設問{n+1} 未選択では解答できない", s.locator(".answer-button").is_disabled())
                    label = q["answer_label"] if right else next(c["label"] for c in q["choices"] if c["label"] != q["answer_label"])
                    choose(s, label)
                    ok(f"{tag} 設問{n+1} 判定", ("is-correct" if right else "is-wrong") in s.get_attribute("class"))
                    ok(f"{tag} 設問{n+1} 正解の行に印", s.locator(f'label.is-answer input[value="{q["answer_label"]}"]').count() == 1)
                    if q["type"] == "fill_blank":
                        code = page.locator("#mode-practice .program").inner_text()
                        ok(f"{tag} 空欄が正解で埋まる", "［" not in code and q["answer"] in code)
                    ok(f"{tag} 設問{n+1} 横にはみ出さない", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                    proceed(page)
                ok(f"{tag} JavaScript エラーなし", not errors)
                page.context.close()
            # 連打：同じ操作を続けて10回
            page, errors = open_page(i, width)
            s = page.locator('section[data-kind="practice"]').first
            tap(s.locator(f'input[value="{questions[0]["answer_label"]}"]'))
            btn = s.locator(".answer-button")
            btn.element_handle().wait_for_element_state("stable")
            mash(btn)
            nxt = page.locator("#sheet-next:visible, .bar-continue:visible").first
            if nxt.count():
                nxt.element_handle().wait_for_element_state("stable")
                mash(nxt)
            ok(f"{i} 幅{width} 連打で判定は1つ", s.locator(".is-answer").count() == 1 and "is-correct" in s.get_attribute("class"))
            ok(f"{i} 幅{width} 連打で先の設問が解答済みにならない", page.locator('section[data-kind="practice"].answered').count() == 1)
            ok(f"{i} 幅{width} 連打で2問先が開かない",
               page.locator('section[data-kind="practice"]:not(.locked)').count() <= 2)
            ok(f"{i} 幅{width} 連打で JavaScript エラーなし", not errors)
            page.context.close()
            if snap.get("exam"):
                page, errors = open_page(i, width)
                tap(page.locator('.lesson-links button[data-mode="exam"]'))
                s = page.locator('section[data-kind="exam"]')
                choose(s, snap["exam"]["answer_label"])
                ok(f"{i} 幅{width} 本番形式の正解", "is-correct" in s.get_attribute("class"))
                ok(f"{i} 幅{width} 本番形式 はみ出し・エラーなし",
                   page.evaluate("document.documentElement.scrollWidth <= innerWidth") and not errors)
                page.context.close()
    browser.close()
bad = [n for n, good in results if not good]
print(f"対象 {ids}：{len(results)} 項目、NG {len(bad)} 件", *bad, sep="\n")
sys.exit(1 if bad else 0)
PY
$PY "$WORK/pages.py" "$WORK/dist"; echo "exit $?"
```

WebKit がないと言われたら、入れずに「4 は未確認」と報告する（入れ方：`$PY -m playwright install webkit`）。
スクリプトが途中で止まった場合も「未確認」であり、OK にしない。

## 5. 報告

次の形で書く。

| 確認 | 実行したこと | 結果（件数） |
|---|---|---|
| 1 JSON の変更 | | |
| 2 ビルド・警告・問題数 | | |
| 3 答えの照合 | | |
| 4 ページの操作 | | |

- NG：ファイル名と内容。
- **確認できなかった点**（毎回書く）：Chrome・実機、公開中のサイト（手元だけを見た。公開後は `tools/postdeploy_check.py`）、
  全ページの操作（4 は抜き出した問題だけ）、会員向けの模試、解説ページの例題と文章、ほかに飛ばしたもの。
