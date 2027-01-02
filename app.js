'use strict';
// 勉強管理: 科目 → 教材 → 問題。記録は iPhone の中 + GitHub（非公開リポジトリ）に自動保存。
const KEY = 's48-check-v1';          // 前の版と同じ場所（記録をそのまま引き継ぐ）
const SYNC_KEY = 'study-sync-v1';    // GitHub の設定（トークンは記録ファイルには入れない）
const MARK = {o:'○', x:'×', t:'△'};
const WD = '日月火水木金土';
const COMMON = ['英語', '数学', '国語', '理科', '社会'];
const BUILD = (() => { try{ return new URL(document.getElementById('appjs').src).searchParams.get('v') || ''; }catch(e){ return ''; } })();
const $ = s => document.querySelector(s);
const uid = () => Math.random().toString(36).slice(2, 9);

/* ---------- 日付・表示 ---------- */
const pad = n => String(n).padStart(2, '0');
const dayKey = ts => { const d = new Date(ts); return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}`; };
const kd = k => new Date(k + 'T00:00:00');
const today = () => dayKey(Date.now());
const daysBetween = (a, b) => Math.round((kd(b) - kd(a)) / 864e5);
const addDays = (k, n) => { const d = kd(k); d.setDate(d.getDate() + n); return dayKey(d); };
const dayLabel = k => { const d = kd(k); return `${d.getMonth()+1}/${d.getDate()}(${WD[d.getDay()]})`; };
const md = k => { const d = kd(k); return `${d.getMonth()+1}/${d.getDate()}`; };
const weekStart = k => { const d = kd(k); return addDays(k, -((d.getDay() + 6) % 7)); };   // 月曜はじまり
const dt = ts => { const d = new Date(ts); return `${d.getMonth()+1}/${d.getDate()}(${WD[d.getDay()]}) ${d.getHours()}:${pad(d.getMinutes())}`; };
function fmt(ms){ ms = Math.max(0, ms); const s = Math.floor(ms/1000), h = Math.floor(s/3600), m = Math.floor(s%3600/60);
  return (h ? h + ':' + pad(m) : m) + ':' + pad(s%60); }
function fmtH(ms){ ms = Math.max(0, ms); const m = Math.floor(ms/60000), h = Math.floor(m/60); return h ? `${h}時間${m%60}分` : `${m}分`; }
const pct = (a, b) => b ? Math.round(a/b*100) + '%' : '—';
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let toastT; function toast(msg){ const t = $('#toast'); t.textContent = msg; t.classList.add('show'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('show'), 2200); }

/* ---------- データ ---------- */
let db = load();
function load(){ let d = null; try{ d = JSON.parse(localStorage.getItem(KEY)); }catch(e){} return migrate(d); }
function emptyDb(){ return {v:2, exams:[], subjects:[], books:[], running:null, log:[], goalMin:0, weekGoals:[], updatedAt:0, backupAt:null}; }
// 前の版で教材・科目を計測中のまま開いたとき: ストップウォッチ（sw）に移す
function fixSw(d){ const r = d.running; if(!r || r.type !== 'free') return d;
  if(!d.sw){ const b = d.books.find(x => x.id === r.book); d.sw = {ss:r.start, sub:b ? b.subjectId : r.sub, ...(b ? {book:b.id} : {}), acc:0, run:r.start}; }
  d.running = null; return d; }
// 前の版（s1〜s48 だけ）の記録を「教材 1 つ」として引き継ぐ
function migrate(d){
  if(d && d.v === 2) return fixSw(d);
  const n = emptyDb();
  if(d && Array.isArray(d.rounds) && d.rounds.length){
    const now = Date.now();
    const sub = {id:uid(), name:'未設定の科目', slot:0};
    const book = {id:uid(), subjectId:sub.id, name:'s1〜s48', count:48, prefix:'s', parts:d.parts || {}, target:'',
      cur:Math.min(d.cur || 0, d.rounds.length - 1), rounds:d.rounds.map(r => ({name:r.name, items:r.items || {}}))};
    d.rounds.forEach((r, i) => { if(r.running){ const its = book.rounds[i].items; const it = its[r.running.id] || (its[r.running.id] = {t:0, m:null}); it.t += now - r.running.start; } });
    book.rounds.forEach((r, i) => Object.entries(r.items).forEach(([q, it]) => {
      const at = it.at || it.s; if(at && it.t > 0) n.log.push({d:at - it.t, ms:it.t, sub:sub.id, book:book.id, q, r:i});
    }));
    n.subjects.push(sub); n.books.push(book); n.backupAt = d.backupAt || null; n.updatedAt = Date.now();
  }
  return n;
}
function save(){ db.updatedAt = Date.now(); localStorage.setItem(KEY, JSON.stringify(db)); Sync.schedule(); }

const B = id => db.books.find(b => b.id === id);
const S = id => db.subjects.find(s => s.id === id);
const subName = id => (S(id) || {name:'（削除した科目）'}).name;
const subColor = id => { const s = S(id); return `var(--c${s && s.slot < 8 ? s.slot : 8})`; };
const dot = id => `<span class="dot" style="background:${subColor(id)}"></span>`;
// 問題の番号は start〜start+count-1（start がない教材は 1 から）
const firstNo = b => b.start || 1, lastNo = b => firstNo(b) + b.count - 1;
const noOf = (b, base) => Number(base.slice(b.prefix.length));
// noq の教材（問題番号を使わない）は問題が 0 問。合計や割合を出すところは 0 で割らないこと
function unitIds(b){
  if(b.noq) return [];
  const out = [], P = b.parts || {};
  for(let i = firstNo(b); i <= lastNo(b); i++){ const base = b.prefix + i, k = P[base] || 1;
    if(k === 1) out.push(base); else for(let j = 1; j <= k; j++) out.push(base + '-' + j); }
  return out;
}
const baseOf = id => id.split('-')[0];
// 区切りに「表示する名前」（例: 例題 + 124）があれば、通し番号の代わりにそれを出す
const secAt = (b, base) => { const n = noOf(b, base); return (b.secs || []).find(x => n >= x.from && n <= x.to) || null; };
function shown(b, base){ const x = b && secAt(b, base); return x && x.ls != null ? (x.lp || '') + (x.ls + noOf(b, base) - x.from) : base; }
// 教材の中で何問目か（1 からの通し番号）。表示の番号と違うときだけ小さく出す
const seqOf = (b, base) => noOf(b, base) - firstNo(b) + 1;
const shownNo = (b, base) => { const x = secAt(b, base); return x && x.ls != null ? x.ls + noOf(b, base) - x.from : noOf(b, base); };
const seqTag = (b, base) => seqOf(b, base) === shownNo(b, base) ? '' : `<span class="seq">${seqOf(b, base)}</span>`;
const lab = (id, b) => { const [q, p] = id.split('-'), n = shown(b, q); return p ? `${n} (${p})` : n; };
// 問題ごとのまとめ（小問に分けた問題も 1 問として数える）。小問が全部 ○×△ 済みのときだけ「済み」。
// 印: 全部 ○ なら ○、1 つでも × があれば ×、それ以外は △（一覧の色と同じ決まり）。at は最後に付けた日時
function probs(b, r){
  const out = [];
  unitIds(b).forEach(q => { const base = baseOf(q), it = r.items[q] || {}, g = out[out.length - 1];
    const p = g && g.q === base ? g : (out.push({q:base, ms:[], t:0, at:0}), out[out.length - 1]);
    p.ms.push(it.m || null); p.t += it.t || 0; if(it.rt) p.rt = (p.rt || 0) + it.rt; if(it.at) p.at = Math.max(p.at, it.at); });
  out.forEach(p => { p.m = p.ms.every(Boolean) ? (p.ms.includes('x') ? 'x' : p.ms.includes('t') ? 't' : 'o') : null; if(!p.m || !p.at) p.at = undefined; });
  return out;
}
const item = (b, ri, q) => { const its = b.rounds[ri].items; return its[q] || (its[q] = {t:0, m:null}); };

/* ---------- 計測 ----------
   勉強時間（ストップウォッチ）と、問題の時間は別のもの。足したり引いたりしない。
   db.sw = 上のストップウォッチ {ss:始めた時刻, sub, book?, acc:止めるまでの合計 ms, run:いま動いている区間の始まり（止めている間は 0）}
           「記録」を押したときだけ log に入る。それまでは勉強時間の合計に入れない（スタプラと同じ）
   db.running = 計測中の問題 {type:'q', book, round, q, start}。時間は items[q].t にだけ入る */
const swMs = () => db.sw ? db.sw.acc + (db.sw.run ? Date.now() - db.sw.run : 0) : 0;
const hms = ms => { const t = Math.floor(ms / 1000); return [t / 3600, t / 60 % 60, t % 60].map(x => pad(Math.floor(x))).join(':'); };
const swName = w => { const b = w && B(w.book); return b ? b.name : w ? subName(w.sub) : ''; };
const swSub = w => (B(w.book) || {subjectId:w.sub}).subjectId;
const isRunQ = (b, ri, q) => { const r = db.running; return !!(r && r.type === 'q' && r.book === b.id && r.round === ri && r.q === q); };
function elapsedQ(b, ri, q){ const it = b.rounds[ri] && b.rounds[ri].items[q]; let t = it ? it.t : 0; if(isRunQ(b, ri, q) && !db.running.read) t += Date.now() - db.running.start; return t; }
// 問題の時間は 1 ミリ秒も変えない（止めた時刻 − 始めた時刻）
function stopQ(now = Date.now()){ const r = db.running; if(!r) return; const b = B(r.book); if(b && b.rounds[r.round]) { const it = item(b, r.round, r.q); if(r.read){ it.rt = (it.rt || 0) + now - r.start; it.ra = now; } else it.t += now - r.start; } db.running = null; }
function startQ(b, ri, q, read){ stopQ(); const now = Date.now(), it = item(b, ri, q), rd = read ? {read:1} : {}; db.running = {type:'q', book:b.id, round:ri, q, start:now, ...rd}; db.last = {book:b.id, round:ri, q, ...rd}; if(!read && !it.s) it.s = now; alignSw(now); }
// 読み: 解く時間（t）とは別に items[q].rt に入る。小問に分けた問題でも 1 問で 1 つなので、いつも最初の小問に入れる（readIds）
const readIds = b => unitIds(b).filter((q, i, a) => !i || baseOf(a[i - 1]) !== baseOf(q));
function elapsedR(b, ri, q){ const it = b.rounds[ri] && b.rounds[ri].items[q]; let t = it ? it.rt || 0 : 0; if(isRunQ(b, ri, q) && db.running.read) t += Date.now() - db.running.start; return t; }
// 解く・読むの時間は「記録」するたびに区切る（読み 2026-12-30、解く 12-30 本人の希望）。tl / rl = 前の回までの分（ms の並び）。今回の分 = t − tl の合計（読みは rt − rl）
const KEYS = rd => rd ? ['rt', 'rl'] : ['t', 'tl'];
const doneOf = (it, rd) => (it && it[KEYS(rd)[1]] || []).reduce((a, x) => a + x, 0), rDone = it => doneOf(it, true);
const itemAt = (b, ri, q) => b.rounds[ri] && b.rounds[ri].items[q];
function elapsedRNow(b, ri, q){ return elapsedR(b, ri, q) - doneOf(itemAt(b, ri, q), true); }
function elapsedQNow(b, ri, q){ return elapsedQ(b, ri, q) - doneOf(itemAt(b, ri, q), false); }
// 解いた回を閉じるときは、その回の印も ml に残す（2027-01-02 本人の希望）。mc = 今の m は前の回の印（今回はまだ付けていない）
function closeChunks(){ db.books.forEach(b => b.rounds.forEach(r => Object.values(r.items).forEach(it => [true, false].forEach(rd => { const [k, lk] = KEYS(rd), n = (it[k] || 0) - doneOf(it, rd); if(n < 1000) return;
  (it[lk] = it[lk] || []).push(n);
  if(!rd){ const ml = it.ml || []; while(ml.length < it.tl.length - 1) ml.unshift(null); ml.push(it.mc ? null : it.m || null); it.ml = ml; if(it.m) it.mc = 1; } })))); }
const elapsedOf = (b, r) => (r.read ? elapsedRNow : elapsedQNow)(b, r.round, r.q), labOf = (b, r) => lab(r.read ? baseOf(r.q) : r.q, b);
// 次にやる問題: 計測中の問題か、この教材で最後にやった問題から後ろで、まだ ○×△ のない最初の問題（最後の問題がまだなら、それ自身）。後ろになければ先頭から探す。全部済みなら null
function nextUp(w = swOpen ? swCur() : db.sw){
  if(db.running) return db.running; if(!w) return null;
  const l = db.last, lb = l && B(l.book), b = B(w.book) || (lb && lb.subjectId === w.sub ? lb : null); if(!b || b.noq) return null;
  const read = !!(lb === b && l.read), ids = read ? readIds(b) : unitIds(b), it = b.rounds[b.cur].items, un = q => !(it[q] && (read ? it[q].rt : it[q].m)), when = q => it[q] ? Math.max(it[q].s || 0, it[q].at || 0) : 0;
  let i = lb === b && l.round === b.cur ? ids.indexOf(l.q) : -1;
  if(i < 0) ids.forEach((q, k) => { if(when(q) && (i < 0 || when(q) >= when(ids[i]))) i = k; });      // last がないときは、いちばん新しい記録で見る
  const q = ids.slice(Math.max(0, i)).find(un) || ids.find(un); return q ? {book:b.id, round:b.cur, q, ...(read ? {read:1} : {})} : null;
}
// 上の時計のほうを、計測中の問題に合わせる（2 つの数字が同時に変わるように）。
// adj = 合わせるために足し引きしてある分（−1 秒〜＋1 秒）。いつも置き直すので、何回切りかえてもたまらず、中の問題の合計より短くもならない
// 時計のほうが長いとき（数ミリ秒でも）は、1 秒近く足さずに、端数を引いて合わせる（2026-12-30 に 1 秒ずれて見えたため）
function alignSw(now = Date.now()){ const r = db.running, w = db.sw, b = r && B(r.book); if(!b || !w || !w.run) return;
  const raw = w.acc + now - w.run - (w.adj || 0), it = item(b, r.round, r.q), q = (it[r.read ? 'rt' : 't'] || 0) - doneOf(it, r.read) + now - r.start,      // 今回の分に合わせる（時計も記録のたびに 0 から）
     adj = raw >= q ? -((raw - q) % 1000) : (q - raw) % 1000;
  w.acc += adj - (w.adj || 0); w.adj = adj; }
function swStart(){ const t = Date.now(); if(!db.sw) db.sw = {ss:t, ...swSel, acc:0}; db.sw.run = t; }
function swStop(){ const now = Date.now(); stopQ(now); if(db.sw && db.sw.run){ db.sw.acc += now - db.sw.run; db.sw.run = 0; } }   // 休けいなので、計測中の問題も止める
// ストップウォッチが、この教材（またはその科目だけ）のものか
const swHolds = b => !!db.sw && (B(db.sw.book) ? db.sw.book === b.id : db.sw.sub === b.subjectId);
// 1 時間をこえて幅が広がったら字を小さくする（右の「両方」に重ならないように）
function setWatch(el, t){ el.textContent = t; el.classList.toggle('long', t.length === 7); el.classList.toggle('xl', t.length > 7); }
function swStop(){ const now = Date.now(); stopQ(now); if(db.sw && db.sw.run){ db.sw.acc += now - db.sw.run; db.sw.run = 0; } }   // 休けいなので、計測中の問題も止める
const isRunBook = b => !!(db.sw && db.sw.run && db.sw.book === b.id);   // この教材のストップウォッチが動いている

/* ---------- 勉強時間の集計 ---------- */
function studyByDay(){   // {日付: {科目id: ms}}
  const m = {}; const add = (ts, sub, ms) => { const k = dayKey(ts); const o = m[k] || (m[k] = {}); o[sub] = (o[sub] || 0) + ms; };
  db.log.forEach(l => add(l.d, l.sub, l.ms));
  return m;
}
const sumObj = o => Object.values(o || {}).reduce((a, b) => a + b, 0);
function rangeTotal(m, from, to, sub){ let t = 0; Object.keys(m).forEach(k => { if(k >= from && k <= to) t += sub ? (m[k][sub] || 0) : sumObj(m[k]); }); return Math.max(0, t); }

// 教材ごとの勉強時間 {教材id: ms}。教材がない・消した教材の分は ''（教材なし）
function studyByBook(from, to){
  const o = {}, add = (ts, book, ms) => { const k = dayKey(ts); if(k < from || k > to) return; const id = book && B(book) ? book : ''; o[id] = (o[id] || 0) + ms; };
  db.log.forEach(l => add(l.d, l.book, l.ms));
  return o;
}
const bookMs = (id, from, to) => Math.max(0, studyByBook(from, to)[id] || 0);
const fmtHs = ms => ms > 0 && ms < 60000 ? '1分未満' : fmtH(ms);
// 長い順の行。時間を直した行（fix）で合計がマイナスになった教材は出さない。割合は、出した行の合計に対するもの。教材なしは最後
function bookRows(from, to){
  const o = studyByBook(from, to), rows = Object.entries(o).filter(([, ms]) => ms > 0).map(([id, ms]) => ({b:id ? B(id) : null, ms}));
  rows.sort((x, y) => (x.b ? 0 : 1) - (y.b ? 0 : 1) || y.ms - x.ms);
  const total = rows.reduce((a, x) => a + x.ms, 0);
  rows.forEach(x => { const p = Math.round(x.ms / total * 100); x.p = p ? p + '%' : '1%未満'; });
  return {rows, total, net:sumObj(o)};
}
// さいきん使った教材（新しい順）。手で直した行は数えない
function recentBooks(n){
  const at = {}; db.log.forEach(l => { if(l.book && !l.fix) at[l.book] = Math.max(at[l.book] || 0, l.d); });
  if(db.sw && db.sw.book) at[db.sw.book] = Date.now();
  return db.books.filter(b => at[b.id]).sort((x, y) => at[y.id] - at[x.id]).slice(0, n);
}

/* ---------- 今週の目標 ---------- */
// weekGoals = [{from:'月曜の日付', min}]（古い順）。その週から先の目標。変えても、前の週の目標はそのまま残る
function weekGoal(ws){ let g = 0; (db.weekGoals || []).forEach(x => { if(x.from <= ws) g = x.min; }); return g; }
function setWeekGoal(min){ const ws = weekStart(today());
  db.weekGoals = (db.weekGoals || []).filter(x => x.from < ws);
  if(weekGoal(ws) !== min) db.weekGoals.push({from:ws, min}); }
const weekPct = (ms, min) => Math.floor(ms / (min * 60000) * 100);
const weekLabel = ws => `${md(ws)}〜${md(addDays(ws, 6))}`;
const weekCol = p => `--rc:var(--w${Math.max(0, Math.min(9, Math.floor(p / 10)))})`;   // 10% ごとの色（スタプラと同じ。90% から上は同じ色）
function ring(p){   // 達成率の輪（100% をこえたら 1 周のまま、数字だけ増える）
  const C = 2 * Math.PI * 40, on = C * Math.min(100, p) / 100;
  return `<svg class="ring" style="${weekCol(p)}" viewBox="0 0 100 100" role="img" aria-label="達成率 ${p}%"><circle class="bg" cx="50" cy="50" r="40"/>`
    + (on ? `<circle class="fg" cx="50" cy="50" r="40" stroke-dasharray="${on} ${C}" transform="rotate(-90 50 50)"/>` : '')
    + `<text x="50" y="54" text-anchor="middle">${p}</text><text class="u" x="50" y="68" text-anchor="middle">%</text></svg>`;
}
function weekNow(m){   // ホームの「今週の目標」の中身（計測中は tick() が書き換える）
  const t = today(), ws = weekStart(t), ms = rangeTotal(m, ws, t), g = weekGoal(ws), p = weekPct(ms, g), left = g * 60000 - ms;
  return `<div class="wtop"><div><div class="k">目標</div><div class="v">${fmtH(g * 60000)}</div></div><div><div class="k">結果</div><div class="v res" style="${weekCol(p)}">${fmtH(ms)}</div></div></div>${ring(p)}
    <div class="hint">${left > 0 ? `あと ${fmtH(Math.ceil(left / 60000) * 60000)}（今日を入れて 1日 ${fmtH(Math.ceil(left / 60000 / (7 - daysBetween(ws, t))) * 60000)}）` : '<span class="ok">✓ 達成</span>'}</div>`;
}

/* ---------- 計画（締切までに 1 日何問） ---------- */
function plan(b){
  if(!b.target || b.noq) return null;
  const ids = probs(b, b.rounds[b.cur]), t = today();
  const done = ids.filter(p => p.m).length;
  const doneToday = ids.filter(p => p.m && p.at && dayKey(p.at) === t).length;
  const daysLeft = daysBetween(t, b.target) + 1;     // 今日と締切の日を含む
  const left = ids.length - done;
  const need = daysLeft > 0 ? Math.ceil((left + doneToday) / daysLeft) : left + doneToday;
  return {total:ids.length, done, doneToday, left, daysLeft, need};
}

/* ---------- 画面の状態 ---------- */
let tab = 'home', bookId = null, openQ = null, anaOpen = false, filter = null;
let dOpen = false;   // 問題の画面の「詳細」を開いているか
let qRead = null;    // 問題の画面が「読む」か。null = まだ決めていない（最後にはかったほうに合わせる）

// iPhone アプリ（study-log-ios）の中で開いているときだけ、計測の様子を知らせる。ロック画面に時間を出すため。Safari やホーム画面の版では何もしない
let toldApp;
function tellApp(){
  const n = window.ReactNativeWebView; if(!n) return; const w = db.sw, r = db.running, b = r && B(r.book);
  const s = JSON.stringify({type:'sw', sw:w ? {name:swName(w), sub:!w.run ? '一時停止中' : b ? labOf(b, r) + (r.read ? ' を読み中' : ' を計測中') : '計測中', color:getComputedStyle(document.documentElement).getPropertyValue('--c' + (S(swSub(w)) || {slot:8}).slot).trim() || '#8e8e93',
    paused:!w.run, start:w.run ? w.run - w.acc : 0, total:w.run ? 0 : w.acc} : null});
  if(s !== toldApp){ toldApp = s; n.postMessage(s); }
}
function renderAll(){
  tellApp();
  if(bookId && !B(bookId)){ bookId = null; openQ = null; anaOpen = false; }
  document.querySelectorAll('.view').forEach(v => v.classList.toggle('show', v.id === 'v-' + tab));
  document.querySelectorAll('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === tab));
  ({home:renderHome, books:renderBooks, log:renderLog, set:renderSet})[tab]();
  $('#book').classList.toggle('show', !!bookId);
  $('#detail').classList.toggle('show', !!(bookId && openQ));
  $('#ana').classList.toggle('show', !!(bookId && anaOpen));
  if(bookId) renderBook();
  if(bookId && openQ) renderDetail();
  if(bookId && anaOpen) renderAna();
  $('#recs').classList.toggle('show', recOpen && tab === 'log');
  if(recOpen && tab === 'log') renderRecs();
  renderBar(); renderSw();
  tick();
}
// いちばん上にいつも出ている勉強時間
function renderBar(){
  const r = db.running, w = db.sw, on = !!(w && w.run), q = r && B(r.book), t = today();
  const qt = q ? `<b>${esc(labOf(q, r))}${r.read ? ' 読み' : ''} <span data-live="rq">${fmt(elapsedOf(q, r))}</span></b> ・ ` : '';
  $('#sbar').classList.toggle('on', !!w); $('#sbar').classList.toggle('run', on);
  $('#sbar .n').innerHTML = w ? dot(swSub(w)) + esc(swName(w)) : '勉強時間';
  $('#sbar .s').innerHTML = qt + (w && !on ? '一時停止中 ・ ' : '') + `今日 ${fmtH(rangeTotal(studyByDay(), t, t))}`;
  $('#sbar .t').textContent = w ? fmt(swMs()) : '';
}
/* ---------- 記録の入力（上のバーを押すと開く全体画面。スタプラと同じ流れ） ----------
   ストップウォッチ: スタート → 一時停止・再開 → 完了 → 手動入力の画面に時間（分。秒は切り捨て）が入る → 直して「記録」 */
let swOpen = false, swTab = 'sw', swFrom = false, swSel = null;     // swFrom = 「完了」から来た。swSel = まだ始めていないとき・手動入力で選んである教材・科目
const swCur = () => (swTab === 'rec' && !swFrom) || !db.sw ? swSel : db.sw;
const swLocked = () => !!db.sw && swCur() === db.sw;
function swBook(){ const x = swCur(), b = x && B(x.book);
  return `${b ? coverHtml(b) : ''}<span class="nm">${x ? (b ? '' : dot(swSub(x))) + esc(swName(x)) : '教材か科目を選ぶ'}</span>${swLocked() ? '' : '<span class="pl">›</span>'}`; }
// 番号のある教材なら、区切り（章など）を並べる。押すと、ストップウォッチは続けたまま（計測中の問題は止める）その問題の一覧へ
function swSecs(){
  const x = swCur(), b = x && B(x.book); if(!b || b.noq) return '';
  const ps = probs(b, b.rounds[b.cur]), secs = (b.secs || []).slice().sort((p, q) => p.from - q.from);
  const row = (id, name, l) => `<button class="btn" data-act="swSec" data-id="${id}"><b>${esc(name)}</b><span>${l.filter(p => p.m).length}/${l.length}問</span></button>`;
  return `<div class="hint swsh">どこをやりますか？（押すと問題の一覧が開きます）</div><div class="swsecs">${secs.length ? secs.map(s => row(s.id, s.name, ps.filter(p => secAt(b, p.q) === s))).join('') : row('', '問題の一覧', ps)}</div>`;
}
function renderSw(){
  $('#sw').classList.toggle('show', swOpen); if(!swOpen){ $('#swBody').innerHTML = ''; return; }
  const w = db.sw, r = db.running, on = !!(w && w.run), mid = nextUp(), mb = mid && B(mid.book), rec = swTab === 'rec', now = Date.now();
  document.querySelectorAll('#sw .seg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.k === swTab));
  $('#swDone').textContent = rec ? '記録' : '完了'; $('#swDone').disabled = !rec && !w;
  if(rec && $('#swH')){ $('#swBook').innerHTML = swBook(); return; }      // 書いている途中の入力を消さない
  // 計測を始めたら、記録するかリセットするまで教材は変えられない（まちがえたときは、記録したあとに直せる）
  const pick = swLocked() ? `<div class="subjbtn swpick" id="swBook">${swBook()}</div>` : `<button class="subjbtn swpick" id="swBook" data-act="pickRun">${swBook()}</button>`;
  if(!rec){ $('#swBody').innerHTML = pick + `<div class="watch${on ? ' on' : ''}" data-live="sw">${hms(swMs())}</div>
    ${mb ? `<button class="btn swq" data-act="openRun">${esc(labOf(mb, mid))} ${r ? (r.read ? 'を読み中' : 'を計測中') : elapsedOf(mb, mid) ? 'のつづき' : mid.read ? 'から読む' : 'から始める'} ${r || elapsedOf(mb, mid) ? `<b${r ? ' data-live="rq"' : ''}>${fmt(elapsedOf(mb, mid))}</b> ` : ''}›</button>` : ''}
    ${swSecs()}
    ${w && !on ? `<button class="btn swgo" data-act="swGo">再開</button>
    <div class="swsub"><button class="btn swreset swrec" data-act="swDone">記録する</button><button class="btn swreset" data-act="swReset">リセット</button></div>
    <div class="hint swst">終わったら「記録する」（右上の「完了」も同じ）</div>`      // 一時停止中も、大きいボタンは再開（2027-01-01 本人の希望）。記録は下に
    : `<button class="btn swgo${on ? ' on' : ''}" data-act="swGo">${on ? '一時停止' : 'スタート'}</button>
    <button class="btn swreset" data-act="swReset" disabled>リセット</button>
    <div class="hint swst">終わったら、右上の「完了」から記録します</div>`}`; return; }
  const min = swFrom ? Math.min(1440, Math.floor(swMs() / 60000)) : 0, at = swFrom ? w.ss : now, opt = n => Array.from({length:n + 1}, (_, i) => `<option>${i}</option>`).join('');
  $('#swBody').innerHTML = pick + `<div class="rows swrec">
      <div class="rowi"><input type="date" id="swD" value="${dayKey(at)}"><input type="time" id="swT" value="${hhmm(at)}"><button class="btn sm" data-act="swNow">現時刻</button></div>
      <div class="swmin"><div class="hint">勉強時間</div><div class="hm"><select id="swH">${opt(24)}</select>時間<select id="swM">${opt(59)}</select>分</div>
        <div class="adj">${[-5, -1, 1, 5].map(n => `<button class="btn" data-act="swAdd" data-n="${n}">${n < 0 ? '−' : '＋'} ${Math.abs(n)}分</button>`).join('')}</div></div>
      <textarea id="swNote" rows="3" placeholder="要点・ひとことメモ"></textarea></div>
    <div class="hint swst">${swFrom ? `はかった時間 ${hms(swMs())}。右上の「記録」を押すまで、勉強時間には入りません` : 'あとから手で入れるときは、ここに時間を入れて「記録」を押します'}</div>`;
  setMin(min);
}
const getMin = () => Number($('#swH').value) * 60 + Number($('#swM').value);
function setMin(n){ n = Math.max(0, Math.min(1440, n)); $('#swH').value = Math.floor(n / 60); $('#swM').value = n % 60; }

// ホームの「さいきんの記録」（スタプラのタイムラインと同じ形）。1 分未満のものと、前の版の時間の直しは出さない
// ホームには今日の記録を全部出す（新しい順）。見出しの合計と、並んだ記録の合計が合うように（2026-12-30 本人の希望）
function homeRecs(){
  const t = today(), rs = db.log.map((l, i) => ({l, i})).filter(x => !x.l.fix && dayKey(x.l.d) === t).sort((a, b) => b.l.d - a.l.d);
  const tot = db.log.reduce((a, l) => a + (dayKey(l.d) === t ? l.ms : 0), 0);
  return `<h2 class="hday">今日の記録${rs.length ? `<span>合計 <b>${fmtH(tot)}</b></span>` : ''}</h2>`
    + (rs.length ? '<div class="hrecs">' + rs.map(({l, i}) => { const b = recBook(l);
    return `<button class="hrec" data-act="editRec" data-i="${i}">${coverHtml(b)}<span class="r"><span class="nm">${dot(l.sub)}${esc(b ? b.name : subName(l.sub))}</span><b>${l.ms < 60000 ? '1分未満' : fmtH(l.ms)}</b>${recNoTime(l) ? '' : `<span class="tm">${hhmm(l.d)}</span>`}${l.note ? `<span class="nt">${esc(l.note)}</span>` : ''}</span></button>`; }).join('') + '</div>'
      : '<div class="note empty">今日の記録は、まだありません</div>')
    + (db.log.length ? '<button class="btn wide" data-act="openRecs">すべての記録を見る</button>' : '');
}
function renderHome(){
  const t = today(), m = studyByDay();
  let h = '<h1 class="ttl">勉強管理</h1>' + Chat.card();
  // 試験までの日数
  const ex = db.exams.filter(e => daysBetween(t, e.date) >= 0).sort((a, b) => a.date < b.date ? -1 : 1);
  // 試験日がないときは出さない（2026-12-30 本人の希望。登録は設定から）
  if(ex.length) h += '<h2>試験まで</h2><div class="cards">' + ex.map(e => { const d = daysBetween(t, e.date);
    return `<div class="card" data-act="editExam" data-id="${e.id}"><div class="k">${esc(e.name)}（${md(e.date)}）</div><div class="v">${d === 0 ? '今日' : `あと ${d}<small> 日</small>`}</div></div>`; }).join('') + '</div>';
  // 今日の勉強時間
  const todayMs = rangeTotal(m, t, t);
  h += '<h2>今日の勉強時間</h2><div class="note"><div class="big">' + fmtH(todayMs) + '</div>';
  if(db.goalMin){ const p = Math.min(100, Math.round(todayMs / (db.goalMin * 60000) * 100));
    h += `<div class="meter${p >= 100 ? ' done' : ''}"><i style="width:${p}%"></i></div>
      <div class="hint">目標 ${fmtH(db.goalMin*60000)} ・ ${p >= 100 ? '<span class="ok">✓ 達成</span>' : p + '%'}</div>`; }
  // 目標がないときは、決めるリンクも出さない（2026-12-30 本人の希望。決めるのは設定から）
  const subsToday = db.subjects.filter(s => (m[t] || {})[s.id] > 0);
  if(subsToday.length) h += '<div style="margin-top:6px">' + subsToday.map(s =>
    `<div style="display:flex; justify-content:space-between">${'<span>' + dot(s.id) + esc(s.name) + '</span>'}<span class="hint" style="font-size:14px">${fmtH(m[t][s.id])}</span></div>`).join('') + '</div>';
  h += '</div>' + homeRecs();
  // 今週の目標
  const ws = weekStart(t), lws = addDays(ws, -7), lwe = addDays(ws, -1);
  h += `<h2>今週の目標（${weekLabel(ws)}）</h2><div class="note wgoal">`;
  h += weekGoal(ws) ? `<div>${weekNow(m)}</div><div class="wbtns"><button class="btn" data-act="editWeekGoal">目標を変える</button><button class="btn" data-act="showWeeks">これまでの週</button></div>`
    : '1週間の目標時間を決めると、どこまで進んだかが輪で出ます<button class="btn wide" data-act="editWeekGoal">今週の目標を決める</button>';
  h += '</div>';
  // 勉強をはじめる
  h += '<h2>勉強をはじめる</h2>';
  if(db.subjects.length) h += '<div class="subjbtns">' + db.subjects.map(s => {
    const on = db.sw && db.sw.run && !B(db.sw.book) && db.sw.sub === s.id;
    return `<button class="subjbtn" data-act="openSw" data-sub="${s.id}">${dot(s.id)}${esc(s.name)}<span class="pl">${on ? '計測中' : '▶'}</span></button>`; }).join('') + '</div>' + recentBtns()
    + '<div class="hint" style="margin:6px 4px">問題ごとの時間は、教材から問題を開いてはかります（教材の時計も一緒に動きます）</div>';
  else h += `<div class="note">まず科目を登録してください<button class="btn wide" data-act="addSubjects">よく使う科目をまとめて登録</button></div>`;
  // 今日の計画
  const plans = db.books.map(b => ({b, p:plan(b)})).filter(x => x.p);
  h += '<h2>今日の計画</h2>';
  if(plans.length) h += plans.map(({b, p}) => {
    let st;
    if(p.left === 0) st = '<span class="ok">✓ 完了</span>';
    else if(p.daysLeft <= 0) st = `<span class="late">! 締切を過ぎています（残り ${p.left} 問）</span>`;
    else if(p.doneToday >= p.need) st = `<span class="ok">✓ 今日の分 達成</span>`;
    else st = `今日 <b>${p.doneToday} / ${p.need}</b> 問`;
    const pr = Math.round(p.done / p.total * 100);
    return `<div class="plan" data-act="openBook" data-id="${b.id}"><div class="h"><span class="n">${dot(b.subjectId)}${esc(b.name)}</span><span>${st}</span></div>
      <div class="meter${p.left === 0 ? ' done' : ''}"><i style="width:${pr}%"></i></div>
      <div class="s">${esc(b.rounds[b.cur].name)} ${p.done}/${p.total} 問 ・ 締切 ${md(b.target)}${p.daysLeft > 0 ? `（あと ${p.daysLeft} 日）` : ''} ・ 残り ${p.left} 問</div></div>`; }).join('');
  else h += '<div class="note hint" style="font-size:13px">教材に「締切」を入れると、1日に何問やれば間に合うかがここに出ます（教材 → 教材を開く → 設定）</div>';
  // 今週
  h += `<h2>今週</h2><div class="cards">
    <div class="card"><div class="k">今週の勉強時間</div><div class="v">${fmtH(rangeTotal(m, ws, t))}</div></div>
    <div class="card"><div class="k">先週</div><div class="v">${fmtH(rangeTotal(m, lws, lwe))}</div></div></div>`;
  $('#v-home').innerHTML = h;
}

// ホーム: さいきん使った教材を、問題を選ばずにすぐはじめるボタン
function recentBtns(){
  const bs = recentBooks(4); if(!bs.length) return '';
  return '<div class="hint" style="margin:12px 4px 6px; font-size:13px">さいきん使った教材</div><div class="bookbtns">' + bs.map(b =>
    `<button class="subjbtn" data-act="openSw" data-sub="${b.subjectId}" data-book="${b.id}">${dot(b.subjectId)}<span class="nm">${esc(b.name)}</span><span class="pl">${isRunBook(b) ? '計測中' : '▶'}</span></button>`).join('') + '</div>';
}

/* ---------- 教材の一覧 ---------- */
function bookSummary(b){
  const ps = probs(b, b.rounds[b.cur]), done = ps.filter(p => p.m);
  return {n:ps.length, done:done.length, o:done.filter(p => p.m === 'o').length};
}
function renderBooks(){
  let h = '<h1 class="ttl">教材</h1>';
  const spent = {}; db.log.forEach(l => { if(l.book) spent[l.book] = (spent[l.book] || 0) + l.ms; });
  if(!db.subjects.length) h += `<div class="note">まず科目を登録してください<button class="btn wide" data-act="addSubjects">よく使う科目をまとめて登録</button></div>`;
  const groups = db.subjects.map(s => ({id:s.id, books:db.books.filter(b => b.subjectId === s.id)}));
  const orphan = db.books.filter(b => !S(b.subjectId)); if(orphan.length) groups.push({id:null, books:orphan});
  groups.forEach(g => {
    h += `<h2>${g.id ? dot(g.id) + esc(subName(g.id)) : '科目なし'}</h2>`;
    if(!g.books.length){ h += '<div class="hint" style="margin:0 4px">まだ教材がありません</div>'; return; }
    h += g.books.map(b => { const row = x => `<div class="book bookrow" data-act="openBook" data-id="${esc(b.id)}">${coverHtml(b)}<div class="bmain"><div class="n">${esc(b.name)}</div>${x}</div></div>`;
      if(b.noq) return row(`<div class="s">勉強した時間 ${fmtH(spent[b.id] || 0)}</div>`);   // 問題番号を使わない教材は、時間だけ
      const s = bookSummary(b), p = s.n ? Math.round(s.done / s.n * 100) : 0;
      return row(`<div class="meter${s.n && s.done === s.n ? ' done' : ''}"><i style="width:${p}%"></i></div>
        <div class="s">${esc(b.rounds[b.cur].name)} ${s.done}/${s.n} 問 ・ 正答率 ${pct(s.o, s.done)}${b.target ? ' ・ 締切 ' + md(b.target) : ''}</div>`); }).join('');
  });
  if(db.subjects.length) h += '<button class="btn wide primary" data-act="addBook">＋ 教材を追加</button>';
  $('#v-books').innerHTML = h;
}

/* ---------- 教材の中（問題一覧） ---------- */
// 問題番号を使わない教材の画面: 勉強時間と、大きなスタート / ストップ
function noqBody(b){
  const t = today(), on = isRunBook(b), card = (k, from) => `<div class="card"><div class="k">${k}</div><div class="v">${fmtHs(bookMs(b.id, from, t))}</div></div>`;
  return `${b.cover ? `<div class="noqcv">${coverHtml(b, 'lg')}</div>` : ''}<div class="dsub">${dot(b.subjectId)}${esc(S(b.subjectId) ? subName(b.subjectId) : '科目なし')}</div>
    <div class="cards" style="margin-top:12px">${card('今週の勉強時間', weekStart(t))}${card('これまでの勉強時間', '0000')}</div>
    <button class="btn primary wide noqgo" data-act="openSw" data-sub="${b.subjectId}" data-book="${b.id}">${on ? '計測中（ストップウォッチを開く）' : 'ストップウォッチを開く'}</button>`;
}
// ふつうの教材: 一覧の上に、教材ぜんぶの勉強時間
function bookTimeBar(b){
  const t = today(), v = from => `<b>${fmtHs(bookMs(b.id, from, t))}</b>`;
  return `<div class="btime"><div><div class="hint">この教材の勉強時間</div><div><span>${v('0000')}</span> <span class="hint">今週 ${v(weekStart(t))}</span></div></div></div>`;
}
function renderBook(){
  const b = B(bookId), ri = b.cur, R = b.rounds[ri], ids = unitIds(b);
  $('#bTitle').textContent = b.name;
  $('#book').classList.toggle('noq', !!b.noq);   // 問題のための操作（回・区切り・印の数・分析など）を隠す
  if(b.noq){ $('#bList').innerHTML = noqBody(b); return; }
  const sel = $('#round');
  sel.innerHTML = b.rounds.map((r, i) => `<option value="${i}">${esc(r.name)}</option>`).join(''); sel.value = ri;
  const c = {o:0, x:0, t:0, none:0}; let total = 0;
  const PS = probs(b, R), pm = {}; PS.forEach(p => { c[p.m || 'none']++; pm[p.q] = p.m; });
  ids.forEach(q => { total += elapsedQ(b, ri, q); });
  $('#bStats').innerHTML = ['o','x','t','none'].map(k => `<div class="stat ${k}${filter === k ? ' on' : ''}" data-act="filter" data-f="${k}"><b>${c[k]}</b>${k === 'none' ? '未' : MARK[k]}</div>`).join('');
  const done = PS.length - c.none, rdN = PS.filter(p => p.rt).length, rdT = readIds(b).reduce((a, q) => a + elapsedR(b, ri, q), 0);
  $('#bTotal').textContent = `合計 ${fmt(total)}　・　${done}/${PS.length}問` + (done ? `　・　正答率 ${Math.round(c.o/done*100)}%` : '') + (filter ? '　（絞り込み中）' : '') + (rdN ? `\n読み ${rdN}/${PS.length}問　・　${fmt(rdT)}` : '');
  // 一覧は 1 問 1 行。小問に分けた問題も 1 行にまとめ、印を並べて出す（中の (1)(2) は問題の画面で切り替える）
  const groups = []; ids.forEach(q => { const g = groups[groups.length - 1];
    if(g && g.base === baseOf(q)) g.subs.push(q); else groups.push({base:baseOf(q), subs:[q]}); });
  const mk = q => (R.items[q] || {}).m || null;
  // 区切り（章など）: 区切りが変わるところに見出しを出す
  const secs = (b.secs || []).slice().sort((x, y) => x.from - y.from);
  const secOf = base => secAt(b, base);
  const secHead = x => { const sp = PS.filter(p => secOf(p.q) === x), d = sp.filter(p => p.m).length, o = sp.filter(p => p.m === 'o').length;
    const t = ids.filter(q => secOf(baseOf(q)) === x).reduce((a, q) => a + elapsedQ(b, ri, q), 0), sq = sp;
    return `<div class="sec" data-act="editSec" data-id="${x.id}"><div class="n">${esc(x.name)} <span>${x.ls != null ? `${esc(x.lp || '')}${x.ls}〜${esc(x.lp || '')}${x.ls + x.to - x.from}（${esc(b.prefix)}${x.from}〜${x.to}）` : `${esc(b.prefix)}${x.from}〜${x.to}`}</span></div>
      <div class="s">${d}/${sq.length}問${d ? ' ・ 正答率 ' + Math.round(o/d*100) + '%' : ''}${t ? ' ・ ' + fmt(t) : ''}${sp.some(p => p.rt) ? ` ・ 読み ${sp.filter(p => p.rt).length}問` : ''}</div></div>`; };
  let lastSec;
  $('#bList').innerHTML = bookTimeBar(b) + '<div class="grid">' + groups.filter(g => { if(!filter) return true;
      return filter === 'none' ? !pm[g.base] : pm[g.base] === filter; })
    .map(g => {
      const x = secOf(g.base); let head = '';
      if(x !== lastSec){ head = x ? secHead(x) : (lastSec ? '<div class="sec none">区切りなし</div>' : ''); lastSec = x; }
      const ms = g.subs.map(mk), multi = g.subs.length > 1;
      const runQ = g.subs.find(q => isRunQ(b, ri, q)), t = g.subs.reduce((a, q) => a + elapsedQ(b, ri, q), 0), runR = runQ && db.running.read, rt = elapsedR(b, ri, g.subs[0]);
      const cls = ms.every(Boolean) ? (ms.includes('x') ? 'x' : ms.includes('t') ? 't' : 'o') : '';   // 全部付いたら色を付ける
      const st = multi
        ? `<span class="st multi">${ms.map(m => m ? `<span class="${m}">${MARK[m]}</span>` : '<span class="n">・</span>').join('')}</span>`
        : `<span class="st${ms[0] ? '' : ' none'}">${ms[0] ? MARK[ms[0]] : (runR ? '読み中' : runQ ? '計測中' : 'まだ')}</span>`;
      const open = runQ || g.subs.find(q => !mk(q)) || g.subs[0];   // 計測中か、まだの小問から開く
      return head + `<div class="tile${cls ? ' ' + cls : ''}${runQ ? ' running' : ''}" data-act="openQ" data-q="${open}">
        <div class="id">${esc(shown(b, g.base))} ${seqTag(b, g.base)}${multi ? ` <span class="p">${g.subs.length}問</span>` : ''}</div>
        <div class="right">${rt || runR ? `<span class="memo rd${runR ? ' on' : ''}">読 <span${runR ? ' data-live="rqt"' : ''}>${fmt(rt)}</span></span>` : ''}${g.subs.some(q => (b.memo || {})[q]) ? '<span class="memo">メモ</span>' : ''}<span class="tm"${runQ && !runR ? ` data-live="qsum" data-base="${esc(g.base)}"` : ''}>${t || (runQ && !runR) ? fmt(t) : ''}</span>${st}</div></div>`; }).join('') + '</div>'
    + ((b.secs || []).length ? `<button class="btn wide" data-act="listSec">区切りの一覧・直す（${b.secs.length}）</button>` : '')
    + `<button class="btn wide" data-act="addSec">＋ 区切り（章など）を作る</button>`
    + `<div class="hint" style="margin:6px 4px">例: 「2章 微分」を ${esc(b.prefix)}${Math.min(firstNo(b) + 10, lastNo(b))}〜${esc(b.prefix)}${lastNo(b)} のようにまとめられます。区切りごとに「例題124〜」のような表示の名前も付けられます。見出しをタップすると直せます</div>`;
}

/* ---------- 問題の画面 ---------- */
function renderDetail(){
  const b = B(bookId), ri = b.cur;
  if(isRunQ(b, ri, openQ)) qRead = !!db.running.read; else if(qRead === null) qRead = !!(db.last && db.last.read);
  if(qRead) openQ = readIds(b).find(q => baseOf(q) === baseOf(openQ)) || openQ;
  const it = b.rounds[ri].items[openQ] || {}, on = isRunQ(b, ri, openQ);
  const sec = secAt(b, baseOf(openQ)), ms = (qRead ? elapsedRNow : elapsedQNow)(b, ri, openQ);
  $('#detail').classList.toggle('reading', qRead); document.querySelectorAll('#dMode button').forEach(x => x.classList.toggle('on', (x.dataset.k === 'read') === qRead));
  $('#dSub').innerHTML = dot(b.subjectId) + esc(b.name) + (sec ? ' ・ ' + esc(sec.name) : '') + ' ・ ' + esc(b.rounds[ri].name);
  const mo = $('#dMemo'); if(document.activeElement !== mo) mo.value = (b.memo || {})[openQ] || '';   // 書いている途中は上書きしない
  const nm = lab(qRead ? baseOf(openQ) : openQ, b); $('#dTitle').textContent = nm; { const tg = seqTag(b, baseOf(openQ)); if(tg) $('#dTitle').innerHTML = esc(nm) + ' ' + tg; }
  // 小問に分けた問題は、(1)(2)… を足した時間を上に出す（計測中は tick() が書き換える）
  const base = baseOf(openQ), subsAll = unitIds(b).filter(q => baseOf(q) === base), ds = $('#dSum');
  if(subsAll.length > 1 && !qRead){ ds.innerHTML = `(${subsAll.length}) までの合計 <b data-live="qsum" data-base="${esc(base)}">${fmt(subsAll.reduce((a, q) => a + elapsedQ(b, ri, q), 0))}</b>`; ds.hidden = false; }
  else { ds.innerHTML = ''; ds.hidden = true; }
  // 前の回の分と合計（大きい時計は今回の分だけ）。解く回は印も並べる（1回目 × 13:28・今回 ○）
  const pastQ = (it, tot) => { const tl = it.tl || [], ml = it.ml || [], off = tl.length - ml.length; if(!tl.length) return '';
    return tl.map((x, i) => `${i + 1}回目 ${ml[i - off] ? `<b class="${ml[i - off]}">${MARK[ml[i - off]]}</b> ` : ''}${fmt(x)}`).slice(-4).join('・') + (it.m && !it.mc ? ` ・ 今回 <b class="${it.m}">${MARK[it.m]}</b>` : '') + ` ／ 合計 <b data-live="qtot">${fmt(tot)}</b><br>`; };
  const rl = it.rl || [], tl = it.tl || [], pastOf = (l, live, tot) => l.length ? l.map((x, i) => `${i + 1}回目 ${fmt(x)}`).slice(-4).join('・') + ` ／ 合計 <b data-live="${live}">${fmt(tot)}</b><br>` : '';
  // 回ごとの時間・印、始めた日時などは「詳細」を押したときだけ出す（2027-01-02 本人の希望）
  $('#dWhen').hidden = !dOpen; $('#dMore').textContent = dOpen ? '詳細をとじる ⌃' : '詳細 ›'; $('#dMore').setAttribute('aria-expanded', dOpen);
  $('#dWhen').innerHTML = qRead ? pastOf(rl, 'rtot', elapsedR(b, ri, openQ)) + (it.ra ? '最後に読んだ日時 ' + dt(it.ra) : 'まだ読んでいません') : (it.rt ? '読み ' + fmt(it.rt) + (rl.length ? `（${rl.length + (it.rt > rDone(it) ? 1 : 0)} 回）` : '') + '<br>' : '') + pastQ(it, elapsedQ(b, ri, openQ)) + (it.s ? '開始 ' + dt(it.s) : 'まだ始めていません') + (it.at && it.m ? '<br>' + MARK[it.m] + 'を付けた日時 ' + dt(it.at) : '');
  const k = (b.parts || {})[baseOf(openQ)] || 1;
  $('#dSplit').textContent = k > 1 ? `小問の数を変える（今 ${k} 個）` : '(1)(2)… の小問に分ける';
  // 小問の切り替え
  const subs = unitIds(b).filter(q => baseOf(q) === baseOf(openQ));
  $('#dParts').innerHTML = subs.length > 1 ? subs.map(q => { const m = (b.rounds[ri].items[q] || {}).m;
    return `<button class="part${q === openQ ? ' on' : ''}" data-act="openQ" data-q="${q}">(${q.split('-')[1]})<b class="${m || ''}">${m ? MARK[m] : '・'}</b></button>`; }).join('') : '';
  const w = $('#watch'); w.dataset.live = 'watch'; setWatch(w, fmt(ms)); w.classList.toggle('on', on);
  const st = $('#startQ'); st.textContent = on ? 'ストップ' : (ms ? '再開' : 'スタート'); st.classList.toggle('on', on);
  $('#stopAll').disabled = !(db.running || (db.sw && db.sw.run));      // 問題と、上の教材の時計をまとめて止める
  document.querySelectorAll('.dm').forEach(x => x.classList.toggle('on', !it.mc && it.m === x.dataset.m));      // 前の回の印は、ボタンには出さない（上の「1回目 ×」に出る）
  const ids = qRead ? readIds(b) : unitIds(b), i = ids.indexOf(openQ);
  $('#prevQ').disabled = i <= 0; $('#nextQ').disabled = i === ids.length - 1;
}

/* ---------- 教材の分析 ---------- */
// △ = 計算ミス、× = 必要な知識がわかっていなかった（2026-12-23 本人の付け方）。だから ○＋△ = 解き方がわかった問題
const GOAL_O = 80, SLOW_MIN = 15, FEW = 10, ENOUGH = 50;   // 目標: ○ が 8 割・1 問 15 分以内。FEW 問より少ない数字は「参考」、ENOUGH 問で見通しが安定
function anaStat(l){
  const d = l.filter(p => p.m), c = m => d.filter(p => p.m === m).length, tm = d.filter(p => p.t > 0), time = tm.reduce((s, p) => s + p.t, 0);
  return {all:l.length, n:d.length, o:c('o'), t:c('t'), x:c('x'), know:c('o') + c('t'), timed:tm.length, avg:tm.length ? time / tm.length : 0, fast:tm.filter(p => p.t <= SLOW_MIN * 60000).length};
}
function anaOutlook(b){
  const ps = probs(b, b.rounds[b.cur]), s = anaStat(ps), left = s.all - s.n;
  let h = `<h2>見通し（${esc(b.rounds[b.cur].name)}）</h2>`;
  if(!s.n) return h + '<div class="note empty">問題に ○×△ を付けると、ここに見通しが出ます</div>';
  const row = (name, a, n, goal, note) => { const p = n ? Math.round(a / n * 100) : 0;
    return `<div class="ol"><div class="l"><span>${name}</span><b>${n ? p + '%' : '—'}<small> ${a}/${n}問</small></b></div><div class="track"><i style="width:${p}%"></i>${goal ? `<em style="left:${goal}%"></em>` : ''}</div><div class="hint">${note}</div></div>`; };
  const op = Math.round(s.o / s.n * 100);
  h += '<div class="rows outlook">' + row('解き方がわかった（○＋△）', s.know, s.n, 0, s.x ? `× の ${s.x} 問は、必要な知識からやり直す問題です` : '知識が足りなかった問題はありません')
    + row('正解した（○）', s.o, s.n, GOAL_O, (op >= GOAL_O ? `目標の ${GOAL_O}% に届いています` : `目標の ${GOAL_O}% まで、あと ${GOAL_O - op}%`) + (s.t ? `。計算ミスがなければ ${Math.round(s.know / s.n * 100)}% でした` : ''))
    + row(`${SLOW_MIN}分以内に解けた`, s.fast, s.timed, 0, s.timed ? `1問の平均は ${fmt(s.avg)} です` : '時間をはかった問題がまだありません') + '</div>';
  if(left && s.timed) h += `<div class="note" style="margin-top:8px">残り ${left} 問を解く時間は、今の平均だと<b>約 ${fmtH(left * s.avg)}</b>（復習の時間は入っていません）</div>`;
  if(s.n < ENOUGH) h += `<div class="hint" style="margin:6px 4px">まだ ${s.n} 問なので、参考の数字です。${ENOUGH} 問くらいたまると安定します</div>`;
  return h;
}
function anaSecs(b){
  const ps = probs(b, b.rounds[b.cur]), secs = b.secs || []; if(!secs.length) return '';
  const l = secs.map(x => ({x, s:anaStat(ps.filter(p => secAt(b, p.q) === x))})).filter(r => r.s.all);
  // 弱い順: 解き方がわかった割合 → 正解の割合。まだ解いていない区切りは最後
  l.sort((p, q) => (p.s.n ? 0 : 1) - (q.s.n ? 0 : 1) || (p.s.n ? p.s.know / p.s.n - q.s.know / q.s.n || p.s.o / p.s.n - q.s.o / q.s.n : 0) || p.x.from - q.x.from);
  return '<h2>単元ごと（弱い順）</h2><table class="asec"><tr><th>単元</th><th>済</th><th>わかった</th><th>○</th><th>計算ミス</th><th>平均</th></tr>' + l.map(({x, s}) =>
    `<tr${s.n && s.n < FEW ? ' class="few"' : ''}><td class="wrap">${esc(x.name)}</td><td>${s.n}/${s.all}</td><td>${pct(s.know, s.n)}</td><td>${pct(s.o, s.n)}</td><td>${s.n ? s.t : '—'}</td><td>${s.timed ? fmt(s.avg) : '—'}</td></tr>`).join('')
    + `</table>${l.some(r => r.s.n && r.s.n < FEW) ? `<div class="hint" style="margin:6px 4px">うすい字は、まだ ${FEW} 問より少ないので参考です</div>` : ''}`;
}
// 読みと解き: 先に読んで、あとから追いかけて解く（2026-12-23 本人のやり方）
function anaRead(b){
  const ps = probs(b, b.rounds[b.cur]), rd = ps.filter(p => p.rt), sum = rd.reduce((a, p) => a + p.rt, 0); if(!rd.length) return '';
  const wait = rd.filter(p => !p.m), a = anaStat(rd), z = anaStat(ps.filter(p => !p.rt)), left = ps.length - rd.length;
  let h = '<h2>読みと解き</h2><div class="cards">' + [['読んだ問題', `${rd.length}<small> / ${ps.length} 問</small>`], ['読みの平均（1問）', fmt(sum / rd.length)], ['読んで、まだ解いていない', `${wait.length}<small> 問</small>`], ['読みの合計', fmt(sum)]].map(([k, v]) => `<div class="card"><div class="k">${k}</div><div class="v">${v}</div></div>`).join('') + '</div>';
  if(left) h += `<div class="note" style="margin-top:8px">残り ${left} 問を読む時間は、今の平均だと<b>約 ${fmtH(left * sum / rd.length)}</b></div>`;
  if(a.n && z.n) h += `<div class="hint" style="margin:6px 4px">正解（○）の割合: 読みをはかった問題 ${pct(a.o, a.n)}（${a.n}問）、はかっていない問題 ${pct(z.o, z.n)}（${z.n}問）</div>`;
  return h;
}
// 解き直す問題: いちばん新しく ○×△ を付けた回の結果で決める。× → △ → ○ でも時間がかかった問題の順
function redoList(b){
  const last = {}; b.rounds.forEach(r => probs(b, r).forEach(p => { if(p.m) last[p.q] = p; }));
  const kind = p => p.m === 'x' ? 0 : p.m === 't' ? 1 : p.t > SLOW_MIN * 60000 ? 2 : 3;
  return Object.values(last).map(p => ({...p, kind:kind(p)})).filter(p => p.kind < 3).sort((p, q) => p.kind - q.kind || noOf(b, p.q) - noOf(b, q.q));
}
function anaRedo(b){
  const l = redoList(b), K = [['x', '知識からやり直す'], ['t', '計算を直す'], ['', `もっと速く（${SLOW_MIN}分をこえた）`]];
  let h = `<h2>解き直す問題（${l.length}問）</h2>`;
  if(!l.length) return h + '<div class="note empty">ありません</div>';
  K.forEach(([c, name], k) => { const g = l.filter(p => p.kind === k); if(!g.length) return;
    h += `<div class="hint" style="margin:8px 4px 4px">${c ? `<b class="${c}">${MARK[c]}</b> ` : ''}${name}　${g.length}問</div><div class="redo">` + g.map(p => `<button class="btn sm" data-act="redoQ" data-q="${p.q}">${esc(lab(p.q, b))}${p.t ? `<small> ${fmt(p.t)}</small>` : ''}</button>`).join('') + '</div>'; });
  return h;
}
function renderAna(){
  const b = B(bookId), ids = unitIds(b), np = probs(b, b.rounds[0]).length;   // np = 問題の数（小問に分けても 1 問）
  $('#aTitle').textContent = b.name + ' の分析';
  const A = [];
  b.rounds.forEach((r, ri) => probs(b, r).forEach(p => { if(p.m) A.push({ri, q:p.q, m:p.m, t:p.t, at:p.at}); }));
  const cnt = a => ({o:a.filter(x => x.m === 'o').length, x:a.filter(x => x.m === 'x').length, t:a.filter(x => x.m === 't').length, n:a.length,
    time:a.reduce((s, x) => s + x.t, 0), timed:a.filter(x => x.t > 0).length});
  const avg = c => c.timed ? fmt(c.time / c.timed) : '—';
  const card = (k, v) => `<div class="card"><div class="k">${k}</div><div class="v">${v}</div></div>`;
  const all = cnt(A), dated = A.filter(x => x.at), days = {};
  dated.forEach(x => (days[dayKey(x.at)] = days[dayKey(x.at)] || []).push(x));
  const dayKeys = Object.keys(days).sort();
  let h = '<h2>全体（すべての回）</h2><div class="cards">';
  h += card('解いた問題', `${all.n}<small> 問</small>`) + card('正答率（○の割合）', pct(all.o, all.n));
  h += card('○ / × / △', `<span style="color:var(--o)">${all.o}</span> / <span style="color:var(--x)">${all.x}</span> / <span style="color:var(--t)">${all.t}</span>`);
  h += card('1問の平均時間', avg(all)) + card('合計時間', fmt(all.time)) + card('取り組んだ日数', `${dayKeys.length}<small> 日</small>`) + '</div>';
  h += anaOutlook(b) + anaSecs(b) + anaRead(b) + anaRedo(b);
  const r = b.rounds[b.cur], cur = cnt(A.filter(x => x.ri === b.cur)), curDated = dated.filter(x => x.ri === b.cur);
  h += `<h2>ペース（${esc(r.name)}）</h2>`;
  if(curDated.length){
    const first = Math.min(...curDated.map(x => x.at)), curDays = new Set(curDated.map(x => dayKey(x.at))).size;
    const span = daysBetween(dayKey(first), today()) + 1, perDay = curDated.length / span, left = np - cur.n;
    let fin;
    if(left === 0) fin = '全問終わりました';
    else { const d = Math.ceil(left / perDay), f = addDays(today(), d); fin = `このペースだと、残り ${left} 問はあと約 <b>${d} 日</b>（${md(f)}ごろ）で終わります`; }
    const p = plan(b);
    if(p && left) fin += `<br>締切 ${md(b.target)} に間に合わせるには 1日 <b>${p.need} 問</b>`;
    h += `<div class="cards">${card('進み具合', `${cur.n}<small> / ${np} 問</small>`)}${card('正答率', pct(cur.o, cur.n))}
      ${card('1日あたり（始めた日から）', `${perDay.toFixed(1)}<small> 問</small>`)}${card('取り組んだ日の平均', `${(curDated.length / curDays).toFixed(1)}<small> 問</small>`)}</div>
      <div class="note" style="margin-top:8px">${md(dayKey(first))} に始めて ${span} 日目（うち取り組んだ日 ${curDays} 日）<br>${fin}</div>`;
  } else h += '<div class="note empty">この回は、まだ日時つきの記録がありません</div>';
  h += '<h2>日別</h2>';
  if(dayKeys.length){
    h += '<table><tr><th>日付</th><th>問</th><th>○</th><th>×</th><th>△</th><th>正答率</th><th>時間</th><th>平均</th></tr>';
    dayKeys.slice().reverse().forEach(k => { const c = cnt(days[k]);
      h += `<tr><td>${dayLabel(k)}</td><td>${c.n}</td><td class="o">${c.o}</td><td class="x">${c.x}</td><td class="t">${c.t}</td><td>${pct(c.o, c.n)}</td><td>${fmt(c.time)}</td><td>${avg(c)}</td></tr>`; });
    h += '</table>';
  } else h += '<div class="note empty">まだ記録がありません</div>';
  h += '<h2>回ごと</h2><table><tr><th>回</th><th>済</th><th>正答率</th><th>○</th><th>×</th><th>△</th><th>平均</th></tr>';
  b.rounds.forEach((rr, i) => { const c = cnt(A.filter(x => x.ri === i));
    h += `<tr><td>${esc(rr.name)}</td><td>${c.n}/${np}</td><td>${pct(c.o, c.n)}</td><td class="o">${c.o}</td><td class="x">${c.x}</td><td class="t">${c.t}</td><td>${avg(c)}</td></tr>`; });
  h += '</table>';
  // 苦手な問題（× か △ が付いたことがある問題）
  const weak = ids.map(q => ({q, ms:b.rounds.map(r => (r.items[q] || {}).m).filter(Boolean)})).filter(x => x.ms.some(m => m !== 'o'));
  h += '<h2>苦手な問題（×・△ が付いたことがある）</h2>';
  h += weak.length ? '<div class="rows">' + weak.map(x => `<div class="rowi"><b>${esc(lab(x.q, b))}</b><span class="r">${x.ms.map(m => MARK[m]).join(' → ')}</span></div>`).join('') + '</div>'
    : '<div class="note empty">ありません</div>';
  if(A.length > dated.length) h += `<div class="hint" style="margin-top:12px">日時の記録を始める前に付けた ${A.length - dated.length} 問は、日別とペースには入っていません</div>`;
  h += '<div class="hint" style="margin-top:8px">正答率 = ○ ÷ 解いた問題（△は正解に入れていません）。△ = 計算ミス、× = 必要な知識がわかっていなかった問題です。日付は○×△を付けた日で数えています</div>';
  $('#aBody').innerHTML = h;
}

/* ---------- 記録（勉強時間） ---------- */
let chartUnit = 'd', chartBack = 0, chartSel = null, weeksShown = 8;
// 記録タブの「科目ごと」「日別」の表は、はじめはたたんでおき、見出しを押すと開く（2026-12-30 本人の希望）
const logFold = {sub:false, day:false};
const foldHead = (k, name) => `<h2 class="fold${logFold[k] ? ' open' : ''}" data-act="fold" data-k="${k}" role="button" aria-expanded="${logFold[k]}">${name}<span class="chev">›</span></h2>`;
function renderLog(){
  const m = studyByDay(), t = today(), ws = weekStart(t), ms = t.slice(0, 8) + '01';
  let h = '<h1 class="ttl">勉強時間の記録</h1><div class="cards">';
  [['今日', t, t], ['今週', ws, t], ['今月', ms, t], ['これまで', '0000', t]].forEach(([k, a, z]) =>
    h += `<div class="card"><div class="k">${k}</div><div class="v">${fmtH(rangeTotal(m, a, z))}</div></div>`);
  h += '</div>';
  // グラフ
  h += '<h2>勉強時間のグラフ</h2>' + chartSection(m);
  // 週ごとの目標と結果（新しい順）
  const first = Object.keys(m).filter(k => sumObj(m[k]) > 0).sort()[0];
  if(first){
    const n = Math.max(1, daysBetween(weekStart(first), ws) / 7 + 1);
    h += '<h2 id="weeks">週ごとの目標と結果</h2><div class="rows">';
    for(let i = 0; i < Math.min(n, weeksShown); i++){
      const w = addDays(ws, -7 * i), r = rangeTotal(m, w, addDays(w, 6)), g = weekGoal(w), y = w.slice(0, 4) !== t.slice(0, 4) ? w.slice(0, 4) + '/' : '';
      h += `<div class="rowi week"><div><div class="wk">${y}${weekLabel(w)}${i ? '' : '（今週）'}</div><div class="hint">目標 ${g ? fmtH(g * 60000) : 'なし'}</div><div>結果 <b${g ? ` style="${weekCol(weekPct(r, g))}"` : ''}>${fmtH(r)}</b></div></div>${g ? ring(weekPct(r, g)) : ''}</div>`;
    }
    h += '</div>';
    if(n > weeksShown) h += `<button class="btn wide" data-act="moreWeeks">もっと前の週を見る（残り ${n - weeksShown} 週）</button>`;
  }
  // 科目ごと
  if(db.subjects.length){
    h += foldHead('sub', '科目ごと');
    if(logFold.sub){ h += '<table><tr><th>科目</th><th>今日</th><th>今週</th><th>今月</th><th>これまで</th></tr>';
    db.subjects.forEach(s => h += `<tr><td>${dot(s.id)}${esc(s.name)}</td><td>${fmtH(rangeTotal(m, t, t, s.id))}</td><td>${fmtH(rangeTotal(m, ws, t, s.id))}</td><td>${fmtH(rangeTotal(m, ms, t, s.id))}</td><td>${fmtH(rangeTotal(m, '0000', t, s.id))}</td></tr>`);
    h += '</table>'; }
  }
  // 日別（表）。日をタップすると、その日の記録を 1 件ずつ見る
  const dk = Object.keys(m).filter(k => sumObj(m[k]) > 0).sort().reverse();
  h += foldHead('day', '日別');
  if(db.log.length) h += '<button class="btn wide" style="margin:0 0 8px" data-act="openRecs">1件ずつの記録を見る（直す・消す）</button>';
  if(logFold.day) h += dk.length ? '<table class="days"><tr><th>日付</th><th>合計</th><th style="text-align:left">内訳</th><th></th></tr>' + dk.map(k =>
    `<tr data-act="openRecs" data-k="${k}"><td>${dayLabel(k)}</td><td>${fmtH(sumObj(m[k]))}</td><td class="wrap">${Object.entries(m[k]).filter(([, v]) => v >= 60000).map(([id, v]) => esc(subName(id)) + ' ' + fmtH(v)).join('、')}</td><td class="go">›</td></tr>`).join('') + '</table>'
    : '<div class="note empty">まだ記録がありません</div>';
  h += '<button class="btn wide" data-act="addManual">＋ 勉強時間を手で追加</button>';
  h += '<div class="hint" style="margin:8px 4px">問題のストップウォッチと「問題なしで勉強」の時間が、ここに自動で入ります</div>';
  $('#v-log').innerHTML = h;
}
// スタプラと同じ形: 日・週・月ごとに 7 本ずつ。chartBack = 何画面分さかのぼったか
function chartBars(back = chartBack){
  const t = today();
  return Array.from({length:7}, (_, i) => { const n = i - 6 - back * 7;
    if(chartUnit === 'd'){ const k = addDays(t, n), d = kd(k); return {k, z:k, a:md(k), b:WD[d.getDay()], name:dayLabel(k)}; }
    if(chartUnit === 'w'){ const k = addDays(weekStart(t), n * 7); return {k, z:addDays(k, 6), a:md(k), b:'月', name:weekLabel(k)}; }
    const d = kd(t.slice(0, 8) + '01'); d.setMonth(d.getMonth() + n); const k = dayKey(d); d.setMonth(d.getMonth() + 1);
    return {k, z:addDays(dayKey(d), -1), a:Number(k.slice(5, 7)) + '月', b:'', name:`${k.slice(0, 4)}年${Number(k.slice(5, 7))}月`}; });
}
function chartSection(m){
  const bars = chartBars(), first = Object.keys(m).filter(k => sumObj(m[k]) > 0).sort()[0], jp = k => `${k.slice(0, 4)}年${Number(k.slice(5, 7))}月${Number(k.slice(8))}日`;
  bars.forEach(b => { b.d = {}; }); Object.keys(m).forEach(k => { const b = bars.find(x => k >= x.k && k <= x.z); if(b) Object.entries(m[k]).forEach(([id, v]) => { b.d[id] = (b.d[id] || 0) + v; }); });
  const subs = db.subjects.filter(s => bars.some(b => b.d[s.id] > 0)), other = bars.some(b => Object.keys(b.d).some(id => !S(id) && b.d[id] > 0));
  const sel = bars.find(b => b.k === chartSel) || bars[6], more = first && first < bars[0].k;
  let h = '<div class="chart"><div class="cseg">' + [['d', '日'], ['w', '週'], ['m', '月']].map(([k, n]) => `<button class="${chartUnit === k ? 'on' : ''}" data-act="chartUnit" data-k="${k}">${n}</button>`).join('') + '</div>';
  h += `<div class="cnav"><button data-act="chartMove" data-n="1" aria-label="前の期間"${more ? '' : ' disabled'}>‹</button><span>${jp(bars[0].k)}〜${jp(bars[6].z)}</span><button data-act="chartMove" data-n="-1" aria-label="次の期間"${chartBack ? '' : ' disabled'}>›</button></div>`;
  h += chartSvg(bars, subs, other, sel.k) + `<div class="tip" id="tip">${tipText(sel)}</div>`;
  if(subs.length + (other ? 1 : 0) >= 2) h += '<div class="legend">' + subs.map(s => `<span>${dot(s.id)}${esc(s.name)}</span>`).join('') + (other ? `<span>${dot(null)}その他</span>` : '') + '</div>';
  return h + '</div><div class="hint" style="margin:4px">棒をタップすると、教材ごとの時間が出ます</div>';
}
function chartSvg(bars, subs, other, sel){
  const W = 360, H = 236, L = 40, Bt = 32, T = 32, cw = (W - L) / 7, bw = 27;
  const tot = bars.map(b => Math.max(0, sumObj(b.d))), maxH = Math.max(1, Math.max(...tot) / 3.6e6);
  const step = [1, 2, 5, 10, 20, 30, 50, 100, 200].find(x => maxH / x <= 5) || 500, top = Math.ceil(maxH / step) * step;
  const y = v => T + (H - T - Bt) * (1 - v / (top * 3.6e6));
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="勉強時間のグラフ">`;
  for(let v = 0; v <= top; v += step) s += `<line class="gl" x1="${L}" x2="${W}" y1="${y(v*3.6e6)}" y2="${y(v*3.6e6)}"/><text class="ax" x="${L - 4}" y="${y(v*3.6e6) + 3}" text-anchor="end">${v ? v + '時間' : '0分'}</text>`;
  const order = subs.map(x => x.id); if(other) order.push('__other');
  bars.forEach((b, i) => {
    const x0 = L + i * cw, bx = x0 + (cw - bw) / 2, mid = x0 + cw / 2;
    s += `<g class="col${sel === b.k ? ' sel' : ''}" data-act="chartSel" data-k="${b.k}"><rect class="hit" x="${x0}" y="0" width="${cw}" height="${H}" fill="transparent" rx="6"/>`;
    let acc = 0;
    order.forEach(id => { const v = id === '__other' ? Object.keys(b.d).filter(z => !S(z)).reduce((a, z) => a + Math.max(0, b.d[z]), 0) : Math.max(0, b.d[id] || 0); if(v <= 0) return;
      const y0 = y(acc), y1 = y(acc + v), gap = acc && y0 - y1 > 3 ? 1 : 0; acc += v;    // 科目の境目に 1px のすき間
      s += `<rect class="b" x="${bx}" y="${y1}" width="${bw}" height="${Math.max(0, y0 - y1 - gap)}" style="fill:${id === '__other' ? 'var(--c8)' : subColor(id)}"/>`; });
    const min = Math.floor(tot[i] / 60000), hh = Math.floor(min / 60), ty = y(acc) - 5;
    if(min) s += (hh ? `<text x="${mid}" y="${ty - 11}" text-anchor="middle">${hh}時間</text>` : '') + `<text x="${mid}" y="${ty}" text-anchor="middle">${min % 60}分</text>`;
    s += `<text class="dl" x="${mid}" y="${H - 18}" text-anchor="middle">${b.a}</text><text class="dl" x="${mid}" y="${H - 5}" text-anchor="middle">${b.b}</text></g>`;
  });
  return s + '</svg>';
}
function tipText(b){
  const {rows, total} = bookRows(b.k, b.z), show = rows.slice(0, 6);
  return `<b>${b.name}　合計 ${fmtH(total)}</b>` + (rows.length ? show.map(x => `<div class="tl"><span>${dot(x.b ? x.b.subjectId : null)}${x.b ? esc(x.b.name) : '教材なし'}</span><span>${fmtH(x.ms)}</span></div>`).join('')
    + (rows.length > 6 ? `<div class="hint">ほか ${rows.length - 6} 冊</div>` : '') : '<br><span class="hint">勉強の記録はありません</span>');
}

