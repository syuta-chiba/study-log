"""対話のテスト。本物のサーバーを、にせの Claude と、にせの記録で動かす。外部には一切つながない:  python tests/e2e_chat.py"""
import functools, http.server, json, os, socket, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT))); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/"
with socket.socket() as s: s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
T = Path(tempfile.mkdtemp()); KEY = "k" * 30; now = int(time.time() * 1000); (T / "key").write_text(KEY)
DATA = {"v": 2, "subjects": [{"id": "m", "name": "数学", "slot": 0}], "exams": [], "weekGoals": [{"from": "2020-01-06", "min": 600}], "log": [{"d": now - 1000, "ms": 5400000, "sub": "m", "book": "b"}],
        "books": [{"id": "b", "subjectId": "m", "name": "本", "count": 3, "prefix": "q", "parts": {"q2": 2}, "cur": 0, "memo": {"q1": "符号ミス"}, "rounds": [{"name": "1周目", "items": {"q1": {"t": 60000, "m": "t", "at": now}, "q2-1": {"t": 1, "m": "o", "rt": 90000}}}]}]}
(T / "data.json").write_text(json.dumps(DATA), encoding="utf-8"); (T / "profile.md").write_text("目標は合格", encoding="utf-8")
# にせの Claude: --session-id で会話を作り、--resume で続ける（会話は sess/ に、渡されたものを全部ためる）。会話がなければ失敗する
(T / "sess").mkdir()
fake = T / "fake.py"; fake.write_text("""import sys,json,time,pathlib
sys.stdin.reconfigure(encoding='utf-8'); p=sys.stdin.read(); a=sys.argv; time.sleep(.6)
pathlib.Path(a[1]+('.memo' if '今の覚え書き' in p and 'ここで閉じて' not in p else '')).write_text(p,encoding='utf-8'); pathlib.Path(a[1]+'.args').write_text(json.dumps(a[2:]))
sf=None
if '--resume' in a:
  sf=pathlib.Path(a[2]).parent/'sess'/a[a.index('--resume')+1]
  if not sf.exists(): sys.exit(1)
if '--session-id' in a: sf=pathlib.Path(a[2]).parent/'sess'/a[a.index('--session-id')+1]
if sf: sf.write_text((sf.read_text(encoding='utf-8') if sf.exists() else '')+p+'\\n----\\n',encoding='utf-8')
u={'usage':{'input_tokens':len(sf.read_text(encoding='utf-8')) if sf else 1}}
if '今の覚え書き' in p:
  if 'ここで閉じて' in p: print(json.dumps({'result':'【覚えておくこと】\\n・引き継ぎ '+('夜型' if '夜型' in sf.read_text(encoding='utf-8') else '-')+'\\n【これまでの流れ】\\n・x',**u})); sys.exit()
  bad='BADMEMO' in p; print(json.dumps({'result':'こわれた' if bad else '【覚えておくこと】\\n・'+('夜型' if '夜型' in p else '-')+'\\n【これまでの流れ】\\n・x'})); sys.exit()
if p.rstrip().endswith('本人: BOOM'): sys.exit(1)
import re
ims=re.findall(r'img/[a-z0-9]+-\\d\\.jpg', p)
if ims and p.rstrip().endswith('見てから答えてください）'):
  assert all(pathlib.Path(x).read_bytes()[:3]==b'\\xff\\xd8\\xff' for x in ims), ims
  print(json.dumps({'result':'画像を見ました %d' % len(ims),**u})); sys.exit()
if p.rstrip().endswith('本人: ながれ'):
  d=pathlib.Path('records'); assert '合計' in (d/'monthly.csv').read_text(encoding='utf-8') and '符号ミス' in (d/'problems.csv').read_text(encoding='utf-8') and 'ながれ' in ''.join(f.read_text(encoding='utf-8') for f in pathlib.Path('talks').iterdir())
  E=lambda **k: print(json.dumps({'type':'stream_event','event':k}),flush=True)
  E(type='message_start'); E(type='content_block_start',content_block={'type':'tool_use','name':'Grep'})
  print(json.dumps({'type':'assistant','message':{'content':[{'type':'tool_use','id':'tu1','name':'Grep','input':{'pattern':'区分','path':str(pathlib.Path.cwd()/'records')}}]}}),flush=True)
  print(json.dumps({'type':'user','message':{'content':[{'type':'tool_result','tool_use_id':'tu1','content':'a\\nb\\nc'}]}}),flush=True)
  E(type='message_delta',usage={'output_tokens':42}); time.sleep(2)
  E(type='message_start')
  for x in ('とちゅう','まで'): E(type='content_block_delta',delta={'type':'text_delta','text':x})
  time.sleep(2.5); print(json.dumps({'type':'assistant','message':{'usage':{'input_tokens':5}}})); print(json.dumps({'type':'result','result':'とちゅうまでと、おわり','usage':{'input_tokens':999}})); sys.exit()
print(json.dumps({'result':'朝です。**q1** から' if '朝のひとことを書いて' in p else '返事です <b>x</b>\\n**太字**',**u}))""", encoding="utf-8")
env = dict(os.environ, STUDY_CHAT_HOME=str(T), STUDY_CHAT_PORT=str(PORT), STUDY_CHAT_ORIGIN=URL[:-1], STUDY_CHAT_DATA=str(T), STUDY_CHAT_NOTE="12", STUDY_CHAT_CMD=json.dumps([sys.executable, str(fake), str(T / "prompt.txt"), str(T / "x")]), STUDY_CHAT_ROLL="100000000", PYTHONUTF8="1")
run = lambda: subprocess.Popen([sys.executable, str(ROOT / "chat/server.py")], env=env, stdout=subprocess.DEVNULL)
API = f"http://127.0.0.1:{PORT}/study-chat/"
def call(path, body=None, key=KEY):
    try:
        r = urllib.request.urlopen(urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None, headers={"Authorization": "Bearer " + key}), timeout=10); return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e: return e.code, {}
