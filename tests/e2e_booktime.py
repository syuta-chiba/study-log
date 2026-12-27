"""教材ごとの勉強時間と、問題を選ばない教材タイマーのテスト。GitHub にはつながない（api.github.com は全部止める）。

    python tests/e2e_booktime.py                 # 失敗すると AssertionError で止まる
    python tests/e2e_booktime.py --shots <フォルダ>  # 画面を保存（390px、ライトとダーク）
"""
import functools, http.server, sys, threading
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/index.html"

# 記録を作って入れる。日付が月や週の変わり目でも同じ結果になるよう、今日と 40 日前だけを使う
SEED = """()=>{ const H=3.6e6, n=Date.now(), at=k=>kd(k).getTime()+1000, T=at(today()), old=at(addDays(today(),-40));
  const mk=(id,sub,name,o)=>({id,subjectId:sub,name,count:5,prefix:'q',parts:{},target:'',cur:0,rounds:[{name:'1回目',items:{}}],...o});
  db=Object.assign(emptyDb(),{subjects:[{id:'m',name:'数学',slot:1},{id:'e',name:'英語',slot:0}],
   books:[mk('a','m','青い問題集',{target:addDays(today(),5)}), mk('w','e','単語カード <b>&',{noq:1,count:0,prefix:'',target:addDays(today(),5),rounds:[{name:'1周目',items:{}}]}), mk('u','e','まだの本'), mk('neg','m','直した本')],
   log:[{d:T,ms:3*H,sub:'m',book:'a',q:'q1',r:0},{d:T,ms:-H,sub:'m',book:'a',q:'q1',fix:1},{d:T,ms:H,sub:'e',book:'w'},
        {d:T,ms:.5*H,sub:'e'},{d:T,ms:.5*H,sub:'m',book:'消した本',q:'q9'},{d:T,ms:-H,sub:'m',book:'neg',q:'q1',fix:1},
        {d:old,ms:6*H,sub:'e',book:'w'},{d:old,ms:2*H,sub:'m',book:'neg',q:'q1'}]});
  localStorage.setItem(KEY,JSON.stringify(db)); }"""

