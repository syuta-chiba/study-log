"""1件ずつの記録（一覧・直す・消す・手で追加）のテスト。GitHub にはつながない（api.github.com は止める）。

    python tests/e2e_loglist.py                  # 失敗すると AssertionError で止まる
    python tests/e2e_loglist.py --shots <フォルダ>  # 画面を保存（明るい・暗い）

データはすべて作り物。
"""
import functools, http.server, sys, threading, time
from datetime import datetime, timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
T0 = time.time()

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/index.html"

today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
day = lambda n: (today - timedelta(days=n)).strftime("%Y-%m-%d")
at = lambda n, h, m=0, s=0: int((today - timedelta(days=n) + timedelta(hours=h, minutes=m, seconds=s)).timestamp() * 1000)
MIN = 60000

def base():
    """科目 2・教材 3（two = 回が 2 つ）。log は 1 日前から前の日付"""
    return {"v": 2, "exams": [], "goalMin": 0, "weekGoals": [], "updatedAt": 1, "backupAt": None, "running": None,
        "subjects": [{"id": "ma", "name": "数学", "slot": 0}, {"id": "en", "name": "英語", "slot": 1}],
        "books": [
            {"id": "one", "subjectId": "ma", "name": "例題集 <A> & 微分", "count": 30, "prefix": "s", "parts": {}, "target": "", "cur": 0,
             "secs": [{"id": "x", "name": "2章", "from": 11, "to": 20, "lp": "例題", "ls": 101}],
             "rounds": [{"name": "1回目", "items": {"s1": {"t": 30 * MIN, "m": "o", "s": at(2, 10), "at": at(2, 11)}, "s12": {"t": 10 * MIN, "m": "x", "s": at(1, 9), "at": at(1, 9, 10)}}}]},
            {"id": "two", "subjectId": "ma", "name": "計算ドリル", "count": 10, "prefix": "", "parts": {}, "target": "", "cur": 1,
             "rounds": [{"name": "1回目", "items": {"3": {"t": 5 * MIN, "m": "t"}}}, {"name": "2回目", "items": {"3": {"t": 8 * MIN, "m": "o"}}}]},
            {"id": "tan", "subjectId": "en", "name": "英単語帳", "count": 0, "noq": 1, "prefix": "", "parts": {}, "target": "", "cur": 0, "rounds": [{"name": "1回目", "items": {}}]}],
        "log": [
            {"d": at(2, 10), "ms": 20 * MIN, "sub": "ma", "book": "one", "q": "s1"},                  # 0: r がない（回は 1 つ）
            {"d": at(2, 11), "ms": 10 * MIN, "sub": "ma", "book": "one", "q": "s1", "r": 0},          # 1
            {"d": at(1, 9), "ms": 10 * MIN, "sub": "ma", "book": "one", "q": "s12", "r": 0},          # 2
            {"d": at(1, 14), "ms": 5 * MIN, "sub": "ma", "book": "two", "q": "3"},                    # 3: r がなく、どの回か分からない
            {"d": at(1, 15), "ms": 8 * MIN, "sub": "ma", "book": "two", "q": "3", "r": 1},            # 4
            {"d": at(1, 12), "ms": 45 * MIN, "sub": "en", "manual": 1},                               # 5: 時刻なし
            {"d": at(1, 20), "ms": 25 * MIN + 7000, "sub": "en", "book": "tan"},                      # 6
            {"d": at(1, 21), "ms": 15 * MIN, "sub": "en", "book": "gone", "q": "5"},                  # 7: 教材は削除ずみ
            {"d": at(2, 10, 30), "ms": -4 * MIN, "sub": "ma", "book": "one", "q": "s2", "r": 0, "fix": 1}]}  # 8

