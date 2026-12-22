# 引き継ぎメモ（勉強管理 PWA）

人向けの説明は README.md にあります。このファイルは、直す人（Claude を含む）向けの決まりごとと、データの形をまとめたものです。

## 前提

- 使う人は、大学・高校受験の勉強をする本人です。iPhone のホーム画面から開きます。画面の文はすべて、やさしい日本語で書きます。
- 公開は GitHub Pages（`syuta-chiba/study-log` の main ブランチ直下）です。push すると反映されます。
- **`app.js` や `index.html` を直したら、commit の前に必ず `sh tools/bump.sh` を実行すること。** index.html の `app.js?v=番号`（キャッシュバスター）が新しくなります。開いている iPhone のアプリは、開き直したときにこの番号の違いを見つけて、自動で読み込み直します（`checkUpdate()`）。番号を変えないと、iPhone に古い版が残ります。
- Service Worker（sw.js）はネット優先で、毎回サーバーに確かめます。つながらないときだけキャッシュを使います。ファイルを増やしたら `FILES` に足し、`C` の番号を上げてください。
- **URL・localStorage のキー `s48-check-v1` を変えないこと。** 変えると iPhone の中の記録が読めなくなります（キーは旧名のまま。2026-12-08 にリポジトリ名を s48-check → study-log に変えたときは、新しいアイコンに GitHub から読み込み直して移した）。
- 記録の保存先は非公開リポジトリ `syuta-chiba/study-data` です（`data.json` と `README.md`）。

## 作り

- `index.html`: 画面の骨組みと CSS。ボタンには `data-act="名前"` を付け、`app.js` の `ACT[名前]` が受け取ります（クリックは document で 1 か所にまとめて処理しています）。
- `app.js`: データ（`db`）、描画（`renderHome / renderBooks / renderLog / renderSet / renderBook / renderDetail / renderAna`）、計測、集計、ファイル保存、GitHub 保存（`Sync`）を受け持ちます。
  - 状態を変えたら `save()` → `renderAll()` を呼びます。`save()` は `updatedAt` を更新して localStorage に書き、GitHub 保存を予約します。
  - 0.25 秒ごとの `tick()` が、`data-live` の付いた要素（計測中の時間など）だけを書き換えます。
- 入力は `form(title, fields, {del})`（下から出るシート）で受けます。prompt/confirm は、短い確認にだけ使います。

## データの形（db, v:2）

```js
{
  v: 2,
  exams:    [{id, name, date:'YYYY-MM-DD'}],
  subjects: [{id, name, slot}],            // slot 0〜7 = 色（--c0〜--c7）、8 = 灰色
  books:    [{id, subjectId, name, start?, count, prefix, parts:{s4:2}, secs?:[{id, name, from, to, lp?, ls?}], memo?:{問題id: 'メモ'}, target:'YYYY-MM-DD'|'', cur, rounds:[{name, items:{}}]}],
            // 問題の番号は start〜start+count-1（start がなければ 1 から。firstNo/lastNo）。secs = 章などの区切り（番号の範囲、重ならない）。lp+ls があれば、その範囲の問題を lp+(ls+番号-from) の名前で出す（例: 通し番号 82〜224 → 例題124〜266）。id は通し番号のまま。名前は lab(id, b) / shown(b, base) で出す
  running:  null | {type:'q', book, round, q, start} | {type:'free', sub, book?, start},   // 勉強時間の時計は 1 つ。どちらにも ss?（この教材の計測を始めた時刻）が付くことがある
  log:      [{d:開始ms, ms, sub, book?, q?, r?, ss?, manual?, hm?, fix?, zero?}],     // 勉強時間の記録
            // r = 何回目か（rounds の番号）。-1 = 回や小問が消えて、問題の時間とつながらない行。前の版の行には r がない（回が 1 つならその回、2 つ以上なら不明）
            // manual = 手入力。d は仮に昼の 12 時。時刻も入れたときは hm:1。 fix = 時間の直し（マイナスもある）。zero:1 = 問題の時間を 0 に戻した直し
  goalMin, weekGoals: [{from:'月曜の日付', min}], updatedAt, backupAt   // weekGoals = その週から先の 1 週間の目標（古い順）。変えても前の週の目標は残る。ない記録もあるので (db.weekGoals || []) で読む
}
// items のキー = 問題の id。prefix + 番号（例 s12）。小問に分けた問題は s4-1, s4-2…
// items[id] = {t: 時間ms, m: 'o'|'x'|'t'|null, s: 最初にスタートした時刻, at: ○×△を付けた時刻}
```

