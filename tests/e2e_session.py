"""上の勉強時間（どこでも見える・問題の時間を中に含む）のテスト: python tests/e2e_session.py [--shots フォルダ]"""
import functools, http.server, pathlib, sys, threading
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = pathlib.Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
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
    # 時計を手で進める（昼の 12 時から）
    ev("""()=>{ const D=new Date(); D.setHours(12,0,0,0); window.NOW=D.getTime(); Date.now=()=>window.NOW; }""")
    go = lambda m: ev("m=>{ NOW+=m*60000; tick(); }", m)
    def shot(n):
        if SHOTS: SHOTS.mkdir(parents=True, exist_ok=True); p.wait_for_timeout(150); p.screenshot(path=str(SHOTS / f"{n}.png"))
    # まだ何もないとき
    p.click('#sbar button'); assert "科目を登録" in p.inner_text('#form'); p.click('[data-sheet="close"]')
    ev("""()=>{ db=emptyDb(); db.subjects=[{id:'m',name:'数学',slot:0},{id:'e',name:'英語',slot:1}];
      const bk=(id,sub,name)=>({id,subjectId:sub,name,count:5,prefix:'例題',parts:{},target:'',cur:0,rounds:[{name:'1回目',items:{}}]});
      db.books=[bk('f','m','Focus Gold 数学III'),bk('g','m','青い問題集')]; save(); renderAll(); }""")
    # どの画面でも上に見えて、押せる
    top = lambda: ev("()=>{ const e=$('#sbar button').getBoundingClientRect(); return document.elementFromPoint(e.x+e.width/2,e.y+e.height/2)===$('#sbar button') }")
    for t in ("home", "books", "log", "set"): p.click(f'#tabs [data-tab="{t}"]'); assert top(), t
    p.click('#tabs [data-tab="log"]')
    # 選んではじめる
    p.click('#sbar button'); shot("pick"); p.click('#form [data-book="f"]'); go(10)
    assert p.inner_text('#sbar .t') == "10:00" and "Focus Gold" in p.inner_text('#sbar .n') and "今日 10分" in p.inner_text('#sbar .s')
    # 勉強時間の中で問題をはかる
    p.click('#sbar .l'); assert ev("bookId") == "f" and top(); p.click('.tile >> nth=0'); assert top(); p.click('#startQ'); go(5)
    assert p.inner_text('#sbar .t') == "15:00" and p.inner_text('#watch') == "5:00" and "例題1 5:00" in p.inner_text('#sbar .s'), p.inner_text('#sbar')
    shot("question"); assert not ev("[...document.querySelectorAll('#detail button')].some(e=>{const r=e.getBoundingClientRect(); return r.width && r.top<$('#sbar').getBoundingClientRect().bottom})"), "バーに隠れない"
    p.click('.dm.o'); go(2); assert p.inner_text('#sbar .t') == "17:00" and p.inner_text('#watch') == "5:00", "問題は止まり、勉強時間は続く"
    p.click('#nextQ'); p.click('#startQ'); go(3); p.click('#startQ'); go(1)
    p.click('#startQ'); go(4); p.click('[data-act="resetQ"]')      # 計測中にリセット → 問題は 0、その 4 分は勉強時間として残る
    assert ev("db.books[0].rounds[0].items['例題2'].t") == 0 and p.inner_text('#sbar .t') == "25:00"
    # 開き直しても続く
    keep = ev("NOW"); ev("save()"); p.reload(); ev("n=>{ window.NOW=n; Date.now=()=>window.NOW; renderAll(); }", keep); go(1); assert p.inner_text('#sbar .t') == "26:00"
    p.click('#sbar button'); assert ev("db.running") is None
    L = ev("db.log.filter(l=>!l.fix)"); assert sum(l["ms"] for l in L) == 26 * 60000, "二重に数えない・ぬけない"
    assert sum(l["ms"] for l in L if l.get("q") == "例題1") == 5 * 60000 and all(l["book"] == "f" for l in L)
    assert all(a["d"] + a["ms"] == b["d"] for a, b in zip(L, L[1:])), "切れ目がない"
    # 1件ずつの記録は、1 回の計測でまとまる
    p.click('#tabs [data-tab="log"]'); p.click('[data-act="openRecs"] >> nth=0'); shot("recs")
    assert p.locator('.rec.grp').count() == 1 and "26分" in p.inner_text('.rec.grp') and "12:00–12:26" in p.inner_text('.rec.grp') and p.locator('.rec.sub').count() == len(L) and top()
    p.click('.rec.sub >> nth=0'); assert "記録を直す" in p.inner_text('#form'); p.click('[data-f="cancel"]'); p.click('[data-act="closeRecs"]')
    # 止まっているときに問題を始めると勉強時間も始まる。別の教材に移ると、そちらの時計になる
    ev("()=>{ db.log=[]; ACT.openBook({id:'f'}); goQ('例題3'); }"); p.click('#startQ'); go(6); assert p.inner_text('#sbar .t') == "6:00"
    ev("()=>{ ACT.openBook({id:'g'}); goQ('例題1'); }"); p.click('#startQ'); go(2); assert p.inner_text('#sbar .t') == "2:00" and "青い問題集" in p.inner_text('#sbar .n')
    assert ev("[bookMs('f','0000','9999'),bookMs('g','0000','9999')]") == [360000, 120000]
    # 計測中の問題が消えても（小問を減らす・回の記録を消す）、勉強時間は続く
    ev("()=>{ ACT.splitTo({k:'3'}); goQ('例題1-3'); }"); p.click('#startQ'); go(1); ev("ACT.splitTo({k:'2'})"); go(1)
    assert ev("[db.running.type, bookMs('g','0000','9999')]") == ["free", 240000] and p.inner_text('#sbar .t') == "4:00"
    p.click('#sbar button'); p.click('#sbar button'); assert ev("db.running.book") == "g", "教材の画面では、その教材をはじめる"
    p.click('#sbar button'); assert ev("document.documentElement.scrollWidth") <= 390 and not errs, errs
    ev("()=>{bookId=null; tab='home'; startFree('m','f'); NOW+=3725000; renderAll()}"); shot("home")
    br.close()
srv.shutdown(); print("session ok")
