"""読みの時間のテスト。
外部には一切つながない:  python tests/e2e_read.py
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
    ev("""()=>{ db=emptyDb(); db.subjects=[{id:'m',name:'数学',slot:0}]; db.books=[{id:'b',subjectId:'m',name:'本',count:4,prefix:'q',parts:{q2:2},target:'',cur:0,rounds:[{name:'1周目',items:{}}]}]; save(); renderAll(); ACT.openBook({id:'b'}); ACT.openQ({q:'q1'}); }""")
    I = "db.books[0].rounds[0].items"
    back = lambda: ev("()=>{ db.running.start -= 60000; db.sw.run -= 60000; }")
    assert p.is_visible('.dmarks'); p.click('#dMode [data-k="read"]'); assert not p.is_visible('.dmarks')
    p.click('#startQ'); assert ev("db.running.read===1 && !!db.sw.run"); back(); p.wait_for_timeout(300)
    assert p.inner_text('#watch').startswith('1:0') and "読み" in p.inner_text('#sbar .s')
    # 次へ: 止めずに次の読みへ。小問に分けた問題も 1 問
    p.click('#nextQ'); assert ev("db.running.q==='q2-1' && db.running.read===1 && !!db.sw.run") and p.inner_text('#dTitle').strip().startswith('q2') and '(1)' not in p.inner_text('#dTitle')
    r1 = ev(f"{I}.q1.rt"); p.wait_for_timeout(400); assert ev(f"{I}.q1.rt") == r1, "画面に映っていない前の問題は進まない"
    back(); p.click('#nextQ'); assert ev("db.running.q") == 'q3'; p.click('#stopAll'); assert ev("!db.running && !db.sw.run")
    assert ev(f"{I}.q1.rt>=60000 && {I}['q2-1'].rt>=60000 && {I}.q1.t===0 && !{I}.q1.s && !{I}.q1.m && {I}.q1.ra>0"), ev(f"JSON.stringify({I})")
    # 次は「まだ読んでいない問題」
    assert ev("nextUp().q==='q4' && nextUp().read===1")
    # 読みと解きは別々。切りかえると止まる
    ev("ACT.openQ({q:'q1'})"); rt = ev(f"{I}.q1.rt"); p.click('#startQ'); p.click('#dMode [data-k="solve"]'); assert ev("!db.running")
    rt = ev(f"{I}.q1.rt"); p.click('#startQ'); assert ev("!db.running.read"); back(); p.click('.dm.o'); assert ev(f"!db.running && {I}.q1.rt==={rt} && {I}.q1.t>=60000 && {I}.q1.m==='o'")
    assert ev("nextUp().q==='q2-1' && !nextUp().read")
    # 一覧・分析・まとめ
    p.click('[data-act="closeDetail"]'); assert p.locator('.tile .rd').count() == 3 and "読み 3/4問" in p.inner_text('#bTotal')
    p.click('[data-act="openAna"]'); a = p.inner_text('#aBody'); assert "読みと解き" in a and ev("probs(B('b'),B('b').rounds[0]).filter(x=>x.rt&&!x.m).length") == 2; p.click('[data-act="closeAna"]')
    assert "読み 1:0" in ev("mdReport()") and "NaN" not in ev("mdReport()")
    # 手で直す・リセットは、読みだけに効く
    ev("()=>{ ACT.openQ({q:'q1'}); ACT.qMode({k:'read'}); ACT.editTime(); }"); p.select_option('#tM', '5'); p.select_option('#tS', '0'); p.click('[data-act="timeOk"]'); assert ev(f"{I}.q1.rt===300000 && {I}.q1.t>=60000 && {I}.q1.t<120000")
    p.click('[data-act="resetQ"]'); assert ev(f"!('rt' in {I}.q1) && {I}.q1.t>=60000 && {I}.q1.m==='o'")
    # 読み直しても続きから。開き直しても計測は続く
    p.click('#startQ'); back(); ev("save()"); p.reload(); assert ev("db.running.read===1"); p.wait_for_timeout(400); assert ev("openQ==='q1' && qRead===true") and p.inner_text('#watch').startswith('1:0')
    # 一覧・区切りの一覧へ移ったら、問題の計測だけ止まる
    p.click('[data-act="closeDetail"]'); assert ev("!db.running && !!db.sw.run && !openQ"); r1 = ev(f"{I}.q1.rt"); p.wait_for_timeout(300); assert ev(f"{I}.q1.rt") == r1
    ev("()=>{ ACT.openQ({q:'q3'}); ACT.toggleQ(); ACT.openSw(); }"); assert ev("!!db.running"); ev("ACT.swSec({})"); assert ev("!db.running && !!db.sw.run")
    # 計測中に開き直したら、その問題の画面から始まる
    ev("()=>{ ACT.openQ({q:'q3'}); ACT.toggleQ(); }"); p.reload(); assert ev("openQ==='q3' && db.running.q==='q3'") and p.is_visible('#watch')
    # 小問のある問題で画面が縦にあふれても、「解く / 読む」はつぶれない（iPhone で見えなくなっていた）
    p.set_viewport_size({"width": 390, "height": 600}); ev("ACT.openQ({q:'q2-1'})"); assert p.locator('#dMode').bounding_box()['height'] >= 36
    # 解く / 読むを切りかえても、ボタンの位置は動かない（続けて押せるように）
    y = lambda: p.locator('#dMode').bounding_box()['y']; y0 = y(); p.click('#dMode [data-k="read"]'); y1 = y(); p.click('#dMode [data-k="solve"]'); assert y0 == y1 == y(), (y0, y1, y())
    # 読みは「記録」するたびに区切る: 1回目・2回目…。時計は今回の分。リセットはまず今回の分だけ
    p.set_viewport_size({"width": 390, "height": 844})
    ev("()=>{ db.sw=null; db.running=null; const it=B('b').rounds[0].items; delete it.q3.rt; delete it.q3.rl; save(); ACT.openQ({q:'q3'}); ACT.qMode({k:'read'}); }")
    p.click('#startQ'); back(); p.click('#stopAll'); ev("ACT.openSw()"); p.click('#swDone'); p.click('#swDone')
    assert ev(f"{I}.q3.rl.length===1 && {I}.q3.rl[0]>=60000 && {I}.q3.rl[0]==={I}.q3.rt && !db.sw"), ev(f"JSON.stringify({I}.q3)")
    ev("()=>{ ACT.openBook({id:'b'}); ACT.openQ({q:'q3'}); ACT.qMode({k:'read'}); }"); assert p.inner_text('#watch') == "0:00" and "1回目 1:0" in p.inner_text('#dWhen')
    p.click('#startQ'); back(); p.wait_for_timeout(300); assert p.inner_text('#watch').startswith('1:0') and "合計 2:0" in p.inner_text('#dWhen'), p.inner_text('#dWhen')
    p.click('#stopAll'); r1 = ev(f"{I}.q3.rl[0]"); p.click('[data-act="resetQ"]'); assert ev(f"{I}.q3.rt==={r1} && {I}.q3.rl.length===1") and p.inner_text('#watch') == "0:00"
    p.click('[data-act="resetQ"]'); assert ev(f"!('rt' in {I}.q3) && !('rl' in {I}.q3)")
    # 前の回と分けていなかった分を、手で分ける（合計 16:22 → 前の回 8:05 + 今回 8:17）
    ev(f"()=>{{ {I}.q3.rt=982000; {I}.q3.ra=Date.now(); save(); renderAll(); ACT.editTime(); }}")
    for k, v in (("tM", "8"), ("tS", "17"), ("tpM", "8"), ("tpS", "5")): p.select_option('#' + k, v)
    p.click('[data-act="timeOk"]'); assert ev(f"{I}.q3.rt===982000 && {I}.q3.rl[0]===485000") and p.inner_text('#watch') == "8:17" and "1回目 8:05" in p.inner_text('#dWhen')
    ev("ACT.qMode({k:'solve'})"); assert "読み 16:22（2 回）" in p.inner_text('#dWhen')
    # 下のタブは、どの画面でも見えて押せる。押すと重ねた画面を閉じる（計測中の問題は止め、ストップウォッチは続く）
    vis = lambda: ev("(()=>{ const e=document.querySelector('#tabs [data-tab=\\'log\\']').getBoundingClientRect(); return document.elementFromPoint(e.x+e.width/2,e.y+e.height/2).closest('#tabs')!==null })()")
    ev("()=>{ ACT.openBook({id:'b'}); ACT.openQ({q:'q1'}); ACT.toggleQ(); }"); assert vis() and p.is_visible('.lfoot [data-act="openAna"]') is not None
    ev("ACT.openSw()"); assert vis(); ev("ACT.closeSw()"); ev("ACT.openAna()"); assert vis(); ev("ACT.closeAna()")
    p.click('#tabs [data-tab="log"]'); assert ev("tab==='log' && !bookId && !openQ && !db.running && !!db.sw.run") and not p.is_visible('#detail') and not p.is_visible('#book')
    # 時計がほんの少し（数ミリ秒）長いときも、問題と同じ秒を出す（1 秒近く足さない）
    ev("()=>{ db.running=null; const T=Date.now(), b=B('b'); b.rounds[0].items.q1.t=60000; delete b.rounds[0].items.q1.tl; db.sw={ss:T-60002, sub:'m', book:'b', acc:0, run:T-60002}; tab='books'; ACT.openBook({id:'b'}); ACT.openQ({q:'q1'}); qRead=false; ACT.toggleQ(); }")
    for _ in range(3):
        d = ev("(()=>{ const b=B('b'), n=Date.now(); return [Math.floor(swMs()/1000), Math.floor(elapsedQ(b,0,'q1')/1000), db.sw.adj]; })()"); assert d[0] == d[1] and -1000 < d[2] <= 0, d; p.wait_for_timeout(350)
    ev("ACT.stopAll()")
    # 解く時間も「記録」するたびに区切る。大きい時計は今回の分、合計は別に出す。上の時計と同じ秒で動く
    ev("()=>{ db.sw=null; db.running=null; delete B('b').rounds[0].items.q4; save(); tab='books'; ACT.openBook({id:'b'}); ACT.openQ({q:'q4'}); ACT.qMode({k:'solve'}); }")
    p.click('#startQ'); back(); p.click('#stopAll'); ev("ACT.openSw()"); p.click('#swDone'); p.click('#swDone')
    assert ev(f"{I}.q4.tl.length===1 && {I}.q4.tl[0]==={I}.q4.t && {I}.q4.t>=60000 && !db.sw"), ev(f"JSON.stringify({I}.q4)")
    ev("()=>{ ACT.openBook({id:'b'}); ACT.openQ({q:'q4'}); }"); assert p.inner_text('#watch') == "0:00" and "1回目 1:0" in p.inner_text('#dWhen')
    p.click('#startQ'); back(); p.wait_for_timeout(300); assert p.inner_text('#watch').startswith('1:0') and "合計 2:0" in p.inner_text('#dWhen') and p.inner_text('#watch') == ev("fmt(swMs())"), (p.inner_text('#watch'), ev("fmt(swMs())"))
    p.click('#stopAll'); t1 = ev(f"{I}.q4.tl[0]"); p.click('[data-act="resetQ"]'); assert ev(f"{I}.q4.t==={t1}") and p.inner_text('#watch') == "0:00"
    ev(f"()=>{{ {I}.q4.t=2097000; delete {I}.q4.tl; save(); renderAll(); ACT.editTime(); }}")
    for k, v in (("tM", "14"), ("tS", "0"), ("tpM", "20"), ("tpS", "57")): p.select_option('#' + k, v)
    p.click('[data-act="timeOk"]'); assert ev(f"{I}.q4.t===2097000 && {I}.q4.tl[0]===1257000") and p.inner_text('#watch') == "14:00" and "合計 34:57" in p.inner_text('#dWhen')
    # 印も解いた回ごとに残す: 1回目 × → 記録 → 2回目 ○。数えるのはいちばん新しい印。今回の印を消すと前の回の印に戻る
    ev("()=>{ db.sw=null; db.running=null; delete B('b').rounds[0].items.q3; save(); tab='books'; ACT.openBook({id:'b'}); ACT.openQ({q:'q3'}); ACT.qMode({k:'solve'}); }")
    p.click('#startQ'); back(); p.click('.dm.x'); ev("ACT.openSw()"); p.click('#swDone'); p.click('#swDone')
    assert ev(f"JSON.stringify([{I}.q3.ml, {I}.q3.m, {I}.q3.mc])") == '[["x"],"x",1]', ev(f"JSON.stringify({I}.q3)")
    ev("()=>{ ACT.openBook({id:'b'}); ACT.openQ({q:'q3'}); }"); assert "1回目 × 1:0" in p.inner_text('#dWhen') and p.locator('.dm.on').count() == 0, p.inner_text('#dWhen')
    p.click('.dm.o'); assert ev(f"{I}.q3.m==='o' && !{I}.q3.mc") and "今回 ○" in p.inner_text('#dWhen') and p.locator('.dm.o.on').count() == 1 and ev("probs(B('b'),B('b').rounds[0]).find(x=>x.base==='q3')?.m ?? 'o'") == 'o'
    p.click('.dm.o'); assert ev(f"{I}.q3.m==='x' && {I}.q3.mc===1") and "今回" not in p.inner_text('#dWhen') and p.locator('.dm.on').count() == 0
    # 回ごとの時間・印などは「詳細」を押したときだけ出る
    assert not p.is_visible('#dWhen'); p.click('#dMore'); assert p.is_visible('#dWhen') and "1回目" in p.inner_text('#dWhen'); p.click('#dMore'); assert not p.is_visible('#dWhen')
    assert not errs, errs
    br.close()
srv.shutdown(); print("read ok")
