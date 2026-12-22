"""機能をまたぐ動きのテスト（教材だけのタイマー・1件ずつの記録・番号つきへの変更・削除・GitHub からの読み込み直し）。
外部には一切つながない:  python tests/e2e_together.py
"""
import functools, http.server, threading
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/"
with sync_playwright() as pw:
    br = pw.chromium.launch(); c = br.new_context(viewport={"width": 390, "height": 844}, service_workers="block"); c.set_default_timeout(5000)
    c.route("**/*", lambda r: r.continue_() if r.request.url.startswith(URL) else r.abort())
    p = c.new_page(); errs = []; p.on("pageerror", lambda e: errs.append(str(e))); p.on("dialog", lambda d: d.accept()); p.goto(URL + "index.html")
    ev = lambda js, a=None: p.evaluate(js, a)
    ev("""()=>{ db=emptyDb(); db.subjects=[{id:'m',name:'数学',slot:0},{id:'e',name:'英語',slot:1}]; save(); renderAll(); }""")
    # 検索せずに、番号を使わない教材を追加 → その画面で計る
    p.click('#tabs [data-tab="books"]'); p.click('[data-act="addBook"]'); p.click('[data-act="bookManual"]')
    ev("()=>{ const i=[...document.querySelectorAll('#form .fields input')].find(x=>x.type==='text'); i.value='過去問'; }")
    p.click('#form .qbtns .btn >> nth=1'); p.click('[data-f="ok"]')
    assert ev("db.books.length===1 && db.books[0].noq===1 && db.books[0].name==='過去問'"), ev("JSON.stringify(db.books)")
    p.click('#book .noqgo'); ev("db.running.start -= 600000"); assert ev("db.running.book===db.books[0].id")
    # 計っている途中で番号つきに変えても、タイマーは止まらず、時間も消えない
    ev("()=>{ const b=db.books[0]; delete b.noq; b.count=3; b.prefix='q'; save(); renderAll(); }")
    assert ev("!!db.running && document.querySelectorAll('#bList .tile').length===3")
    p.click('#bList [data-act="startFree"]'); assert ev("!db.running && db.log.length===1 && db.log[0].book===db.books[0].id && !db.log[0].q")
    # 問題を計る → 一覧で消す → 問題の時間も教材ごとの時間も戻る
    ev("()=>{ const b=db.books[0]; startQ(b,0,'q1'); db.running.start-=300000; stopRun(); save(); bookId=null; tab='log'; renderAll(); }")
    assert "15分" in p.inner_text('.btimes .sum') and ev("db.log[1].r===0")
    p.click('[data-act="openRecs"] >> nth=0'); assert p.locator('#recs [data-act="editRec"]').count() == 2
    p.click('#recs [data-act="editRec"][data-i="1"]'); p.click('#form .fdel')
    assert ev("db.log.length===1 && db.books[0].rounds[0].items.q1.t < 1000")
    # 一覧で教材なしに変える → 教材ごとの一覧も変わる
    p.click('#recs [data-act="editRec"]'); p.select_option('#form [data-i="1"]', ''); p.click('[data-f="ok"]')
    p.click('[data-act="closeRecs"]'); assert "教材なし" in p.inner_text('.btimes') and "過去問" not in p.inner_text('.btimes')
    # 計っている教材を消しても、時間は科目に残る
    ev("()=>{ startFree('m', db.books[0].id); db.running.start-=120000; db.books=[]; renderAll(); stopRun(); save(); tab='home'; renderAll(); }")
    assert ev("db.log.length===2 && db.log[1].sub==='m' && !('book' in db.log[1])")
    assert "NaN" not in ev("mdReport()") and not errs, errs
    br.close()
srv.shutdown(); print("together ok")
