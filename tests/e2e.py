"""ブラウザで動かして確かめるテスト。GitHub は本物を使わず、ここで模擬する（本物のトークンは使わない）。

    python tests/e2e.py            # 失敗すると AssertionError で止まる
    python tests/e2e.py --shots    # /tmp/study-*.png に画面を保存

必要なもの: Python の playwright（chromium）。リポジトリ直下を http で配信して開く。
"""
import base64, json, re, sys, threading, time, functools, http.server
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = "--shots" in sys.argv
NOW = int(time.time() * 1000); D = 86400000

# ---- リポジトリを配信 ----
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
handler = functools.partial(Quiet, directory=str(ROOT))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/index.html"

# ---- 模擬 GitHub（contents API） ----
TOKEN = "github_pat_TEST"
files = {}; writes = [0]
def gh(route):
    req = route.request; h = {"access-control-allow-origin": "*", "content-type": "application/json"}
    if req.headers.get("authorization") != "Bearer " + TOKEN:
        return route.fulfill(status=401, body='{"message":"Bad credentials"}', headers=h)
    m = re.search(r"/contents/([^?]+)", req.url)
    if not m: return route.fulfill(status=200, body='{"full_name":"x/study-data"}', headers=h)
    path = m.group(1); f = files.get(path)
    if req.method == "GET":
        if not f: return route.fulfill(status=404, body='{"message":"Not Found"}', headers=h)
        return route.fulfill(status=200, body=json.dumps({"sha": f[0], "content": base64.b64encode(f[1].encode()).decode()}), headers=h)
    body = json.loads(req.post_data)
    if f and body.get("sha") != f[0]: return route.fulfill(status=409, body='{"message":"conflict"}', headers=h)
    writes[0] += 1; files[path] = (f"sha{writes[0]}", base64.b64decode(body["content"]).decode())
    return route.fulfill(status=200, body=json.dumps({"content": {"sha": files[path][0]}}), headers=h)

# 前の版（s1〜s48 だけのアプリ）の記録
V1 = {"cur": 0, "parts": {"s4": 2}, "rounds": [{"name": "1回目", "running": None, "items": {
    "s1": {"t": 267000, "m": "t", "at": NOW - D}, "s2": {"t": 430000, "m": "o", "at": NOW - D},
    "s4-1": {"t": 766000, "m": "t", "at": NOW}, "s5": {"t": 2524000, "m": "x", "at": NOW}}}]}

def shot(p, name):
    if SHOTS: p.screenshot(path=f"/tmp/study-{name}.png", full_page=True)

