"""アプリの中の対話（VPS で動く）。記録を読んで claude -p に答えてもらう。記録（data.json）は読むだけで、書かない。
1 つのトーク = 1 つの Claude Code の会話（--session-id で始めて、--resume で続ける）。Claude Code と同じように前の話を覚えていて、長くなると自動で要約される。
「新しいトーク」では、今のトークの Claude に覚え書きを書き直してもらい、次のトークはその覚え書きから始める。
  python3 chat/server.py          サービス（127.0.0.1:8793、外へは Caddy の /study-chat/*）
  python3 chat/server.py daily    毎朝のひとことを頼む（cron）
  python3 chat/server.py push     やり取りを study-data の chat.json に写す（cron。変わったときだけ）
秘密と記録は ~/.study-chat/（key = 合言葉、chat.json = やり取り）。公開リポジトリなので、ここに個人のことや合言葉を書かない。
本人の目標などは study-data の profile.md（非公開）に書く。"""
import base64, csv, datetime as D, hmac, json, os, re, subprocess, sys, tempfile, threading, time, urllib.request, uuid
from collections import Counter, defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HOME = Path(os.environ.get("STUDY_CHAT_HOME", Path.home() / ".study-chat"))
PORT = int(os.environ.get("STUDY_CHAT_PORT", "8793"))
ORIGIN = os.environ.get("STUDY_CHAT_ORIGIN", "https://syuta-chiba.github.io")
REPO, MODEL = "syuta-chiba/study-data", os.environ.get("STUDY_CHAT_MODEL", "opus")      # 対話。覚え書きの書き直し（会話とは別のもの）は sonnet
VER = 3      # 話し方の決まり（SYSTEM）や道具を変えたら増やす。会話は始めたときの決まりのまま続くので、番号がちがうトークは次に話すとき新しい会話で始め直す（やり取りは渡す）
TOOLS, LIVE = "Read,Grep,Glob,WebSearch", {}      # LIVE = いま書いている途中の返事 {text, doing, steps, t0, out}。steps = Claude Code と同じ形の、調べたことの行
BASE, MAX_TEXT, MAX_DAY, KEEP = "/study-chat/", 2000, 80, 3000
MAX_IMG, IMG_BYTES = 4, 4_000_000      # 1 回に送れる画像の数と、1 枚の大きさ（アプリで縮めてから送る）
IMG_TYPES = {b"\xff\xd8\xff": "jpg", b"\x89PNG": "png"}
RECENT, NOTE = 30, int(os.environ.get("STUDY_CHAT_NOTE", "20"))      # そのまま渡す件数、メモを書き直す間隔（NOTE < RECENT なので、すき間ができない）
ROLL = int(os.environ.get("STUDY_CHAT_ROLL", "120000"))      # トークがこの長さ（トークン）を超えたら、覚え書きに引き継いで新しいトークにする
LOCK, WORK = threading.Lock(), threading.Lock()
MARK = {"o": "○", "x": "×", "t": "△"}

SYSTEM = """あなたは、受験勉強をしている人の学習コーチです。勉強管理アプリの中の小さな対話画面で話します。
- やさしい日本語で、具体的に答える。かんたんな質問は 2〜6 文。分析・計画・解き方を聞かれたときは、必要なだけ書いてよい（結論を先に）。
- 記録はトークの最初に全部、そのあとは本人の発言のたびに「変わったところ」だけを渡す。同じ項目は、いちばん新しく渡した行が正しい。
- 渡された「記録」と、下のファイルの数字だけを根拠にする。記録にないことは「記録からはわかりません」と言い、数字を作らない。計算済みの数字があればそれを使う。「昨日」「今日」の話は、その日の行の数字だけを使い、全体の数字と混ぜない。
- 数が少ないとき（目安: 10 問未満）は、まだ参考だと一言そえる。
- むやみにほめない。よくない所もはっきり、責めない言い方で伝える。最後は次にやることを 1 つに絞る。
- 「覚え書き」は前のトークから覚えていること。自然に使う。覚えて・忘れてと言われたら、そうすると答える（書き直しは自動で行われる）。覚え書きにもこのトークにもない昔の話は、覚えているふりをしない。
- 記録を直す・消す、アプリの機能を変えることはできない。頼まれたら、できないと伝える。
- 数学の質問には解き方を答えてよい。自信がないときはそう言う。
- 本人が画像（問題・答案・ノートの写真など）を送ったら、書いてある場所を Read で開いて見てから答える。読み取れないところは推測せず、そう伝える。画像の場所（ファイル名）は本人に言わない。
- 渡された記録で足りないとき（昔のこと、教材ごとの細かい数字、前に話したこと）は、推測せずに、今いるフォルダのファイルを Read・Grep で調べてから答える。足りるときは調べずにすぐ答える。
  records/daily.csv = 日×教材の時間（分）、records/weekly.csv・records/monthly.csv = 週・月×教材の合計（分、計算済み。自分で足し算せずこれを使う）、records/log.csv = 1 件ずつの記録とメモ、records/problems.csv = 問題ごとの印・時間・読み・メモ（全部の教材と回）、talks/年-月.txt = これまでの対話の原文
- 入試の日程や配点など外の事実は、WebSearch で調べてよい。どこの情報かを一言そえる。検索の言葉に本人の個人的なことを入れない。
- 調べる前の「調べます」のような前置きは書かない。返事には調べた結果だけを書く。ファイル名は本人に言わない。
- 画面は文字だけ。見出し・表・コード・LaTeX は使わない。箇条書きは「・」、強調したい所だけ **太字**。式は x^2、∫、√ のような文字で書く。"""
DAILY = """今日の朝のひとことを書いてください。3〜4 文。
1. 昨日の勉強時間と結果を数字で 1 つ。昨日の記録がなければ責めずにそう書く
2. 今週の目標まで、あと 1 日どのくらい必要か、または気づいたことを 1 つ
3. 今日やることを 1 つ（問題の番号や単元がわかれば具体的に）
あいさつは短く。前の日と同じ言い方・同じ話題をくり返さない。"""