with sync_playwright() as pw:
    br = pw.chromium.launch()
    def device(scheme="light"):
        c = br.new_context(viewport={"width": 390, "height": 844}, color_scheme=scheme, service_workers="block")
        c.route("https://api.github.com/**", lambda r: r.abort())
        p = c.new_page(); p.errs = []; p.on("pageerror", lambda e: p.errs.append(str(e)))
        p.on("dialog", lambda d: d.accept()); p.goto(URL); return p
    p = device(); ev = p.evaluate
    def go(tab): ev("t=>{bookId=null; openQ=null; tab=t; renderAll()}", tab)
    def clean(sel="body"):
        t = p.inner_text(sel); assert not any(x in t for x in ("NaN", "Infinity", "undefined")), t
    rows = lambda: [[x.locator('.n').inner_text().split("\n")[0], x.locator('.tm').inner_text(), x.locator('b').last.inner_text()] for x in p.locator('.bt:not(.sum)').all()]

    # 1. 記録がまったくないとき
    go("log"); assert "今月の勉強の記録は、まだありません" in p.inner_text('#v-log'); go("home"); clean()
    assert p.locator('.bookbtns').count() == 0

    # 2. 集計（今月 / 今週 / これまで）
    ev(SEED); p.reload(); go("log"); clean()
    want = [["2時間0分", "50%"], ["1時間0分", "25%"], ["1時間0分", "25%"]]
    got = rows(); assert [x[1:] for x in got] == want, got
    assert got[0][0].startswith("青い問題集") and got[1][0].startswith("単語カード <b>&") and got[2][0] == "教材なし", got
    assert "4時間0分" in p.inner_text('.bt.sum') and "ちがいます" in p.inner_text('#v-log'), "マイナスの教材は出さず、断りを出す"
    assert p.locator('.bt .bar').first.evaluate("e=>getComputedStyle(e).backgroundColor") == ev("()=>{const d=document.createElement('i'); d.style.color='var(--c1)'; document.body.append(d); const c=getComputedStyle(d).color; d.remove(); return c}"), "科目の色"
    hs = ev("[...document.querySelectorAll('#v-log h2')].map(x=>x.firstChild.textContent.trim())")
    i = hs.index("教材ごとの勉強時間"); assert hs[i - 1] == "勉強時間のグラフ" and hs[i + 1] == "週ごとの目標と結果", hs
    # スタプラと同じ棒グラフ: 7 本ずつ、日・週・月、前の期間へ。棒の合計は記録と同じ
    for u, step in (("d", 1), ("w", 7), ("m", 0)):
        p.click(f'[data-act="chartUnit"][data-k="{u}"]'); assert p.locator('.chart .col').count() == 7
        assert p.locator('.cnav button >> nth=1').is_disabled()
        r = p.evaluate("()=>{ const m=studyByDay(), b=chartBars(), o=chartBars(1); return {end:b[6].z>=today()&&b[6].k<=today(), join:addDays(o[6].z,1)===b[0].k&&b.every((x,i)=>!i||addDays(b[i-1].z,1)===x.k), sum:b.map(x=>Math.floor(rangeTotal(m,x.k,x.z)/60000))}; }")
        assert r["end"] and r["join"], (u, r)
        txt = p.evaluate("[...document.querySelectorAll('.chart .col')].map(g=>{ let n=0; g.querySelectorAll('text:not(.dl)').forEach(t=>{ const v=parseInt(t.textContent); n+=t.textContent.endsWith('時間')?v*60:v; }); return n; })")
        assert txt == r["sum"], (u, txt, r["sum"])
    p.evaluate("()=>{ window._l=db.log; db.log=[...db.log,{d:Date.now()-9*864e5,ms:36e5,sub:db.subjects[0].id}]; }"); p.click('[data-act="chartUnit"][data-k="d"]')
    p.click('.cnav button >> nth=0'); assert p.evaluate("chartBack") == 1 and "1時間" in p.text_content('.chart svg'); p.click('.cnav button >> nth=1'); assert p.evaluate("chartBack") == 0
    p.evaluate("()=>{ db.log=window._l; renderAll(); }")
    p.click('[data-act="bookSpan"][data-k="week"]'); assert [x[1:] for x in rows()] == want
    p.click('[data-act="bookSpan"][data-k="all"]'); got = rows()
    assert [x[1:] for x in got] == [["7時間0分", "64%"], ["2時間0分", "18%"], ["1時間0分", "9%"], ["1時間0分", "9%"]], got
    p.click('.bt[data-id="a"]'); assert ev("bookId") == "a"

    # 3. ふつうの教材: 合計と、問題を選ばないタイマー
    assert "2時間0分" in p.inner_text('.btime') and p.locator('.tile').count() == 5 and p.is_visible('#round')
    assert p.locator('.btime button').count() == 0; p.click('#sbar'); p.click('.swgo'); assert ev("[db.sw.book,db.sw.sub]") == ["a", "m"]
    ev("db.sw.acc += 60000"); p.click('#swDone'); p.click('#swDone'); l = ev("db.log.pop()"); assert l["book"] == "a" and l["sub"] == "m" and l["ms"] == 60000 and "q" not in l; ev("()=>{save(); renderAll()}")
    clean('#book')

    # 4. 問題番号を使わない教材の画面
    go("books"); ev("ACT.openBook({id:'w'})"); clean('#book')
    for s in ('#round', '#bStats', '#bTotal', '#book .lfoot', '#book [data-act="listSec"]', '#book [data-act="newRound"]'): assert not p.is_visible(s), s
    assert p.locator('#bList .tile, #bList [data-act="addSec"]').count() == 0 and p.is_visible('#book [data-act="editBook"]')
    v = p.locator('#bList .card .v').all_inner_texts(); assert v == ["1時間0分", "7時間0分"], v
    p.click('.noqgo'); assert not ev("db.sw"); p.click('.swgo'); ev("()=>{db.sw.acc+=65000}"); p.wait_for_timeout(400)
    assert p.inner_text('#sw .watch').startswith("00:01:0") and p.locator('#bList .card .v').first.inner_text() == "1時間0分", "記録するまで勉強時間は増えない"
    p.click('[data-act="closeSw"]'); go("home"); assert "単語カード <b>&" in p.inner_text('#sbar'); p.click('#sbar')
    # 科目を変えたら、計測中の分も新しい科目に入る
    ev("()=>{B('w').subjectId='m'}"); p.click('#swDone'); p.click('#swDone'); l = ev("db.log.at(-1)"); assert l["sub"] == "m" and l["book"] == "w" and l["ms"] == 60000, "秒は切り捨て"
    ev("()=>{B('w').subjectId='e'; db.log.pop(); save()}")

    # 5. ホームの「さいきん使った教材」と科目ボタン
    ev("()=>{const t=Date.now(); for(let i=0;i<4;i++){db.books.push({...B('w'),id:'n'+i,name:'本'+i}); db.log.push({d:t+i,ms:2000,sub:'e',book:'n'+i})} save()}")
    go("home"); assert p.locator('.bookbtns .nm').all_inner_texts() == ["本3", "本2", "本1", "本0"], "新しい順に 4 冊まで"
    p.click('.bookbtns button >> nth=1'); p.click('.swgo'); p.click('[data-act="closeSw"]'); assert ev("db.sw.book") == "n2"
    assert p.locator('.subjbtns .pl').all_inner_texts() == ["▶", "▶"], "教材のタイマーは科目ボタンを計測中にしない"
    ev("()=>{db.sw=null; save(); renderAll()}"); p.click('.subjbtns button >> nth=1'); p.click('.swgo'); r = ev("db.sw"); assert r["sub"] == "e" and "book" not in r
    assert "英語" in p.inner_text('#swBook'); p.click('.swgo'); p.click('[data-act="swReset"]'); assert ev("db.sw") is None; p.click('[data-act="closeSw"]')

    # 6. 計測中の教材を消しても壊れない
    ev("()=>{swSel={sub:'e',book:'n0'}; swStart(); db.sw.acc=300000; db.books=db.books.filter(b=>b.id!=='n0'); renderAll()}"); clean()
    p.click('#sbar'); p.click('#swDone'); p.click('#swDone'); assert "book" not in ev("db.log.at(-1)")

    # 7. 0 で割らない（計画・まとめ・分析・README）
    assert ev("[plan(B('w')), bookSummary(B('w')), unitIds(B('w'))]") == [None, {"n": 0, "done": 0, "o": 0}, []]
    assert ev("plan(B('a')).total") == 5 and p.locator('.plan').count() == 1
    ev("()=>{ACT.openBook({id:'w'}); ACT.openAna()}"); clean('#ana'); ev("ACT.closeAna()")
    md = ev("mdReport()"); assert "NaN" not in md and "undefined" not in md and "### 教材ごと" in md
    assert "| 青い問題集 | 数学 | 2時間0分 | 2時間0分 | 2時間0分 |" in md, md
    sec = md.split("## 英語：単語カード")[1].split("\n## ")[0]; assert "勉強時間: 7時間0分（今週 1時間0分）" in sec and "問" not in sec, sec

    # 8. 教材が多いとき（20 冊）
    ev("""()=>{ const S0=['数学','英語','国語','物理','化学','日本史','地理','情報','小論文'].map((n,i)=>({id:'s'+i,name:n,slot:i})), T=Date.now()-2000;
      const N=['やさしい計算ドリル','英単語カード 2000','現代文の読み方','物理の基本問題','化学まとめノート','日本史の流れ','地図で学ぶ地理','情報 I 入門','小論文の書き方','とても長い名前の教材 数学I・A・II・B・C 標準問題をくり返し解いて身につける本'];
      db=Object.assign(emptyDb(),{subjects:S0}); for(let i=0;i<20;i++){ const s='s'+(i%10===9?0:i%9);
        db.books.push({id:'k'+i,subjectId:s,name:N[i%10]+(i>9?' 2':''),noq:i%2,count:i%2?0:30,prefix:'',parts:{},target:'',cur:0,rounds:[{name:'1周目',items:{}}]});
        db.log.push({d:T-i*1000,ms:(21-i)*(21-i)*60000,sub:s,book:'k'+i}); }
      db.log.push({d:T,ms:5e6,sub:'s1'}); save(); bookId=null; tab='log'; bookSpan='month'; renderAll(); }""")
    assert p.locator('.bt:not(.sum)').count() == 11 and "あと 10 冊" in p.inner_text('[data-act="moreBooks"]')
    p.click('[data-act="moreBooks"]'); assert p.locator('.bt:not(.sum)').count() == 21; clean()
    for t in ("log", "home"): go(t); assert ev("document.documentElement.scrollWidth") <= 390, "横にはみ出さない"

    # 画面の写真
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True); data = ev("JSON.stringify(db)")
        for sc in ("light", "dark"):
            q = device(sc); q.evaluate("d=>localStorage.setItem(KEY,d)", data); q.reload()
            snap = lambda n, full=False: (q.wait_for_timeout(100), q.screenshot(path=str(SHOTS / f"{n}-{sc}.png"), full_page=full))
            q.evaluate("()=>{tab='log'; renderAll(); document.querySelector('.bth').scrollIntoView()}"); snap("log")
            q.evaluate("()=>{ACT.moreBooks()}"); snap("log20", True)
            q.evaluate("()=>{tab='home'; swSel={sub:'s1',book:'k1'}; swStart(); db.sw.acc=754000; renderAll(); window.scrollTo(0,0)}"); snap("home", True)
            q.evaluate("ACT.openSw()"); snap("sw-run"); q.evaluate("ACT.closeSw()")
            q.evaluate("ACT.openBook({id:'k3'})"); snap("noq-other")
            q.evaluate("ACT.openBook({id:'k0'})"); snap("book")
            q.evaluate("()=>{ACT.closeSw()}"); snap("book-run"); assert not q.errs, q.errs
    assert not p.errs, p.errs
    br.close()
srv.shutdown()
print("booktime ok")