/* ---------- 1件ずつの記録（log の行を見る・直す・消す） ---------- */
const REC_PAGE = 100;
let recOpen = false, recTop = null, recN = REC_PAGE, recSig = null, recUndo = null, recUndoT;   // recTop = いちばん上に出す日（null なら最新）
const hhmm = ts => { const d = new Date(ts); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
function fmtS(ms){ const s = Math.floor(Math.abs(ms) / 1000), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
  return (h ? `${h}時間` : '') + (h || m ? `${m}分` : '') + (s % 60 || s < 60 ? `${s % 60}秒` : ''); }
const recNoTime = l => !!(l.manual && !l.hm);      // 時刻を入れていない手入力（d は仮に昼の 12 時）
const recBook = l => B(l.book) || null;             // 削除した教材は「教材なし」と同じ
function recName(l){ const b = recBook(l); return b ? b.name + (l.q ? ' ' + lab(l.q, b) : '') : subName(l.sub); }
function recDays(){   // 新しい順に、日ごとにまとめる [{k, ms, rows:[{l, i}]}]
  const out = [];
  db.log.map((l, i) => ({l, i})).sort((a, b) => b.l.d - a.l.d || b.i - a.i).forEach(x => { const k = dayKey(x.l.d), g = out[out.length - 1];
    if(g && g.k === k){ g.rows.push(x); g.ms += x.l.ms; } else out.push({k, ms:x.l.ms, rows:[x]}); });
  return out;
}
const recStart = days => { if(!recTop) return 0; const i = days.findIndex(g => g.k <= recTop); return i < 0 ? Math.max(0, days.length - 1) : i; };
function recRow({l, i}){
  const b = recBook(l), t = l.fix ? '時間の直し' : recNoTime(l) ? '手入力' : `${hhmm(l.d)}–${hhmm(l.d + l.ms)}`;
  return `<div class="rec${l.fix ? ' fix' : ''}" data-act="editRec" data-i="${i}"><div class="tm">${t}</div>
    <div class="nm"><div>${dot(l.sub)}${esc(b ? b.name : subName(l.sub))}</div>${b && l.q ? `<div class="q">${esc(lab(l.q, b))}</div>` : ''}${l.note ? `<div class="nt">${esc(l.note)}</div>` : ''}</div>
    <div class="ms">${l.fix ? (l.ms < 0 ? '−' : '＋') : ''}${fmtS(l.ms)}</div></div>`;
}
function renderRecs(){
  // 中身が変わっていなければ作り直さない（長い一覧なので）。作り直すときもスクロールの位置は残す
  const sig = [db.updatedAt, db.log.length, recTop, recN, db.sw ? 1 : 0, today()].join('|'); if(sig === recSig) return; recSig = sig;
  const L = $('#recs'), y = L.scrollTop, days = recDays(), a = recStart(days), yr = today().slice(0, 4);
  let z = a, n = 0; while(z < days.length && n < recN) n += days[z++].rows.length;     // 日の途中では切らない
  const rest = days.slice(z).reduce((s, g) => s + g.rows.length, 0);
  let h = db.sw ? '<div class="hint" style="margin:0 4px 6px">計測中の分は、「記録」を押すとここに入ります</div>' : '';
  if(a) h += '<button class="btn wide" style="margin:0" data-act="newerRecs">もっと新しい記録を見る</button>';
  h += days.slice(a, z).map(g => `<div class="recday" data-k="${g.k}"><b>${g.k.slice(0, 4) !== yr ? g.k.slice(0, 4) + '/' : ''}${dayLabel(g.k)}</b><span>合計 ${fmtH(g.ms)}</span></div><div class="rows">${g.rows.map(recRow).join('')}</div>`).join('')
    || '<div class="note empty">まだ記録がありません</div>';
  if(rest) h += `<button class="btn wide" style="margin-top:14px" data-act="olderRecs">もっと見る（残り ${rest} 件）</button>`;
  $('#recList').innerHTML = h; L.scrollTop = y;
}
// 日付・時刻・長さを確かめる。だめなら toast を出して null。time が空なら昼の 12 時（時刻なし）
function recWhen(date, time, ms, noTimeOk){
  const ng = s => { toast(s); return null; };
  if(!date || date < '2000-01-01') return ng('日付を入れてください');
  if(date > today()) return ng('先の日付は入れられません');
  if(!time && !noTimeOk) return ng('始めた時刻を入れてください');
  if(!(ms > 0)) return ng('勉強した時間を入れてください');
  if(ms > 864e5) return ng('勉強した時間は 24時間までです');
  if(!time) return {d:kd(date).getTime() + 12 * 3.6e6, ms};
  const d = new Date(`${date}T${time}`).getTime();
  if(d > Date.now()) return ng('始めた時刻が、今より先になっています');
  if(d + ms > Date.now()) return ng('終わりの時刻が、今より先になっています');
  return {d, ms, hm:1};
}
const bookOptions = sub => [{value:'', label:'教材なし'}].concat(db.books.filter(b => b.subjectId === sub).map(b => ({value:b.id, label:b.name})));
// form() を出した直後に呼ぶ: 科目（si 番目）を変えたら、教材（bi 番目）の選択肢も変える
function linkBooks(si, bi){ const s = $(`#form [data-i="${si}"]`), k = $(`#form [data-i="${bi}"]`);
  s.addEventListener('change', () => { k.innerHTML = bookOptions(s.value).map(o => `<option value="${esc(o.value)}">${esc(o.label)}</option>`).join(''); }); }
// form() の欄を横に並べる（最初の欄があった所に置く）
function formRow(...is){ const ls = is.map(i => $(`#form [data-i="${i}"]`).closest('label')), w = document.createElement('div'); w.className = 'frow'; ls[0].before(w); w.append(...ls); }
function showUndo(prev, msg){   // 消した直後だけ「元に戻す」を出す。そのあと何か変わっていたら戻さない
  recUndo = {prev, at:db.updatedAt}; $('#undo span').textContent = msg; $('#undo').classList.add('show');
  clearTimeout(recUndoT); recUndoT = setTimeout(hideUndo, 8000); }
function hideUndo(){ recUndo = null; clearTimeout(recUndoT); $('#undo').classList.remove('show'); }

/* ---------- 設定 ---------- */
function renderSet(){
  const t = today();
  let h = '<h1 class="ttl">設定</h1><h2>試験日</h2>';
  h += db.exams.length ? '<div class="rows">' + db.exams.slice().sort((a, b) => a.date < b.date ? -1 : 1).map(e => { const d = daysBetween(t, e.date);
    return `<div class="rowi" data-act="editExam" data-id="${e.id}"><span>${esc(e.name)}</span><span class="r">${e.date.replace(/-/g, '/')}　${d > 0 ? 'あと' + d + '日' : d === 0 ? '今日' : '終了'}</span></div>`; }).join('') + '</div>' : '';
  h += '<button class="btn wide" data-act="addExam">＋ 試験日を追加</button>';
  h += '<h2>科目</h2>';
  h += db.subjects.length ? '<div class="rows">' + db.subjects.map(s => `<div class="rowi" data-act="editSubject" data-id="${s.id}"><span>${dot(s.id)}${esc(s.name)}</span><span class="r">教材 ${db.books.filter(b => b.subjectId === s.id).length}</span></div>`).join('') + '</div>' : '';
  h += '<button class="btn wide" data-act="addSubject">＋ 科目を追加</button>';
  if(COMMON.some(n => !db.subjects.some(x => x.name === n))) h += `<button class="btn wide" data-act="addSubjects">${COMMON.join('・')} をまとめて登録</button>`;
  h += `<h2>1日の目標時間</h2><div class="rows"><div class="rowi" data-act="editGoal"><span>目標</span><span class="r">${db.goalMin ? fmtH(db.goalMin*60000) : '決めていない'}</span></div></div>`;
  const wg = weekGoal(weekStart(t));
  h += `<h2>1週間の目標時間</h2><div class="rows"><div class="rowi" data-act="editWeekGoal"><span>目標</span><span class="r">${wg ? fmtH(wg*60000) : '決めていない'}</span></div></div>`;
  // GitHub
  const c = Sync.cfg;
  h += '<h2>GitHub に自動保存</h2><div class="note">';
  if(c.token){
    h += `保存先: <b>${esc(c.repo)}</b>（非公開）<br>` + (c.err ? `<span class="late">! ${esc(c.err)}</span>` : c.last ? `最後に保存・確認した日時: ${dt(c.last)}` : 'まだ保存していません');
    h += '<div style="display:flex; gap:8px; margin-top:10px"><button class="btn" style="flex:1" data-act="syncNow">今すぐ保存</button><button class="btn" style="flex:1" data-act="syncSetup">設定を変える</button></div>';
    h += '<div class="hint" style="margin-top:6px">記録を変えると数秒後に自動で GitHub に保存されます。アプリを開いたときは GitHub の新しい記録を読み込みます</div>';
  } else h += 'まだ設定していません。設定すると、記録が GitHub の非公開リポジトリに自動で保存され、履歴を消しても・別の端末でも戻せます。'
    + '<button class="btn wide" data-act="syncSetup">トークンを貼り付けて設定</button>';
  h += '<button class="btn wide primary" data-act="qrScan">📷 QR コードでトークンを受け取る（iPhone）</button>'
    + '<button class="btn wide" data-act="qrShow">トークンを QR コードにする（PC）</button>'
    + '<div class="hint" style="margin-top:4px">PC で作ったトークンは、PC でこのアプリを開いて「トークンを QR コードにする」を押し、iPhone のこのアプリで「📷 QR コードで受け取る」を押して写します</div>';
  h += `<details style="margin-top:8px"><summary class="hint" style="font-size:13px">トークンの作り方</summary><div class="hint" style="font-size:13px; margin-top:6px">
    1. <a href="https://github.com/settings/personal-access-tokens/new?name=%E5%8B%89%E5%BC%B7%E7%AE%A1%E7%90%86&amp;target_name=${esc(c.repo.split('/')[0])}&amp;expires_in=366&amp;contents=write" target="_blank" rel="noopener">GitHub のトークン作成ページ</a>を開く（GitHub にログインした状態で）<br>
    2. Token name に「勉強管理」、Expiration は選べるいちばん長い期間<br>
    3. Repository access で「Only select repositories」→ <b>${esc(c.repo.split('/')[1] || '')}</b> を選ぶ<br>
    4. Permissions の Repository permissions で <b>Contents</b> を「Read and write」にする<br>
    5. 下の「Generate token」を押して、出てきた github_pat_… をコピーし、上の設定に貼り付ける<br>
    ※ トークンはパスワードと同じです。人に見せないでください。履歴を消すとトークンも消えるので、iPhone のパスワードアプリかメモに控えておくと、すぐ戻せます
  </div></details>`;
  h += '</div>';
  h += Chat.setHtml();
  h += `<h2>ファイルに保存</h2><div class="note">${db.backupAt ? '最後に保存した日時: ' + dt(db.backupAt) : 'まだファイルに保存していません'}
    <div style="display:flex; gap:8px; margin-top:10px"><button class="btn" style="flex:1" data-act="fileSave">ファイルに保存</button><button class="btn" style="flex:1" data-act="fileLoad">ファイルから戻す</button></div></div>`;
  h += `<div class="hint" style="text-align:center; margin-top:16px">版 ${esc(BUILD || '不明')}</div>`;
  $('#v-set').innerHTML = h;
}

/* ---------- 入力フォーム ---------- */
// 数字の欄: 全角の数字（日本語のキーボード）や空白も読む。空なら null、数字でなければ NaN
function toNum(t){ const s = String(t).replace(/[０-９]/g, c => String.fromCharCode(c.charCodeAt(0) - 0xFEE0)).replace(/[－ー−]/g, '-').replace(/[\s　,，]/g, '');
  return s === '' ? null : /^-?\d+(\.\d+)?$/.test(s) ? Number(s) : NaN; }
function form(title, fields, opts = {}){
  return new Promise(res => {
    const L = $('#form'), box = L.querySelector('.fields');
    L.querySelector('h3').textContent = title;
    box.innerHTML = fields.map((f, i) => `<label>${esc(f.label)}` + (f.type === 'select'
      ? `<select data-i="${i}">${f.options.map(o => `<option value="${esc(o.value)}"${o.value === f.value ? ' selected' : ''}>${esc(o.label)}</option>`).join('')}</select>`
      : `<input data-i="${i}" type="${f.type === 'number' ? 'text' : f.type || 'text'}" value="${esc(f.value ?? '')}"${f.placeholder ? ` placeholder="${esc(f.placeholder)}"` : ''}${f.type === 'number' ? ' inputmode="numeric" autocomplete="off"' : ''}${f.type === 'password' ? ' autocomplete="off"' : ''}>`)
      + (f.hint ? `<small>${esc(f.hint)}</small>` : '') + '</label>').join('');
    const del = L.querySelector('.fdel'); del.style.display = opts.del ? '' : 'none'; del.textContent = opts.del || '';
    if(opts.init) opts.init(box);   // 入力欄のほかの部品（表紙など）を足す
    L.classList.add('show');
    const done = v => { L.classList.remove('show'); L.onclick = null; res(v); };
    L.onclick = e => {
      if(e.target === L) return done(null);
      const a = e.target.dataset.f; if(!a) return;
      if(a === 'cancel') done(null);
      else if(a === 'del') done({_del:true});
      else { const v = {}; fields.forEach((f, i) => { const el = box.querySelector(`[data-i="${i}"]`);
        v[f.key] = f.type === 'number' ? toNum(el.value) : el.value.trim(); });
        if(opts.check && !opts.check(v)) return;   // 入力がおかしいときは、シートを閉じずに直してもらう
        done(v); }
    };
  });
}
const subjectOptions = () => db.subjects.map(s => ({value:s.id, label:s.name}));
function nextSlot(){ const used = new Set(db.subjects.map(s => s.slot)); for(let i = 0; i < 8; i++) if(!used.has(i)) return i; return 8; }

/* ---------- 表紙と、教材の検索 ---------- */
// 表紙は URL だけを持つ（画像は db に入れない）。https だけを使い、http は https でも出せると分かっている所だけ直す
function coverUrl(u){
  try{ const x = new URL(String(u || ''));
    if(x.protocol === 'http:' && /^(books\.google\.com|cover\.openbd\.jp|[\w-]+\.mzstatic\.com)$/.test(x.hostname)) x.protocol = 'https:';
    return x.protocol === 'https:' && !x.username && x.href.length <= 600 ? x.href : '';
  }catch(e){ return ''; }
}
const badCovers = new Set();   // 出せなかった画像（描き直すたびに読みに行かない）
// 教材の表紙。大きさは CSS で決まっているので、読み込みの前後で画面がずれない。cls で大きさを変えられる（例: 'lg'）
function coverHtml(b, cls){ const u = coverUrl(b && b.cover);
  return `<span class="cover${cls ? ' ' + esc(cls) : ''}" aria-hidden="true">${u && !badCovers.has(u) ? `<img src="${esc(u)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer">` : ''}</span>`; }
function dropCover(img){ badCovers.add(img.src); img.remove(); }
// load / error は上に伝わらないので、capture で受ける
document.addEventListener('error', e => { if(e.target.matches && e.target.matches('.cover img')) dropCover(e.target); }, true);
document.addEventListener('load', e => { const i = e.target; if(!i.matches || !i.matches('.cover img')) return;
  if(noCoverImg(i)) dropCover(i); else i.parentNode.classList.add('on'); }, true);
window.addEventListener('online', () => badCovers.clear());
// Google ブックスは表紙がなくても「画像なし」の絵を返す。zoom=5 だと本物は幅 128、「画像なし」は 57 か 80 なので、幅で見分ける
const googleCover = isbn => `https://books.google.com/books/content?vid=ISBN${isbn}&printsec=frontcover&img=1&zoom=5`;
const noCoverImg = i => new URL(i.src).hostname === 'books.google.com' && i.naturalWidth < 100;

const nfkc = s => String(s ?? '').normalize('NFKC');
// ISBN なら 13 桁にして返す。ISBN の形なのに数字がまちがっていれば ''、ISBN でなければ null
function toIsbn(t){
  const s = nfkc(t).replace(/^\s*ISBN(-1[03])?\s*:?/i, '').replace(/[\s\-‐‑–—―−ー]/g, '').toUpperCase();
  if(!/^(\d{13}|\d{9}[\dX])$/.test(s)) return null;
  const c13 = d => (10 - [...d].reduce((a, c, i) => a + c * (i % 2 ? 3 : 1), 0) % 10) % 10;
  if(s.length === 13) return /^97[89]/.test(s) && c13(s.slice(0, 12)) === Number(s[12]) ? s : '';
  if([...s].reduce((a, c, i) => a + (c === 'X' ? 10 : Number(c)) * (10 - i), 0) % 11) return '';
  const d = '978' + s.slice(0, 9); return d + c13(d);
}
const flat = s => nfkc(s).toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
const cleanAuthor = s => nfkc(s).replace(/^([^\x00-\x7f]{1,2}),\s*(?=[^\x00-\x7f,]+$)/, '$1')   // 「霜, 康司」→「霜康司」
  .replace(/\s*(共?[著編]|編著|監修|著・文・その他)$/, '').trim();

/* 検索する所（どれもキーがいらず、ブラウザから直接読める）
   - Apple Books: 速くて表紙もある。電子書籍がある本だけ。関係のない本も返すので、名前に言葉が入っているものだけ残す
   - 国立国会図書館サーチ: ほとんどの本がある。1 分近くかかることや、混んでいて 429 になることがある
   - openBD: ISBN だけ。速い。見つからなければ国会図書館でさがす */
const SEARCH = {fast:10000, ndl:60000, retry:3000};   // 待つ時間（ms）
async function getApi(url, ms, signal, type){
  const c = new AbortController(), stop = () => c.abort(); let late = false;
  if(signal.aborted) c.abort(); signal.addEventListener('abort', stop);
  const t = setTimeout(() => { late = true; c.abort(); }, ms);
  try{
    const r = await fetch(url, {signal:c.signal, credentials:'omit', referrerPolicy:'no-referrer'});
    if(!r.ok) throw {why:r.status === 429 || r.status === 403 ? 'busy' : 'down'};
    return await r[type]();
  }catch(e){ throw {why:late ? 'slow' : e.why || (navigator.onLine === false ? 'offline' : 'down')}; }
  finally{ clearTimeout(t); signal.removeEventListener('abort', stop); }
}
async function searchApple(q, signal){
  const d = await getApi('https://itunes.apple.com/search?country=JP&media=ebook&entity=ebook&limit=25&term=' + encodeURIComponent(q), SEARCH.fast, signal, 'json');
  const words = nfkc(q).split(/\s+/).map(flat).filter(Boolean);
  return (Array.isArray(d && d.results) ? d.results : []).filter(x => x && x.trackName && words.every(w => flat(x.trackName + (x.artistName || '')).includes(w)))
    .map(x => ({title:String(x.trackName), author:String(x.artistName || ''), pub:'', isbn:'', cover:coverUrl(String(x.artworkUrl100 || '').replace(/\/100x100bb\./, '/200x200bb.'))}));
}
async function searchOpenBD(isbn, signal){
  const d = await getApi('https://api.openbd.jp/v1/get?isbn=' + isbn, SEARCH.fast, signal, 'json');
  return (Array.isArray(d) ? d : []).filter(x => x && x.summary && x.summary.title).map(({summary:s}) =>
    ({title:[s.title, s.volume].filter(Boolean).join(' '), author:cleanAuthor(s.author), pub:String(s.publisher || ''), isbn, cover:coverUrl(s.cover) || googleCover(isbn)}));
}
async function searchNdl(param, signal){
  const url = 'https://ndlsearch.ndl.go.jp/api/opensearch?mediatype=books&cnt=30&' + new URLSearchParams(param);
  let text;
  try{ text = await getApi(url, SEARCH.ndl, signal, 'text'); }
  catch(e){ if(e.why !== 'busy') throw e;      // 混んでいるときは、少し待ってもう 1 回だけ
    await new Promise(r => setTimeout(r, SEARCH.retry)); text = await getApi(url, SEARCH.ndl, signal, 'text'); }
  const doc = new DOMParser().parseFromString(text, 'text/xml'); if(doc.querySelector('parsererror') || !doc.querySelector('channel')) throw {why:'down'};
  const words = nfkc(param.title || '').split(/\s+/).map(flat).filter(Boolean);
  const list = [...doc.getElementsByTagName('item')].map(it => {
    const all = n => [...it.getElementsByTagName(n)], one = n => all(n).length ? all(n)[0].textContent.trim() : '';
    const id = all('dc:identifier').find(x => /ISBN/.test(x.getAttribute('xsi:type') || '') && toIsbn(x.textContent)), isbn = id ? toIsbn(id.textContent) : '';
    const more = [one('dcndl:volume'), one('dcndl:edition')].filter(Boolean).map(x => ' ' + x).join(''), t = one('title');
    return {title:t + more, name:t.split(/\s+:\s+/)[0] + more, author:cleanAuthor(one('dc:creator') || one('author')), pub:nfkc(one('dc:publisher')), year:(one('dc:date').match(/\d{4}/) || [''])[0], isbn, cover:isbn ? googleCover(isbn) : ''};
  }).filter(x => x.title.trim());
  // 読みがなでも見つかるので外さずに、名前に言葉が入っているもの → 新しいもの の順に出す
  const hit = x => words.every(w => flat(x.title).includes(w)) ? 0 : 1;
  return list.sort((a, b) => hit(a) - hit(b) || Number(b.year) - Number(a.year));
}
const WHY = {offline:'インターネットにつながっていません', busy:'検索が混みあっています。少し待ってからもう一度ためしてください', slow:'返事に時間がかかりすぎたので、やめました', down:'検索のサイトにつながりませんでした'};

// box の中に検索の画面を作る。本をタップすると onPick({title, name, author, isbn, cover})。返り値は、検索をやめる関数
function bookSearch(box, q0, onPick){
  box.innerHTML = `<div class="sbar"><input type="text" class="sq" placeholder="教材の名前 か ISBN" enterkeyhint="search" autocomplete="off" value="${esc(q0 || '')}"><button type="button" class="btn primary sgo">検索</button></div>
    <div class="smsg hint" role="status"></div><div class="sres"></div>`;
  const inp = box.querySelector('.sq'), msg = box.querySelector('.smsg'), out = box.querySelector('.sres');
  let ctl = null, list = [];
  const add = xs => { const key = x => flat(x.title) + '/' + flat(x.author);
    xs.forEach(x => { if(list.length >= 40 || list.some(y => (x.isbn && x.isbn === y.isbn) || (key(x) === key(y) && !(x.isbn && y.isbn)))) return;
      out.insertAdjacentHTML('beforeend', `<button type="button" class="sitem" data-n="${list.length}">${coverHtml(x)}<span class="bmain"><b>${esc(x.title)}</b><span>${esc([x.author, x.pub, x.year].filter(Boolean).join(' ・ '))}</span></span></button>`);
      list.push(x); }); };
  async function go(){
    const q = nfkc(inp.value).trim(), isbn = toIsbn(q);
    if(ctl) ctl.abort(); ctl = null; list = []; out.innerHTML = '';
    if(!q){ msg.textContent = '教材の名前か ISBN を入れてください'; return; }
    if(isbn === ''){ msg.textContent = 'ISBN の数字がまちがっているようです。もう一度たしかめてください'; return; }
    if(navigator.onLine === false){ msg.textContent = WHY.offline + '。「自分で入力」は使えます'; return; }
    inp.blur();
    const me = ctl = new AbortController(), sg = me.signal, errs = []; let left = 0;
    const show = () => { if(me !== ctl) return;
      const n = list.length ? `${list.length} 件見つかりました。` : '';
      if(left) msg.textContent = n + (n ? 'ほかの本もさがしています…' : 'さがしています…') + '（1 分くらいかかることがあります）';
      else if(errs.length) msg.textContent = n + (n ? 'ただし、一部の検索ができませんでした（' + WHY[errs[0]] + '）' : WHY[errs[0]] + '。「自分で入力」は使えます');
      else if(!n) msg.textContent = isbn ? 'この ISBN の本は見つかりませんでした。教材の名前でためしてください' : '見つかりませんでした。言葉を短くするか、本の裏の ISBN でためしてください';
      else msg.textContent = n + (!isbn && list.length < 5 && /[ァ-ヶー]{4}/.test(q) ? 'ほしい本がないときは、英語の書き方でもためしてください（例: Focus Gold）' : ''); };
    // 前の検索の返事があとから来ても、me !== ctl なので捨てる
    const run = p => { left++; return p.then(xs => { if(me === ctl) add(xs); return xs; }, e => { errs.push(WHY[e && e.why] ? e.why : 'down'); return []; }).then(xs => { left--; show(); return xs; }); };
    if(isbn) run(searchOpenBD(isbn, sg).catch(() => []).then(xs => xs.length ? xs : searchNdl({isbn}, sg)));
    else { run(searchApple(q, sg)); run(searchNdl({title:q}, sg)); }
    show();
  }
  box.querySelector('.sgo').onclick = go;
  inp.onkeydown = e => { if(e.key === 'Enter' && !e.isComposing && e.keyCode !== 229){ e.preventDefault(); go(); } };
  out.onclick = e => { const el = e.target.closest('.sitem'); if(!el) return; const x = list[el.dataset.n];
    onPick({...x, name:x.name || x.title, cover:badCovers.has(x.cover) ? '' : x.cover}); };
  return () => { if(ctl) ctl.abort(); ctl = null; };
}

// 問題ごとの記録（○×△・時間・メモ・小問）があるか。あるときは「番号を使わない」に変えられない
const hasQRecords = b => b.rounds.some(r => Object.values(r.items || {}).some(it => it && (it.m || it.t || it.s || it.rt))) || Object.keys(b.memo || {}).length > 0
  || Object.keys(b.parts || {}).length > 0 || db.log.some(l => l.book === b.id && l.q) || !!(db.running && db.running.type === 'q' && db.running.book === b.id);

// 教材を追加・教材の設定で使うフォーム。b があれば設定、なければ追加（pick = 検索で選んだ本）。
// 返り値は form() と同じ値に、noq / cover / author / isbn を足したもの
async function bookForm(b, pick){
  const st = {noq:!!(b && b.noq), cover:'', author:'', isbn:''}, src = b || pick || {}; ['cover', 'author', 'isbn'].forEach(k => st[k] = src[k] || '');
  const num = b && !b.noq, lock = !!(num && hasQRecords(b)); let stop = null;
  const v = await form(b ? '教材の設定' : '教材を追加', [
    {key:'sub', label:'科目', type:'select', options:subjectOptions(), value:b ? b.subjectId : db.subjects[0].id},
    {key:'name', label:'教材の名前', placeholder:'例: 青チャート 数IA', value:b ? b.name : pick ? pick.name : ''},
    {key:'from', label:'最初の問題の番号', type:'number', value:num ? firstNo(b) : 1},
    {key:'to', label:'最後の問題の番号', type:'number', value:num ? lastNo(b) : 48, hint:num ? '範囲をせまくしても、記録は消えずに見えなくなるだけです' : '例: 例題124〜例題266 なら、124 と 266'},
    num ? {key:'prefix', label:'番号の前に付ける文字', value:b.prefix, hint:'変えると、今までの記録とつながらなくなるので注意'}
      : {key:'prefix', label:'番号の前に付ける文字（なくてもOK）', value:'', placeholder:'例: 例題 → 例題124, 例題125, …', hint:'(1)(2) の小問は、あとで問題ごとに分けられます。章などの区切りは、教材を開いた画面のいちばん下で作れます'},
    num ? {key:'target', label:'締切（この日までに今の回を1周する）', type:'date', value:b.target || ''}
      : {key:'target', label:'締切（この日までに1周する）', type:'date', value:'', hint:'入れると、ホームに「今日やる問題数」が出ます。あとで決めてもOK'}],
    {del:b ? 'この教材を削除' : '', check:v => st.noq ? !!v.name || (toast('教材の名前を入れてください'), false) : bookCheck(v),
     init(box){
      const label = i => box.querySelector(`[data-i="${i}"]`).closest('label');
      const cv = document.createElement('div'); cv.className = 'cvbox'; box.prepend(cv);
      const mode = document.createElement('div'); mode.className = 'qmode'; label(2).before(mode);
      const drawCover = () => { if(stop) stop(); stop = null;
        cv.innerHTML = `<div class="cvrow">${coverHtml(st, 'lg')}<div class="bmain">${st.author ? `<div class="hint">${esc(st.author)}</div>` : ''}<button type="button" class="btn sm" data-c="find">${st.cover ? '表紙を変える' : '表紙をさがす'}</button>${st.cover ? ' <button type="button" class="btn sm" data-c="off">表紙を外す</button>' : ''}</div></div><div class="cvfind"></div>`; };
      const drawMode = () => {
        mode.innerHTML = `<div class="ql">問題の管理</div><div class="qbtns"><button type="button" class="btn" data-n="" aria-pressed="${!st.noq}">問題番号を使う</button><button type="button" class="btn" data-n="1" aria-pressed="${st.noq}">番号を使わない</button></div>
          <div class="hint">${lock ? '問題ごとの記録があるので、「番号を使わない」には変えられません' : st.noq ? '勉強した時間だけを記録します。あとで「問題番号を使う」に変えられます' : '問題ごとに、時間と ○×△ を記録します'}</div>`;
        [2, 3, 4, 5].forEach(i => { label(i).style.display = st.noq ? 'none' : ''; }); };
      cv.onclick = e => { const c = e.target.dataset.c; if(!c) return;
        if(c === 'off'){ st.cover = ''; drawCover(); return; }
        const f = cv.querySelector('.cvfind'); if(f.innerHTML){ drawCover(); return; }   // もう一度押すと閉じる
        e.target.textContent = '検索を閉じる';
        stop = bookSearch(f, st.isbn || box.querySelector('[data-i="1"]').value, x => { if(!x.cover) return toast('この本は表紙の画像がありません。ほかの本を選んでください');
          Object.assign(st, {cover:x.cover, author:x.author, isbn:x.isbn}); drawCover(); toast('「決定」を押すと、この表紙になります'); }); };
      mode.onclick = e => { const n = e.target.dataset.n; if(n == null) return;
        if(n && lock) return toast('問題ごとの記録があるので変えられません。時間だけ記録したいときは、新しい教材を追加してください');
        st.noq = !!n; drawMode(); };
      drawCover(); drawMode(); }});
  if(stop) stop();
  return v && (v._del ? v : {...v, ...st});
}
// フォームの値を教材に入れる（追加・設定で同じ）
function bookSet(b, v){
  Object.assign(b, {subjectId:v.sub, name:v.name});
  if(v.noq) Object.assign(b, {noq:1, count:0, prefix:'', target:''}), delete b.start;
  else { delete b.noq; Object.assign(b, noRange(v), {prefix:v.prefix.replace(/-/g, ''), target:v.target}); }
  ['cover', 'author', 'isbn'].forEach(k => { if(v[k]) b[k] = v[k]; else delete b[k]; });
  return b;
}

/* ---------- 操作 ---------- */
// 開いている問題の時間を sec 秒にする（勉強時間の記録も差の分だけ直す）
function setQTime(sec){
  const pe = $('#tpH'), pv = pe ? (Number(pe.value) * 3600 + Number($('#tpM').value) * 60 + Number($('#tpS').value)) * 1000 : null;      // 前の回の欄。シートを閉じる前に読む
  if(sheetClose) sheetClose();
  const b = B(bookId); if(!b || !openQ) return;
  if(isRunQ(b, b.cur, openQ)) stopQ();
  const it = item(b, b.cur, openQ);
  // 今回の分を直す。前の回が 1 つまでなら、それも直せる（区切る前の分を分けるため）
  const [k, lk] = KEYS(qRead); let p = doneOf(it, qRead);
  if(pv !== null){ p = pv; if(p) it[lk] = [p]; else delete it[lk]; }
  if(qRead){ it.rt = p + sec*1000; if(!it.rt){ delete it.rt; delete it.ra; } else if(!it.ra) it.ra = Date.now(); }
  else { it.t = p + sec*1000; if(!it.s && it.t) it.s = Date.now(); } save(); renderAll();
}
// 教材の「最初の番号〜最後の番号」を確かめる。だめなら toast を出して null
function secCheck(b, v, self){
  if(!v.name) { toast('区切りの名前を入れてください'); return null; }
  const a = v.from, z = v.to;
  if(!(Number.isInteger(a) && Number.isInteger(z) && z >= a)) { toast('番号は整数で、最後 ≧ 最初 になるように入れてください'); return null; }
  if(z < firstNo(b) || a > lastNo(b)) { toast(`この教材の問題は ${firstNo(b)}〜${lastNo(b)} 番です`); return null; }
  const o = (b.secs || []).find(s => s !== self && a <= s.to && z >= s.from);
  if(o) { toast(`「${o.name}」（${o.from}〜${o.to}）と重なっています`); return null; }
  if(v.ls != null && !(Number.isInteger(v.ls) && v.ls >= 0)) { toast('表示する最初の番号は 0 以上の整数で入れてください'); return null; }
  return v.ls != null ? {name:v.name, from:a, to:z, lp:v.lp, ls:v.ls} : {name:v.name, from:a, to:z, lp:undefined, ls:undefined};
}
function bookCheck(v){ if(!v.name){ toast('教材の名前を入れてください'); return false; } return !!noRange(v); }
function noRange(v){
  const a = v.from, z = v.to;
  if(!(Number.isInteger(a) && Number.isInteger(z) && a >= 0 && z >= a)) { toast('番号は 0 以上の整数で、最後 ≧ 最初 になるように入れてください'); return null; }
  if(z - a + 1 > 2000){ toast('問題は 2000 問までです'); return null; }
  return {start:a, count:z - a + 1};
}
// 前・次の問題へ。読みをはかっている間は、続けて次の問題の読みをはかる（止めずに読み進められるように）
function stepQ(n){
  const b = B(bookId), ids = qRead ? readIds(b) : unitIds(b), q = ids[ids.indexOf(openQ) + n]; if(!q) return;
  if(qRead && isRunQ(b, b.cur, openQ)){ startQ(b, b.cur, q, true); openQ = q; save(); renderAll(); } else goQ(q);
}
// 問題を開く。問題の計測中に別の問題を開いたら、計測中の問題は止める（時間が進み続けないように）。ストップウォッチは止めない
// 画面に映っていない問題の計測は進めない（2026-12-23 本人の希望）。問題の画面を離れたら止める。ストップウォッチは続く
function leaveQ(){ if(db.running){ stopQ(); save(); } }
function goQ(q){
  const r = db.running;
  if(r && r.type === 'q' && !isRunQ(B(bookId), B(bookId).cur, q)){ stopQ(); save(); }
  openQ = q; renderAll();
}
const ACT = {
  // タブを押したら、重ねている画面（教材・問題・分析・記録の一覧・対話・記録の入力）を閉じて、そのタブのいちばん上へ。ストップウォッチは止めない
  tab(d){ leaveQ(); tab = d.tab; bookId = null; openQ = null; anaOpen = false; recOpen = false; swOpen = false; Chat.open = false; Chat.draw(); window.scrollTo(0, 0); renderAll(); },
  // 記録の入力を開く。d に教材・科目があれば、それを選んだ状態で（計測は始めない）
  openSw(d){ const b = d && B(d.book), x = b ? {sub:b.subjectId, book:b.id} : d && d.sub ? {sub:d.sub} : null, w = db.sw, c = B(bookId) || recentBooks(1)[0];
    if(w && x && ((x.book || '') !== ((B(w.book) || {}).id || '') || (!x.book && x.sub !== w.sub))) toast(`「${swName(w)}」の計測が残っています。先に記録するか、リセットしてください`);
    swSel = x || (c ? {sub:c.subjectId, book:c.id} : null); swTab = 'sw'; swFrom = false; swOpen = true; $('#swBody').innerHTML = ''; renderAll(); $('#sw').scrollTo(0, 0); },
  // 上のバー: 計測中・一時停止中なら、次にやる問題へ。問題の画面にいるときや、次の問題がないときは、記録の入力を開く
  // 上のバーは、いつも「記録の入力」を開く（問題へ勝手に飛ばない。2027-01-01 本人の希望）。次の問題へは、そこの「〇〇 から始める」から
  bar(){ ACT.openSw(); },
  closeSw(){ swOpen = false; renderAll(); },      // 計測中・一時停止中のものは残る
  swTab(d){ if(d.k === swTab) return; swTab = d.k; swFrom = false; if(db.sw) swSel = {sub:swSub(db.sw), ...(B(db.sw.book) ? {book:db.sw.book} : {})}; $('#swBody').innerHTML = ''; renderAll(); },
  swSec(d){ leaveQ(); const x = swCur(), b = x && B(x.book); if(!b) return;
    swOpen = false; tab = 'books'; bookId = b.id; openQ = null; anaOpen = false; filter = null; renderAll();
    const e = [...document.querySelectorAll('#bList .sec')].find(s => d.id && s.dataset.id === d.id), L = $('#book');
    L.scrollTo(0, e ? L.scrollTop + e.getBoundingClientRect().top - L.querySelector('.lhead').getBoundingClientRect().bottom - 4 : 0); },
  swGo(){ if(db.sw && db.sw.run) swStop(); else { if(!db.sw && !(swSel && (B(swSel.book) || S(swSel.sub)))) return ACT.pickRun(); swStart(); } save(); renderAll(); },
  swReset(){ if(!db.sw || db.sw.run || !confirm(`はかった時間（${hms(swMs())}）を消します。記録には入りません。よろしいですか？`)) return;
    swSel = {sub:swSub(db.sw), ...(B(db.sw.book) ? {book:db.sw.book} : {})}; db.sw = null; save(); renderAll(); },
  swNow(){ const t = Date.now(); $('#swD').value = dayKey(t); $('#swT').value = hhmm(t); },
  swAdd(d){ setMin(getMin() + Number(d.n)); },
  // 右上: ストップウォッチなら「完了」（時間を入れた入力画面へ）、入力画面なら「記録」
  swDone(){ if(swTab === 'sw'){ if(!db.sw) return; swStop(); save(); swTab = 'rec'; swFrom = true; $('#swBody').innerHTML = ''; return renderAll(); }
    const x = swCur(), b = x && B(x.book), ms = getMin() * 60000, date = $('#swD').value, time = $('#swT').value, note = $('#swNote').value.trim(), now = Date.now();
    if(!x || !(b || S(x.sub))) return ACT.pickRun();
    if(!ms) return toast('勉強時間を 1 分以上にしてください');
    if(!date || date < '2000-01-01' || !time) return toast('日付と時刻を入れてください');
    let at = new Date(`${date}T${time}`).getTime(); if(at > now) return toast('時刻が、今より先になっています');
    if(swFrom && dayKey(db.sw.ss) === date && hhmm(db.sw.ss) === time) at = db.sw.ss;
    if(at + ms > now) at = Math.max(kd(date).getTime(), now - ms);      // 終わりが今より先になるときは、いま終わったことにする（日付は変えない）
    db.log.push({d:at, ms, sub:b ? b.subjectId : x.sub, ...(b ? {book:b.id} : {}), ...(swFrom ? {} : {manual:1, hm:1}), ...(note ? {note} : {})});
    if(swFrom){ db.sw = null; closeChunks(); } swOpen = false; save();
    // 記録したら、ホームの「今日の記録」へ移って、入ったことを見せる（2026-12-27 本人の希望）
    leaveQ(); tab = 'home'; bookId = null; openQ = null; anaOpen = false; recOpen = false; Chat.open = false; renderAll(); Chat.draw();
    const e = $('#v-home .hrec[data-i="' + (db.log.length - 1) + '"]');
    if(e){ e.scrollIntoView({block:'center'}); e.classList.add('flash'); setTimeout(() => e.classList.remove('flash'), 2400); } else window.scrollTo(0, 0);
    toast(`${swName(x)} ${fmtH(ms)} を記録しました`); },
  pickRun(){ if(swLocked()) return; const rec = recentBooks(4), bs = rec.concat(db.books.filter(b => !rec.includes(b)));
    const btn = (sub, b) => `<button class="subjbtn" data-act="pickTo" data-sub="${sub}"${b ? ` data-book="${b.id}"` : ''}>${dot(sub)}<span class="nm">${esc(b ? b.name : subName(sub))}</span></button>`;
    openSheet(`<h3>何を勉強しますか？</h3>${bs.length ? `<div class="hint" style="margin:0 4px 6px">教材</div><div class="bookbtns">${bs.map(b => btn(b.subjectId, b)).join('')}</div>` : ''}
      ${db.subjects.length ? `<div class="hint" style="margin:14px 4px 6px">教材を決めずに、科目だけ</div><div class="subjbtns">${db.subjects.map(s => btn(s.id)).join('')}</div>` : '<div class="note">まず、設定で科目を登録してください</div>'}
      <button class="btn wide" data-sheet="close" style="margin-top:14px">やめる</button>`); },
  pickTo(d){ if(sheetClose) sheetClose(); const b = B(d.book), v = {sub:b ? b.subjectId : d.sub};
    if(!swLocked()) swSel = b ? {...v, book:b.id} : v;
    renderAll(); },
  // 次にやる問題（計測中・つづき・まだの問題）の画面を開く
  openRun(){ const r = nextUp(); if(!r) return; const b = B(r.book); if(!b || !b.rounds[r.round]) return; swOpen = false;
    if(b.cur !== r.round){ b.cur = r.round; save(); }
    tab = 'books'; bookId = b.id; openQ = r.q; qRead = !!r.read; filter = null; anaOpen = false; renderAll(); },
  openBook(d){ bookId = d.id; filter = null; openQ = null; anaOpen = false; renderAll(); $('#book').scrollTo(0, 0); },
  closeBook(){ bookId = null; renderAll(); },
  openQ(d){ goQ(d.q); },
  closeDetail(){ leaveQ(); openQ = null; renderAll(); },
  prevQ(){ stepQ(-1); }, nextQ(){ stepQ(1); },
  qMode(d){ const b = B(bookId), rd = d.k === 'read'; if(rd === qRead) return; if(isRunQ(b, b.cur, openQ)){ stopQ(); save(); } qRead = rd; renderAll(); },
  toggleQ(){ const b = B(bookId); if(isRunQ(b, b.cur, openQ)) stopQ();
    else {   // 教材の時計の中で問題をはかる。止まっていれば一緒に動かす（問題の時間が、教材の時間より長くならないように）
      if(db.sw && !swHolds(b)) return ACT.openSw({book:b.id});      // 別の教材の分が残っている。先に記録かリセットをしてもらう
      if(!db.sw) swSel = {sub:b.subjectId, book:b.id};
      if(!db.sw || !db.sw.run) swStart();
      startQ(b, b.cur, openQ, qRead); }
    save(); renderAll(); },
  stopAll(){ swStop(); save(); renderAll(); },
  dMore(){ dOpen = !dOpen; renderAll(); },
  mark(d){ const b = B(bookId), it = item(b, b.cur, openQ);
    const prev = (it.ml || []).filter(Boolean).at(-1);      // 前の回の印
    if(!it.mc && it.m === d.m){ if(prev){ it.m = prev; it.mc = 1; } else { it.m = null; delete it.at; } }      // 今回の印を消したら、前の回の印に戻る
    else { it.m = d.m; delete it.mc; it.at = Date.now(); }
    if(it.m && isRunQ(b, b.cur, openQ)) stopQ();     // 印を付けたら計測は止める
    save(); renderAll(); },
  resetQ(){ const b = B(bookId), it = item(b, b.cur, openQ);
    if(isRunQ(b, b.cur, openQ)) db.running = null;
    // まず今回の分だけ消す。今回の分がないときに押すと、前の回も消す
    const p = doneOf(it, qRead);
    if(qRead){ if(p && it.rt > p) it.rt = p; else { delete it.rt; delete it.rl; delete it.ra; } }
    else { if(p && it.t > p) it.t = p; else { it.t = 0; delete it.s; delete it.tl; } } save(); renderAll(); },
  // 時間を手で直す: iPhone のタイマーのように、時間・分・秒をくるくる回して選ぶ（: は打たない）
  editTime(){ const b = B(bookId), sec = Math.floor((qRead ? elapsedRNow : elapsedQNow)(b, b.cur, openQ) / 1000), it = b.rounds[b.cur].items[openQ] || {}, rl = it[KEYS(qRead)[1]] || [];
    const sel = (id, max, v, unit) => `<div class="tpick"><select id="${id}">${Array.from({length:max + 1}, (_, i) => `<option value="${i}"${i === v ? ' selected' : ''}>${i}</option>`).join('')}</select><span>${unit}</span></div>`;
    const picks = (p, sec) => { const h = Math.floor(sec / 3600); return `<div class="tpicks">${sel(p + 'H', Math.max(9, h), h, '時間')}${sel(p + 'M', 59, Math.floor(sec / 60) % 60, '分')}${sel(p + 'S', 59, sec % 60, '秒')}</div>`; };
    const n = rl.length + 1, ps = Math.floor(doneOf(it, qRead) / 1000);
    openSheet(`<h3>${esc(lab(qRead ? baseOf(openQ) : openQ, b))} の${qRead ? '読みの' : ''}時間</h3>
      <div class="hint" style="margin:0 2px 4px">今回（${n}回目）</div>${picks('t', sec)}
      ${rl.length <= 1 ? `<div class="hint" style="margin:4px 2px">前の回（1回目）。前の回と分けたいときは、ここに前の回の分を入れて、今回の分を減らします</div>${picks('tp', ps)}` : ''}
      <div class="hint" style="margin:0 2px 10px">数字をタップすると、回して選べます</div>
      <div style="display:flex; gap:8px"><button class="btn" style="flex:1" data-sheet="close">やめる</button><button class="btn" style="flex:1" data-act="timeZero">0 にする</button><button class="btn primary" style="flex:1" data-act="timeOk">決める</button></div>`); },
  timeOk(){ const v = id => Number($('#' + id).value); setQTime(v('tH') * 3600 + v('tM') * 60 + v('tS')); },
  timeZero(){ setQTime(0); },
  // 小問の数はボタンで選ぶ（下から出るシート）
  split(){ const b = B(bookId), base = baseOf(openQ), cur = (b.parts || {})[base] || 1;
    const btn = (k, t) => `<button class="btn${k === cur ? ' primary' : ''}" data-act="splitTo" data-k="${k}"${k === 1 ? ' style="grid-column:1 / -1"' : ''}>${t}</button>`;
    let g = ''; for(let k = 2; k <= 10; k++) g += btn(k, `(${k})`);
    openSheet(`<h3>${esc(lab(base, b))} を小問に分ける</h3><div class="hint" style="margin:2px 2px 0">いくつまであるかを選んでください（(3) なら (1)(2)(3)）</div>
      <div style="display:grid; grid-template-columns:repeat(3, 1fr); gap:8px; margin:12px 0">${btn(1, '分けない')}${g}</div>
      <button class="btn wide" data-sheet="close">やめる</button>`); },
  splitTo(d){ if(sheetClose) sheetClose();
    const b = B(bookId), base = baseOf(openQ); b.parts = b.parts || {};
    const cur = b.parts[base] || 1, k = Number(d.k); if(!(k >= 1 && k <= 20) || k === cur) return;
    const gone = []; for(let i = k + 1; i <= cur; i++) gone.push(base + '-' + i);
    const M = b.memo || {};
    const lost = gone.some(id => M[id]) || b.rounds.some(r => gone.some(id => r.items[id] && (r.items[id].m || r.items[id].t))) || (db.running && db.running.book === b.id && gone.includes(db.running.q));
    if(lost && !confirm(`${gone.map(q => lab(q, b)).join('、')} の記録が消えます。よろしいですか？`)) return;
    const ren = (ri, from, to) => { const r = b.rounds[ri]; if(r.items[from]){ r.items[to] = r.items[from]; delete r.items[from]; }
      const x = db.running; if(x && x.type === 'q' && x.book === b.id && x.round === ri && x.q === from) x.q = to; };
    b.rounds.forEach((r, ri) => {
      gone.forEach(id => { delete r.items[id]; const x = db.running; if(x && x.type === 'q' && x.book === b.id && x.round === ri && x.q === id) db.running = null; });
      if(cur === 1 && k > 1) ren(ri, base, base + '-1');
      if(cur > 1 && k === 1) ren(ri, base + '-1', base);
    });
    gone.forEach(id => delete M[id]);
    const mv = (from, to) => { if(M[from] != null){ M[to] = M[from]; delete M[from]; } };
    if(cur === 1 && k > 1) mv(base, base + '-1'); if(cur > 1 && k === 1) mv(base + '-1', base);
    if(k === 1) delete b.parts[base]; else b.parts[base] = k;
    if(!unitIds(b).includes(openQ)) openQ = k === 1 ? base : base + '-1';
    save(); renderAll(); },
  filter(d){ filter = filter === d.f ? null : d.f; renderAll(); },
  newRound(){ const b = B(bookId), name = prompt('新しい回の名前', (b.rounds.length + 1) + '回目'); if(!name) return;
    b.rounds.push({name:name.trim(), items:{}}); b.cur = b.rounds.length - 1; filter = null; save(); renderAll(); },
  roundMenu(){ const b = B(bookId), r = b.rounds[b.cur];
    const v = prompt(`「${r.name}」をどうしますか？\n1: 名前を変える\n2: この回の記録を全部消す\n3: この回を削除する`);
    if(v === '1'){ const n = prompt('新しい名前', r.name); if(n){ r.name = n.trim(); save(); renderAll(); } }
    else if(v === '2'){ if(confirm(`「${r.name}」の時間と印を全部消します。よろしいですか？`)){ if(db.running && db.running.book === b.id && db.running.round === b.cur) db.running = null; r.items = {}; save(); renderAll(); } }
    else if(v === '3'){ if(b.rounds.length === 1) return toast('最後の1つは削除できません（2で記録を消せます）');
      if(confirm(`「${r.name}」を削除します。よろしいですか？`)){ if(db.running && db.running.book === b.id){ if(db.running.round === b.cur) db.running = null; else if(db.running.round > b.cur) db.running.round--; }
        b.rounds.splice(b.cur, 1); b.cur = 0; save(); renderAll(); } } },
  copyBook(){ const b = B(bookId), r = b.rounds[b.cur], lines = [b.name + ' ' + r.name];
    unitIds(b).forEach(q => { const it = r.items[q] || {}; lines.push(`${lab(q, b)}\t${fmt(elapsedQ(b, b.cur, q))}\t${it.m ? MARK[it.m] : ''}\t${it.at ? dt(it.at) : ''}${(b.memo || {})[q] ? '\t' + b.memo[q].replace(/\s+/g, ' ') : ''}`); });
    lines.push($('#bTotal').textContent.replace(/　（.*$/, ''));
    const text = lines.join('\n');
    navigator.clipboard.writeText(text).then(() => toast('コピーしました'), () => prompt('コピーしてください', text)); },
  redoQ(d){ const b = B(bookId), ids = unitIds(b).filter(q => baseOf(q) === d.q), it = b.rounds[b.cur].items; if(!ids.length) return;
    anaOpen = false; qRead = false; goQ(ids.find(q => ['x', 't'].includes((it[q] || {}).m)) || ids[0]); },
  openAna(){ anaOpen = true; renderAll(); $('#ana').scrollTo(0, 0); },
  closeAna(){ anaOpen = false; renderAll(); },
  // 教材を追加: まず検索（しなくてもいい）→ 選んだ本か、空のフォームへ
  addBook(){ let stop = null;
    openSheet(`<h3>教材を追加</h3><div class="sbox"></div><div class="hint">検索: 国立国会図書館サーチ、Apple Books、openBD　表紙: Google ブックス、Apple Books</div>
      <div class="sfoot"><button class="btn" data-sheet="close">やめる</button><button class="btn" data-act="bookManual">検索せずに自分で入力</button></div>`, () => { if(stop) stop(); });
    stop = bookSearch($('#form .sbox'), '', x => { sheetClose(); ACT.bookNew(x); }); },
  bookManual(){ if(sheetClose) sheetClose(); ACT.bookNew(null); },
  async bookNew(pick){
    const v = await bookForm(null, pick); if(!v) return;
    const b = bookSet({id:uid(), parts:{}, cur:0, rounds:[{name:v.noq ? '1周目' : '1回目', items:{}}]}, v);
    db.books.push(b); save(); bookId = b.id; renderAll(); toast('教材を追加しました'); },
  // 区切りの一覧（シート）。タップすると直す画面へ
  listSec(){ const b = B(bookId), secs = (b.secs || []).slice().sort((x, y) => x.from - y.from);
    const out = x => x.to < firstNo(b) || x.from > lastNo(b);   // 今の問題の範囲の外（一覧に見出しが出ない）
    openSheet(`<h3>区切りの一覧</h3><div class="hint" style="margin:2px 2px 10px">直したい区切りをタップしてください</div>
      <div class="rows">${secs.length ? secs.map(x => `<button class="secrow" data-act="editSec" data-id="${x.id}">
        <b>${esc(x.name)}</b><span>${esc(b.prefix)}${x.from}〜${esc(b.prefix)}${x.to}${x.ls != null ? `　→ ${esc(x.lp || '')}${x.ls}〜${esc(x.lp || '')}${x.ls + x.to - x.from}` : ''}${out(x) ? '　<em>（問題の範囲の外）</em>' : ''}</span></button>`).join('') : '<div class="note empty">まだ区切りがありません</div>'}</div>
      <div style="display:flex; gap:8px; margin-top:12px"><button class="btn" style="flex:1" data-sheet="close">閉じる</button><button class="btn primary" style="flex:1" data-act="addSec">＋ 区切りを作る</button></div>`); },
  async addSec(){ if(sheetClose) sheetClose(); const b = B(bookId), secs = b.secs || [];
    const from = Math.min(Math.max(firstNo(b), ...secs.map(x => x.to + 1)), lastNo(b));
    const v = await form('区切りを作る', [
      {key:'name', label:'区切りの名前', placeholder:'例: 2章 微分'},
      {key:'from', label:'最初の問題の番号', type:'number', value:from},
      {key:'to', label:'最後の問題の番号', type:'number', value:lastNo(b), hint:'問題の番号で入れます（表示の名前を付ける前の番号）'},
      {key:'lp', label:'表示する名前の前の文字（なくてもOK）', value:'', placeholder:'例: 例題'},
      {key:'ls', label:'表示する最初の番号（なくてもOK）', type:'number', value:'', hint:'例: 通し番号 82〜224 を「例題124〜例題266」と出すなら、例題 と 124'}], {check:v => !!secCheck(b, v, null)});
    if(!v) return; const x = secCheck(b, v, null); if(!x) return;
    (b.secs = secs).push({id:uid(), ...x}); save(); renderAll(); },
  async editSec(d){ if(sheetClose) sheetClose(); const b = B(bookId), x = (b.secs || []).find(s => s.id === d.id); if(!x) return;
    const v = await form('区切り', [
      {key:'name', label:'区切りの名前', value:x.name},
      {key:'from', label:'最初の問題の番号', type:'number', value:x.from},
      {key:'to', label:'最後の問題の番号', type:'number', value:x.to, hint:'問題の番号で入れます（表示の名前を付ける前の番号）'},
      {key:'lp', label:'表示する名前の前の文字（なくてもOK）', value:x.lp || '', placeholder:'例: 例題'},
      {key:'ls', label:'表示する最初の番号（なくてもOK）', type:'number', value:x.ls ?? '', hint:'空にすると、通し番号のまま出します'}], {del:'この区切りを消す（問題と記録は消えません）', check:v => !!secCheck(b, v, x)});
    if(!v) return;
    if(v._del){ b.secs = b.secs.filter(s => s !== x); save(); renderAll(); return; }
    const y = secCheck(b, v, x); if(!y) return; Object.assign(x, y); save(); renderAll(); },
  async editBook(){
    const b = B(bookId), v = await bookForm(b); if(!v) return;
    if(v._del){ if(!confirm(`「${b.name}」${b.noq ? '' : 'と、その○×△・時間の記録'}を削除します。\n（勉強時間の合計からは消えません）\nよろしいですか？`)) return;
      if(db.running && db.running.book === b.id) db.running = null;
      db.books = db.books.filter(x => x !== b); bookId = null; save(); renderAll(); return; }
    const r = db.running && db.running.book === b.id ? db.running : null;
    if(v.sub !== b.subjectId){ db.log.forEach(l => { if(l.book === b.id) l.sub = v.sub; }); if(db.sw && db.sw.book === b.id) db.sw.sub = v.sub; }
    bookSet(b, v);
    if(r && r.type === 'q' && !unitIds(b).includes(r.q)) stopQ();
    if(openQ && !unitIds(b).includes(openQ)) openQ = null;
    save(); renderAll(); },
  async addExam(){ const v = await form('試験日を追加', [{key:'name', label:'試験の名前', placeholder:'例: 共通テスト'}, {key:'date', label:'日付', type:'date', value:''}]);
    if(!v) return; if(!v.name || !v.date) return toast('名前と日付を入れてください');
    db.exams.push({id:uid(), name:v.name, date:v.date}); save(); renderAll(); },
  async editExam(d){ const e = db.exams.find(x => x.id === d.id);
    const v = await form('試験日', [{key:'name', label:'試験の名前', value:e.name}, {key:'date', label:'日付', type:'date', value:e.date}], {del:'この試験日を削除'});
    if(!v) return; if(v._del){ db.exams = db.exams.filter(x => x !== e); save(); renderAll(); return; }
    if(!v.name || !v.date) return toast('名前と日付を入れてください'); e.name = v.name; e.date = v.date; save(); renderAll(); },
  async addSubject(){ const v = await form('科目を追加', [{key:'name', label:'科目の名前', placeholder:'例: 英語、数学、物理、日本史'}]);
    if(!v || !v.name) return; db.subjects.push({id:uid(), name:v.name, slot:nextSlot()}); save(); renderAll(); },
  addSubjects(){ COMMON.forEach(n => { if(!db.subjects.some(s => s.name === n)) db.subjects.push({id:uid(), name:n, slot:nextSlot()}); });
    save(); renderAll(); toast(COMMON.join('・') + ' を登録しました（設定で名前を変えられます）'); },
  async editSubject(d){ const s = S(d.id), nb = db.books.filter(b => b.subjectId === s.id).length;
    const v = await form('科目', [{key:'name', label:'科目の名前', value:s.name}], {del:'この科目を削除'});
    if(!v) return;
    if(v._del){ if(nb) return toast('この科目の教材があるので削除できません（先に教材の科目を変えるか削除してください）');
      if(!confirm(`「${s.name}」を削除します。よろしいですか？`)) return;
      if(db.sw && !B(db.sw.book) && db.sw.sub === s.id) db.sw = null;
      db.subjects = db.subjects.filter(x => x !== s); save(); renderAll(); return; }
    if(v.name){ s.name = v.name; save(); renderAll(); } },
  async editGoal(){ const v = await form('1日の目標時間', [{key:'h', label:'時間', type:'number', value:Math.floor((db.goalMin || 0) / 60)}, {key:'m', label:'分', type:'number', value:(db.goalMin || 0) % 60, hint:'0時間0分にすると目標なし'}]);
    if(!v) return; db.goalMin = Math.max(0, (v.h || 0) * 60 + (v.m || 0)); save(); renderAll(); },
  async editWeekGoal(){ const g = weekGoal(weekStart(today()));
    const v = await form('1週間の目標時間', [{key:'h', label:'時間', type:'number', value:Math.floor(g / 60)}, {key:'m', label:'分', type:'number', value:g % 60, hint:'今週から先の目標が変わります（前の週はそのまま）。0時間0分にすると目標なし'}],
      {check:v => { const ok = [v.h, v.m].every(x => x === null || (Number.isInteger(x) && x >= 0)) && (v.h || 0) * 60 + (v.m || 0) <= 168 * 60; if(!ok) toast('時間と分を数字で入れてください（168時間まで）'); return ok; }});
    if(!v) return; setWeekGoal((v.h || 0) * 60 + (v.m || 0)); save(); renderAll(); },
  showWeeks(){ tab = 'log'; renderAll(); const e = $('#weeks'); if(e) e.scrollIntoView(); },
  fold(d){ logFold[d.k] = !logFold[d.k]; renderAll(); },
  moreWeeks(){ weeksShown += 26; renderAll(); },
  async addManual(){ if(!db.subjects.length) return toast('先に科目を登録してください');
    const sub0 = db.subjects[0].id, num = x => x === null ? 0 : Number.isInteger(x) && x >= 0 ? x : NaN;
    const when = v => { const ms = (num(v.h) * 60 + num(v.m)) * 60000; if(Number.isNaN(ms)){ toast('時間と分を数字で入れてください'); return null; } return recWhen(v.date, v.time, ms, true); };
    const p = form('勉強時間を手で追加', [{key:'sub', label:'科目', type:'select', options:subjectOptions(), value:sub0},
      {key:'date', label:'日付', type:'date', value:today()}, {key:'h', label:'時間', type:'number', value:0}, {key:'m', label:'分', type:'number', value:30},
      {key:'book', label:'教材', type:'select', options:bookOptions(sub0), value:''}, {key:'time', label:'始めた時刻（なくてもOK）', type:'time', value:''}], {check:v => !!when(v)});
    linkBooks(0, 4); formRow(1, 5); formRow(2, 3); $('#form .frow').before($('#form [data-i="4"]').closest('label'));   // 教材は科目のすぐ下に出す
    const v = await p; if(!v) return; const w = when(v); if(!w) return;
    db.log.push({d:w.d, ms:w.ms, sub:v.sub, ...(v.book ? {book:v.book} : {}), manual:1, ...(w.hm ? {hm:1} : {})}); hideUndo(); save(); renderAll(); toast('追加しました'); },
  // 1件ずつの記録
  openRecs(d){ tab = 'log'; recOpen = true;      // ホームからも開く（一覧は記録タブの上に重ねる）
    recTop = d.k || null; recN = REC_PAGE; recSig = null; renderAll(); $('#recs').scrollTo(0, 0); },
  closeRecs(){ recOpen = false; recSig = null; $('#recList').innerHTML = ''; hideUndo(); renderAll(); },
  olderRecs(){ recN += REC_PAGE; renderAll(); },
  newerRecs(){ const days = recDays(), L = $('#recs'), h0 = L.scrollHeight, y = L.scrollTop; let i = recStart(days), n = 0;
    while(i > 0 && n < REC_PAGE) n += days[--i].rows.length;
    recTop = i ? days[i].k : null; recN += n; renderAll(); L.scrollTop = y + L.scrollHeight - h0; },   // 見ていた所が動かないように
  async editRec(d){ let l = db.log[Number(d.i)]; if(!l) return;
    const b = recBook(l), isQ = !!(b && l.q), was = JSON.stringify(l);
    if(l.fix) return openSheet(`<h3>時間の直し</h3><div class="note">${dot(l.sub)}${esc(recName(l))}<br>${dayLabel(dayKey(l.d))}　<b>${l.ms < 0 ? '−' : '＋'}${fmtS(l.ms)}</b></div>
      <div class="hint" style="font-size:13px; margin:10px 2px">前の版で、問題の時間を手で直したり、リセットしたりした分です。ここでは変えられません。</div>
      <button class="btn wide" data-sheet="close">閉じる</button>`);
    const sec = Math.floor(l.ms / 1000), H = Math.floor(sec / 3600), date0 = dayKey(l.d), time0 = recNoTime(l) ? '' : hhmm(l.d);
    const nums = max => Array.from({length:max + 1}, (_, i) => ({value:String(i), label:String(i)}));
    const secOf = v => Number(v.h) * 3600 + Number(v.m) * 60 + Number(v.s);
    // 日時と長さ。さわっていない所は、元の値（秒より細かい所も）をそのまま残す
    const when = v => { const sameD = v.date === date0 && v.time === time0, sameL = secOf(v) === sec, old = {d:l.d, ms:l.ms, hm:l.hm};
      if(sameD && sameL) return old;
      const w = recWhen(v.date, v.time, sameL ? Math.min(l.ms, 864e5) : secOf(v) * 1000, !!l.manual); if(!w) return null;
      return {d:sameD ? l.d : w.d, ms:sameL ? l.ms : w.ms, hm:w.hm}; };
    const subs = S(l.sub) ? subjectOptions() : [{value:l.sub, label:subName(l.sub)}].concat(subjectOptions());
    const fs = isQ ? [] : [{key:'sub', label:'科目', type:'select', options:subs, value:l.sub}, {key:'book', label:'教材', type:'select', options:bookOptions(l.sub), value:b ? b.id : ''}];
    const n = fs.length;
    fs.push({key:'date', label:'日付', type:'date', value:date0}, {key:'time', label:l.manual ? '始めた時刻（なくてもOK）' : '始めた時刻', type:'time', value:time0},
      {key:'h', label:'時間', type:'select', options:nums(Math.max(24, H)), value:String(H)}, {key:'m', label:'分', type:'select', options:nums(59), value:String(Math.floor(sec / 60) % 60)}, {key:'s', label:'秒', type:'select', options:nums(59), value:String(sec % 60)}, {key:'note', label:'メモ（なくてもOK）', value:l.note || ''});
    const p = form('記録を直す', fs, {del:'この記録を消す', check:v => !!when(v)});
    if(isQ) $('#form .fields').insertAdjacentHTML('afterbegin', `<div class="note" style="margin-bottom:12px">${dot(l.sub)}<b>${esc(recName(l))}</b><div class="hint">ここで直しても、問題の画面に出る時間は変わりません</div></div>`);
    else linkBooks(0, 1);
    formRow(n, n + 1); formRow(n + 2, n + 3, n + 4);
    const v = await p; if(!v) return;
    if(v._del && !confirm(`${dayLabel(date0)}${time0 ? ' ' + time0 : ''}「${recName(l)}」${fmtS(l.ms)} の記録を消します。よろしいですか？`)) return;
    l = db.log.find(x => JSON.stringify(x) === was);       // 入力中に GitHub から読み込み直していることがある
    if(!l) return toast('記録が新しくなっています。もう一度開いて直してください');
    if(v._del){ const prev = JSON.stringify(db); db.log = db.log.filter(x => x !== l); save(); renderAll(); showUndo(prev, '記録を消しました'); return; }
    const w = when(v); if(!w) return;
    l.d = w.d; l.ms = w.ms; if(v.note) l.note = v.note; else delete l.note; if(w.hm && l.manual) l.hm = 1; else delete l.hm;
    if(!isQ){ l.sub = v.sub; if(v.book){ l.book = v.book; delete l.q; delete l.r; } else if(b) delete l.book; }
    hideUndo(); save(); renderAll(); toast('直しました'); },
  undoRec(){ const u = recUndo; hideUndo(); if(!u) return;
    if(u.at !== db.updatedAt) return toast('そのあとに記録が変わったので、元に戻せません');
    db = JSON.parse(u.prev); save(); renderAll(); toast('元に戻しました'); },
  chartUnit(d){ chartUnit = d.k; chartBack = 0; chartSel = null; renderAll(); },
  chartMove(d){ chartBack = Math.max(0, chartBack + Number(d.n)); chartSel = null; renderAll(); },
  chartSel(d){ chartSel = d.k; document.querySelectorAll('.chart .col').forEach(g => g.classList.toggle('sel', g.dataset.k === d.k)); const b = chartBars().find(x => x.k === d.k); if(b) $('#tip').innerHTML = tipText(b); },
  syncNow(){ Sync.sync(true); },
  async syncSetup(){ const c = Sync.cfg;
    const v = await form('GitHub に保存する設定', [
      {key:'token', label:'トークン（github_pat_ で始まる文字）', type:'password', value:c.token, hint:'作り方はこの下の説明を見てください。トークンはこの iPhone の中だけに置かれます'},
      {key:'repo', label:'保存先のリポジトリ', value:c.repo}], {del:c.token ? 'GitHub への保存をやめる' : ''});
    if(!v) return;
    if(v._del){ Object.assign(c, {token:'', sha:null, last:null, err:null}); Sync.store(); renderAll(); return; }
    if(!v.token || !/^[\w.-]+\/[\w.-]+$/.test(v.repo)) return toast('トークンとリポジトリを入れてください');
    Object.assign(c, {token:v.token, repo:v.repo, sha:null, last:null, err:null}); Sync.store();
    toast('接続を確かめています…'); await Sync.sync(true); },
  fileSave(){ fileSave(); },
  async qrShow(){
    const v = await form('トークンを QR コードにする', [{key:'token', label:'トークン（github_pat_ で始まる文字）を貼り付け', type:'password', value:Sync.cfg.token,
      hint:'この画面ではトークンを保存しません。QR コードを出すだけです'}]);
    if(!v || !v.token) return;
    if(!/^(github_pat_|ghp_)\w+$/.test(v.token)) return toast('トークンの形が違います（github_pat_ で始まる文字）');
    try{ await loadScript('lib/qrcode.js'); }catch(e){ return toast('QR コードの部品を読み込めませんでした'); }
    const q = qrcode(0, 'M'); q.addData(`STUDYTOKEN1 ${Sync.cfg.repo} ${v.token}`); q.make();
    openSheet(`<h3>iPhone で読み取ってください</h3>
      <div style="background:#fff; padding:16px; border-radius:12px; width:min(100%, 340px); margin:0 auto">${q.createSvgTag({cellSize:6, margin:4, scalable:true})}</div>
      <div class="hint" style="font-size:14px; margin:10px 2px">iPhone のホーム画面の「勉強管理」→ 設定 →「📷 QR コードでトークンを受け取る」を押して、この画面を写します。<br>
      ※ カメラアプリで読み取らないでください（Safari で開いてしまい、アプリに入りません）<br>※ 終わったら閉じてください。この QR コードはトークンそのものです</div>
      <button class="btn wide primary" data-sheet="close">閉じる</button>`);
  },
  async qrScan(){ qrScan(); },
  fileLoad(){ $('#bkFile').click(); },
};
document.addEventListener('click', e => {
  const el = e.target.closest('[data-act]'); if(!el) return;
  if(el.tagName === 'A') e.preventDefault();
  const f = ACT[el.dataset.act]; if(f) f(el.dataset, el);
});
// メモは問題（小問）ごと。回をまたいで同じメモを使う。打つたびに保存（画面は描き直さない）
$('#dMemo').addEventListener('input', e => { const b = B(bookId); if(!b || !openQ) return; b.memo = b.memo || {};
  const v = e.target.value; if(v.trim()) b.memo[openQ] = v; else delete b.memo[openQ]; save(); });
$('#round').addEventListener('change', e => { const b = B(bookId); b.cur = Number(e.target.value); filter = null; save(); renderAll(); });

/* ---------- 表示を動かす（0.25 秒ごと） ---------- */
function tick(){
  const r = db.running; if(!r && !(db.sw && db.sw.run)) return;
  document.querySelectorAll('[data-live]').forEach(el => {
    const k = el.dataset.live;
    if(k === 'run') el.textContent = fmt(swMs());
    else if(k === 'sw') el.textContent = hms(swMs());
    else if(k === 'rtot' && bookId){ const b = B(bookId); if(b && openQ) el.textContent = fmt(elapsedR(b, b.cur, openQ)); }
    else if(k === 'rqt'){ const b = r && B(r.book); if(b) el.textContent = fmt(elapsedR(b, r.round, r.q)); }      // 一覧の「読」は合計
    else if(k === 'rq'){ const b = r && B(r.book); if(b) el.textContent = fmt(elapsedOf(b, r)); }
    else if(k === 'qsum' && bookId){ const b = B(bookId); if(b) el.textContent = fmt(unitIds(b).filter(q => baseOf(q) === el.dataset.base).reduce((a, q) => a + elapsedQ(b, b.cur, q), 0)); }
    else if((k === 'q' || k === 'watch') && bookId){ const b = B(bookId), q = k === 'q' ? el.dataset.q : openQ; if(b && q && isRunQ(b, b.cur, q)) setWatch(el, fmt(k === 'q' ? (r.read ? elapsedR : elapsedQ)(b, r.round, r.q) : elapsedOf(b, r))); }      // 一覧は合計、大きい時計は今回の分
    else if(k === 'qtot' && bookId){ const b = B(bookId); if(b && openQ) el.textContent = fmt(elapsedQ(b, b.cur, openQ)); }
  });
}
setInterval(tick, 250);
let lastDay = today();
setInterval(() => { if(today() !== lastDay){ lastDay = today(); renderAll(); } }, 30000);   // 日付が変わったら描き直す

/* ---------- QR コード（PC → iPhone でトークンを渡す） ---------- */
const loaded = {};
function loadScript(src){ return loaded[src] || (loaded[src] = new Promise((ok, ng) => { const s = document.createElement('script'); s.src = src; s.onload = ok; s.onerror = () => { delete loaded[src]; ng(); }; document.head.appendChild(s); })); }
let sheetClose = null;
function openSheet(html, onClose){
  const L = $('#form'); L.querySelector('.sheet').dataset.saved = L.querySelector('.sheet').dataset.saved || L.querySelector('.sheet').innerHTML;
  const sh = L.querySelector('.sheet'); sh.innerHTML = html; L.classList.add('show');
  sheetClose = () => { L.classList.remove('show'); sh.innerHTML = sh.dataset.saved; delete sh.dataset.saved; L.onclick = null; sheetClose = null; if(onClose) onClose(); };
  L.onclick = e => { if(e.target === L || e.target.dataset.sheet === 'close') sheetClose(); };
}
async function qrScan(){
  if(!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return toast('この端末ではカメラが使えません。「トークンを貼り付けて設定」を使ってください');
  try{ await loadScript('lib/jsQR.js'); }catch(e){ return toast('読み取りの部品を読み込めませんでした（電波を確認）'); }
  let stream, stop = false;
  openSheet(`<h3>PC の QR コードを写してください</h3>
    <video id="qrVideo" playsinline muted autoplay style="width:100%; border-radius:12px; background:#000; aspect-ratio:1; object-fit:cover"></video>
    <div class="hint" id="qrMsg" style="font-size:14px; margin:8px 2px">カメラの使用を「許可」してください</div>
    <button class="btn wide" data-sheet="close">やめる</button>`, () => { stop = true; if(stream) stream.getTracks().forEach(t => t.stop()); });
  try{ stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'}, audio:false}); }
  catch(e){ if(sheetClose) sheetClose(); return toast('カメラを使えませんでした（iPhone の設定でカメラを許可してください）'); }
  if(stop){ stream.getTracks().forEach(t => t.stop()); return; }
  const v = $('#qrVideo'); v.srcObject = stream; await v.play().catch(() => {});
  $('#qrMsg').textContent = 'QR コードを枠の中に入れてください';
  const cv = document.createElement('canvas'), cx = cv.getContext('2d', {willReadFrequently:true});
  const loop = () => {
    if(stop) return;
    if(v.videoWidth){ const w = Math.min(720, v.videoWidth), h = Math.round(v.videoHeight * w / v.videoWidth);
      cv.width = w; cv.height = h; cx.drawImage(v, 0, 0, w, h);
      const r = jsQR(cx.getImageData(0, 0, w, h).data, w, h, {inversionAttempts:'dontInvert'});
      if(r && useQrText(r.data)){ sheetClose(); return; } }
    requestAnimationFrame(loop);
  };
  loop();
}
// QR の中身「STUDYTOKEN1 リポジトリ トークン」を受け取って保存をはじめる
function useQrText(text){
  const k = /^STUDYCHAT1 (https:\/\/[\w.-]+\/[\w\/-]+\/) ([\w-]{20,})$/.exec(String(text).trim());
  if(k){ Chat.cfg = {url:k[1], key:k[2], msgs:[]}; Chat.store(); toast('対話につなぎました'); setTimeout(() => ACT.openChat(), 0); return true; }
  const m = /^STUDYTOKEN1 ([\w.-]+\/[\w.-]+) ((?:github_pat_|ghp_)\w+)$/.exec(String(text).trim());
  if(!m) return false;
  Object.assign(Sync.cfg, {repo:m[1], token:m[2], sha:null, last:null, err:null}); Sync.store();
  toast('トークンを受け取りました。GitHub に保存しています…'); Sync.sync(true).then(() => renderAll());
  return true;
}

/* ---------- ファイルに保存 / 戻す ---------- */
async function fileSave(){
  const now = new Date(), name = `study_${dayKey(now)}_${pad(now.getHours())}${pad(now.getMinutes())}.json`;
  const prev = db.backupAt; db.backupAt = now.getTime();
  const file = new File([JSON.stringify({app:'study', version:2, savedAt:now.toISOString(), data:db})], name, {type:'application/json'});
  try{
    if(navigator.canShare && navigator.canShare({files:[file]})) await navigator.share({files:[file]});
    else { const a = document.createElement('a'); a.href = URL.createObjectURL(file); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); }
    save(); renderAll(); toast('保存しました');
  }catch(e){ db.backupAt = prev; if(e.name !== 'AbortError') toast('保存できませんでした'); }
}
$('#bkFile').addEventListener('change', async e => {
  const f = e.target.files[0]; e.target.value = ''; if(!f) return;
  try{
    const j = JSON.parse(await f.text());
    const raw = j && (j.app === 'study' || j.app === 's48-check') ? j.data : null;
    if(!raw) throw 0;
    const d = migrate(raw);
    if(!confirm(`${f.name}\n（科目 ${d.subjects.length}・教材 ${d.books.length}）\n\n今の記録をこのファイルの内容に置き換えます。よろしいですか？`)) return;
    db = d; bookId = null; openQ = null; anaOpen = false; save(); renderAll(); toast('ファイルから戻しました');
  }catch(err){ toast('このアプリの保存ファイルではありません'); }
});

/* ---------- GitHub で読めるまとめ（README.md） ---------- */
function mdReport(){
  const m = studyByDay(), t = today(), ws = weekStart(t), mst = t.slice(0, 8) + '01';
  const c = x => String(x).replace(/\|/g, '｜').replace(/\n/g, ' ');
  const L = [`# 勉強の記録`, '', `最終更新: ${new Date().getFullYear()}/${dt(Date.now())}（アプリから自動で書き換えています。記録の本体は data.json）`, ''];
  const ex = db.exams.filter(e => daysBetween(t, e.date) >= 0).sort((a, b) => a.date < b.date ? -1 : 1);
  if(ex.length){ L.push('## 試験まで', ''); ex.forEach(e => L.push(`- **${c(e.name)}**（${e.date.replace(/-/g, '/')}）あと ${daysBetween(t, e.date)} 日`)); L.push(''); }
  L.push('## 勉強時間', '', '| | 今日 | 今週 | 今月 | これまで |', '|---|---:|---:|---:|---:|');
  L.push(`| **合計** | ${fmtH(rangeTotal(m, t, t))} | ${fmtH(rangeTotal(m, ws, t))} | ${fmtH(rangeTotal(m, mst, t))} | ${fmtH(rangeTotal(m, '0000', t))} |`);
  db.subjects.forEach(s => L.push(`| ${c(s.name)} | ${fmtH(rangeTotal(m, t, t, s.id))} | ${fmtH(rangeTotal(m, ws, t, s.id))} | ${fmtH(rangeTotal(m, mst, t, s.id))} | ${fmtH(rangeTotal(m, '0000', t, s.id))} |`));
  if(weekGoal(ws)){ const r = rangeTotal(m, ws, t), g = weekGoal(ws); L.push('', `今週の目標: ${fmtH(g * 60000)} ・ 結果 ${fmtH(r)}（${weekPct(r, g)}%）`); }
  const br = bookRows('0000', t).rows;
  if(br.length){ const wk = studyByBook(ws, t), mo = studyByBook(mst, t);
    L.push('', '### 教材ごと', '', '| 教材 | 科目 | 今週 | 今月 | これまで | 割合 |', '|---|---|---:|---:|---:|---:|');
    br.forEach(({b, ms, p}) => { const id = b ? b.id : ''; L.push(`| ${b ? c(b.name) : '教材なし'} | ${b ? c(subName(b.subjectId)) : ''} | ${fmtHs(wk[id] || 0)} | ${fmtHs(mo[id] || 0)} | ${fmtHs(ms)} | ${p} |`); }); }
  const dk = Object.keys(m).filter(k => sumObj(m[k]) >= 60000).sort().reverse().slice(0, 60);
  if(dk.length){ L.push('', '### 日別（新しい順・最大 60 日）', '', '| 日付 | 合計 | 内訳 |', '|---|---:|---|');
    dk.forEach(k => L.push(`| ${dayLabel(k)} | ${fmtH(sumObj(m[k]))} | ${Object.entries(m[k]).filter(([, v]) => v >= 60000).map(([id, v]) => c(subName(id)) + ' ' + fmtH(v)).join('、')} |`)); }
  db.books.forEach(b => {
    const ids = unitIds(b);
    L.push('', `## ${c(subName(b.subjectId))}：${c(b.name)}`, '');
    if(b.noq){ L.push(`- 勉強時間: ${fmtHs(bookMs(b.id, '0000', t))}（今週 ${fmtHs(bookMs(b.id, ws, t))}）`); return; }   // 問題がない教材
    const meta = [];
    if(b.target){ const p = plan(b); meta.push(`締切 ${b.target.replace(/-/g, '/')}` + (p && p.left ? `（1日 ${p.need} 問ペース）` : '')); }
    b.rounds.forEach(r => { const ps = probs(b, r), done = ps.filter(p => p.m), o = done.filter(p => p.m === 'o').length;
      const tm = ids.reduce((a, q) => a + ((r.items[q] || {}).t || 0), 0);
      meta.push(`${c(r.name)}: ${done.length}/${ps.length} 問・正答率 ${pct(o, done.length)}・${fmt(tm)}`); });
    meta.forEach(x => L.push('- ' + x));
    const rows = ids.filter(q => b.rounds.some(r => r.items[q] && (r.items[q].m || r.items[q].t || r.items[q].rt)));
    if(rows.length){
      L.push('', '| 問題 | ' + b.rounds.map(r => c(r.name)).join(' | ') + ' |', '|---|' + b.rounds.map(() => '---|').join(''));
      rows.forEach(q => L.push(`| ${c(lab(q, b))} | ` + b.rounds.map(r => { const it = r.items[q]; if(!it || !(it.m || it.t || it.rt)) return '';
        return [it.m ? MARK[it.m] : '', it.t ? fmt(it.t) : '', it.rt ? '読み ' + fmt(it.rt) : '', it.at ? md(dayKey(it.at)) : ''].filter(Boolean).join(' '); }).join(' | ') + ' |'));
    }
  });
  return L.join('\n') + '\n';
}

/* ---------- GitHub に自動保存 ---------- */
function b64enc(str){ const u = new TextEncoder().encode(str); let s = ''; for(let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); }
function b64dec(b){ const s = atob(b.replace(/\s/g, '')); return new TextDecoder().decode(Uint8Array.from(s, c => c.charCodeAt(0))); }
const Sync = {
  cfg: Object.assign({token:'', repo:'syuta-chiba/study-data', path:'data.json', sha:null, last:null, err:null}, (() => { try{ return JSON.parse(localStorage.getItem(SYNC_KEY)) || {}; }catch(e){ return {}; } })()),
  timer: null, busy: false, again: false,
  store(){ localStorage.setItem(SYNC_KEY, JSON.stringify(this.cfg)); },
  schedule(){ if(!this.cfg.token) return; clearTimeout(this.timer); this.timer = setTimeout(() => this.sync(), 4000); },
  req(method, body, keepalive, path){
    return fetch(`https://api.github.com/repos/${this.cfg.repo}/contents/${encodeURIComponent(path || this.cfg.path)}` + (method === 'GET' ? '?t=' + Date.now() : ''), {
      method, cache:'no-store', keepalive:!!keepalive,
      headers:Object.assign({Authorization:'Bearer ' + this.cfg.token, Accept:'application/vnd.github+json'}, body ? {'Content-Type':'application/json'} : {}),
      body:body ? JSON.stringify(body) : undefined});
  },
  async why(r){ if(r.status === 401) return 'トークンが正しくないか、期限が切れています';
    if(r.status === 403) return 'トークンに書き込みの許可がありません（Contents を Read and write に）';
    if(r.status === 404) return 'リポジトリが見つかりません（トークンでこのリポジトリを選んでいるか確認）';
    let m = ''; try{ m = (await r.json()).message; }catch(e){} return `GitHub エラー ${r.status} ${m}`; },
  async push(sha, keepalive){
    const r = await this.req('PUT', {message:'記録を更新 ' + dt(Date.now()), content:b64enc(JSON.stringify(db)), sha:sha || undefined}, keepalive);
    if(!r.ok) throw new Error(await this.why(r));
    this.cfg.sha = (await r.json()).content.sha;
    if(!keepalive) await this.pushReadme().catch(() => {});   // 読めるまとめ（失敗しても記録そのものは保存済み）
  },
  // GitHub のリポジトリのトップに出る README.md を、記録のまとめで書き換える
  async pushReadme(){
    const put = sha => this.req('PUT', {message:'まとめを更新 ' + dt(Date.now()), content:b64enc(mdReport()), sha:sha || undefined}, false, 'README.md');
    let r = await put(this.cfg.rsha);
    if(r.status === 409 || r.status === 422){   // sha が古い → 取り直して 1 回だけやり直す
      const g = await this.req('GET', null, false, 'README.md');
      r = await put(g.ok ? (await g.json()).sha : undefined);
    }
    if(r.ok) this.cfg.rsha = (await r.json()).content.sha;
  },
  async sync(manual){
    if(!this.cfg.token) return;
    if(this.busy){ this.again = true; return; }
    this.busy = true; clearTimeout(this.timer); this.timer = null;
    try{
      const r = await this.req('GET');
      let remote = null, sha = null;
      if(r.status === 404){
        const rr = await fetch(`https://api.github.com/repos/${this.cfg.repo}`, {headers:{Authorization:'Bearer ' + this.cfg.token}, cache:'no-store'});
        if(!rr.ok) throw new Error(await this.why(rr));     // リポジトリ自体が見えない
      } else if(!r.ok) throw new Error(await this.why(r));
      else { const j = await r.json(); sha = j.sha; remote = JSON.parse(b64dec(j.content)); }
      // この端末で初めてつなぐとき：GitHub に記録があれば、どちらを残すか聞く（空の端末で上書きしないため）
      let useRemote = remote && (remote.updatedAt || 0) > (db.updatedAt || 0);
      if(remote && !this.cfg.sha && !useRemote && (remote.updatedAt || 0) !== (db.updatedAt || 0)){
        const rb = (remote.books || []).length, rs = (remote.subjects || []).length;
        useRemote = confirm(`GitHub に記録があります（科目 ${rs}・教材 ${rb}、${remote.updatedAt ? dt(remote.updatedAt) + ' 保存' : ''}）。\n\nOK：GitHub の記録を読み込む（おすすめ）\nキャンセル：この iPhone の記録で GitHub を上書きする`);
      }
      if(useRemote){
        db = migrate(remote); localStorage.setItem(KEY, JSON.stringify(db)); this.cfg.sha = sha;
        renderAll(); toast('GitHub の新しい記録を読み込みました');
      } else if(!remote && !db.subjects.length && !db.books.length && !db.log.length){
        if(manual) toast('この端末にはまだ記録がないので、保存するものがありません');   // 空の記録で GitHub を作らない
      } else if(!remote || (remote.updatedAt || 0) < (db.updatedAt || 0)){
        await this.push(sha); if(manual) toast('GitHub に保存しました');
      } else { this.cfg.sha = sha; if(manual) toast('GitHub と同じです（保存済み）'); }
      this.cfg.last = Date.now(); this.cfg.err = null;
    }catch(e){
      this.cfg.err = e.message === 'Failed to fetch' || e.message === 'Load failed' ? 'つながりませんでした（電波がないときは、つながったら保存します）' : e.message;
      if(manual) toast(this.cfg.err);
    }finally{
      this.busy = false; this.store(); if(tab === 'set' && !$('#form').classList.contains('show')) renderAll();
      if(this.again){ this.again = false; this.schedule(); }
    }
  },
  // アプリを閉じるとき：読み込みはせずにすぐ保存（失敗しても次に開いたときに直る）
  flush(){ if(!this.cfg.token || !this.timer) return; clearTimeout(this.timer); this.timer = null;
    const body = JSON.stringify(db); this.push(this.cfg.sha, body.length < 45000).catch(() => {}); },
};
/* ---------- 対話（VPS の chat/server.py が、記録を読んで Claude に答えてもらう。つなぐ先と合言葉は QR で受け取る） ----------
   1 つのトーク = Claude Code の 1 つの会話（前の話を覚えている）。「新しいトーク」で、覚え書きに引き継いで始め直す。msgs は今のトークの分だけ */
const CHAT_KEY = 'study-chat-v1';    // {url, key, msgs}。合言葉なので db やファイルには入れない
const Chat = {
  cfg: (() => { try{ return JSON.parse(localStorage.getItem(CHAT_KEY)) || {}; }catch(e){ return {}; } })(), open:false, sending:null, err:'', timer:null, sig:'', live:{},
  store(){ localStorage.setItem(CHAT_KEY, JSON.stringify(this.cfg)); },
  get on(){ return !!(this.cfg.url && this.cfg.key); },
  msgs(){ return this.cfg.msgs || []; },
  async req(path, body){
    const r = await fetch(this.cfg.url + path, {method:body ? 'POST' : 'GET', cache:'no-store', headers:Object.assign({Authorization:'Bearer ' + this.cfg.key}, body ? {'Content-Type':'application/json'} : {}), body:body ? JSON.stringify(body) : undefined});
    let j = {}; try{ j = await r.json(); }catch(e){}
    if(!r.ok) throw Object.assign(new Error(r.status === 401 ? '合言葉がちがいます。設定から QR をもう一度読んでください' : j.error || 'つながりませんでした'), {status:r.status}); return j;
  },
  text(s){ return esc(s).replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>'); },
  when(at){ const k = dayKey(at); return (k === today() ? '今日' : dayLabel(k)) + ' ' + hhmm(at); },
  async load(){
    if(!this.on) return; clearTimeout(this.timer);
    try{ const j = await this.req('log'); Object.assign(this.cfg, {msgs:j.msgs || [], memory:j.memory || '', last:j.last || null, talks:j.talks || [], busy:!!j.busy}); this.err = ''; this.store(); }
    catch(e){ this.err = e.status ? e.message : '対話のサーバーにつながりません（計測と記録は使えます）'; }
    this.draw(); if(tab === 'home' && !$('#form').classList.contains('show')) renderHome();
    if((this.cfg.busy || this.msgs().some(m => m.wait)) && document.visibilityState === 'visible') this.timer = setTimeout(() => this.open && !this.err ? this.watch() : this.load(), this.err ? 8000 : this.open ? 700 : 2500);
    else this.live = {};
  },
  // 返事を書いている途中を、少しずつ出す。終わったら load() で全部を読み直す
  async watch(){
    clearTimeout(this.timer); let j; try{ j = await this.req('live'); }catch(e){ this.timer = setTimeout(() => this.load(), 3000); return; }
    if(!j.busy || !this.open || document.visibilityState !== 'visible') return this.load();
    this.live = j; const el = $('#chatLive'), box = $('#chatList');
    if(el){ const near = box.scrollHeight - box.scrollTop - box.clientHeight < 120, h = this.liveHtml(); if(el.innerHTML !== h){ el.innerHTML = h; if(near) box.scrollTop = box.scrollHeight; } }
    this.timer = setTimeout(() => this.watch(), 900);
  },
  // Claude Code と同じ形: 調べたこと（⏺ Read(…) ⎿ 12 行を読みました）、考えている間は ✻ と秒数・トークン数、書き始めたら本文
  stepsHtml(st){ return (st || []).length ? '<div class="csteps">' + st.map(x => `<div class="cst"><span class="dot">●</span><span><b>${esc(x.t)}</b>${x.r ? `<span class="r">⎿ ${esc(x.r)}</span>` : ''}</span></div>`).join('') + '</div>' : ''; },
  liveHtml(){ const l = this.live, meta = [l.sec ? l.sec + '秒' : '', l.out ? '↓ ' + l.out.toLocaleString() + ' トークン' : ''].filter(Boolean).join(' · ');
    return this.stepsHtml(l.steps) + (l.text ? `<div class="tx">${this.text(l.text)}<span class="cur"></span></div>` : '')
      + `<div class="cspin"><span class="star">✻</span> ${esc(l.text ? '書いています' : l.doing || '考えています')}…${meta ? `<span class="meta">（${meta}）</span>` : ''}</div>`; },
  async send(text){
    if(this.sending) return; const pics = this.pics; const m = {id:Date.now().toString(36) + Math.random().toString(36).slice(2, 10), role:'me', text, at:Date.now(), ...(pics.length ? {local:pics} : {})};
    this.sending = m; this.err = ''; this.live = {}; $('#chatIn').value = ''; this.pics = []; this.drawPics(); this.draw(true);
    try{ if(Sync.cfg.token) await Promise.race([Sync.sync(), new Promise(ok => setTimeout(ok, 6000))]);     // 今の記録を見て答えてもらうため、先に保存する
      await this.req('ask', {id:m.id, text, ...(pics.length ? {imgs:pics} : {})}); pics.forEach((u, i) => { this.imgs[`${m.id}-${i + 1}.jpg`] = u; }); this.sending = null; await this.load(); }
    catch(e){ this.sending = null; this.err = e.status ? e.message : '送れませんでした（電波を確認して、もう一度送ってください）'; if(!$('#chatIn').value) $('#chatIn').value = text; if(!this.pics.length){ this.pics = pics; this.drawPics(); } this.draw(); }
  },
  // 画像: 送る前に長い辺 1600px の JPEG に縮める（iPhone の写真は大きいので）。送ったものは合言葉を付けて読み、ここに残す
  pics:[], imgs:{},
  shrink(file){ return new Promise((ok, ng) => { const u = URL.createObjectURL(file), im = new Image();
    im.onload = () => { const k = Math.min(1, 1600 / Math.max(im.naturalWidth, im.naturalHeight)), c = document.createElement('canvas');
      c.width = Math.round(im.naturalWidth * k); c.height = Math.round(im.naturalHeight * k); c.getContext('2d').drawImage(im, 0, 0, c.width, c.height); URL.revokeObjectURL(u); ok(c.toDataURL('image/jpeg', .85)); };
    im.onerror = () => { URL.revokeObjectURL(u); ng(new Error('この画像は開けませんでした')); }; im.src = u; }); },
  async addPics(files){
    for(const f of files){ if(this.pics.length >= 4){ toast('画像は 1 回に 4 枚までです'); break; }
      try{ this.pics.push(await this.shrink(f)); }catch(e){ toast(e.message); } }
    this.drawPics();
  },
  drawPics(){ $('#chatPics').innerHTML = this.pics.map((u, i) => `<div class="cpic"><img src="${u}" alt=""><button data-act="chatUnpic" data-i="${i}" aria-label="この画像をはずす">✕</button></div>`).join(''); },
  imgsHtml(m){ const a = m.local || m.imgs || []; if(!a.length) return '';
    return '<div class="cimgs">' + a.map(x => m.local ? `<img src="${x}" alt="">` : `<img data-img="${esc(x)}" data-act="chatView" alt="送った画像">`).join('') + '</div>'; },
  async fillImgs(root){
    for(const el of root.querySelectorAll('img[data-img]')){ const n = el.dataset.img; if(this.imgs[n]){ el.src = this.imgs[n]; continue; }
      try{ const r = await fetch(this.cfg.url + 'img/' + n, {headers:{Authorization:'Bearer ' + this.cfg.key}}); if(!r.ok) continue;
        this.imgs[n] = URL.createObjectURL(await r.blob()); el.src = this.imgs[n]; }catch(e){} }
  },
  draw(bottom){
    $('#chat').classList.toggle('show', this.open); if(!this.open) return;
    const ms = this.msgs().slice(), box = $('#chatList'); if(this.sending) ms.push({...this.sending, wait:1});
    const wait = this.cfg.busy || ms.some(m => m.wait), sig = JSON.stringify([ms, this.err]); $('#chatSend').disabled = wait; if(sig === this.sig && !bottom) return; this.sig = sig;
    const near = bottom || box.scrollHeight - box.scrollTop - box.clientHeight < 120;
    box.innerHTML = (ms.length ? ms.map(m => m.role === 'sys' ? `<div class="cm sys hint">${esc(m.text)}</div>` : `<div class="cm ${m.role}">${m.daily ? '<div class="hint">朝のひとこと</div>' : ''}${this.imgsHtml(m)}${this.stepsHtml(m.steps)}${m.text ? `<div class="tx">${this.text(m.text)}</div>` : ''}<div class="hint">${this.when(m.at)}${m.secs >= 5 ? ` ・ ${m.secs}秒` : ''}</div></div>`).join('') : '<div class="note">記録を見ながら答えます。たとえば「今日は何をやればいい？」と聞いてみてください</div>')
      + (wait && !ms.some(m => m.role === 'sys' && m.wait) ? `<div class="cm ai" id="chatLive">${this.liveHtml()}</div>` : '') + (this.err ? `<div class="hint late" style="margin:8px 4px">! ${esc(this.err)}</div>` : '');
    if(near) box.scrollTop = box.scrollHeight;
    this.fillImgs(box);
  },
  // ホームのいちばん上: いちばん新しい Claude の言葉
  card(){
    if(!this.on) return ''; const m = this.cfg.last || this.msgs().filter(x => x.role === 'ai').pop();
    return `<div class="note chatcard" data-act="openChat"><div class="hint">Claude${m ? ' ・ ' + this.when(m.at) : ''}</div><div class="tx">${m ? this.text(m.text) : '記録を見ながら、相談や分析ができます'}</div><button class="btn wide" data-act="openChat">話す・質問する</button></div>`;
  },
  setHtml(){
    return '<h2>Claude との対話</h2><div class="note">' + (this.on ? 'つながっています。記録を読んで答えます（記録は書きかえません）<button class="btn wide" data-act="openChat">対話を開く</button><button class="btn wide" data-act="chatOff">この端末のつながりを消す</button>' : 'つなぐと、記録を見ながら相談や分析ができます')
      + `<button class="btn wide${this.on ? '' : ' primary'}" data-act="qrScan">📷 QR コードでつなぐ</button></div>`;
  },
};
Object.assign(ACT, {
  openChat(){ if(!Chat.on) return; Chat.open = true; swOpen = false; renderAll(); Chat.draw(true); Chat.load(); },
  closeChat(){ Chat.open = false; $('#chatIn').blur(); Chat.draw(); renderAll(); },
  chatSend(){ const v = $('#chatIn').value.trim(); if((!v && !Chat.pics.length) || $('#chatSend').disabled) return; if(v.length > 2000) return toast('2000 字までにしてください'); Chat.send(v); },
  chatPick(){ $('#chatFile').click(); },
  chatUnpic(d){ Chat.pics.splice(Number(d.i), 1); Chat.drawPics(); },
  chatView(d, el){ openSheet(`<img class="bigimg" src="${el.src}" alt=""><button class="btn wide" data-sheet="close">閉じる</button>`); },
  chatAsk(d){ if(!$('#chatSend').disabled) Chat.send(d.t); },
  chatMenu(){
    const ts = Chat.cfg.talks || [];
    openSheet(`<h3>トーク</h3><div class="hint" style="margin:0 2px 8px">今のトークの話は、Claude が覚えています。話題を変えたいときや長くなったときは、新しいトークにしてください（今のトークの内容は覚え書きに引き継ぎます）</div>
      <button class="btn wide primary" data-act="chatNew" data-sheet="close">＋ 新しいトーク</button><button class="btn wide" data-act="chatMemo">覚え書きを読む</button>
      ${ts.length ? '<h3 style="margin-top:14px">前のトーク</h3>' + ts.map(t => `<button class="btn wide oldtalk" data-act="chatOld" data-id="${esc(t.id)}">${esc(Chat.when(t.at))}<span class="hint"> ${t.n} 件${t.first ? '・' + esc(t.first) : ''}</span></button>`).join('') : ''}
      <button class="btn wide" data-sheet="close">閉じる</button>`); },
  async chatNew(){
    if(Chat.cfg.busy || Chat.sending || !Chat.msgs().some(m => m.role === 'me' || m.role === 'ai')) return toast(Chat.cfg.busy ? '少し待ってください' : '今のトークは、まだ何も話していません');
    try{ await Chat.req('new', {}); }catch(e){ return toast(e.message || 'つながりませんでした'); }
    Chat.draw(true); Chat.load(); },
  async chatOld(d){
    let j; try{ j = await Chat.req('log?talk=' + encodeURIComponent(d.id)); }catch(e){ return toast(e.message || 'つながりませんでした'); }
    openSheet(`<h3>前のトーク</h3><div class="oldlist">${(j.msgs || []).map(m => m.role === 'sys' ? `<div class="cm sys hint">${esc(m.text)}</div>` : `<div class="cm ${m.role}">${Chat.imgsHtml(m)}${m.text ? `<div class="tx">${Chat.text(m.text)}</div>` : ''}<div class="hint">${Chat.when(m.at)}</div></div>`).join('')}</div><button class="btn wide" data-sheet="close">閉じる</button>`); Chat.fillImgs($('.oldlist')); },
  chatMemo(){ openSheet(`<h3>Claude が覚えていること</h3><div class="note memo-tx">${Chat.cfg.memory ? Chat.text(Chat.cfg.memory) : 'まだありません。話した内容が、20 件くらいごとと、新しいトークにしたときに、ここへまとまります'}</div><div class="hint" style="margin:8px 2px">直したいときは、対話で「〇〇を覚えて」「〇〇は忘れて」と送ってください</div><button class="btn wide" data-sheet="close">閉じる</button>`); },
  chatOff(){ if(!confirm('この端末から、対話のつながりを消します。やり取りはサーバーに残ります。よろしいですか？')) return; Chat.cfg = {}; localStorage.removeItem(CHAT_KEY); renderAll(); },
});

document.addEventListener('visibilitychange', () => {
  if(document.visibilityState === 'hidden') Sync.flush();
  else { Sync.sync(); renderAll(); Chat.load(); }
});
window.addEventListener('online', () => Sync.sync());
$('#chatFile').addEventListener('change', e => { const f = [...e.target.files]; e.target.value = ''; Chat.addPics(f); });

/* ---------- 新しい版が出ていたら自動で読み込み直す ---------- */
async function checkUpdate(){
  if(location.protocol === 'file:' || $('#form').classList.contains('show')) return;   // 入力中は待つ
  try{
    const html = await (await fetch('index.html?check=' + Date.now(), {cache:'no-store'})).text();
    const m = /app\.js\?v=(\w+)/.exec(html);
    if(m && BUILD && m[1] !== BUILD){ Sync.flush(); toast('新しい版に更新します'); setTimeout(() => location.reload(), 800); }
  }catch(e){}
}
document.addEventListener('visibilitychange', () => { if(document.visibilityState === 'visible') checkUpdate(); });

// 計測中のままアプリが開き直されたら、その問題の画面から始める（見えない所で進まないように）
{ const r = db.running, b = r && B(r.book); if(b && b.rounds[r.round] && unitIds(b).includes(r.q)){ b.cur = r.round; tab = 'books'; bookId = b.id; openQ = r.q; } }
renderAll();
Sync.sync();
Chat.load();
if('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register('sw.js', {updateViaCache:'none'}).then(r => r.update()).catch(() => {});
checkUpdate();