MEMO_HEAD = """あなたは、学習コーチの「覚え書き」を書き直す係です。今の覚え書きと、そのあとの新しい対話を渡すので、両方をまとめた新しい覚え書きの全文だけを返してください。次の対話では、古い会話の代わりにこれだけが渡されます。
"""
HANDOFF = """このトークをここで閉じて、新しいトークにします。次のトークのあなたには、このトークの代わりに「覚え書き」だけが渡されます。
下の今の覚え書きに、このトークで話したことを足した、新しい覚え書きの全文だけを返してください（前置きやあいさつは書かない）。
"""
MEMO_RULE = """形（この 2 つの見出しだけ。箇条書きは「・」）:
【覚えておくこと】 本人の希望・決めたこと・約束・使っている本・生活の都合・話し方の好み・苦手なところ。日付が大事なら付ける
【これまでの流れ】 日付ごとに 1〜2 行。何を相談して、何が決まり、何が途中か
決まり:
- 今の覚え書きにあることは、本人が取り消した・変わった・「忘れて」と言ったとき以外は残す。変わったことは新しいほうに直す
- 本人が言ったことと、コーチの提案を区別する。提案は「提案（返事なし）」のように書く
- 勉強時間や正答率などの数字は、いつも別に渡されるので書かない。書くなら日付を付ける
- 対話にないことを足さない。全部で 5000 字まで。長くなったら【これまでの流れ】の古い日からまとめて短くする"""
MEMO = MEMO_HEAD + MEMO_RULE


def load():
    try: c = json.loads((HOME / "chat.json").read_text(encoding="utf-8"))
    except FileNotFoundError: c = {"msgs": []}
    for m in c["msgs"]: m.setdefault("talk", "t0")      # トークを分ける前のやり取り
    if not c.get("talk"): c["talk"] = new_talk(); store(c)
    return c

def new_talk():
    t = int(time.time() * 1000); return {"id": f"t{t}", "sid": "", "at": t, "tok": 0}      # sid = Claude の会話。まだ話していなければ空

def store(c):
    old, c["msgs"] = c["msgs"][:-KEEP], c["msgs"][-KEEP:]
    if old:      # 古い分も消さない
        with open(HOME / "old.jsonl", "a", encoding="utf-8") as f: f.writelines(json.dumps(m, ensure_ascii=False) + "\n" for m in old)
    t = HOME / "chat.json.tmp"; t.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8"); t.replace(HOME / "chat.json")

def memory(): return (HOME / "memory.md").read_text(encoding="utf-8") if (HOME / "memory.md").exists() else ""
def key(): return (HOME / "key").read_text().strip()

def gh_file(path):
    f = os.environ.get("STUDY_CHAT_DATA")            # テスト用: フォルダから読む
    if f:
        p = Path(f) / path; return p.read_text(encoding="utf-8") if p.exists() else None
    r = subprocess.run(["gh", "api", f"repos/{REPO}/contents/{path}", "-H", "Accept: application/vnd.github.raw"], capture_output=True, text=True, encoding="utf-8", timeout=40, stdin=subprocess.DEVNULL)
    if r.returncode == 0: return r.stdout
    if "404" in r.stderr: return None
    raise RuntimeError("GitHub から記録を読めませんでした")