- `books` には `noq:1`（問題番号を使わない教材。count:0, prefix:'', parts:{}, target:''）、`cover`（表紙の https の URL だけ。画像は db に入れない）、`author`、`isbn` が付くことがあります。`noq` では `unitIds()` は空、`plan()` は null、`bookSummary().n` は 0 なので、0 で割らないこと。
- **勉強時間の中に問題の時間が入ります。** 上のバー（`#sbar`、`renderBar()`。どの画面でも出る）が勉強時間の時計で、問題を始めた所・止めた所で `log` の行を分けます（切れ目なく、重ならない）。だから `log` を足すだけで二重になりません。問題だけ止めるのは `stopQ()`（勉強時間は続く）、全部止めるのは `stopRun()`、計測中の問題の記録が消えるときは `dropQ()`（問題には入れず勉強時間に残す）。同じ教材の中で分けた行には同じ `ss` が付き、1件ずつの記録では `recRows()` が 1 つにまとめて見せます。時計は `runSs(r)` から数えます。別の教材を始めると、時計は 0 からになります。
- `type:'free'` に `book` があれば、問題を選ばずに教材の時間を計っています。止めると `log` に `q` なしの行が入ります。
- 時間は「スタートした時刻との差」で計っています。アプリが裏で止まっていても時間はずれません。
- 勉強時間は `log` の合計です。問題の時間を手で直したりリセットしたりしたときは、差の分を `fix:1` の行として `log` に足します（マイナスもあります）。
- 前の版（`{rounds, cur, parts}` だけの形）は `migrate()` で v2 に変えます。ファイルから戻すときも `migrate()` を通します。

## 集計の決まり

- 正答率 = ○ ÷ ○×△ を付けた問題。△ は正解に数えません。
- 「その日にやった問題」は ○×△ を付けた日（`at`）で数えます。
- 問題の数は、小問に分けても 1 問として数えます（`probs()`。2026-12-18 に変更。前は小問 1 つを 1 問としていた）。小問が全部 ○×△ 済みになったら「済み」。その問題の印は、全部 ○ なら ○、1 つでも × があれば ×、それ以外は △（一覧の色と同じ）。正答率・計画・分析・まとめも、この問題ごとの印で数えます。苦手な問題の一覧だけは小問ごとです。
- 計画: `need = ceil((残り + 今日やった数) / (締切までの日数 + 1))`。今日と締切の日の両方を数に入れます。
- 週は月曜はじまりです。
- 教材ごとの勉強時間は `studyByBook(from, to)`。教材がない行と、消した教材の行は「教材なし」（キーは `''`）。`fix` で合計がマイナスの教材は一覧に出さず、割合は出した行の合計に対して出します（`bookRows()`）。
- 今週の目標の達成率 = その週の勉強時間 ÷ 目標（小数は切り捨て）。ホームに今週の輪、記録タブに週ごとの一覧を出します。輪と結果の色は達成率 10% ごとに変わります（`weekCol()`、`--w0〜--w9`。Studyplus と同じ色。科目の色とは別）。

## GitHub 保存（Sync）

- GitHub の contents API で `data.json` を GET し、`updatedAt` の新しいほうを残します。GitHub のほうが新しければ読み込み、iPhone のほうが新しければ PUT します。PUT が成功したら `README.md`（`mdReport()`）も書き換えます。
- この端末で初めてつなぐとき（`cfg.sha` がない）に GitHub に記録があれば、どちらを残すか confirm で聞きます。空の端末で上書きしないためです。
- 記録が空の端末からは、GitHub にファイルを作りません。
- アプリを閉じるとき（visibilitychange → hidden）は、読み込みをせずにすぐ PUT します（`flush`）。
- トークン（fine-grained PAT。study-data だけ、Contents read/write）は `study-sync-v1` に入れます。db やリポジトリには入れません。

## グラフ

- 日ごとの勉強時間を、科目ごとに積み上げた棒グラフ（SVG、手書き）にしています。科目の色は、科目を登録した順に固定の色を割り当てます（`slot`）。並び替えで色は変わりません。
- 色は、色の見分けにくさを検証済みの 8 色（ライト・ダークで別の値）です。index.html の `--c0〜--c7` にあります。勝手に足したり順番を変えたりしないでください。9 個目以降の科目は灰色にします。
- 同じ数字を表でも出しています（記録タブの「科目ごと」「日別」）。

## 確かめ方

