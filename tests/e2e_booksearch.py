"""教材の検索・表紙・「番号を使わない教材」のテスト。本の API と GitHub は全部ここで模擬する（本物にはつながない）。

    python tests/e2e_booksearch.py              # 失敗すると AssertionError で止まる
    python tests/e2e_booksearch.py --shots DIR  # DIR に画面を保存（幅 390px、ライトとダーク）
"""
import functools, http.server, json, sys, threading, time
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/index.html"

# ---- 模擬の本の API ----
H = {"access-control-allow-origin": "*"}
XSS = '<img src=x onerror="window.pwned=1">見本'
GOOD, NOIMG, BROKEN = "9784000000017", "9784000000024", "9784000000031"   # 架空の本（検査数字だけ正しい）
def svg(w, h, c="#3a7"): return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}"><rect width="100%" height="100%" fill="{c}"/></svg>'
def ndl_item(t, isbn="", vol="", au="見本太郎 著"):
    e = lambda s: s.replace("&", "&amp;").replace("<", "&lt;")
    i = f'<dc:identifier xsi:type="dcndl:ISBN">{isbn[:3]}-{isbn[3:]}</dc:identifier>' if isbn else ""
    return f"<item><title>{e(t)}</title><dc:creator>{e(au)}</dc:creator><dcndl:volume>{vol}</dcndl:volume><dc:publisher>見本出版</dc:publisher><dc:date>2024</dc:date>{i}</item>"
def ndl_xml(*items):
    return ('<?xml version="1.0" encoding="UTF-8"?><rss xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcndl="http://ndl.go.jp/dcndl/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><channel>' + "".join(items) + "</channel></rss>")
calls = []; ndl_mode = {"v": "ok"}; held = []; img_refs = []
def ndl(route):
    q = {k: v[0] for k, v in parse_qs(urlparse(route.request.url).query).items()}; calls.append(("ndl", q))
    m = ndl_mode["v"]
    if m == "busy": return route.fulfill(status=429, body="too many", headers=H)
    if m == "busy1": ndl_mode["v"] = "ok"; return route.fulfill(status=429, body="too many", headers=H)
    if m == "hold": return held.append(route)
    if m == "html": return route.fulfill(status=200, body="<html><br>maintenance", headers=H)
    if q.get("title") == "なし" or q.get("isbn") == "9784000000000": return route.fulfill(status=200, body=ndl_xml(), headers=H)
    route.fulfill(status=200, headers=H, body=ndl_xml(ndl_item("よみがなだけ合う本"), ndl_item("見本 数学ノート : 基礎", GOOD, "1"), ndl_item("見本 画像なし", NOIMG),
                                                      ndl_item("見本 こわれた画像", BROKEN), ndl_item(XSS, "", "", XSS)))
def apple(route):
    q = parse_qs(urlparse(route.request.url).query)["term"][0]; calls.append(("apple", q))
    if q == "なし": return route.fulfill(status=200, body='{"results":[]}', headers=H)
    route.fulfill(status=200, headers=H, body=json.dumps({"results": [
        {"trackName": "見本 電子の本", "artistName": "電子花子", "artworkUrl100": "http://is1-ssl.mzstatic.com/a/100x100bb.jpg"},
        {"trackName": "ぜんぜん関係ない本", "artistName": "だれか", "artworkUrl100": "https://is1-ssl.mzstatic.com/b/100x100bb.jpg"},
        {"trackName": "見本 あぶない表紙", "artistName": "x", "artworkUrl100": "javascript:alert(1)"}]}))
def openbd(route):
    i = parse_qs(urlparse(route.request.url).query)["isbn"][0]; calls.append(("openbd", i))
    body = [{"summary": {"title": "見本 openBD の本", "volume": "", "author": "見本次郎／著", "publisher": "見本社", "cover": ""}}] if i == GOOD else [None]
    route.fulfill(status=200, body=json.dumps(body), headers=H)
def gbook(route):
    img_refs.append(route.request.headers.get("referer")); u = route.request.url
    if BROKEN in u: return route.fulfill(status=500, body="x")
    w = (57, 80) if NOIMG in u else (128, 182)
    route.fulfill(status=200, content_type="image/svg+xml", body=svg(*w))