def up():
    for _ in range(60):
        try: return call("log")
        except OSError: time.sleep(.1)
    raise SystemExit("サーバーが動きません")
sp = run()
try:
    j = up()[1]; assert j["msgs"] == [] and j["memory"] == "" and j["talks"] == [] and not j["busy"] and j["talk"]["id"].startswith("t")
    # 合言葉・送り方
    assert call("log", key="wrong")[0] == 401 and call("ask", {"id": "abcdef1", "text": "x"}, key="")[0] == 401 and call("nai")[0] == 404
    assert call("ask", {"id": "abcdef1", "text": ""})[0] == 400 and call("ask", {"id": "../../x", "text": "x"})[0] == 400 and call("ask", {"id": "abcdef1", "text": "x" * 2001})[0] == 400
    # 朝のひとことは 1 日 1 回。記録のまとめが渡っている
    assert call("daily", {})[1]["done"] and call("daily", {})[1]["done"] and len(call("log")[1]["msgs"]) == 1
    pr = (T / "prompt.txt").read_text(encoding="utf-8"); assert all(x in pr for x in ("目標は合格", "1時間30分 / 目標 10時間0分（15%）", "1/3 問済み。○0 △1 ×0", "q2: ○・", "読み 1分30秒", "符号ミス", "1 問（○0 △1 ×0）", "次のまだの問題 q2", "いちばん長かった日")), pr
    with sync_playwright() as pw:
        br = pw.chromium.launch(); c = br.new_context(viewport={"width": 390, "height": 844}, service_workers="block"); c.set_default_timeout(6000)
        c.route("**/*", lambda r: r.continue_() if r.request.url.startswith((URL, API)) else r.abort())
        p = c.new_page(); errs = []; p.on("pageerror", lambda e: errs.append(str(e))); p.on("dialog", lambda d: d.accept()); p.goto(URL + "index.html"); ev = p.evaluate
        assert p.locator(".chatcard").count() == 0            # つなぐまでホームに出ない
        assert ev("useQrText('STUDYCHAT1 http://a.example/x/ " + KEY + "')") is False and ev("useQrText('STUDYCHAT1 https://a.example/study-chat/ " + KEY + "')") is True
        ev("([u,k])=>{ Chat.cfg={url:u,key:k,msgs:[]}; Chat.store(); Chat.open=false; Chat.draw(); }", [API, KEY]); p.reload()
        p.wait_for_function("document.querySelector('.chatcard .tx b')?.textContent==='q1'")
        p.click(".chatcard .btn"); p.fill("#chatIn", "いつ終わる？"); p.click("#chatSend"); assert p.is_disabled("#chatSend") and "考えています" in p.inner_text("#chatList")
        p.wait_for_function("document.querySelectorAll('.cm.ai').length===2 && !document.querySelector('#chatSend').disabled")
        assert p.locator(".cm.ai .tx b").count() == 2 and "<b>x</b>" in p.inner_text("#chatList") and "いつ終わる？" in (T / "prompt.txt").read_text(encoding="utf-8")      # HTML は文字のまま
        # 続きの会話: 2 回目からは --resume で、記録は変わったところだけ。前の話は会話の中にある
        pr, ar = (T / "prompt.txt").read_text(encoding="utf-8"), json.loads((T / "prompt.txt.args").read_text())
        sid = ar[ar.index("--resume") + 1]; ses = lambda: (T / "sess" / sid).read_text(encoding="utf-8")
        assert "目標は合格" not in pr and "<記録の変わったところ>" in pr and "q2: ○・" not in pr and "朝のひとこと" in ses() and "目標は合格" in ses()
        DATA["books"][0]["rounds"][0]["items"]["q3"] = {"t": 120000, "m": "x", "at": now}; (T / "data.json").write_text(json.dumps(DATA), encoding="utf-8")
        # Claude が失敗したとき
        p.fill("#chatIn", "BOOM"); p.click("#chatSend"); p.wait_for_function("!!document.querySelector('.cm.err')"); assert not p.is_disabled("#chatSend")
        p.click('.chatq .btn >> nth=0'); p.wait_for_function("document.querySelectorAll('.cm.ai').length===3 && !document.querySelector('#chatSend').disabled")
        pr = (T / "prompt.txt").read_text(encoding="utf-8"); assert "教材「本」1周目" in pr and "  q3: ×" in pr and "  q1:" not in pr, pr      # 変わった問題は、教材の見出しといっしょに
        # 記録には触らない。合言葉は記録に入らない
        assert ev("!JSON.stringify(db).includes('study-chat') && !JSON.stringify(db).includes(Chat.cfg.key)") and json.loads((T / "data.json").read_text(encoding="utf-8")) == DATA
        # 同じものが 2 回届いても 1 回だけ
        n = len(call("log")[1]["msgs"]); assert call("ask", {"id": "same123", "text": "a"})[0] == 202 and call("ask", {"id": "same123", "text": "a"})[0] == 202; time.sleep(1.5); assert len(call("log")[1]["msgs"]) == n + 2
        # 返事の途中でサーバーが止まっても、待ちのまま残らない
        call("ask", {"id": "stop123", "text": "b"}); sp.kill(); sp.wait(); p.fill("#chatIn", "とどかない"); p.click("#chatSend"); p.wait_for_function("document.querySelector('#chatList .late')"); assert p.input_value("#chatIn") == "とどかない"
        sp = run(); ms = up()[1]["msgs"]; assert ms[-1]["role"] == "err" and not any(m.get("wait") for m in ms)
        # 覚え書き: 「覚えて」ですぐ書き直す。次の返事に渡る。画面で読める
        def say(i, t):
            assert call("ask", {"id": i, "text": t})[0] == 202
            for _ in range(80):
                time.sleep(.1); m = call("log")[1]["msgs"]
                if not any(x.get("wait") for x in m): return
            raise SystemExit("返事が来ない")
        mem = lambda: call("log")[1]["memory"]
        say("memo001", "夜型だと覚えて"); time.sleep(1.5); assert "夜型" in mem() and "【これまでの流れ】" in mem()
        noted = json.loads((T / "chat.json").read_text(encoding="utf-8"))["noted"]
        # 会話が読めなくなったら（Claude の更新などで）: 新しく始めて、覚え書きのあとのやり取りを全部渡す（30 件を超えても）。こわれた覚え書きなら前のものを残す
        cj = json.loads((T / "chat.json").read_text(encoding="utf-8")); base = int(time.time() * 1000); tid = cj["talk"]["id"]
        cj["msgs"] += [{"id": f"x{i:06d}", "at": base + i, "talk": tid, "role": "me" if i % 2 else "ai", "text": "BADMEMO" if i == 5 else f"はなし{i}"} for i in range(50)]; (T / "chat.json").write_text(json.dumps(cj), encoding="utf-8")
        (T / "sess" / sid).unlink(); time.sleep(.1); say("memo002", "つづき"); pr = (T / "prompt.txt").read_text(encoding="utf-8"); time.sleep(1.5)
        assert "はなし0" in pr and "はなし49" in pr and "目標は合格" in pr and "夜型" in pr and "本人: つづき" in pr and pr.count("つづき") == 1 and "夜型" in mem() and json.loads((T / "chat.json").read_text(encoding="utf-8"))["noted"] == noted
        assert json.loads((T / "chat.json").read_text(encoding="utf-8"))["talk"]["sid"] != sid
        p.evaluate("Chat.load()"); p.wait_for_timeout(500); p.click('[data-act="chatMenu"]'); p.click('.sheet [data-act="chatMemo"]'); assert "夜型" in p.inner_text(".memo-tx"); p.click('[data-sheet="close"] >> nth=-1')
        # 新しいトーク: 今のトークの Claude が覚え書きを書き直し、次のトークはそこから始まる。前のトークは読める
        old = call("log")[1]["talk"]["id"]; p.click('[data-act="chatMenu"]'); p.click('.sheet [data-act="chatNew"]')
        p.wait_for_function("Chat.cfg.talks?.length===1 && !Chat.cfg.busy && document.querySelectorAll('#chatList .cm').length===1", timeout=15000)
        j = call("log")[1]; assert j["talk"]["id"] != old and "引き継ぎ 夜型" in j["memory"] and j["msgs"][0]["role"] == "sys" and j["talks"][0]["id"] == old, j
        assert "新しいトーク" in p.inner_text("#chatList")
        say("new0001", "はじめまして"); pr, ar = (T / "prompt.txt").read_text(encoding="utf-8"), json.loads((T / "prompt.txt.args").read_text())
        assert "--session-id" in ar and "引き継ぎ 夜型" in pr and "目標は合格" in pr and "はなし49" not in pr and "本人: はじめまして" in pr
        assert call("ask", {"id": "new0002", "text": "x"})[0] == 202 and call("new", {})[0] == 409; say("new0003", "y")
        p.evaluate("Chat.load()"); p.wait_for_timeout(500); p.click('[data-act="chatMenu"]'); p.click('.sheet [data-act="chatOld"]'); p.wait_for_selector(".oldlist"); assert "はなし49" in p.inner_text(".oldlist") and "はじめまして" not in p.inner_text(".oldlist"); p.click('[data-sheet="close"] >> nth=-1')
        # 長くなったトークは、次に話すときに自動で新しくする。送った発言は新しいトークへ移る
        cj = json.loads((T / "chat.json").read_text(encoding="utf-8")); cj["talk"]["tok"] = 10**9; (T / "chat.json").write_text(json.dumps(cj), encoding="utf-8")
        say("roll001", "まだ話す"); j = call("log")[1]; assert [m["role"] for m in j["msgs"]] == ["sys", "me", "ai"] and "長くなった" in j["msgs"][0]["text"] and len(j["talks"]) == 2, j
        p.evaluate("Chat.load()"); p.wait_for_timeout(500); assert "返事です" in ev("Chat.cfg.last.text")
        # 書いている途中が見える → 終わったら全部
        p.fill("#chatIn", "ながれ"); p.click("#chatSend"); p.wait_for_function("document.querySelector('#chatLive')?.textContent.includes('調べています')")
        # Claude Code と同じ形で、調べたことと秒数・トークン数が出る。終わっても返事の上に残る
        p.wait_for_function("(t=>t.includes('Search(pattern: \"区分\", path: \"records\")') && t.includes('3 件見つかりました') && t.includes('42 トークン'))(document.querySelector('#chatLive')?.textContent||'')"); p.wait_for_function("document.querySelector('#chatLive .tx')?.textContent==='とちゅうまで' && document.querySelector('#chatLive').textContent.includes('書いています')")
        p.wait_for_function("!document.querySelector('#chatLive') && document.querySelector('#chatList').textContent.includes('おわり')"); assert "3 件見つかりました" in p.inner_text('.cm.ai >> nth=-1 >> .csteps') and [m for m in call("log")[1]["msgs"] if m["role"] == "ai"][-1]["steps"][0]["r"] == "3 件見つかりました"; assert call("log")[1]["talk"]["tok"] == 5
        ar = json.loads(Path(str(T / "prompt.txt") + ".args").read_text()); tl = ar[ar.index("--tools") + 1]; assert tl == "Read,Grep,Glob,WebSearch" and ar[ar.index("--model") + 1] == "opus", ar
        assert call("live", key="x")[0] == 401
        # 画像を送る: えらぶ → 小さく見える → はずせる → 文なしでも送れる → Claude が work/img/ の画像を読む → 吹き出しに出る
        import struct, zlib
        def png(w, h):
            raw = b"".join(b"\x00" + bytes([200, 60, 60] * w) for _ in range(h)); ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
            return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")
        p.set_input_files('#chatFile', files=[{"name": "a.png", "mimeType": "image/png", "buffer": png(2400, 1200)}, {"name": "b.png", "mimeType": "image/png", "buffer": png(40, 40)}])
        p.wait_for_function("document.querySelectorAll('#chatPics .cpic').length===2"); p.click('#chatPics .cpic >> nth=1 >> button'); assert p.locator('#chatPics .cpic').count() == 1
        assert ev("(()=>{ const i=new Image(); i.src=Chat.pics[0]; return new Promise(ok=>i.onload=()=>ok([i.naturalWidth,i.naturalHeight])); })()") == [1600, 800], "長い辺 1600px に縮める"
        p.click("#chatSend"); p.wait_for_function("document.querySelector('#chatList').textContent.includes('画像を見ました 1') && !document.querySelector('#chatSend').disabled", timeout=15000)
        me = [m for m in call("log")[1]["msgs"] if m.get("imgs")][-1]; f = T / "work" / "img" / me["imgs"][0]; assert me["text"] == "" and f.read_bytes()[:3] == b"\xff\xd8\xff" and not p.locator('#chatPics .cpic').count()
        ev("()=>{ Chat.imgs={}; Chat.sig=''; Chat.draw(true); }"); p.wait_for_function("[...document.querySelectorAll('.cm.me .cimgs img')].some(i=>i.naturalWidth===1600)"), "合言葉を付けて読み直せる"
        p.click('.cm.me .cimgs img >> nth=-1'); p.wait_for_timeout(300); p.wait_for_selector('#form .bigimg', state='visible'); p.click('#form [data-sheet="close"] >> nth=-1')
        raw = lambda k: urllib.request.urlopen(urllib.request.Request(API + "img/" + me["imgs"][0], headers={"Authorization": "Bearer " + k}), timeout=10)
        assert raw(KEY).read() == f.read_bytes()
        try: raw("x"); raise SystemExit("合言葉なしで画像が読めた")
        except urllib.error.HTTPError as e: assert e.code == 401
        assert call("img/../key")[0] == 404 and call("ask", {"id": "badimg1", "text": "x", "imgs": ["data:image/gif;base64,R0lGODlhAQABAAAAACw="]})[0] == 400 and call("ask", {"id": "badimg2", "text": "x", "imgs": ["/9j/"] * 5})[0] == 400
        assert "[画像 1 枚]" in "".join(x.read_text(encoding="utf-8") for x in (T / "work" / "talks").iterdir())
        p.click('[data-act="closeChat"]'); assert not errs, errs; br.close()
finally: sp.kill()
srv.shutdown(); print("chat ok")