- `python tests/e2e.py` を実行します。リポジトリを配信して、Chromium で、引き継ぎ、科目・教材、計測、小問、科目タイマー、手入力、グラフ、GitHub 保存（模擬）、2 台の間で記録が行き来すること、履歴を消した端末、空の端末を確かめます。
- 機能ごとのテスト（同時に走らせてよい）: `tests/e2e_booktime.py`（教材ごとの時間）、`tests/e2e_loglist.py`（1件ずつの記録）、`tests/e2e_booksearch.py`（本の検索。本の API も模擬）、`tests/e2e_session.py`（上の勉強時間と、中に入る問題の時間）、`tests/e2e_together.py`（機能をまたぐ動き）。
- **本物の GitHub やトークンでは試さないこと。** テストでは `page.route` で api.github.com を模擬します。
- 画面を変えたら `--shots` で /tmp に画像を出し、見て確かめます（幅 390px＝iPhone）。

## 現在地（2026-12-08）

- リポジトリ名を `s48-check` から `study-log` に変えました。URL は https://syuta-chiba.github.io/study-log/ です。iPhone には新しい URL でホーム画面に追加し直し、GitHub から記録を読み込み直しました。
- GitHub 保存用のトークン「勉強管理-study-log」（使えるのは `study-data` だけ、Contents は Read and write）の期限は **2027-12-08** です。切れたら作り直して、PC から QR で iPhone に渡します。
- 小問の数は、ボタンのシート（`ACT.split` → `ACT.splitTo`）で選びます。小問に分けた問題の画面では、問題名の下に (1)〜(n) の合計時間（`#dSum`、計測中は `tick()` の `qsum` が書き換え）を出します。
- PC では、PowerShell で `s` と打つとこのフォルダで Claude Code が起動します。
- 計測中の問題は、上のバーをタップすると開けます（`ACT.barTap` → `openRun`）。開き直したあとホームに戻ってしまうため。上のバーの高さは CSS の `--sb`。重ねる画面（`.layer`）はその下から始まります（入力のシート `#form` だけは上まで）。
- 計測中に別の問題（小問も含む）を開くと、計測中の問題は止まります（`goQ()`。勉強時間は続く）。一覧に戻るだけ、計測中の問題を開き直すだけなら止めません。
- 教材の問題は「最初の番号〜最後の番号」で決めます（例: 例題124〜例題266）。章などの区切り（`secs`）は、教材の一覧のいちばん下の「＋ 区切り」で作り、見出しをタップすると直せます。
- 問題の画面のメモ（`#dMemo`）は `b.memo[問題id]` に入ります。小問ごと、回をまたいで同じメモです。打つたびに `save()` だけ呼び、画面は描き直しません（書いている途中に上書きしないため）。
- 問題の時間を手で直すのは、時間・分・秒の select を並べたシート（`ACT.editTime` → `timeOk` / `timeZero` → `setQTime()`）。iPhone では select が回して選ぶ形で出るので、: を打たずに入れられます。
- 区切りの一覧は、教材の画面の上の「区切り」ボタン（と一覧のいちばん下）から開くシート（`ACT.listSec`）。タップで `editSec`。問題の範囲の外になった区切りも、ここから直せます。
- フォームの数字の欄は type=text + inputmode=numeric で、`toNum()` が全角の数字も読みます（iPhone の日本語キーボードで type=number に全角を打つと空になり、区切りの変更が効かなかったため）。`form(..., {check})` で入力がおかしいときはシートを閉じずに toast を出します。
- 2026-12-22 に Studyplus の全記録（990 件・1437 時間）を取り込みました。それより前のテスト期間の記録は `study-data` の `beta/` にあります。
- 1件ずつの記録（`#recs`、`renderRecs()`）は約 100 件ずつ出します。中身（`recSig`）が変わったときだけ作り直し、スクロールの位置は残します。
- 記録の長さを変える・消すときは、先に `recShift(l, 差)` を呼びます（問題の時間 `items[q].t` も同じだけ変える）。回を消すときは先に `cutRound()`。`q` の行を log に足すときは必ず `r` も入れます。
- 消した直後の「元に戻す」は 8 秒だけ出ます。そのあとに何か保存されていたら戻しません（`updatedAt` で見分ける）。
- 教材の検索（`bookSearch()`）はキーのいらない所だけを使います: 名前 = Apple Books（iTunes Search）と国会図書館サーチを同時に、ISBN = openBD → なければ国会図書館サーチ。国会図書館は 1 分近くかかることや 429 があり、申請なしで使えるのは個人の非営利の範囲です（一般提供するなら見直す）。Google Books の検索 API はキーなしだと使えません。
- 表紙は `coverHtml(b, cls)`。Google ブックスは表紙がなくても「画像なし」の絵を返すので、`zoom=5` の幅（100 未満なら画像なし）で見分けます。URL は必ず `coverUrl()` を通します。
- 問題ごとの記録がある教材は、番号を使わない教材に変えられません（`hasQRecords()`）。逆はいつでもできます。