# ---------- 記録のまとめ（数字は Python で計算して渡す） ----------
JST = D.timezone(D.timedelta(hours=9))
WD = "月火水木金土日"
def ts(ms): return D.datetime.fromtimestamp(ms / 1000, JST)
def hm(ms):
    m = int(max(0, ms) // 60000); return f"{m // 60}時間{m % 60}分" if m >= 60 else f"{m}分"
def ms_(ms):
    s = int(max(0, ms) // 1000); return f"{s // 60}分{s % 60:02d}秒"
def dlab(d): return f"{d.month}/{d.day}({WD[d.weekday()]})"
def pc(a, b): return f"{round(a / b * 100)}%" if b else "—"

def books_q(b):
    """アプリの probs() と同じ数え方: 小問に分けても 1 問。全部付いたら済み、× があれば ×、△ があれば △"""
    st, secs = b.get("start") or 1, b.get("secs") or []
    def name(n):
        for s in secs:
            if s["from"] <= n <= s["to"]: return (f"{s.get('lp') or ''}{s['ls'] + n - s['from']}" if s.get("ls") is not None else f"{b.get('prefix', '')}{n}"), s["name"]
        return f"{b.get('prefix', '')}{n}", ""
    for r in b["rounds"]:
        out = []
        for n in range(st, st + b.get("count", 0)):
            base = f"{b.get('prefix', '')}{n}"; k = (b.get("parts") or {}).get(base, 1)
            ids = [base] if k <= 1 else [f"{base}-{i}" for i in range(1, k + 1)]
            its = [r["items"].get(i) or {} for i in ids]; ms = [i.get("m") for i in its]
            nm, sec = name(n)
            out.append({"n": nm, "sec": sec, "m": ("x" if "x" in ms else "t" if "t" in ms else "o") if all(ms) else None, "ms": ms, "t": sum(i.get("t") or 0 for i in its),
                        "rt": sum(i.get("rt") or 0 for i in its), "at": max([i.get("at") or 0 for i in its]), "memo": " / ".join(x for x in ((b.get("memo") or {}).get(i) for i in ids) if x)})
        yield r["name"], out

def summary(d, now=None):
    now = now or D.datetime.now(JST); today = now.date(); L = []
    S = {s["id"]: s["name"] for s in d.get("subjects", [])}; B = {b["id"]: b for b in d.get("books", [])}
    day, wk, mon, bk, bkw = Counter(), Counter(), Counter(), defaultdict(Counter), Counter()
    ws = today - D.timedelta(today.weekday()); sub = Counter()
    for l in d.get("log", []):
        x = ts(l["d"]).date(); day[x] += l["ms"]; w = x - D.timedelta(x.weekday()); wk[w] += l["ms"]; mon[f"{x:%Y-%m}"] += l["ms"]
        n = B[l["book"]]["name"] if l.get("book") in B else "教材なし"; bk[S.get(l.get("sub"), "?")][n] += l["ms"]
        if w == ws: bkw[n] += l["ms"]
        if (today - x).days < 28: sub[S.get(l.get("sub"), "?")] += l["ms"]
    L.append(f"いま: {today:%Y年}{dlab(today)} {now:%H:%M}")
    for e in d.get("exams", []): L.append(f"試験: {e['name']} {e['date']}（あと {(D.date.fromisoformat(e['date']) - today).days} 日）")
    goal = next((g["min"] for g in reversed(d.get("weekGoals") or []) if g["from"] <= str(ws)), 0); left = 7 - today.weekday()
    L.append(f"今週（月曜から）: {hm(wk[ws])}" + (f" / 目標 {hm(goal * 60000)}（{int(wk[ws] / (goal * 60000) * 100)}%）。残り {hm(goal * 60000 - wk[ws])}、今日を入れて {left} 日なので 1 日 {hm((goal * 60000 - wk[ws]) / left)}" if goal else ""))
    sw = d.get("sw")
    if sw: L.append(f"まだ「記録」を押していない計測: {hm(sw.get('acc', 0) + (now.timestamp() * 1000 - sw['run'] if sw.get('run') else 0))}（{'計測中' if sw.get('run') else '一時停止中'}。合計には入っていない）")
    L.append("日ごと（新しい順、14 日）: " + "、".join(f"{dlab(x)} {hm(day[x])}" for x in (today - D.timedelta(i) for i in range(14))))
    if day: mx = max(day, key=day.get); L.append(f"全部の期間でいちばん長かった日: {mx.year}/{dlab(mx)} {hm(day[mx])}。いちばん長かった週: {max(wk, key=wk.get)} からの週 {hm(max(wk.values()))}（上の 14 日・下の 8 週は、最近の分だけ）")
    L.append("週ごと（月曜の日付、新しい順）: " + "、".join(f"{x.month}/{x.day}〜 {hm(wk[x])}" for x in (ws - D.timedelta(7 * i) for i in range(8))))
    L.append("月ごと: " + "、".join(f"{k} {hm(v)}" for k, v in sorted(mon.items())[-12:]))
    L.append("最近 28 日の科目: " + ("、".join(f"{k} {hm(v)}" for k, v in sub.most_common()) or "なし"))
    L.append("今週の教材: " + ("、".join(f"{k} {hm(v)}" for k, v in bkw.most_common()) or "なし"))
    L.append(f"これまでの合計 {hm(sum(day.values()))}。" + " ".join(f"[{s}] " + "、".join(f"{k} {hm(v)}" for k, v in c.most_common()) for s, c in bk.items()))
    for b in B.values():
        if b.get("noq"): continue
        for rn, qs in books_q(b):
            use = [q for q in qs if q["m"] or q["t"] or q["rt"] or any(q["ms"]) or q["memo"]]
            if not use: continue
            done = [q for q in qs if q["m"]]; c = Counter(q["m"] for q in done); tm = [q["t"] for q in done if q["t"]]; rd = [q for q in qs if q["rt"]]
            L.append(f"\n教材「{b['name']}」{rn}: {len(done)}/{len(qs)} 問済み。○{c['o']} △{c['t']} ×{c['x']}（正答率 {pc(c['o'], len(done))}、○＋△ {pc(c['o'] + c['t'], len(done))}）。1 問の平均 {ms_(sum(tm) / len(tm)) if tm else '—'}"
                     + (f"。締切 {b['target']}" if b.get("target") else "") + (f"。読み {len(rd)} 問、平均 {ms_(sum(q['rt'] for q in rd) / len(rd))}、読んでまだ解いていない {sum(not q['m'] for q in rd)} 問" if rd else ""))
            by = defaultdict(Counter)
            for q in done:
                if q["at"]: by[ts(q["at"]).date()][q["m"]] += 1
            if by: L.append("・印を付けた日ごとの問題数: " + "、".join(f"{'今日' if x == today else '昨日' if (today - x).days == 1 else ''}{dlab(x)} {sum(k.values())} 問（○{k['o']} △{k['t']} ×{k['x']}）" for x, k in sorted(by.items(), reverse=True)[:14]))
            if done and any(q["at"] for q in done):
                la = max(done, key=lambda q: q["at"]); nx = next((q for q in qs[qs.index(la) + 1:] + qs if not q["m"]), None)
                L.append(f"・最後に印を付けた問題 {la['n']}（済み）" + (f"、次のまだの問題 {nx['n']}" if nx else "、全問済み"))
            for s in b.get("secs") or []:
                g = [q for q in qs if q["sec"] == s["name"]]; e = [q for q in g if q["m"]]; k = Counter(q["m"] for q in e)
                L.append(f"・単元「{s['name']}」{g[0]['n'] if g else ''}〜{g[-1]['n'] if g else ''}: {len(e)}/{len(g)} 問済み" + (f"、○{k['o']} △{k['t']} ×{k['x']}" if e else ""))
            use.sort(key=lambda q: -q["at"])
            for q in use[:120]:
                L.append(f"  {q['n']}: {''.join(MARK.get(m, '・') for m in q['ms'])}" + (f" 解き {ms_(q['t'])}" if q["t"] else "") + (f" 読み {ms_(q['rt'])}" if q["rt"] else "") + (f" {dlab(ts(q['at']).date())}" if q["at"] else "") + (f" メモ「{q['memo'][:200]}」" if q["memo"] else ""))
    return "\n".join(L)[:40000]


# ---------- 返事を作る ----------
def write_files(data):
    """Claude が自分で調べるためのファイルを、今の記録から作り直す（元の記録には触らない）"""
    w = HOME / "work"; (w / "records").mkdir(parents=True, exist_ok=True); (w / "talks").mkdir(exist_ok=True)
    S = {s["id"]: s["name"] for s in data.get("subjects", [])}; B = {b["id"]: b for b in data.get("books", [])}
    def table(name, head, rows):
        with open(w / "records" / name, "w", encoding="utf-8", newline="") as f: c = csv.writer(f, lineterminator="\n"); c.writerow(head); c.writerows(rows)
    sums = {k: Counter() for k in ("daily", "weekly", "monthly")}; log = []
    for l in sorted(data.get("log", []), key=lambda l: l["d"]):
        t = ts(l["d"]); d = t.date(); who = (S.get(l.get("sub"), "?"), B[l["book"]]["name"] if l.get("book") in B else "教材なし")
        for k, p in (("daily", str(d)), ("weekly", f"{d - D.timedelta(d.weekday())}"), ("monthly", f"{d:%Y-%m}")): sums[k][(p, *who)] += l["ms"]; sums[k][(p, "合計", "")] += l["ms"]
        log.append([d, WD[d.weekday()], "" if l.get("manual") and not l.get("hm") else f"{t:%H:%M}", *who, round(l["ms"] / 60000, 1), l.get("note") or ""])
    for k, h in (("daily", "日付"), ("weekly", "週の月曜"), ("monthly", "月")): table(k + ".csv", [h, "科目", "教材", "分", "時間"], [[*a, int(v // 60000), hm(v)] for a, v in sorted(sums[k].items())])
    table("log.csv", ["日付", "曜日", "始めた時刻", "科目", "教材", "分", "メモ"], log)
    table("problems.csv", ["教材", "回", "単元", "問題", "印（小問ごと）", "解き（秒）", "読み（秒）", "印を付けた日", "メモ"],
          [[b["name"], rn, q["sec"], q["n"], "".join(MARK.get(m, "・") for m in q["ms"]), int(q["t"] // 1000), int(q["rt"] // 1000), ts(q["at"]).date() if q["at"] else "", q["memo"]] for b in B.values() if not b.get("noq") for rn, qs in books_q(b) for q in qs if q["t"] or q["rt"] or any(q["ms"]) or q["memo"]])
    ms = [json.loads(x) for x in (HOME / "old.jsonl").read_text(encoding="utf-8").splitlines()] if (HOME / "old.jsonl").exists() else []
    with LOCK: ms += load()["msgs"]
    by = defaultdict(list)
    for m in ms: by[f"{ts(m['at']):%Y-%m}"].append(m)
    for k, v in by.items(): (w / "talks" / f"{k}.txt").write_text("\n".join(f"[{ts(m['at']):%m/%d %H:%M}] {'本人' if m['role'] == 'me' else 'あなた'}: {m['text']}{pics(m)}" for m in v if m["role"] in ("me", "ai")), encoding="utf-8")

DOING = {"WebSearch": "ネットで調べています", "Read": "記録を調べています", "Grep": "記録を調べています", "Glob": "記録を調べています"}
def step_of(b):
    """道具を使った 1 回を、Claude Code と同じ形の 1 行にする（例: Read(records/daily.csv)）"""
    n, i = b.get("name"), b.get("input") or {}
    rel = lambda x: str(x or "").replace(str(HOME / "work") + "/", "")
    if n == "Read": f = rel(i.get("file_path")); return {"t": "Read(画像)" if f.startswith("img/") else f"Read({f})", "k": "img" if f.startswith("img/") else "read"}
    if n == "Grep": return {"t": f'Search(pattern: "{i.get("pattern", "")}"' + (f', path: "{rel(i["path"])}"' if i.get("path") else "") + ")", "k": "grep"}
    if n == "Glob": return {"t": f'Search(pattern: "{i.get("pattern", "")}")', "k": "glob"}
    if n == "WebSearch": return {"t": f'Web Search("{i.get("query", "")}")', "k": "web"}
    return {"t": str(n), "k": ""}
def result_of(k, r):
    """道具の結果を、Claude Code の ⎿ の行のように短く"""
    if r.get("is_error"): return "うまくいきませんでした"
    c = r.get("content"); t = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in (c or []) if isinstance(x, dict))
    n = len([x for x in t.splitlines() if x.strip()])
    if k == "img": return "画像を見ました"
    if k == "read": return f"{n} 行を読みました"
    if k == "grep": return "見つかりませんでした" if not n or t.startswith("No ") else f"{n} 件見つかりました"
    if k == "glob": return "見つかりませんでした" if not n or t.startswith("No ") else f"{n} 個のファイル"
    if k == "web": return "調べました"
    return ""

def ask_claude(prompt, system=SYSTEM, cap=12000, sid=None, resume=False, live=False):
    """sid がなければ、その場かぎり（道具なし）。あれば、その会話を始める（resume なら続ける）。ask_claude.tok に、今の会話の長さ（トークン）。live なら書いている途中を LIVE に出す"""
    (HOME / "work").mkdir(exist_ok=True)
    cmd = json.loads(os.environ["STUDY_CHAT_CMD"]) if os.environ.get("STUDY_CHAT_CMD") else ["claude", "-p", "--restricted", "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands", "--output-format", "stream-json", "--include-partial-messages", "--verbose"]
    # --restricted: コマンドは動かせず、読めるのは work/ の中だけ。書く道具は渡さない
    cmd = cmd + ["--model", MODEL if sid else "sonnet", "--tools", TOOLS if sid else "", "--system-prompt", system]
    if sid: cmd += ["--allowedTools", "WebSearch", *(["--fallback-model", "sonnet"] if MODEL != "sonnet" else [])]
    cmd += ["--resume" if resume else "--session-id", sid] if sid else ["--no-session-persistence"]
    j, use = {}, None
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8", cwd=HOME / "work"); kill = threading.Timer(420, p.kill); kill.start()
        try:
            try: p.stdin.write(prompt); p.stdin.close()
            except OSError: pass
            for line in p.stdout:
                try: e = json.loads(line)
                except ValueError: continue
                k = e.get("type")
                if k == "stream_event":
                    v = e["event"]; b, d = v.get("content_block") or {}, v.get("delta") or {}
                    if not live: continue
                    if v["type"] == "message_start": LIVE.update(text="", base=LIVE.get("out", 0))
                    elif v["type"] == "message_delta": LIVE["out"] = LIVE.get("base", 0) + ((v.get("usage") or {}).get("output_tokens") or 0)
                    elif b.get("type") == "tool_use": LIVE.update(text="", doing="画像を見ています" if LIVE.get("img") and b.get("name") == "Read" else DOING.get(b.get("name"), "調べています"))
                    elif b.get("type") == "thinking": LIVE.update(doing="考えています")
                    elif d.get("type") == "text_delta": LIVE.update(text=LIVE.get("text", "") + d["text"])
                elif k == "assistant":
                    msg = e.get("message") or {}; use = msg.get("usage") or use
                    if live:
                        for b in msg.get("content") or []:
                            if b.get("type") == "tool_use": st = step_of(b); st["id"] = b.get("id"); LIVE.setdefault("steps", []).append(st)
                elif k == "user" and live:      # 道具の結果
                    for r in (e.get("message") or {}).get("content") or []:
                        if isinstance(r, dict) and r.get("type") == "tool_result":
                            for st in LIVE.get("steps", []):
                                if st.get("id") == r.get("tool_use_id"): st["r"] = result_of(st.get("k"), r)
                elif k in (None, "result"): j = e
            p.wait()
        finally: kill.cancel(); p.poll() is None and p.kill()
        err.seek(0); bad = err.read().decode("utf-8", "replace")
    out = (j.get("result") or "").strip()
    if p.returncode or j.get("is_error") or not out:
        print("LLM_STATUS|ng|reason=" + (out or bad or "空の返事")[:300].replace("\n", " "), flush=True); raise RuntimeError("Claude の返事がありませんでした")
    u = use or j.get("usage") or {}; ask_claude.tok = sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"))
    print("LLM_STATUS|ok|", flush=True); return out[:cap]

def pics(m): return f" [画像 {len(m['imgs'])} 枚]" if m.get("imgs") else ""
def talk_of(ms): return "\n".join(f"[{ts(m['at']):%m/%d %H:%M}] {'本人' if m['role'] == 'me' else 'あなた'}: {m['text'][:1500]}{pics(m)}" for m in ms if m["role"] in ("me", "ai"))
def fresh(c): return [m for m in c["msgs"] if m["at"] > c.get("noted", 0) and m["role"] in ("me", "ai")]      # まだ覚え書きに入っていない発言

def remember(force=False):
    """覚え書きを書き直す。失敗しても、入っていない発言はそのまま渡し続けるので忘れない"""
    with LOCK: new = fresh(load())
    asked = any(m["role"] == "me" and re.search("覚え|おぼえ|忘れ|わすれ", m["text"]) for m in new)
    if not new or (len(new) < NOTE and not asked and not force): return True
    old = memory()
    try:
        t = ask_claude(f"<今の覚え書き>\n{old or '（まだない）'}\n</今の覚え書き>\n\n<新しい対話>\n{talk_of(new)}\n</新しい対話>\n\n新しい覚え書きの全文だけを書いてください。", MEMO, 9000)
        if "【覚えておくこと】" not in t or (len(old) > 600 and len(t) < len(old) * .5 and not asked): raise RuntimeError("覚え書きの形がおかしいので、前のものを残します")
    except Exception as e: return print("MEMO_ERR", type(e).__name__, str(e)[:200], flush=True)
    save_memory(t, new[-1]["at"]); return True

def save_memory(t, noted):
    p = HOME / "memory.md.tmp"; p.write_text(t, encoding="utf-8"); p.replace(HOME / "memory.md")
    with LOCK: c = load(); c["noted"] = max(c.get("noted", 0), noted); store(c)

def sent_path(t): return HOME / "work" / f"{t['sid']}.sent"
def changed(t, now_sum):
    """前に渡した記録から変わった行だけ。問題の行には、どの教材かがわかるよう見出しを付ける"""
    try: old = set(sent_path(t).read_text(encoding="utf-8").split("\n"))
    except FileNotFoundError: return now_sum
    out, head, shown = [], "", False
    for l in now_sum.split("\n"):
        if l.startswith("教材「"): head, shown = l, False
        if l and l not in old:
            if head and l != head and not shown: out.append(head)
            out.append(l); shown = shown or l == head or bool(head)
    return "\n".join(out) or "（前から変わっていません）"

def talk_turn(c, prompt_tail, mid=None):
    """今のトークで Claude に 1 回話してもらう。会話がなければ（または読めなくなっていたら）覚え書きと記録から始める"""
    t = c["talk"]; data = json.loads(gh_file("data.json") or "{}"); now_sum = summary(data); live = bool(mid); write_files(data)
    if t["sid"] and t.get("ver") == VER:
        try:
            text = ask_claude(f"<記録の変わったところ>\n{changed(t, now_sum)}\n</記録の変わったところ>\n\n{prompt_tail}", sid=t["sid"], resume=True, live=live)
            sent_path(t).write_text(now_sum, encoding="utf-8"); return text, ask_claude.tok
        except Exception as e: print("RESUME_ERR", str(e)[:200], flush=True)      # 会話が読めない: 新しく始めて、このトークのやり取りを渡す
    prof = gh_file("profile.md") or ""; mine = [m for m in fresh(c) + [m for m in c["msgs"] if m["talk"] == t["id"] and m["at"] <= c.get("noted", 0)] if m["id"] != mid]
    mine.sort(key=lambda m: m["at"]); t["sid"], t["ver"] = str(uuid.uuid4()), VER      # 覚え書きにまだ入っていない発言（前のトークの分も）と、このトークのやり取りは、そのまま渡す
    text = ask_claude(f"<本人について>\n{prof}\n</本人について>\n\n<覚え書き（前のトークから、あなたが覚えていること）>\n{memory() or '（まだない）'}\n</覚え書き>\n\n<記録>\n{now_sum}\n</記録>\n\n"
                      + (f"<覚え書きのあとのやり取り>\n{talk_of(mine[-200:])}\n</覚え書きのあとのやり取り>\n\n" if mine else "") + prompt_tail, sid=t["sid"], live=live)
    sent_path(t).write_text(now_sum, encoding="utf-8"); return text, ask_claude.tok

def close_talk(auto=False):
    """今のトークを閉じて新しいトークにする。覚え書きは、今のトークの Claude に書き直してもらう（だめなら、やり取りから書き直す）"""
    with LOCK: c = load(); t = c["talk"]; last = max([m["at"] for m in c["msgs"] if m["talk"] == t["id"]] or [0])
    ok = True
    if t["sid"] and last > c.get("noted", 0):
        old = memory()
        try:
            m = ask_claude(f"{HANDOFF}{MEMO_RULE}\n\n<今の覚え書き>\n{old or '（まだない）'}\n</今の覚え書き>", sid=t["sid"], resume=True, cap=9000)
            if "【覚えておくこと】" not in m or (len(old) > 600 and len(m) < len(old) * .5): raise RuntimeError("覚え書きの形がおかしい")
            save_memory(m, last)
        except Exception as e:
            print("HANDOFF_ERR", str(e)[:200], flush=True); ok = remember(force=True)
    elif last > c.get("noted", 0): ok = remember(force=True)
    if not ok: return False
    with LOCK:
        c = load(); c["talk"] = n = new_talk(); now = n["at"]
        for m in c["msgs"]: m.pop("wait", None) if m["role"] == "sys" else None
        c["msgs"].append({"id": f"s{now}", "at": now, "role": "sys", "talk": n["id"], "text": ("長くなったので、" if auto else "") + "新しいトークにしました。前のトークの内容は覚え書きに引き継いでいます"}); store(c)
    return True

def answer(mid, daily):
    """mid の発言（または朝のひとこと）への返事を、今のトークの続きとして作って足す。1 つずつ順番に"""
    with WORK:
        tok = 0; LIVE.clear(); LIVE["t0"] = time.time()
        try:
            with LOCK: c = load()
            if c["talk"].get("tok", 0) > ROLL and close_talk(auto=True):      # 長くなったトークは、次に話すときに覚え書きへ引き継いで新しくする
                with LOCK:
                    c = load(); x = next((m for m in c["msgs"] if m["id"] == mid), None)
                    if x: c["msgs"].remove(x); x["talk"] = c["talk"]["id"]; c["msgs"].append(x); store(c)
            if daily: tail = f"（{ts(time.time() * 1000):%m/%d %H:%M}。本人の発言ではなく、毎朝の自動の頼みです）\n{DAILY}"
            else:
                m = next(m for m in c["msgs"] if m["id"] == mid); tail = f"[{ts(m['at']):%m/%d %H:%M}] 本人: {m['text'] or '（文はなし）'}"
                if m.get("imgs"): LIVE["img"] = 1; tail += f"\n（本人が画像を {len(m['imgs'])} 枚送りました: {'、'.join('img/' + x for x in m['imgs'])}。Read で開いて見てから答えてください）"
            text, tok = talk_turn(c, tail, mid)
            with LOCK: c2 = load(); c2["talk"].update(sid=c["talk"]["sid"], tok=tok, ver=VER) if c2["talk"]["id"] == c["talk"]["id"] else None; store(c2)
            steps = [{"t": x["t"][:200], "r": x.get("r", "")} for x in LIVE.get("steps", [])][:40]      # 調べたことは返事に残す（Claude Code と同じように、あとから見える）
            new = {"role": "ai", "text": text, **({"steps": steps} if steps else {}), "secs": int(time.time() - LIVE.get("t0", time.time()))}
        except Exception as e:
            print("ERR", type(e).__name__, str(e)[:200], flush=True)
            if daily: return False
            new = {"role": "err", "text": "返事を作れませんでした。少し待って、もう一度送ってください"}
        now = int(time.time() * 1000)
        with LOCK:
            c = load(); m = {"id": f"a{now}", "at": now, "talk": c["talk"]["id"], **new}
            if daily: m["daily"] = 1
            else:
                for x in c["msgs"]:
                    if x["id"] == mid: x.pop("wait", None)
            c["msgs"].append(m); store(c)
        LIVE.clear(); remember()
        return True

def renew():
    with WORK:
        if close_talk(): return
        with LOCK:
            c = load(); now = int(time.time() * 1000)
            for m in c["msgs"]: m.pop("wait", None) if m["role"] == "sys" else None
            c["msgs"].append({"id": f"e{now}", "at": now, "role": "err", "talk": c["talk"]["id"], "text": "新しいトークにできませんでした。少し待って、もう一度ためしてください"}); store(c)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, code, obj=None):
        b = json.dumps(obj, ensure_ascii=False).encode() if obj is not None else b""
        self.send_response(code)
        for k, v in (("Access-Control-Allow-Origin", ORIGIN), ("Access-Control-Allow-Headers", "Authorization, Content-Type"), ("Access-Control-Allow-Methods", "GET, POST"), ("Access-Control-Max-Age", "600"), ("Vary", "Origin"), ("Cache-Control", "no-store"), ("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(b)))): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)
    def ok(self):
        a = self.headers.get("Authorization") or ""
        if hmac.compare_digest(a.encode("utf-8", "replace"), ("Bearer " + key()).encode()): return True
        time.sleep(.5); self.out(401, {"error": "合言葉がちがいます"}); return False
    def do_OPTIONS(self): self.out(204)
    def do_GET(self):
        g = re.fullmatch(re.escape(BASE) + r"img/([a-z0-9]{6,40}-\d\.(jpg|png))", self.path)
        if g:      # 送った画像（アプリは合言葉を付けて読む）
            if not self.ok(): return
            f = HOME / "work" / "img" / g[1]
            if not f.exists(): return self.out(404, {"error": "ありません"})
            b = f.read_bytes(); self.send_response(200)
            for k, v in (("Access-Control-Allow-Origin", ORIGIN), ("Vary", "Origin"), ("Cache-Control", "private, max-age=86400"), ("Content-Type", "image/jpeg" if g[2] == "jpg" else "image/png"), ("Content-Length", str(len(b)))): self.send_header(k, v)
            self.end_headers(); self.wfile.write(b); return
        if self.path == BASE + "live":      # 書いている途中（1 秒ごとに見に来るので軽く）
            if not self.ok(): return
            with LOCK: busy = any(m.get("wait") for m in load()["msgs"])
            return self.out(200, {"busy": busy, "text": LIVE.get("text", ""), "doing": LIVE.get("doing", ""), "steps": [{"t": x["t"][:200], "r": x.get("r", "")} for x in LIVE.get("steps", [])][-40:],
                                  "sec": int(time.time() - LIVE["t0"]) if LIVE.get("t0") else 0, "out": LIVE.get("out", 0)})
        if self.path.split("?")[0] != BASE + "log": return self.out(404, {"error": "ありません"})
        if not self.ok(): return
        q = re.search(r"[?&]talk=(t\d+)", self.path)
        with LOCK: c = load()
        ms, tid = c["msgs"], c["talk"]["id"]
        if q: return self.out(200, {"msgs": [m for m in ms if m["talk"] == q[1]][-300:]})      # 前のトークを読む
        talks = {}
        for m in ms: talks.setdefault(m["talk"], {"id": m["talk"], "at": m["at"], "n": 0, "first": ""}); x = talks[m["talk"]]; x["n"] += m["role"] in ("me", "ai"); x["first"] = x["first"] or (m["text"][:40] if m["role"] == "me" else "")
        busy = any(m.get("wait") for m in ms)      # 新しいトークにしている途中も含む
        last = next((m for m in reversed(ms) if m["role"] == "ai"), None)
        self.out(200, {"msgs": [m for m in ms if m["talk"] == tid][-60:], "talk": {"id": tid, "at": c["talk"]["at"], "tok": c["talk"].get("tok", 0)}, "busy": busy, "last": last,
                       "talks": [x for x in reversed(talks.values()) if x["id"] != tid and x["n"]][:50], "memory": memory()})
    def do_POST(self):
        p = self.path.split("?")[0]
        if p not in (BASE + "ask", BASE + "daily", BASE + "new"): return self.out(404, {"error": "ありません"})
        if not self.ok(): return
        try: n = int(self.headers.get("Content-Length") or 0); assert 0 <= n <= (MAX_IMG * IMG_BYTES * 4 // 3 + 20000 if p.endswith("ask") else 20000); j = json.loads(self.rfile.read(n) or b"{}"); assert isinstance(j, dict)
        except Exception: return self.out(400, {"error": "送り方がおかしいです"})
        now = int(time.time() * 1000)
        if p.endswith("new"):
            with LOCK:
                c = load()
                if any(m.get("wait") for m in c["msgs"]): return self.out(409, {"error": "返事を待っているところです。少し待ってください"})
                if not any(m["talk"] == c["talk"]["id"] and m["role"] in ("me", "ai") for m in c["msgs"]): return self.out(200, {"ok": True})      # まだ何も話していない
                c["msgs"].append({"id": f"w{now}", "at": now, "role": "sys", "talk": c["talk"]["id"], "text": "今のトークを覚え書きにまとめています…", "wait": 1}); store(c)
            threading.Thread(target=renew, daemon=True).start(); return self.out(202, {"ok": True})
        if p.endswith("daily"):      # 今日の分がもうあれば作らない
            with LOCK: done = any(m.get("daily") and ts(m["at"]).date() == ts(now).date() for m in load()["msgs"])
            return self.out(200, {"done": True}) if done else self.out(200 if (r := answer(None, True)) else 500, {"done": r})
        text, mid, raw = str(j.get("text") or "").strip(), str(j.get("id") or ""), j.get("imgs") or []
        if not (text or raw) or len(text) > MAX_TEXT or not re.fullmatch(r"[a-z0-9]{6,40}", mid): return self.out(400, {"error": f"文字は {MAX_TEXT} 字までです"})
        imgs = []      # 画像は work/img/ に置く（Claude が Read で見る。記録のリポジトリには入れない）
        try:
            assert isinstance(raw, list) and len(raw) <= MAX_IMG
            for i, x in enumerate(raw):
                b = base64.b64decode(str(x).split(",", 1)[-1], validate=True); ext = next(v for k, v in IMG_TYPES.items() if b.startswith(k)); assert len(b) <= IMG_BYTES
                imgs.append((f"{mid}-{i + 1}.{ext}", b))
        except Exception: return self.out(400, {"error": f"画像は {MAX_IMG} 枚まで、写真（JPEG・PNG）だけ送れます"})
        with LOCK:
            c = load()
            if any(m["id"] == mid for m in c["msgs"]): return self.out(202, {"ok": True})      # 同じものが 2 回届いた
            if sum(m["role"] == "me" and ts(m["at"]).date() == ts(now).date() for m in c["msgs"]) >= MAX_DAY: return self.out(429, {"error": "今日はたくさん話したので、続きは明日にしてください"})
            if any(m.get("wait") and m["role"] == "sys" for m in c["msgs"]): return self.out(409, {"error": "新しいトークにしているところです。少し待ってから送ってください"})
            if imgs:
                (HOME / "work" / "img").mkdir(parents=True, exist_ok=True)
                for nm, b in imgs: (HOME / "work" / "img" / nm).write_bytes(b)
            c["msgs"].append({"id": mid, "at": now, "role": "me", "talk": c["talk"]["id"], "text": text, **({"imgs": [x for x, _ in imgs]} if imgs else {}), "wait": 1}); store(c)
        threading.Thread(target=answer, args=(mid, False), daemon=True).start()
        self.out(202, {"ok": True})


def push():
    push1("chat.json", "pushed.json"); push1("memory.md", "pushed.md")

def push1(name, mark):
    t = (HOME / name).read_text(encoding="utf-8") if (HOME / name).exists() else ""; f = HOME / mark
    if not t or (name == "chat.json" and '"wait"' in t) or (f.exists() and f.read_text(encoding="utf-8") == t): return
    r = subprocess.run(["gh", "api", f"repos/{REPO}/contents/{name}", "--jq", ".sha"], capture_output=True, text=True, timeout=40, stdin=subprocess.DEVNULL)
    if r.returncode and "404" not in r.stderr: sys.exit("study-data を読めません")
    body = {"message": "対話を保存", "content": base64.b64encode(t.encode()).decode(), **({"sha": r.stdout.strip()} if r.returncode == 0 else {})}
    r = subprocess.run(["gh", "api", "-X", "PUT", f"repos/{REPO}/contents/{name}", "--input", "-"], input=json.dumps(body), capture_output=True, text=True, timeout=40)
    if r.returncode: sys.exit("study-data に保存できません: " + r.stderr[:200])
    f.write_text(t, encoding="utf-8")

def main():
    os.umask(0o077); a = sys.argv[1:]
    if a == ["push"]: return push()
    if a == ["daily"]:
        q = urllib.request.Request(f"http://127.0.0.1:{PORT}{BASE}daily", data=b"{}", headers={"Authorization": "Bearer " + key()})
        return print(D.datetime.now(JST).strftime("%m/%d %H:%M"), urllib.request.urlopen(q, timeout=400).read().decode())
    c = load()      # 動いている途中で止まった分は、待ちのまま残さない
    for m in [m for m in c["msgs"] if m.pop("wait", None)]: c["msgs"].insert(c["msgs"].index(m) + 1, {"id": "e" + m["id"], "at": m["at"] + 1, "role": "err", "talk": m["talk"], "text": "途中で止まりました。もう一度ためしてください"})
    if c["msgs"]: store(c)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()

if __name__ == "__main__": main()