def wait(p, js):
    try: p.wait_for_function(js, timeout=6000)
    except Exception: raise AssertionError(js + " → " + p.evaluate("(document.querySelector('.smsg')||{}).textContent || ''"))
def shot(p, name):
    if not SHOTS: return
    SHOTS.mkdir(parents=True, exist_ok=True)
    for c in ("light", "dark"):
        p.emulate_media(color_scheme=c); p.wait_for_timeout(250); p.screenshot(path=str(SHOTS / f"{name}-{c}.png"))
    p.emulate_media(color_scheme="light")

SEED = {"v": 2, "exams": [], "subjects": [{"id": "ma", "name": "数学", "slot": 0}, {"id": "en", "name": "英語", "slot": 1}], "running": None, "goalMin": 0, "updatedAt": 1, "backupAt": None,
    "books": [{"id": "old", "subjectId": "ma", "name": "前からある問題集", "count": 10, "prefix": "s", "parts": {}, "target": "", "cur": 0, "rounds": [{"name": "1回目", "items": {"s1": {"t": 60000, "m": "o", "at": 1}}}]}],
    "log": [{"d": int(time.time() * 1000) - 60000, "ms": 60000, "sub": "ma", "book": "old", "q": "s1"}]}

with sync_playwright() as pw:
    br = pw.chromium.launch()
    c = br.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
    leaks = []
    def other(route):
        if not route.request.url.startswith("http://127.0.0.1"): leaks.append(route.request.url); return route.abort()
        route.continue_()
    c.route("**/*", other)
    c.route("https://api.github.com/**", lambda r: r.fulfill(status=401, body="{}", headers=H))
    c.route("https://ndlsearch.ndl.go.jp/**", ndl); c.route("https://itunes.apple.com/**", apple); c.route("https://api.openbd.jp/**", openbd)
    c.route("https://books.google.com/**", gbook)
    c.route("https://*.mzstatic.com/**", lambda r: r.fulfill(status=200, content_type="image/svg+xml", body=svg(140, 200, "#a55")))
    p = c.new_page(); errs = []; p.on("pageerror", lambda e: errs.append(str(e))); ev = p.evaluate
    p.goto(URL); ev("d=>localStorage.setItem('s48-check-v1', JSON.stringify(d))", SEED); p.reload()
    ev("SEARCH.retry = 100")
    p.click('#tabs [data-tab="books"]')
    assert "1/10 問" in p.inner_text(".book") and p.locator(".book .cover").count() == 1, "表紙のない前からの教材もそのまま出る"
    # どれも null になる / 直せる
    assert ev("[toIsbn('4046019263'), toIsbn('４－０４－６０１９２６－３'), toIsbn('441080331X'), toIsbn('ISBN978-4-04-601926-4'), toIsbn('4046019264'), toIsbn('システム英単語'), toIsbn('1900')]") == \
        ["9784046019264", "9784046019264", "9784410803314", "9784046019264", "", None, None]
    assert ev("['http://books.google.com/x','http://example.com/a.jpg','javascript:alert(1)','data:image/png;base64,AA','//x/y',null,'https://a.example/i.jpg'].map(coverUrl)") == \
        ["https://books.google.com/x", "", "", "", "", "", "https://a.example/i.jpg"]
    assert ev("coverHtml(null) + coverHtml({cover:'https://a.example/\"><script>'})").count("<script") == 0

    assert ev("['霜, 康司','霜康司, 刀祢雅彦','関正生 著','Meads, Leo'].map(cleanAuthor)") == ['霜康司', '霜康司, 刀祢雅彦', '関正生', 'Meads, Leo']

    # 1. 名前で検索（ボタンを押すまで検索しない）
    res = "#form .sitem"
    p.click('[data-act="addBook"]'); p.fill(".sq", "見本"); p.wait_for_timeout(200); assert not calls, "打つだけでは検索しない"
    p.click(".sgo"); wait(p, "document.querySelector('.smsg').textContent.startsWith('7 件')")
    titles = p.locator(res + " b").all_text_contents()
    assert "ぜんぜん関係ない本" not in titles and XSS in titles and titles[-1] == "よみがなだけ合う本", titles
    assert "見本 数学ノート : 基礎 1" in titles and "見本太郎 ・ 見本出版 ・ 2024" in p.inner_text("#form .sres")
    wait(p, "badCovers.size === 2"); assert not ev("window.pwned") and p.locator("#form .sres img[src=x]").count() == 0
    p.wait_for_timeout(200)
    assert p.locator(res, has_text="画像なし").locator("img").count() == 0 and p.locator(res, has_text="数学ノート").locator("img").count() == 1, "「画像なし」の絵は出さない"
    assert all(r is None for r in img_refs), img_refs
    assert ev("document.documentElement.scrollWidth") <= 390
    assert p.locator('[data-act="bookManual"]').evaluate("e=>{ const r=e.getBoundingClientRect(); return document.elementFromPoint(r.x+20, r.y+20) === e; }"), "結果が長くても「自分で入力」がいつも見える"
    shot(p, "search")

    # 2. 選んで、番号を使う教材として追加
    p.click(res + ":has-text('数学ノート')")
    assert ev("$('#form input[data-i=\"1\"]').value") == "見本 数学ノート 1", "副題は名前に入れない"
    p.wait_for_timeout(150); shot(p, "form")
    p.fill('#form input[data-i="3"]', "20"); p.click('[data-f="ok"]')
    b = ev("B(bookId)"); assert b["count"] == 20 and b["isbn"] == GOOD and b["author"] == "見本太郎" and b["cover"].startswith("https://books.google.com/") and "noq" not in b, b
    num = b["id"]; p.click('[data-act="closeBook"]')

    # 3. XSS の本を、番号を使わない教材として追加
    p.click('[data-act="addBook"]'); p.fill(".sq", "見本"); p.click(".sgo"); wait(p, "document.querySelectorAll('#form .sitem').length === 7")
    p.locator(res, has_text="onerror").click(); p.click('.qmode [data-n="1"]')
    assert not p.locator('#form input[data-i="2"]').is_visible() and not p.locator('#form input[type=date]').is_visible()
    shot(p, "form-noq"); p.click('[data-f="ok"]')
    b = ev("db.books.at(-1)"); nid = b.pop("id")
    assert b == {"subjectId": "ma", "name": XSS, "noq": 1, "count": 0, "prefix": "", "parts": {}, "target": "", "cur": 0, "rounds": [{"name": "1周目", "items": {}}], "author": XSS}, b
    ev("id=>{ db.log.push({d:Date.now()-5e6, ms:5400000, sub:'ma', book:id}); bookId=null; save(); renderAll(); }", nid)
    row = p.locator(f'.book[data-id="{nid}"]'); assert "1時間30分" in row.inner_text() and row.locator(".meter").count() == 0
    assert "NaN" not in p.inner_text("#v-books") and not ev("window.pwned")
    assert [round(x) for x in ev("[...document.querySelectorAll('.book .cover')].map(e=>e.offsetWidth*1000+e.offsetHeight)")] == [46064] * 3, "表紙の大きさはいつも同じ"
    img = p.locator(".book .cover img").first; assert img.get_attribute("loading") == "lazy" and img.get_attribute("referrerpolicy") == "no-referrer"
    shot(p, "books")

    # 4. 番号を使わない → 使う → 使わない（記録がないうちは行き来できる。勉強時間は消えない）
    log = ev("JSON.stringify(db.log)")
    def edit(id): ev("id=>{ bookId=id; renderAll(); ACT.editBook(); }", id)
    edit(nid); p.click('.qmode [data-n=""]'); assert ev("$('#form input[data-i=\"3\"]').value") == "48"
    p.fill('#form input[data-i="3"]', "30"); p.click('[data-f="ok"]')
    assert ev("[B(bookId).noq ?? null, B(bookId).count, unitIds(B(bookId)).length]") == [None, 30, 30]
    edit(nid); p.click('.qmode [data-n="1"]'); p.click('[data-f="ok"]'); assert ev("[B(bookId).noq, B(bookId).count]") == [1, 0] and ev("JSON.stringify(db.log)") == log

    # 5. 問題の記録がある教材: 番号なしには変えられない・表紙だけ変えても記録はそのまま
    before = ev("JSON.stringify([B('old').rounds, db.log])")
    edit("old"); p.click('.qmode [data-n="1"]'); assert "変えられません" in p.inner_text("#toast") and p.locator('#form input[data-i="2"]').is_visible()
    p.click('[data-c="find"]'); assert ev("$('.sq').value") == "前からある問題集"
    p.fill(".sq", "見本"); p.click(".sgo"); wait(p, "document.querySelectorAll('#form .sitem').length === 7 && badCovers.size === 2")
    p.click(res + ":has-text('画像なし')"); assert "表紙の画像がありません" in p.inner_text("#toast") and p.locator(".cvfind .sitem").count() == 7
    shot(p, "edit-cover")
    p.click(res + ":has-text('電子の本')"); assert p.locator(".cvfind .sitem").count() == 0
    assert not ev("B('old').cover"), "「決定」を押すまで変わらない"
    p.click('[data-f="ok"]')
    assert ev("[B('old').cover, B('old').author, B('old').name]") == ["https://is1-ssl.mzstatic.com/a/200x200bb.jpg", "電子花子", "前からある問題集"], "http は https に直す"
    edit("old"); p.click('[data-c="off"]'); p.click('[data-f="ok"]')
    assert ev("B('old').cover ?? null") is None and ev("JSON.stringify([B('old').rounds, db.log])") == before
    ev("bookId=null; renderAll()")

    # 6. ISBN: openBD → なければ国会図書館。まちがった ISBN は検索しない
    p.click('[data-act="addBook"]'); calls.clear()
    p.fill(".sq", "９７８－４－００－０００００１－７"); p.press(".sq", "Enter"); wait(p, "document.querySelectorAll('#form .sitem').length === 1")
    assert calls == [("openbd", GOOD)]
    p.fill(".sq", "4-00-000002-X"); calls.clear(); p.click(".sgo"); assert "まちがっている" in p.inner_text(".smsg") and not calls
    p.fill(".sq", "9784000000000"); p.click(".sgo"); wait(p, "document.querySelector('.smsg').textContent.includes('見つかりませんでした')"); assert [x[0] for x in calls] == ["openbd", "ndl"]

    # 7. なし・混雑・エラー・おそい・オフライン
    def search(q): p.fill(".sq", q); p.click(".sgo")
    msg = lambda s: wait(p, f"document.querySelector('.smsg').textContent.includes('{s}')")
    search(""); msg("入れてください"); search("なし"); msg("見つかりませんでした")
    ndl_mode["v"] = "busy"; search("なし"); msg("混みあっています"); search("見本"); msg("2 件見つかりました。ただし"); shot(p, "error")
    ndl_mode["v"] = "busy1"; search("見本"); msg("7 件見つかりました")
    ndl_mode["v"] = "html"; search("なし"); msg("つながりませんでした")
    ndl_mode["v"] = "hold"; ev("SEARCH.ndl = 400"); search("なし"); msg("時間がかかりすぎた"); ev("SEARCH.ndl = 60000")
    # 前の検索の返事があとから来ても、混ざらない
    search("見本"); msg("ほかの本もさがしています"); ndl_mode["v"] = "ok"; search("なし"); msg("見つかりませんでした")
    for r in held:
        try: r.fulfill(status=200, body=ndl_xml(ndl_item("古い返事")), headers=H)
        except Exception: pass   # もう取り消されている
    p.wait_for_timeout(200); assert p.locator(res).count() == 0 and "見つかりませんでした" in p.inner_text(".smsg")
    calls.clear(); c.set_offline(True); search("見本"); msg("つながっていません"); assert not calls; c.set_offline(False)

    # 8. 検索しないで自分で入力・やめる
    p.click('[data-act="bookManual"]'); p.click('[data-f="ok"]'); assert "名前を入れて" in p.inner_text("#toast") and p.locator("#form.show").count() == 1
    p.click('.qmode [data-n="1"]'); p.fill('#form input[data-i="1"]', "単語帳"); p.select_option("#form select", "en"); p.click('[data-f="ok"]')
    assert ev("[db.books.at(-1).name, db.books.at(-1).subjectId, db.books.at(-1).noq, 'cover' in db.books.at(-1)]") == ["単語帳", "en", 1, False]
    n = ev("db.books.length"); ev("bookId=null; renderAll()"); p.click('[data-act="addBook"]'); p.click('[data-sheet="close"]')
    assert ev("db.books.length") == n and p.locator("#form.show").count() == 0
    # 保存したものを読み直しても同じ
    p.reload(); assert ev("db.books.length") == n and ev("id=>B(id).cover", num)
    assert not errs, errs; assert not leaks, leaks
    br.close()
srv.shutdown()
print("booksearch ok")