with sync_playwright() as pw:
    br = pw.chromium.launch()
    def device(d, scheme="light"):
        c = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme); c.route("https://api.github.com/**", lambda r: r.abort())
        p = c.new_page(); p.errs = []; p.on("pageerror", lambda e: p.errs.append(str(e))); p.dialogs = []
        p.on("dialog", lambda g: (p.dialogs.append(g.message), g.accept(p.answer) if p.answer else g.accept())); p.answer = None
        p.goto(URL); load(p, d); return p
    def load(p, d):
        p.evaluate("d=>{ localStorage.clear(); localStorage.setItem('s48-check-v1', JSON.stringify(d)); }", d); p.reload(); p.click('#tabs [data-tab="log"]')
    ev = lambda p, js, *a: p.evaluate(js, *a)
    total = lambda p: ev(p, "db.log.reduce((a,l)=>a+l.ms,0)") // 1000
    T = lambda p, b, r, q: ev(p, "([b,r,q])=>(B(b).rounds[r].items[q]||{}).t", [b, r, q])
    isopen = lambda p: ev(p, "$('#form').classList.contains('show')")
    row = lambda p, i: p.click(f'.rec[data-i="{i}"]')
    ok = lambda p: p.click('#form [data-f="ok"]')
    def fill(p, i, v): p.fill(f'#form input[data-i="{i}"]', v)
    def pick(p, i, v): p.select_option(f'#form select[data-i="{i}"]', v)
    def shot(p, name):
        if SHOTS: SHOTS.mkdir(parents=True, exist_ok=True); p.wait_for_timeout(250); p.screenshot(path=str(SHOTS / f"{name}.png"))

    # 1. 一覧
    p = device(base()); before = total(p)
    p.click('#v-log [data-act="openRecs"] >> nth=0'); assert ev(p, "$('#recs').classList.contains('show')")
    assert p.locator('.recday').count() == 2 and p.locator('.rec').count() == 9
    assert ev(p, "[...document.querySelectorAll('.rec')].map(e=>+e.dataset.i)") == [7, 6, 4, 3, 5, 2, 1, 8, 0], "新しい順"
    assert "合計 1時間48分" in p.inner_text('.recday >> nth=0') and "合計 26分" in p.inner_text('.recday >> nth=1')
    r2 = p.inner_text('.rec[data-i="2"]'); assert "09:00–09:10" in r2 and "例題集 <A> & 微分" in r2 and "例題102" in r2 and "10分" in r2, r2
    r5 = p.inner_text('.rec[data-i="5"]'); assert "手入力" in r5 and "12:00" not in r5 and "英語" in r5
    r7 = p.inner_text('.rec[data-i="7"]'); assert "英語" in r7 and "gone" not in r7, "削除した教材は科目の名前で出す"
    r8 = p.inner_text('.rec[data-i="8"]'); assert "時間の直し" in r8 and "−4分" in r8
    shot(p, "list-light")
    # 直しの行は見るだけ
    row(p, 8); assert "ここでは変えられません" in p.inner_text('#form') and p.locator('#form input, #form select').count() == 0; shot(p, "fix-light"); p.click('[data-sheet="close"]')
    # 日別の日をタップすると、その日から出る
    p.click('[data-act="closeRecs"]'); p.click('table.days tr[data-k] >> nth=1')
    assert p.get_attribute('.recday >> nth=0', 'data-k') == day(2); p.click('[data-act="newerRecs"]'); assert p.locator('.recday').count() == 2

    # 2. 問題の記録: 長さを変えると、その回の問題の時間も同じだけ変わる。直しの行は増えない・印は変わらない
    n = ev(p, "db.log.length"); row(p, 0)     # r がなくても回が 1 つなら 1 回目
    assert p.locator('#form select').count() == 3, "科目と教材は変えられない"
    shot(p, "edit-q-light"); pick(p, 3, "25"); ok(p)
    assert T(p, "one", 0, "s1") == 35 * MIN and ev(p, "db.log[0].ms") == 25 * MIN and ev(p, "db.log.length") == n and total(p) == before + 300
    assert ev(p, "B('one').rounds[0].items.s1.m") == "o" and ev(p, "db.log[0].d") == at(2, 10)
    row(p, 0); fill(p, 0, day(3)); fill(p, 1, "08:15"); ok(p)
    assert ev(p, "db.log[0].d") == at(3, 8, 15) and T(p, "one", 0, "s1") == 35 * MIN, "日時だけなら問題の時間は同じ"
    # 消す → 元に戻す → 消す
    row(p, 1); p.click('#form [data-f="del"]'); assert "10分" in p.dialogs[-1]
    assert T(p, "one", 0, "s1") == 25 * MIN and ev(p, "db.log.length") == n - 1 and total(p) == before + 300 - 600; shot(p, "undo-light")
    p.click('[data-act="undoRec"]'); assert T(p, "one", 0, "s1") == 35 * MIN and ev(p, "db.log.length") == n and total(p) == before + 300
    row(p, 1); p.click('#form [data-f="del"]'); ev(p, "()=>{ db.goalMin=60; db.updatedAt=0; save(); db.updatedAt++; }"); p.click('[data-act="undoRec"]')
    assert ev(p, "db.log.length") == n - 1 and ev(p, "db.goalMin") == 60, "あとから変わっていたら戻さない"
    # どの回か分からない行: 問題の時間はそのまま、そう書いてある
    load(p, base()); p.click('#v-log [data-act="openRecs"] >> nth=0')
    row(p, 3); assert "どの回の記録か分からない" in p.inner_text('#form'); p.click('#form [data-f="del"]')
    assert T(p, "two", 0, "3") == 5 * MIN and T(p, "two", 1, "3") == 8 * MIN and total(p) == before - 300
    row(p, 3); assert "2回目" in p.inner_text('#form'); pick(p, 3, "2"); ok(p); assert T(p, "two", 1, "3") == 2 * MIN and T(p, "two", 0, "3") == 5 * MIN

    # 3. 問題なしの記録: 科目・教材・日時・長さ
    load(p, base()); p.click('#v-log [data-act="openRecs"] >> nth=0'); row(p, 6); shot(p, "edit-free-light")
    assert ev(p, "$('#form [data-i=\"1\"]').value") == "tan"; pick(p, 0, "ma")
    assert ev(p, "[...$('#form [data-i=\"1\"]').options].map(o=>o.value)") == ["", "one", "two"], "教材は科目に合わせて変わる"
    pick(p, 1, "two"); ok(p); l = ev(p, "db.log[6]"); assert l == {"d": at(1, 20), "ms": 25 * MIN + 7000, "sub": "ma", "book": "two"}, l
    row(p, 6); pick(p, 1, ""); ok(p); assert "book" not in ev(p, "db.log[6]")
    row(p, 7); pick(p, 1, "tan"); ok(p); l = ev(p, "db.log[7]"); assert l["book"] == "tan" and "q" not in l, "別の教材に付け替えたら、古い問題の番号は外す"
    row(p, 5); assert ev(p, "$('#form [data-i=\"3\"]').value") == ""; fill(p, 3, "18:30"); ok(p)
    assert ev(p, "db.log[5].hm") == 1 and "18:30–19:15" in p.inner_text('.rec[data-i="5"]')
    row(p, 5); fill(p, 3, ""); ok(p); assert "手入力" in p.inner_text('.rec[data-i="5"]') and "hm" not in ev(p, "db.log[5]")
    # おかしい入力ではシートを閉じない
    keep = ev(p, "JSON.stringify(db.log)"); row(p, 6)
    fill(p, 2, (today + timedelta(days=1)).strftime("%Y-%m-%d")); ok(p); assert isopen(p), "先の日付"
    fill(p, 2, day(1)); fill(p, 3, ""); ok(p); assert isopen(p), "時刻が空"
    fill(p, 3, "10:00"); [pick(p, i, "0") for i in (4, 5, 6)]; ok(p); assert isopen(p), "0 分"
    pick(p, 4, "24"); pick(p, 5, "1"); ok(p); assert isopen(p), "24 時間をこえる"
    p.click('#form [data-f="cancel"]'); assert ev(p, "JSON.stringify(db.log)") == keep

    # 4. リセット・手直しのあと / 小問 / 回の削除でも、記録と問題の時間がずれない
    ev(p, "()=>{ db.log=[]; const b=B('one'); b.rounds[0].items={}; bookId='one'; openQ='s5'; }")
    run = lambda m: ev(p, "m=>{ const b=B(bookId); startQ(b,b.cur,openQ); db.running.start-=m*60000; stopRun(); }", m)
    qsum = lambda: ev(p, "db.log.filter(l=>l.q&&l.r>=0).reduce((a,l)=>a+l.ms,0)") // 1000
    t5 = lambda q="s5": (T(p, bookid(), ev(p, "B(bookId).cur"), q) or 0) // 1000
    bookid = lambda: ev(p, "bookId")
    delete = lambda i: ev(p, "i=>{ const l=db.log[i]; recShift(l,-l.ms); db.log=db.log.filter(x=>x!==l); save(); }", i)
    run(5); assert ev(p, "db.log[0].r") == 0; ev(p, "ACT.resetQ()"); run(3); assert t5() == 180
    delete(0); assert t5() == 180 and ev(p, "db.log.length") == 1 and qsum() == 180, "リセットずみの分を消しても、今の時間は減らない"
    ev(p, "setQTime(60)"); delete(0); assert t5() == 0 and qsum() == 0, "手で減らしたあとに元の記録を消しても、マイナスにならない"
    ev(p, "()=>{ db.log=[]; ACT.splitTo({k:'1'}); }"); run(4); ev(p, "ACT.splitTo({k:'3'})"); assert t5("s5-1") == 240
    delete(0); assert t5("s5-1") == 0, "分ける前の記録は (1) につながる"
    ev(p, "openQ='s5-3'"); run(2); ev(p, "ACT.splitTo({k:'2'})"); assert ev(p, "db.log[0].r") == -1
    p.answer = "2回目"; ev(p, "()=>{ db.log=[{d:Date.now()-9e6,ms:60000,sub:'ma',book:'one',q:'s7'}]; B('one').rounds[0].items={s7:{t:60000,m:'o'}}; openQ='s7'; ACT.newRound(); }")
    assert ev(p, "db.log[0].r") == 0, "回を足す前に、前の記録の回を決める"
    run(2); ev(p, "ACT.newRound()"); run(3); assert ev(p, "db.log.map(l=>l.r)") == [0, 1, 2]
    p.answer = "3"; ev(p, "()=>{ B('one').cur=1; ACT.roundMenu(); }"); assert ev(p, "db.log.map(l=>l.r)") == [0, -1, 1]
    delete(1); assert T(p, "one", 0, "s7") == 60000 and T(p, "one", 1, "s7") // 1000 == 180
    delete(1); assert T(p, "one", 1, "s7") == 0 and T(p, "one", 0, "s7") == 60000
    p.answer = "2"; ev(p, "ACT.roundMenu()"); assert ev(p, "db.log[0].r") == -1, "回の記録を消したら切りはなす"
    p.answer = None

    # 5. 手で追加
    load(p, base()); p.click('#v-log [data-act="addManual"]'); shot(p, "add-light")
    fill(p, 3, "0"); ok(p); assert isopen(p); fill(p, 3, "あ"); ok(p); assert isopen(p); fill(p, 2, "25"); fill(p, 3, "0"); ok(p); assert isopen(p)
    fill(p, 2, "1"); fill(p, 3, "２０"); fill(p, 1, day(0)); fill(p, 5, "23:59"); ok(p); assert isopen(p), "今より先"
    pick(p, 0, "en"); pick(p, 4, "tan"); fill(p, 1, day(1)); fill(p, 5, "07:05"); ok(p)
    assert ev(p, "db.log.at(-1)") == {"d": at(1, 7, 5), "ms": 80 * MIN, "sub": "en", "book": "tan", "manual": 1, "hm": 1}
    p.click('#v-log [data-act="addManual"]'); fill(p, 1, day(1)); ok(p); assert ev(p, "db.log.at(-1)") == {"d": at(1, 12), "ms": 30 * MIN, "sub": "ma", "manual": 1}
    assert total(p) == before + 110 * 60

    # 6. 1500 件
    big = base(); big["log"] = [{"d": at(1 + i // 10, 8 + i % 10, i % 50), "ms": (5 + i % 30) * MIN, "sub": "ma" if i % 3 else "en", **({"book": "one", "q": "s1", "r": 0} if i % 3 else {})} for i in range(1500)]
    big["books"][0]["rounds"][0]["items"]["s1"]["t"] = sum(l["ms"] for l in big["log"] if "q" in l); t1 = big["books"][0]["rounds"][0]["items"]["s1"]["t"]
    load(p, big); tot = total(p); assert tot == sum(l["ms"] for l in big["log"]) // 1000
    p.click('#v-log [data-act="openRecs"] >> nth=0'); assert p.locator('.rec').count() == 100
    ms = ev(p, "()=>{ const a=performance.now(); recSig=null; renderRecs(); return performance.now()-a; }"); assert ms < 500, ms
    p.click('[data-act="olderRecs"]'); assert p.locator('.rec').count() == 200 and "残り 1300 件" in p.inner_text('[data-act="olderRecs"]')
    ev(p, "()=>{ $('#recs').scrollTop=3000; window.mark=$('#recList').firstElementChild; startFree('en'); save(); renderAll(); window.mark=$('#recList').firstElementChild; }"); p.wait_for_timeout(700)
    ev(p, "renderAll()"); assert ev(p, "window.mark.isConnected && $('#recs').scrollTop") == 3000, "計測中も作り直さない・位置が残る"
    ev(p, "()=>{ db.running=null; save(); renderAll(); }"); assert ev(p, "$('#recs').scrollTop") == 3000
    i = ev(p, "+[...document.querySelectorAll('.rec')].find(e=>e.getBoundingClientRect().top>300 && db.log[e.dataset.i].q).dataset.i"); x = ev(p, "i=>db.log[i].ms", i)
    row(p, i); p.click('#form [data-f="del"]'); assert ev(p, "$('#recs').scrollTop") == 3000 and total(p) == tot - x // 1000 and T(p, "one", 0, "s1") == t1 - x
    assert ev(p, "sumObj(Object.fromEntries(Object.entries(studyByDay()).map(([k,o])=>[k,sumObj(o)])))") == tot * 1000 - x, "日別の合計とも合う"
    p.click('[data-act="undoRec"]'); assert total(p) == tot and T(p, "one", 0, "s1") == t1
    # 古い日から開いて、新しいほうへ戻る（見ている所は動かない）
    p.click('[data-act="closeRecs"]'); p.click(f'table.days tr[data-k="{day(100)}"]'); assert p.get_attribute('.recday >> nth=0', 'data-k') == day(100) and p.locator('.rec').count() == 100
    pos = f"$('.recday[data-k=\"{day(101)}\"]').getBoundingClientRect().top"; y = ev(p, pos); p.click('[data-act="newerRecs"]'); y2 = ev(p, pos)
    assert p.get_attribute('.recday >> nth=0', 'data-k') == day(90) and p.locator('.rec').count() == 200 and abs(y - y2) < 60, (y, y2)
    p.reload(); assert total(p) == tot and ev(p, "$('#recs').classList.contains('show')") is False

    # 7. 暗い画面（写真用）
    q = device(base(), "dark"); shot(q, "log-dark-top"); q.locator('table.days').scroll_into_view_if_needed(); shot(q, "log-dark")
    q.click('#v-log [data-act="openRecs"] >> nth=0'); shot(q, "list-dark"); q.click('.rec[data-i="6"]'); shot(q, "edit-free-dark"); q.click('#form [data-f="cancel"]')
    q.click('.rec[data-i="2"]'); shot(q, "edit-q-dark"); q.click('#form [data-f="del"]'); shot(q, "undo-dark"); q.click('#recs [data-act="addManual"]'); shot(q, "add-dark")
    for z in (p, q): assert not z.errs, z.errs
    br.close()
srv.shutdown()
print(f"all ok ({time.time() - T0:.1f}s)")
