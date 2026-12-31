"""記録の入力（スタプラと同じ: 完了 → 時間を直す → 記録）のテスト: python tests/e2e_session.py [--shots フォルダ]"""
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
    p = c.new_page(); errs = []; p.on("pageerror", lambda e: errs.append(str(e))); DLG = []; p.on("dialog", lambda d: (DLG.append(d.message), d.accept())); p.goto(URL + "index.html")
    ev = lambda js, a=None: p.evaluate(js, a)
    # 時計を手で進める（昼の 12 時から）
    ev("""()=>{ const D=new Date(); D.setHours(12,0,0,0); window.NOW=D.getTime(); Date.now=()=>window.NOW; }""")
    go = lambda m: ev("m=>{ NOW+=m*60000; tick(); }", m)
    def shot(n):
        if SHOTS: SHOTS.mkdir(parents=True, exist_ok=True); p.wait_for_timeout(150); p.screenshot(path=str(SHOTS / f"{n}.png"))
    # まだ何もないとき
    p.click('#sbar'); p.click('.swgo'); assert "科目を登録" in p.inner_text('#form'); p.click('[data-sheet="close"]'); p.click('[data-act="closeSw"]')
    ev("""()=>{ db=emptyDb(); db.subjects=[{id:'m',name:'数学',slot:0},{id:'e',name:'英語',slot:1}];
      const bk=(id,sub,name)=>({id,subjectId:sub,name,count:5,prefix:'例題',parts:{},target:'',cur:0,rounds:[{name:'1回目',items:{}}]});
      db.books=[bk('f','m','Focus Gold 数学III'),bk('g','m','青い問題集')]; save(); renderAll(); }""")
    bar = lambda: p.inner_text('#sbar'); clock = lambda: p.inner_text('#sbar .t'); IT = lambda q: ev("q=>(db.books[0].rounds[0].items[q]||{t:0}).t", q)
    watch = lambda: p.inner_text('#sw .watch'); minutes = lambda: ev("getMin()"); toast = lambda: p.inner_text('#toast'); close = lambda: p.click('[data-act="closeSw"]')
    top = lambda: ev("()=>{ const e=$('#sbar').getBoundingClientRect(); return !!document.elementFromPoint(e.x+e.width/2,e.y+e.height/2).closest('#sbar') }")
    for t in ("home", "books", "log", "set"): p.click(f'#tabs [data-tab="{t}"]'); assert top(), t
    # 開くだけでは進まない → スタート → 一時停止 → 再開
    p.click('#sbar'); go(3); assert not ev("db.sw") and watch() == "00:00:00" and p.is_disabled('#swDone') and p.is_disabled('.swreset')
    p.click('.swpick'); shot("pick"); p.click('#form [data-book="f"]'); assert not ev("db.sw") and "Focus Gold" in p.inner_text('.swpick'); shot("ready")
    p.click('.swgo'); go(10); assert watch() == "00:10:00" and p.is_disabled('.swreset'); shot("run")
    p.click('.swgo'); go(30); assert watch() == "00:10:00" and p.inner_text('.swgo') == "再開" and "記録する" in p.inner_text('.swsub') and ev("db.log.length") == 0, "止めても記録に入らない"; shot("paused")
    p.click('.swsub [data-act="swDone"]'); assert minutes() == 10 and ev("db.log.length") == 0, "一時停止中の「記録する」で手動入力の画面へ（大きいボタンは再開）"; p.click('#sw [data-k="sw"]')
    close(); assert clock() == "10:00" and "一時停止中" in bar() and "今日 0分" in bar(); shot("bar")
    keep = ev("NOW"); p.reload(); ev("n=>{ window.NOW=n; Date.now=()=>window.NOW; renderAll(); }", keep); assert clock() == "10:00", "開き直しても残る"
    ev("ACT.openSw()"); p.click('.swgo'); go(24.7)
    # 完了 → 時間（秒は切り捨て）を直す → 記録
    p.click('#swDone'); assert minutes() == 34 and ev("db.log.length") == 0 and "00:34:42" in p.inner_text('#sw')
    for n in ("5", "-1", "-1"): p.click(f'[data-act="swAdd"][data-n="{n}"]')
    assert minutes() == 37; p.fill('#swNote', '置換積分'); ev("renderAll()"); assert minutes() == 37 and p.input_value('#swNote') == '置換積分', "描き直しても入力は消えない"; shot("form")
    close(); assert ev("db.log.length") == 0 and clock() == "34:42", "とじても消えない・入らない"
    ev("ACT.openSw()"); p.click('#swDone'); p.click('[data-act="swAdd"][data-n="5"]'); [p.click('[data-act="swAdd"][data-n="-1"]') for _ in range(2)]; p.fill('#swNote', '置換積分'); p.click('#swDone')
    L = ev("db.log"); assert len(L) == 1 and L[0]["ms"] == 37 * 60000 and L[0]["book"] == "f" and L[0]["note"] == '置換積分' and "manual" not in L[0], L
    assert "Focus Gold 数学III 37分 を記録しました" in toast() and not ev("db.sw") and "今日 37分" in bar() and not p.is_visible('#sw')
    assert ev("tab") == 'home' and p.locator('#v-home .hrec.flash').count() == 1 and "37分" in p.inner_text('#v-home .hrec.flash'), "記録したら、ホームの今日の記録へ"
    # 終わりが今より先になる分は、始まりを前にずらす
    p.click('#sbar'); p.click('.swgo'); go(2); p.click('#swDone'); p.click('[data-act="swAdd"][data-n="5"]'); p.click('#swDone'); l = ev("db.log.at(-1)"); assert l["ms"] == 420000 and l["d"] + l["ms"] == ev("NOW")
    # 1 分に届かないときは、そのままでは記録しない / リセット
    p.click('#sbar'); p.click('.swgo'); go(0.5); p.click('#swDone'); p.click('#swDone'); assert "1 分以上" in toast() and ev("db.log.length") == 2 and p.is_visible('#sw')
    p.click('#sw [data-k="sw"]'); assert watch() == "00:00:30"; p.click('[data-act="swReset"]'); assert "よろしいですか" in DLG[-1], "リセットは確かめてから"; assert not ev("db.sw") and watch() == "00:00:00" and ev("db.log.length") == 2
    # 手動入力
    p.click('#sw [data-k="rec"]'); assert minutes() == 0; p.click('.swpick'); p.click('#form [data-sub="e"]:not([data-book])'); p.select_option('#swH', '1'); p.select_option('#swM', '30'); shot("manual")
    p.fill('#swT', '23:59'); p.click('#swDone'); assert "今より先" in toast(); p.fill('#swT', '09:05'); p.click('#swDone')
    l = ev("db.log.at(-1)"); assert l["ms"] == 90 * 60000 and l["sub"] == "e" and "book" not in l and l["hm"] == 1 and ev("hhmm(db.log.at(-1).d)") == "09:05"
    # はかっている途中でも、別の分を手で入れられる（はかっている分はそのまま）
    ev("ACT.openSw({book:'f'})"); p.click('.swgo'); go(3); p.click('#sw [data-k="rec"]'); p.click('.swpick'); p.click('#form [data-book="g"]'); p.click('[data-act="swAdd"][data-n="5"]'); p.click('#swDone')
    assert ev("[db.log.at(-1).book, db.sw.book, !!db.sw.run]") == ["g", "f", True] and clock() == "3:00"
    # 問題の時間は、教材の時計の中に入る。勉強時間に二重に足さない
    n = ev("db.log.length"); ev("()=>{ ACT.openBook({id:'f'}); goQ('例題1'); }"); assert top(); p.click('#startQ'); go(5); assert p.inner_text('#watch') == "5:00" and clock() == "8:00" and "例題1 5:00" in bar(); shot("question")
    p.click('.dm.o'); go(1); assert IT('例題1') == 300000 and clock() == "9:00" and ev("db.log.length") == n
    p.click('#nextQ'); p.click('#startQ'); go(1); p.click('#sbar'); assert "例題2 を計測中" in p.inner_text('#sw'); p.click('.swgo'); go(9); assert not ev("db.running") and IT('例題2') == 60000, "一時停止で問題も止まる"
    # 問題をスタートすると、止まっている・まだない教材の時計も一緒に動く
    close(); c0 = ev("swMs()"); p.click('#startQ'); go(2); assert ev("db.sw.run > 0 && db.sw.book === 'f'") and ev("swMs()") == c0 + 120000 and IT('例題2') == 60000 and p.inner_text('#watch') == "3:00", "一時停止中なら再開"
    ev("()=>{ stopQ(); db.sw=null; save(); renderAll(); }"); ev("$('#toast').textContent=''"); p.click('#startQ'); assert toast() == ""; go(2); assert clock() == "2:00" and "例題2 5:00" in bar(); shot("nest")
    p.click('#startQ'); go(1); assert clock() == "3:00" and not ev("db.running") and ev("db.log.length") == n, "問題を止めても教材の時計は続く"
    p.click('#startQ'); p.click('#nextQ'); assert not ev("db.running") and toast() == "", "止まった・動いたの知らせは出さない"; p.click('#prevQ')
    # 両方止める
    assert p.is_enabled('#stopAll'); p.click('#startQ'); go(2); t1 = IT('例題2'); shot("both")
    p.click('#stopAll'); go(9); assert not ev("db.running") and ev("db.sw.run") == 0 and clock() == "5:00" and IT('例題2') == t1 + 120000 and p.is_disabled('#stopAll') and ev("db.log.length") == n and "止めました" not in toast()
    p.click('#startQ'); go(1); p.click('#startQ'); p.click('#stopAll'); assert ev("db.sw.run") == 0 and clock() == "6:00"
    for wd, ms in ((390, 754000), (390, 3754000), (390, 36754000), (375, 754000), (375, 3754000), (375, 36754000)):
        p.set_viewport_size({"width":wd,"height":664}); ev("ms=>{ const w=$('#watch'); setWatch(w, fmt(ms)); }", ms)
        g = ev("(()=>{ const r=document.createRange(); r.selectNodeContents($('#watch')); const t=r.getBoundingClientRect(), b=$('#stopAll').getBoundingClientRect(); return [b.left-t.right, innerWidth-b.right, t.left] })()"); assert g[0] >= 4 and g[1] >= 8 and g[2] >= 0, (wd, ms, g)
    p.set_viewport_size({"width":390,"height":844}); ev("renderAll()")
    # 上のバーは、いつも記録の入力を開く（問題へ勝手に飛ばない）。次の問題へは「〇〇 から始める / のつづき」から
    tap = lambda: p.click('#sbar'); at = lambda: ev("[$('#detail').classList.contains('show') ? openQ : null, swOpen]"); away = lambda t='log': ev("t=>{ bookId=openQ=null; tab=t; renderAll(); }", t)
    def nxt():
        tap(); assert at() == [None, True] or at()[1], at(); p.click('[data-act="openRun"]'); return at()
    ev("()=>{ db.running=null; db.sw=null; ['例題3','例題4'].forEach(q=>delete B('f').rounds[0].items[q]); goQ('例題3'); }"); p.click('#startQ'); go(2); away(); assert nxt() == ["例題3", False], "計測中"
    p.click('#stopAll'); away('books'); tap(); assert at() == [None, True] and not ev("db.running") and ev("db.sw.run") == 0 and "例題3 のつづき 2:00" in p.inner_text('#sw'), "飛ばずに記録の入力。時計は動かさない"
    close(); ev("()=>{ bookId='f'; renderAll(); goQ('例題4'); }"); tap(); assert at() == ["例題4", True], ("問題の画面でも記録の入力", at(), ev("[bookId,tab]")); p.click('[data-act="openRun"]'); assert at() == ["例題3", False]
    ev("()=>{ delete db.last; B('f').rounds[0].items['例題3'].s=NOW+1; }"); away(); assert nxt() == ["例題3", False], "前の版の記録"
    p.click('.dm.t'); away(); assert nxt() == ["例題4", False] and not ev("db.running") and ev("db.sw.run") == 0, "印を付けたら、次のまだの問題へ"; tap(); assert "例題4 から始める" in p.inner_text('#sw'); close()
    ev("()=>{ const t=B('f').rounds[0].items; window.keepT=JSON.stringify(t); t['例題4']={t:0,m:'x'}; t['例題1'].m=null; }"); away(); assert nxt() == ["例題5", False], "前のとばした問題より、後ろが先"
    ev("()=>{ B('f').rounds[0].items['例題5']={t:0,m:'o'}; }"); away(); assert nxt() == ["例題1", False], "後ろがなければ、残っている問題へ"
    ev("()=>{ ['例題1','例題2'].forEach(q=>B('f').rounds[0].items[q].m='o'); }"); away(); tap(); assert at() == [None, True] and p.locator('.swq').count() == 0, "全部済みなら記録の入力"; close(); ev("()=>{ B('f').rounds[0].items=JSON.parse(keepT); }")
    ev("()=>{ db.last={book:'f',round:0,q:'例題99'}; }"); assert nxt() == ["例題4", False], "消えた問題"; ev("()=>{ db.sw=null; renderAll(); goQ('例題2'); }")
    # iPhone アプリの中では、計測の様子がアプリに伝わる（ロック画面の表示用）。変わったときだけ
    ev("()=>{ window.told=[]; window.ReactNativeWebView={postMessage:m=>told.push(JSON.parse(m))}; db.sw=null; db.running=null; bookId='f'; openQ='例題2'; renderAll(); renderAll(); }"); assert ev("told") == [{"type":"sw","sw":None}]
    p.click('#startQ'); m = ev("told.at(-1).sw"); assert ev("told.length") == 2 and m["name"] == "Focus Gold 数学III" and m["sub"] == "例題2 を計測中" and not m["paused"] and m["color"].startswith('#') and ev("NOW - told.at(-1).sw.start === swMs()"), m
    go(3); ev("renderAll()"); assert ev("told.length") == 2; p.click('#stopAll'); m = ev("told.at(-1).sw"); assert m["paused"] and m["total"] == ev("db.sw.acc") and m["sub"] == "一時停止中"; ev("()=>{ db.sw=null; renderAll(); delete window.ReactNativeWebView; }"); assert ev("told.at(-1).sw") is None
    # 2 つの時計の数字は同時に変わる。問題の時間は 1 ミリ秒も変えず、上の時計を合わせる。200 回切りかえても上のずれは 1 秒未満で、中の合計より短くならない
    r = ev('''()=>{ const keep=JSON.stringify(db), n0=NOW, b=B('f'), qs=['例題3','例題4'], want={'例題3':281,'例題4':0}; qs.forEach(q=>b.rounds[0].items[q]={t:want[q],m:null}); db.running=null; db.sw={ss:NOW,sub:'m',book:'f',acc:12892,run:NOW};
      let bad=0, x=7, min=1e9, max=-1e9; const rnd=n=>(x=(x*1103515245+12345)%2147483648)%n, a0=12892;
      for(let i=0;i<200;i++){ const q=qs[i%2]; if(!db.sw.run) swStart(); startQ(b,0,q); const e=()=>elapsedQ(b,0,q), d=Math.floor(swMs()/1000)-Math.floor(e()/1000), s=NOW;
        for(let k=0;k<12;k++){ NOW+=rnd(700); if(Math.floor(swMs()/1000)-Math.floor(e()/1000)!==d) bad++; } want[q]+=NOW-s; if(i%3){ stopQ(); NOW+=rnd(900); } else swStop();
        if(b.rounds[0].items[q].t!==want[q]) bad+=1000; const off=swMs()-a0-(NOW-n0); min=Math.min(min,off); max=Math.max(max,off); }
      if(!db.sw.run) swStart(); startQ(b,0,'例題3'); bookId='f'; openQ='例題3'; NOW+=333; setQTime(60); NOW+=451; startQ(b,0,'例題3'); NOW+=77; const t=()=>[swMs()%1000, elapsedQ(b,0,'例題3')%1000]; const al=t();
      const out=[bad, min, max, al[0]===al[1]]; NOW=n0; db=JSON.parse(keep); bookId='f'; openQ='例題2'; save(); renderAll(); return out; }''')
    assert r[0] == 0 and r[1] > -1000 and r[2] < 1000 and r[3], r      # 時計は本当の時間と 1 秒未満しかずれない（問題とそろえるため、少し短くなることもある）
    # 科目だけの時計の中でもはかれる。別の教材の時計が残っていたら、先に記録してもらう
    ev("()=>{ db.sw={ss:NOW,sub:'m',acc:0,run:NOW}; renderAll(); }"); p.click('#startQ'); assert ev("!!db.running && !db.sw.book"); p.click('#startQ')
    ev("()=>{ db.sw={ss:NOW,sub:'m',book:'g',acc:600000,run:0}; renderAll(); }"); t0 = IT('例題2'); p.click('#startQ'); assert not ev("db.running") and p.is_visible('#sw') and "残っています" in toast() and ev("[db.sw.book,db.sw.acc,db.sw.run]") == ["g", 600000, 0] and IT('例題2') == t0
    # 計測を始めたら、記録するまで教材は変えられない（手動入力の別の記録は選べる）
    close(); ev("()=>{ db.sw=null; }"); p.click('#startQ'); p.click('#sbar'); lock = lambda: (p.locator('#swBook').get_attribute('data-act') is None and '›' not in p.inner_text('#swBook')); assert lock()
    p.click('#swBook'); ev("()=>{ ACT.pickRun(); ACT.pickTo({book:'g'}); }"); assert not ev("$('#form').classList.contains('show')") and ev("db.sw.book") == "f" and ev("!!db.running")
    p.click('.swgo'); assert lock(); p.click('#swDone'); assert lock(); shot("locked"); p.click('#sw [data-k="sw"]'); p.click('#sw [data-k="rec"]'); assert not lock()
    ev("()=>{ db.sw=null; save(); }"); close()
    p.click('#watch'); p.click('[data-act="timeZero"]'); assert IT('例題2') == 0 and ev("db.log.length") == n
    # 計測中の画面から、区切り → 問題へ（計測は続く）
    ev("()=>{ const b=B('g'); Object.assign(b,{start:224,count:43,prefix:''}); b.secs=[['不定積分',224,228],['置換積分法と部分積分法',229,237],['定積分',238,247],['定積分と微々・区分求積法',248,266]].map(([name,from,to],i)=>({id:'x'+i,name,from,to})); b.rounds[0].items={'238':{t:1,m:'o'}}; bookId=openQ=null; renderAll(); ACT.openSw({book:'g'}); }")
    assert p.locator('.swsecs .btn').count() == 4 and "1/10問" in p.inner_text('.swsecs [data-id="x2"]'); p.click('.swgo'); go(12); shot("secs")
    r = ev("[...document.querySelectorAll('.swsecs .btn')].map(e=>[e.dataset.id,e.getBoundingClientRect().left,e.getBoundingClientRect().top])"); assert [x[0] for x in r] == ['x0','x1','x2','x3'] and len({x[1] for x in r}) == 1 and all(a[2] < b[2] for a, b in zip(r, r[1:])), "番号の順に縦に並ぶ"
    p.click('.swsecs [data-id="x2"]'); assert not p.is_visible('#sw') and ev("bookId") == "g" and clock() == "12:00" and ev("!!db.sw.run")
    assert ev("(()=>{ const y=document.querySelector('#bList .sec[data-id=x2]').getBoundingClientRect().top-document.querySelector('#book .lhead').getBoundingClientRect().bottom; return y>=0 && y<20 })()"), "押した区切りが上に来る"; shot("jump")
    p.click('.tile[data-q="239"]'); p.click('#startQ'); go(4); assert p.inner_text('#watch') == "4:00" and clock() == "16:00" and "239 4:00" in bar()
    ev("()=>{ stopQ(); db.sw=null; ACT.openSw({book:'f'}); }"); assert "問題の一覧" in p.inner_text('.swsecs'); ev("ACT.openSw({sub:'e'})"); assert p.locator('.swsecs').count() == 0; close()
    # ホームに、さいきんの記録が 1時間30分 のように出る。1 分未満は出さない。押すと直せる
    ev("()=>{ db.log.push({d:NOW,ms:3000,sub:'m',book:'f'},{d:NOW,ms:92*60000,sub:'m',book:'g',note:'区分求積法'}); bookId=openQ=null; tab='home'; renderAll(); }"); t = p.locator('.hrec').all_inner_texts(); assert any("1時間32分" in x and "青い問題集" in x and "区分求積法" in x for x in t) and not any("\n0分" in x for x in t) and any("1分未満" in x for x in t) and len(t) == ev("db.log.filter(l=>!l.fix&&dayKey(l.d)===today()).length"), t
    p.click('#v-home [data-act="openRecs"]'); assert p.is_visible('#recs') and ev("tab") == 'log', "ホームの「すべての記録を見る」で一覧が開く"; p.click('#tabs [data-tab="home"]'); assert not p.is_visible('#recs')
    # 日ごとに見出し（今日・昨日・日付と、その日の合計）でまとめる
    # 今日の記録だけを全部出す。見出しに今日の合計（ほかの日の記録は出さない）
    hd = p.locator('#v-home .hday').all_inner_texts(); assert len(hd) == 1 and hd[0].startswith("今日の記録") and ev("fmtH(db.log.filter(l=>dayKey(l.d)===today()).reduce((a,l)=>a+l.ms,0))") in hd[0], hd
    ev("()=>{ db.log.push({d:NOW-864e5,ms:600000,sub:'m',book:'f',note:'きのうの分'}); renderAll(); }"); assert "きのうの分" not in p.inner_text('#v-home'); ev("()=>{ db.log.pop(); renderAll(); }")
    p.click('.hrec >> nth=0'); assert "記録を直す" in p.inner_text('#form'); p.locator('#form button', has_text='やめる').or_(p.locator('#form button', has_text='キャンセル')).first.click(); ev("()=>{ db.log.splice(-2); save(); renderAll(); }")
    # 記録の一覧にメモも出る
    ev("()=>{ bookId=openQ=null; tab='log'; renderAll(); }"); p.click('#v-log [data-act="openRecs"] >> nth=0'); assert p.locator('.rec').count() == n and "置換積分" in p.inner_text('#recList'); shot("recs"); p.click('[data-act="closeRecs"]')
    # 前の版で計測中のまま新しくなったとき
    assert ev("""()=>{ const T=Date.now(), o=JSON.parse(JSON.stringify(db)); delete o.sw; o.running={type:'free',sub:'m',book:'f',start:T-3e5}; db=migrate(o); save(); renderAll(); return [fmt(swMs()), db.running, db.sw.book]; }""") == ["5:00", None, "f"]
    ev("()=>{db.sw=null; db.running=null; save(); renderAll()}")
    ev("()=>{ ACT.openBook({id:'f'}); ACT.openQ({q:unitIds(B('f'))[0]}); ACT.toggleQ(); }"); go(3); ev("()=>{ ACT.stopAll(); ACT.openSw(); }"); p.click('#swDone'); p.click('#swDone')
    assert ev("tab === 'home' && !bookId && !openQ && !db.running") and not p.is_visible('#detail') and p.locator('#v-home .hrec.flash').count() == 1, "問題の画面から記録しても、ホームへ"
    assert ev("document.documentElement.scrollWidth") <= 390 and not errs, errs
    br.close()
srv.shutdown(); print("session ok")