with sync_playwright() as pw:
    br = pw.chromium.launch()
    def device():
        c = br.new_context(viewport={"width": 390, "height": 844}); c.route("https://api.github.com/**", gh)
        p = c.new_page(); errs = []
        p.on("pageerror", lambda e: errs.append(str(e))); p.errs = errs
        p.goto(URL); return p
    ev = lambda p, js, arg=None: p.evaluate(js, arg) if arg is not None else p.evaluate(js)

    # 1. 前の版の記録を引き継ぐ
    p = device(); ev(p, "d=>{localStorage.clear(); localStorage.setItem('s48-check-v1', JSON.stringify(d))}", V1); p.reload()
    assert ev(p, "db.v") == 2 and ev(p, "db.books[0].name") == "s1〜s48"
    assert ev(p, "unitIds(db.books[0]).length") == 49, "s4 が (1)(2) に分かれている"
    assert ev(p, "bookSummary(db.books[0]).n") == 48, "小問に分けても 1 問として数える"
    assert ev(p, "bookSummary(db.books[0]).done") == 3, "s4 は (2) がまだなので済みに入れない（s1 s2 s5）"
    assert ev(p, "probs(db.books[0], db.books[0].rounds[0]).find(x=>x.q==='s4').m") is None
    assert ev(p, "db.log.length") == 4, "問題の時間から勉強時間の記録を作る"
    shot(p, "home")

    # 2. 科目・教材・締切
    p.click('#tabs [data-tab="set"]'); p.click('#v-set [data-act="addSubjects"]')
    assert ev(p, "db.subjects.length") == 6
    p.click('#tabs [data-tab="books"]'); p.click('.book'); p.click('[data-act="editBook"]')
    p.select_option('#form select', ev(p, "db.subjects.find(s=>s.name==='数学').id"))
    p.fill('#form input[type=date]', time.strftime('%Y-%m-%d', time.localtime(time.time() + 20 * 86400)))
    p.click('[data-f="ok"]')
    assert ev(p, "S(db.books[0].subjectId).name") == "数学"
    assert all(ev(p, "db.log.map(l=>S(l.sub).name)")[i] == "数学" for i in range(4)), "教材の科目を変えると勉強時間も付け替える"

    # 3. 問題のストップウォッチと ○×△
    p.click('.tile[data-q="s6"]'); p.click('#startQ'); p.wait_for_timeout(1200)
    assert ev(p, "db.running.q") == "s6"
    p.click('.dm.o'); assert ev(p, "db.running") is None and ev(p, "!!db.sw.run && swMs() >= item(B(bookId), B(bookId).cur, 's6').t"), "印を付けたら問題は止まる。教材の時計は続く"
    it = ev(p, "db.books[0].rounds[0].items.s6"); assert it["m"] == "o" and it["t"] >= 1000 and it["at"]
    p.click('[data-act="resetQ"]'); assert ev(p, "db.books[0].rounds[0].items.s6.t") == 0
    # 小問に分ける → (1) に移る
    p.click('#dSplit'); p.click('#form [data-act="splitTo"][data-k="3"]')
    assert ev(p, "openQ") == "s6-1" and ev(p, "db.books[0].rounds[0].items['s6-1'].m") == "o"
    assert not ev(p, "$('#form').classList.contains('show')"), "選んだらシートが閉じる"
    # 小問の合計が上に出る（(1) に 1:30 を足すと合計も変わる）
    assert not ev(p, "$('#dSum').hidden") and "(3) までの合計" in ev(p, "$('#dSum').textContent")
    p.evaluate("db.books[0].rounds[0].items['s6-2'] = {t:90000, m:null}; renderAll()")
    assert ev(p, "$('#dSum b').textContent") == ev(p, "fmt(90000 + db.books[0].rounds[0].items['s6-1'].t + 0)")
    shot(p, "split")
    # 分けない に戻す・また 3 つに
    p.once("dialog", lambda d: d.accept()); p.click('#dSplit'); p.click('#form [data-act="splitTo"][data-k="1"]')
    assert ev(p, "openQ") == "s6" and ev(p, "$('#dSum').hidden")
    p.click('#dSplit'); shot(p, "splitsheet"); p.click('#form [data-act="splitTo"][data-k="3"]'); assert ev(p, "openQ") == "s6-1"
    # 計測中に別の問題に移ったら、前の問題は止まる（二重に進まない）
    p.click('#startQ'); p.wait_for_timeout(1100); assert ev(p, "db.running.q") == "s6-1"
    p.click('.part[data-q="s6-2"]'); assert ev(p, "db.running") is None, "小問を切り替えたら止まる"
    assert ev(p, "db.books[0].rounds[0].items['s6-1'].t") >= 1000 and ev(p, "openQ") == "s6-2"
    p.click('#startQ'); p.click('[data-act="nextQ"]'); assert ev(p, "db.running") is None and ev(p, "openQ") == "s6-3", "次へで止まる"
    p.click('#startQ'); p.click('[data-act="closeDetail"]'); assert ev(p, "!db.running && !!db.sw.run"), "一覧に戻ったら問題だけ止まる（ストップウォッチは続く）"
    ev(p, "ACT.openQ({q:'s6-3'})"); p.click('#startQ'); ev(p, "ACT.openQ({q:'s6-3'})"); assert ev(p, "db.running.q") == "s6-3" and ev(p, "openQ") == "s6-3", "計測中の問題を開き直しても止めない"
    p.click('[data-act="closeDetail"]'); p.click('.tile[data-q="s7"]')
    assert ev(p, "db.running") is None and ev(p, "openQ") == "s7", "一覧から別の問題を開いたら止まる"
    # 時間を手で直す（時間・分・秒を選ぶ。: は打たない）
    p.click('#watch'); assert ev(p, "!!$('#tM')")
    p.select_option('#tM', '3'); p.select_option('#tS', '25'); p.click('[data-act="timeOk"]')
    assert ev(p, "db.books[0].rounds[0].items.s7.t") == 205000 and ev(p, "$('#watch').textContent") == "3:25"
    assert ev(p, "db.log.length") == 4, "問題の時間は、勉強時間に入れない"
    p.click('#watch'); assert ev(p, "$('#tM').value") == "3" and ev(p, "$('#tS').value") == "25"
    shot(p, "timepick"); p.click('[data-sheet="close"]'); assert ev(p, "db.books[0].rounds[0].items.s7.t") == 205000
    p.click('#watch'); p.click('[data-act="timeZero"]'); assert ev(p, "db.books[0].rounds[0].items.s7.t") == 0
    # メモ（小問ごと・打つと保存・一覧に印）
    p.click('[data-act="closeDetail"]'); p.click('.tile[data-q^="s6"]'); p.click('.part[data-q="s6-2"]'); p.fill('#dMemo', '符号ミス'); assert ev(p, "db.books[0].memo['s6-2']") == "符号ミス"
    assert "符号ミス" in ev(p, "localStorage.getItem('s48-check-v1')")
    p.click('.part[data-q="s6-1"]'); assert ev(p, "$('#dMemo').value") == ""
    p.click('.part[data-q="s6-2"]'); assert ev(p, "$('#dMemo').value") == "符号ミス"
    p.click('[data-act="closeDetail"]'); assert ev(p, "!!document.querySelector('.tile[data-q^=\"s6\"] .memo')")
    shot(p, "book")
    p.click('[data-act="openAna"]'); shot(p, "ana")
    # 分析: △ = 計算ミス、× = 知識。見通し・単元（弱い順）・解き直す問題
    r = p.evaluate('''()=>{ const keep = JSON.stringify(db), bid = bookId, b = B(bid), no = firstNo(b), q = n => b.prefix + (no + n), M = 60000;
      b.parts = {}; b.cur = 0; b.rounds = [{name:'1周目', items:{}}, {name:'2周目', items:{}}]; b.secs = [{id:'A', name:'たんげんA', from:no, to:no + 1}, {id:'B', name:'たんげんB', from:no + 2, to:no + 3}];
      const I = b.rounds[0].items, at = Date.now(); I[q(0)] = {m:'o', t:5*M, at}; I[q(1)] = {m:'t', t:10*M, at}; I[q(2)] = {m:'x', t:20*M, at}; I[q(3)] = {m:'o', t:16*M, at};
      renderAll(); const s = anaStat(probs(b, b.rounds[0])), txt = document.querySelector('#aBody').innerText, sec = [...document.querySelectorAll('.asec td:first-child')].map(e => e.textContent), kinds = redoList(b).map(x => x.kind + x.q);
      b.rounds[1].items[q(2)] = {m:'o', t:3*M, at}; const after = redoList(b).map(x => x.kind + x.q); renderAll();
      document.querySelector('[data-act="redoQ"]').click(); const opened = openQ, closed = !anaOpen;
      const want = [q(2), q(1), q(3)]; db = JSON.parse(keep); bookId = bid; openQ = null; anaOpen = true; save(); renderAll(); return {s, txt, sec, kinds, after, want, opened, closed}; }''')
    a, c, d = r["want"]; assert (r["s"]["know"], r["s"]["o"], r["s"]["fast"], r["s"]["avg"]) == (3, 2, 2, 12.75 * 60000), r["s"]
    assert r["sec"] == ["たんげんB", "たんげんA"] and r["kinds"] == ["0" + a, "1" + c, "2" + d] and r["after"] == ["1" + c, "2" + d], r
    assert r["opened"] == c and r["closed"] and "あと 30%" in r["txt"] and "計算ミスがなければ 75%" in r["txt"], r
    p.click('[data-act="closeAna"]'); p.click('[data-act="closeBook"]')

    # 3b. 計測中に開き直したら、その問題の画面から始まる（見えない所で進まない）
    p.click('.book'); p.click('.tile[data-q="s9"]'); p.click('#startQ'); p.reload()
    assert not p.is_visible('#sw') and ev(p, "tab") == "books" and ev(p, "openQ") == "s9" and ev(p, "$('#detail').classList.contains('show')")
    assert ev(p, "db.running.q") == "s9", "開くだけで止めない"
    p.click('#startQ'); p.click('[data-act="closeDetail"]'); p.click('[data-act="closeBook"]'); ev(p, "()=>{ db.running=db.sw=null; save(); renderAll(); }")

    # 3c. 番号の範囲（例題124〜例題266）と区切り
    p.click('[data-act="addBook"]'); p.click('[data-act="bookManual"]'); p.fill('#form input[data-i="1"]', 'フォーカス')
    p.fill('#form input[data-i="2"]', '124'); p.fill('#form input[data-i="3"]', '266'); p.fill('#form input[data-i="4"]', '例題'); p.click('[data-f="ok"]')
    ids = ev(p, "unitIds(B(bookId))"); assert ids[0] == "例題124" and ids[-1] == "例題266" and len(ids) == 143
    p.click('[data-act="addSec"]'); assert ev(p, "$('#form input[data-i=\"1\"]').value") == "124"
    p.fill('#form input[data-i="0"]', '1章'); p.fill('#form input[data-i="2"]', '150'); p.click('[data-f="ok"]')
    p.click('[data-act="addSec"]'); assert ev(p, "$('#form input[data-i=\"1\"]').value") == "151", "次の区切りは前の区切りの次の番号から"
    p.fill('#form input[data-i="0"]', '2章'); p.fill('#form input[data-i="1"]', '140'); p.click('[data-f="ok"]')
    assert ev(p, "B(bookId).secs.length") == 1, "重なる区切りは作れない"
    assert ev(p, "$('#form').classList.contains('show')"), "まちがえたときはシートを閉じずに直せる"
    p.fill('#form input[data-i="1"]', '１５１'); p.fill('#form input[data-i="2"]', '２００'); p.click('[data-f="ok"]')   # 全角の数字も読む
    assert ev(p, "B(bookId).secs.length") == 2 and ev(p, "document.querySelectorAll('#bList .sec:not(.none)').length") == 2
    assert ev(p, "document.querySelectorAll('#bList .sec.none').length") == 1, "区切りのない問題（201〜）の前に線"
    p.click('.tile[data-q="例題130"]'); p.click('.dm.o'); assert "1章" in ev(p, "$('#dSub').textContent")
    p.click('[data-act="closeDetail"]'); assert "1/27問" in ev(p, "$('#bList .sec').textContent")
    shot(p, "secs")
    p.click('.sec >> nth=1'); p.fill('#form input[data-i="0"]', '2章 微分'); p.click('[data-f="ok"]')
    assert ev(p, "B(bookId).secs.find(x=>x.from===151).name") == "2章 微分"
    # 区切りの一覧から選んで直す（範囲の外になった区切りも直せる）
    p.click('[data-act="listSec"]'); assert ev(p, "document.querySelectorAll('.secrow').length") == 2
    p.click('.secrow >> nth=0'); assert ev(p, "$('#form input[data-i=\"0\"]').value") == "1章"
    p.fill('#form input[data-i="2"]', '149'); p.click('[data-f="ok"]'); assert ev(p, "B(bookId).secs.find(x=>x.name==='1章').to") == 149
    p.click('[data-act="listSec"]'); shot(p, "seclist"); p.click('[data-sheet="close"]')
    # 範囲を変えても記録は番号でつながる
    p.click('[data-act="editBook"]'); p.fill('#form input[data-i="2"]', '120'); p.click('[data-f="ok"]')
    assert ev(p, "unitIds(B(bookId))[0]") == "例題120" and ev(p, "B(bookId).rounds[0].items['例題130'].m") == "o"
    assert ev(p, "$('.tile[data-q=\"例題120\"] .seq').textContent") == "1" and ev(p, "$('.tile[data-q=\"例題130\"] .seq').textContent") == "11", "1 からの通し番号も出す"
    p.click('[data-act="closeBook"]')

    # 3d. 1〜224 の通し番号のまま、区切りに「例題124〜」の名前を付けて出す
    p.click('[data-act="addBook"]'); p.click('[data-act="bookManual"]'); p.fill('#form input[data-i="1"]', '積分法')
    p.fill('#form input[data-i="2"]', '1'); p.fill('#form input[data-i="3"]', '224'); p.click('[data-f="ok"]')
    p.click('[data-act="addSec"]'); p.fill('#form input[data-i="0"]', '例題'); p.fill('#form input[data-i="1"]', '82')
    p.fill('#form input[data-i="3"]', '例題'); p.fill('#form input[data-i="4"]', '124'); p.click('[data-f="ok"]')
    assert ev(p, "B(bookId).secs[0].ls") == 124 and ev(p, "unitIds(B(bookId)).length") == 224, "通し番号はそのまま"
    assert "例題124〜例題266" in ev(p, "$('#bList .sec').textContent")
    assert ev(p, "$('.tile[data-q=\"82\"] .id').textContent").startswith("例題124") and ev(p, "$('.tile[data-q=\"81\"] .id').textContent").strip() == "81" and "82" in ev(p, "$('.tile[data-q=\"82\"] .id').textContent")
    p.click('.tile[data-q="224"]'); assert ev(p, "$('#dTitle').textContent").startswith("例題266")
    ev(p, "()=>{ db.running=db.sw=null; save(); renderAll(); }"); p.click('#startQ'); assert "例題266" in p.inner_text('#sbar'); p.click('#startQ'); p.click('[data-act="closeDetail"]'); ev(p, "()=>{ db.running=db.sw=null; save(); renderAll(); }")
    shot(p, "label")
    p.click('.sec'); p.fill('#form input[data-i="4"]', ''); p.click('[data-f="ok"]')
    assert ev(p, "$('.tile[data-q=\"82\"] .id').textContent").strip() == "82", "空にすると通し番号に戻る"
    p.click('[data-act="closeBook"]')

    # 4. 問題なしの勉強（科目タイマー）と手入力
    p.click('#tabs [data-tab="home"]'); p.click('.subjbtn >> nth=1'); assert ev(p, "db.running") is None; n0 = ev(p, "db.log.length"); p.click('.swgo'); p.wait_for_timeout(1100)
    assert ev(p, "!!db.sw.run"); ev(p, "db.sw.acc += 37*60000"); p.click('#swDone'); assert ev(p, "db.log.length") == n0, "完了だけでは入らない"
    p.click('#swDone'); assert ev(p, "db.sw") is None and ev(p, "db.log.at(-1).ms") == 37 * 60000
    p.click('#tabs [data-tab="log"]'); p.click('[data-act="addManual"]')
    p.fill('#form input[data-i="3"]', '45'); p.click('[data-f="ok"]')
    assert ev(p, "db.log.some(l=>l.manual && l.ms===45*60000)")
    p.click('.chart .col >> nth=6'); assert "合計" in p.inner_text('#tip')
    shot(p, "log")

    # 4b. 今週の目標（変えても前の週の目標は変わらない）
    p.click('#tabs [data-tab="home"]'); p.click('#v-home [data-act="editWeekGoal"]')
    p.fill('#form input[data-i="0"]', 'あ'); p.click('[data-f="ok"]')
    assert ev(p, "document.querySelector('#form').classList.contains('show')"), "数字でなければ閉じない"
    p.fill('#form input[data-i="0"]', '４２'); p.click('[data-f="ok"]')
    assert ev(p, "db.weekGoals") == [{"from": ev(p, "weekStart(today())"), "min": 2520}]
    keep = ev(p, "JSON.stringify([db.log, db.weekGoals])")
    ev(p, "()=>{ const w=n=>addDays(weekStart(today()),-7*n), sub=db.subjects[0].id; db.weekGoals=[{from:w(2),min:600}]; db.log=[[3,5],[2,3],[1,12]].map(([n,h])=>({d:kd(w(n)).getTime()+3.6e6,ms:h*3.6e6,sub})); setWeekGoal(1200); save(); renderAll(); }")
    assert ev(p, "[3,2,1,0].map(n=>weekGoal(addDays(weekStart(today()),-7*n)))") == [0, 600, 600, 1200]
    p.click('[data-act="showWeeks"]')
    assert p.locator('.week').count() == 4 and p.locator('.week .ring').count() == 3, "目標がない週は輪を出さない"
    assert [x.split()[0] for x in p.locator('.week .ring').all_text_contents()] == ["0%", "120%", "30%"]
    assert ev(p, "[0,9,10,41,89,90,100,250].map(x=>weekCol(x).slice(-2,-1)).join('')") == "00148999", "10% ごとに色が変わる"
    was = p.inner_text('.week >> nth=0'); ev(p, "()=>{ swSel={sub:db.subjects[0].id}; swStart(); db.sw.acc=61000; tab='home'; renderAll(); }"); p.wait_for_timeout(300)
    assert "0分" in p.inner_text('.wgoal .res'), "記録するまで入らない"
    ev(p, "k=>{ db.running=db.sw=null; [db.log, db.weekGoals]=JSON.parse(k); save(); renderAll(); }", keep)
    shot(p, "goal")

    # 5. GitHub に保存（間違ったトークン → 正しいトークン）
    p.click('#tabs [data-tab="set"]'); p.click('[data-act="syncSetup"]')
    p.fill('#form input[type=password]', 'bad'); p.click('[data-f="ok"]'); p.wait_for_timeout(800)
    assert "トークン" in ev(p, "Sync.cfg.err")
    p.click('[data-act="syncSetup"]'); p.fill('#form input[type=password]', TOKEN); p.click('[data-f="ok"]'); p.wait_for_timeout(1500)
    assert ev(p, "Sync.cfg.err") is None and "data.json" in files and "README.md" in files
    assert "## 数学：s1〜s48" in files["README.md"][1] and "| s5 | × 42:04" in files["README.md"][1]
    shot(p, "set")

    # 6. 別の端末（空）で開く → GitHub から読み込む
    q = device(); ev(q, "t=>{localStorage.clear(); localStorage.setItem('study-sync-v1', JSON.stringify({token:t}))}", TOKEN); q.reload(); q.wait_for_timeout(1200)
    assert ev(q, "db.subjects.length") == 6
    ev(q, "db.goalMin = 180; save(); Sync.sync(true)"); q.wait_for_timeout(1200)
    ev(p, "document.dispatchEvent(new Event('visibilitychange'))"); p.wait_for_timeout(1200)
    assert ev(p, "db.goalMin") == 180, "もう一方の端末の変更を読み込む"

    # 7. 履歴を消した端末で先に触ってからつなぐ → どちらを残すか聞く
    r = device(); ev(r, "localStorage.clear()"); r.reload(); ev(r, "db.subjects.push({id:'z',name:'テスト',slot:0}); save()")
    asked = []
    r.once("dialog", lambda d: (asked.append(d.message), d.accept()))
    ev(r, f"Sync.cfg.token='{TOKEN}'; Sync.store(); Sync.sync()"); r.wait_for_timeout(1200)
    assert asked and ev(r, "db.subjects.length") == 6, "GitHub の記録を読み込む"

    # 8. 空の端末からは GitHub に保存しない
    files.clear(); s = device(); ev(s, f"localStorage.clear(); localStorage.setItem('study-sync-v1', JSON.stringify({{token:'{TOKEN}'}}))"); s.reload(); s.wait_for_timeout(1200)
    assert "data.json" not in files

    for x in (p, q, r, s): assert not x.errs, x.errs
    br.close()
srv.shutdown()
print("all ok")
