# -*- coding: utf-8 -*-
"""pr-tour のステップ進行を 1 コマンドで反映する。

Markdown（正）と HTML（俯瞰）の 2 ファイルを毎ステップ手で直すと、どちらかを忘れて
文脈要約後に位置を失う。このスクリプトは両方を同時に更新する。

使い方:
  # ステップ k の解説を終えたとき（現在位置を k にする）
  python3 plan-step.py <plan.md> <plan.html> --step k \
      [--figure fig.html [fig2.html]] [--topics "論点1" ...] [--findings "#2 CONFIRMED file:line 要点" ...] \
      [--total-steps M] [--status 完了]

  # 現在位置を変えずに、ステップ m へ指摘・論点・図を追記するとき（後から届いた指摘など）
  python3 plan-step.py <plan.md> <plan.html> --annotate m [--findings ...] [--topics ...] [--figure fig.html]

  # プランを書いた直後に、全ステップの「見る場所」を HTML に反映するとき（Phase 4-8）
  python3 plan-step.py <plan.md> <plan.html> --sync

  # このテンプレートより前に作った HTML に、見る場所・拡大表示・パスのコピーの仕組みを差し込むとき（再開時など）
  python3 plan-step.py <plan.md> <plan.html> --upgrade

  # 見る場所のタグ（📖/✏️/🆕/🧪）と PR の帰属を差分と照合するとき（プランを書いた後と、各ステップの見る場所を確定した後）
  python3 plan-step.py <plan.md> <plan.html> --check-tags --base <ref> --head <ref> \
      [--pr "#21=<#21 の head ref>" --pr "#22=<#22 の head ref>" ...] [--only k] [-C <repo>]

やること:
  --step k
    1. plan.md の「- 現在のステップ:」を k に、「- [ ] Step k:」を「- [x] Step k:」にする
    2. plan.html の各ステップの done を plan.md の [x] と同期する（Markdown が正）。
       飛ばしたステップは done にならず、巻き戻しても先の done は消えない。#step-k を current にする
    3. 進捗率は [x] の数 / 全ステップ数。footer の「更新: … ／ 現在: …」を書き換える
    4. Step k の「見る場所」を HTML に反映して「確定」の印を付け、チャットにそのまま貼る
       「### 見る場所」の Markdown を標準出力に出す
    5. plan.md の「## 先送りした論点」にある「- [ ] Step k で回収: …」を標準出力に出して [x] にする
       （そのステップの冒頭で回収する論点）
  --annotate m
    plan.md の現在位置と [x]、HTML の done / current と進捗率には触れず、#step-m だけを更新する
    （見る場所も同期する。「確定」の印は変えない）
  --sync
    全ステップの「見る場所」を HTML に反映する。plan.md・ステップの状態・図には触れない
  見る場所の書式（plan.md。1 範囲 1 行の子箇条書き。パスはリポジトリ相対のフルパス）:
    - 見る場所:
      - 📖 `src/routes/orders.ts:12-20` — ルートとハンドラの結線
      - ✏️ `src/handlers/cancel-order.ts:88-95` — 入力検証の追加
      - 🆕 `web/src/lib/cart-draft.ts:1-40` #23 — スタックのツアーでは、パスの後ろに入った PR を書く
    タグは 📖 既存 / ✏️ 変更 / 🆕 新規 / 🧪 テスト。旧書式（1 行に「 / 」区切り、理由は（）書き）も読む。
    読めない行は warning を出し、そのステップの HTML の見る場所は変えない
  共通（#step-N の <details class="explain"> の中身）
    --figure があれば図の部分だけを差し替える（1 ステップ 2 枚まで。並べて渡す）。--findings / --topics は既存の箇条書きに追記する
    （同じ文言は重ねない）。指定しなかった部分（既存の図・指摘・論点）はそのまま残す
  --status 完了 なら plan.md の状態を完了にし、HTML の current を外して footer を完了表記にする
  --check-tags
    plan.md の全ステップ（--only k なら Step k だけ）の見る場所を、git diff <base>...<head> と機械的に照合する。
      🆕 その範囲で追加されたファイルだけ
      ✏️ その範囲で変更されたファイルで、行範囲が変更行（ハンクの + 行・削除位置）に掛かるものだけ
      📖 差分に無いファイル、または変更行に掛からない行範囲だけ
      🧪 その範囲で追加・変更されたファイルだけ
    --pr を下の PR から順に渡すと、差分に掛かる見る場所ごとに、その行がどの PR で入ったか
    （git blame の各コミットを、それを含む一番下の PR head に割り当てる）を出し、書いた #N と食い違えば NG にする。
    NG が 1 件でもあれば終了コード 1。plan.md と HTML には触れない
  --upgrade
    assets/plan-view.html の id="pr-tour-*" の <style> / <script> をすべて plan.html に差し込む（既にあれば
    差し替える）。plan.md・ステップの状態・図には触れない。何度実行しても結果は同じ

HTML 側の前提: assets/plan-view.html の構造（article.step#step-N と details.explain）。
更新後に fig.py --check で SVG の整形式を確認してから Artifact を再公開する。
"""
import argparse
import datetime as dt
import html
import re
import subprocess
import sys
from pathlib import Path

FINDINGS_RE = re.compile(r'<ul class="findings">(.*?)</ul>\n?', re.S)
TOPICS_RE = re.compile(r'<p class="topics">チャットで議論した論点: (.*?)</p>\n?', re.S)
TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "plan-view.html"
BLOCK_RE = re.compile(r'<(style|script) id="(pr-tour-[\w-]+)">.*?</\1>\n?', re.S)
MAX_FIGURES = 2

# 見る場所のタグ: 絵文字 → (表示, class, 語)
# ステップの行。[x] は大文字も、コロンは全角も受け付ける（見る場所の欄と揃える）
STEP_RE = r"^- \[[ xX]\] Step (\d+)[:：]"
TAGS = {"📖": ("📖", "ctx", "既存"), "✏": ("✏️", "mod", "変更"), "🆕": ("🆕", "new", "新規"), "🧪": ("🧪", "test", "テスト")}
LOC_RE = re.compile(r"^(📖|✏\ufe0f?|🆕|🧪)\s*`([^`]+)`\s*((?:#\d+[\s,、]*)+)?\s*(?:(?:—|–|：|:|-)\s*(.+?)|（(.+?)）|\((.+?)\))?\s*$")
OLD_SPLIT = re.compile(r"\s*(?:/|、)\s*(?=(?:📖|✏|🆕|🧪))")


def merge_items(existing, new, tag):
    """既存の <li>/<span> の列に、まだ無い文言だけを足す。"""
    items = re.findall(rf"<{tag}>(.*?)</{tag}>", existing, re.S)
    for x in new:
        e = html.escape(x)
        if e not in items:
            items.append(e)
    return items


def update_explain(t, step, figure, findings, topics):
    pat = re.compile(rf'(<article class="[^"]*" id="step-{step}">(?:(?!</article>).)*?<details class="explain"[^>]*><summary>)[^<]*(</summary>)(.*?)(</details>)', re.S)
    m = pat.search(t)
    if not m:
        print('warning: step の <details class="explain"> が見つからない。図・指摘は挿入されなかった', file=sys.stderr)
        return t
    inner = m.group(3)
    fm = FINDINGS_RE.search(inner)
    tm = TOPICS_RE.search(inner)
    old_findings = fm.group(1) if fm else ""
    old_topics = tm.group(1) if tm else ""
    rest = TOPICS_RE.sub("", FINDINGS_RE.sub("", inner)).strip()
    if figure:
        rest = "\n".join(open(f, encoding="utf-8").read().strip() for f in figure)

    body = "\n" + (rest + "\n" if rest else "")
    f_items = merge_items(old_findings, findings, "li")
    if f_items:
        body += '<ul class="findings">' + "".join(f"<li>{x}</li>" for x in f_items) + "</ul>\n"
    t_items = merge_items(old_topics, topics, "span")
    if t_items:
        body += '<p class="topics">チャットで議論した論点: ' + "".join(f"<span>{x}</span>" for x in t_items) + "</p>\n"
    return t[: m.start()] + m.group(1) + "図解" + m.group(2) + body + m.group(4) + t[m.end():]


def template_blocks():
    tpl = TEMPLATE.read_text(encoding="utf-8")
    blocks = [(m.group(1), m.group(2), m.group(0)) for m in BLOCK_RE.finditer(tpl)]
    if not blocks:
        sys.exit(f"error: テンプレートに id=\"pr-tour-*\" のブロックが見つからない: {TEMPLATE}")
    return blocks


def missing_blocks(t):
    return [bid for kind, bid, _ in template_blocks() if f'<{kind} id="{bid}">' not in t]


def upgrade(t):
    """テンプレートの id="pr-tour-*" ブロックを t に差し込む（あれば差し替える）。"""
    for kind, bid, block in template_blocks():
        pat = re.compile(rf'<{kind} id="{bid}">.*?</{kind}>\n?', re.S)
        if pat.search(t):
            t = pat.sub(lambda _: block, t, count=1)
        elif kind == "style":
            # 本文より前にある最後の <style> の直後に置く
            body = t.find('<div class="wrap">')
            j = t.rfind("</style>", 0, body if body >= 0 else len(t))
            j = j + len("</style>\n") if j >= 0 else 0
            t = t[:j] + block + t[j:]
        else:
            # 末尾のテンプレート説明コメントの前、無ければ末尾に置く
            j = t.rfind("\n<!--")
            j = j + 1 if j > t.rfind("</footer>") >= 0 else len(t)
            t = t[:j] + block + t[j:]
    return t


def inline(s):
    """エスケープしたうえで `…` を <code> にする。"""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(s))


def parse_locations(md, k):
    """plan.md の Step k の「見る場所」を [(タグ, パス, (PR, ...), 説明)] で返す。欄が無ければ None。
    2 つ目の戻り値は読めなかった行。"""
    head = re.search(rf"^- \[[ xX]\] Step {k}[:：].*$", md, re.M)
    if not head:
        return None, []
    nxt = re.compile(r"^(?:- \[[ xX]\] Step \d+[:：]|#)", re.M).search(md, head.end())
    block = md[head.end(): nxt.start() if nxt else len(md)]
    m = re.search(r"^([ \t]*)- 見る場所[:：][ \t]*(.*)$", block, re.M)
    if not m:
        return None, []
    indent, rest = len(m.group(1)), m.group(2).strip()
    if rest:
        raw = [x.strip() for x in OLD_SPLIT.split(rest) if x.strip()]
    else:
        raw = []
        for line in block[m.end():].splitlines():
            if not line.strip():
                continue
            lm = re.match(r"^([ \t]*)- (.*)$", line)
            if not lm or len(lm.group(1)) <= indent:
                break
            raw.append(lm.group(2).strip())
    locs, bad = [], []
    for r in raw:
        x = LOC_RE.match(r)
        if not x:
            bad.append(r)
            continue
        key = "✏" if x.group(1).startswith("✏") else x.group(1)
        prs = tuple(re.findall(r"#\d+", x.group(3) or ""))
        why = next((g for g in x.group(4, 5, 6) if g), "")
        locs.append((key, x.group(2), prs, why.strip()))
    return locs, bad


def div_end(t, start):
    """t[start] から始まる <div> の、対応する </div> の直後の位置を返す。"""
    depth = 0
    for m in re.compile(r"<div\b|</div>").finditer(t, start):
        depth += 1 if m.group(0) == "<div" else -1
        if depth == 0:
            return m.end()
    return len(t)


def sync_files(t, k, locs, confirm=False):
    """#step-k の <div class="files"> を locs から作り直す。無ければ title の直後に置く。"""
    am = re.search(rf'<article class="[^"]*" id="step-{k}">', t)
    if not am:
        print(f"warning: HTML に #step-{k} が無い。見る場所は反映されなかった", file=sys.stderr)
        return t
    aend = t.find("</article>", am.end())
    aend = aend if aend >= 0 else len(t)
    rows = []
    for key, path, prs, why in locs:
        emoji, cls, word = TAGS[key]
        p = f'<span class="pr">{" ".join(prs)}</span>' if prs else ""
        w = f'<span class="why">{inline(why)}</span>' if why else ""
        rows.append(f'<div class="loc"><span class="tag {cls}">{emoji} {word}</span><code>{html.escape(path)}</code>{p}{w}</div>')
    fm = re.compile(r'<div class="files"([^>]*)>').search(t, am.end(), aend)
    keep = confirm or bool(fm and "data-confirmed" in fm.group(1))
    block = f'<div class="files"{" data-confirmed" if keep else ""}>\n' + "\n".join(rows) + "\n</div>"
    if fm:
        return t[: fm.start()] + block + t[div_end(t, fm.start()):]
    tm = re.compile(r'<div class="title"').search(t, am.end(), aend)
    pos = div_end(t, tm.start()) if tm else am.end()
    return t[:pos] + "\n" + block + t[pos:]


def sync_step(t, md, k, confirm=False):
    locs, bad = parse_locations(md, k)
    for b in bad:
        print(f"warning: Step {k} の見る場所を読めない行: {b}", file=sys.stderr)
    if locs is None:
        print(f"warning: Step {k} に「見る場所:」欄が無い。HTML の見る場所は変えていない", file=sys.stderr)
        return t, None
    if bad or not locs:
        if not bad:
            print(f"warning: Step {k} の見る場所が空。HTML の見る場所は変えていない", file=sys.stderr)
        return t, None
    return sync_files(t, k, locs, confirm), locs


def chat_block(locs):
    lines = ["### 見る場所"]
    for key, path, prs, why in locs:
        lines.append(f"- {TAGS[key][0]} `{path}`" + (" " + " ".join(prs) if prs else "") + (f" — {why}" if why else ""))
    return "\n".join(lines)


def take_deferred(md, k):
    """「## 先送りした論点」の「- [ ] Step k で回収: …」を返し、[x] にした md を返す。"""
    sec = re.search(r"^## 先送りした論点[^\n]*\n(.*?)(?=^## |\Z)", md, re.S | re.M)
    if not sec:
        return md, []
    # 「Step k:」と書くとステップの行と見分けられないので、「Step k で回収:」と書く
    pat = re.compile(rf"^(\s*)- \[ \] Step {k} で回収: (.+)$", re.M)
    items = [m.group(2).strip() for m in pat.finditer(sec.group(1))]
    body = pat.sub(lambda m: f"{m.group(1)}- [x] Step {k} で回収: {m.group(2)}", sec.group(1))
    return md[: sec.start(1)] + body + md[sec.end(1):], items


# ---- --check-tags: 見る場所のタグと PR の帰属を差分と照合する ----

def git(repo, *args, check=True, raw=False):
    """git を実行する。pathspec はグロブとして解釈しない（`app/[id]/page.tsx` が `app/i/page.tsx` に当たらない）。
    出力は UTF-8 で読み、読めないバイトは置き換える（Shift_JIS などのファイルが差分にあっても落ちない）。
    raw=True ならバイト列のまま返す。"""
    # ユーザーの設定で出力の形が変わらないようにする（署名の検証結果、パスの接頭辞、サブディレクトリ相対の diff）
    cmd = ["git", "--literal-pathspecs", "-c", "core.quotepath=false", "-c", "log.showSignature=false",
           "-c", "diff.noprefix=false", "-c", "diff.mnemonicPrefix=false", "-c", "diff.relative=false",
           "-C", repo, *args]
    if raw:
        r = subprocess.run(cmd, capture_output=True)
    else:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace") if raw else r.stderr
        sys.exit(f"error: git {' '.join(args)}: {err.strip()}")
    return r


def count_lines(data):
    """git と同じ数え方の行数（\n の数。末尾に改行が無ければ 1 足す）。U+2028 や \r では区切らない。"""
    if not data:
        return 0
    return data.count(b"\n") + (0 if data.endswith(b"\n") else 1)


def is_ancestor(repo, a, b):
    return git(repo, "merge-base", "--is-ancestor", a, b, check=False).returncode == 0


def split_loc(path):
    """`path:12-20` → (path, 12, 20)。行が無ければ (path, None, None)。"""
    m = re.match(r"^(.+?):(\d+)(?:-(\d+))?$", path)
    if not m:
        return path, None, None
    a = int(m.group(2))
    return m.group(1), a, int(m.group(3) or a)


def diff_index(repo, base, head):
    """{path: 状態}（A/M/D/R）と {path: [(開始, 終了, 削除だけか)]}（head 側の変更行。削除だけのハンクは削除位置の前後 1 行）。
    パスは -z で読む（空白・タブ・引用符を含むパスでもキーが揃う）。変更行はファイルごとの diff の @@ 行だけから取る
    （ハンク本文の「+++ 」で始まる追加行をファイルヘッダと取り違えない）。"""
    status, pairs = {}, []
    f = git(repo, "diff", "--name-status", "-z", "-M", "--no-textconv", f"{base}...{head}").stdout.split("\0")
    i = 0
    while i < len(f) and f[i]:
        st = f[i][0]
        if st in "RC":
            old, new = f[i + 1], f[i + 2]
            i += 3
        else:
            old = new = f[i + 1]
            i += 2
        status[new] = st
        pairs.append((st, old, new))
    changed = {}
    mb = git(repo, "merge-base", base, head).stdout.strip()
    for st, old, new in pairs:
        if st == "D":
            continue
        paths = [old, new] if old != new else [new]
        out = git(repo, *DIFF0, f"{base}...{head}", "--", *paths).stdout
        base_lines = None
        for o, ol, c, d in hunks(out):
            if d:
                changed.setdefault(new, []).append((c, c + d - 1, False, c, frozenset()))
                continue
            # 削除だけのハンクは削除位置の前後 1 行を変更行とし、head での位置（直前の行。先頭なら 0）と、
            # 消えた base の行の中身を持つ（誰が消したかを deleters() で中身と位置から探す）
            if base_lines is None:
                blob = git(repo, "cat-file", "blob", f"{mb}:{old}", raw=True, check=False).stdout
                base_lines = blob.decode("utf-8", "replace").split("\n")
            gone = frozenset(x.strip() for x in base_lines[o - 1: o - 1 + ol] if x.strip())
            changed.setdefault(new, []).append((max(c, 1), c + 1, True, c, gone))
    return status, changed


# 変更行を取る diff。textconv（git-crypt など）を通すと blame・行数と行番号がずれ、interHunkContext は離れたハンクをまとめる
DIFF0 = ("diff", "-U0", "-M", "--no-color", "--no-ext-diff", "--no-textconv", "--inter-hunk-context=0")
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)


def hunks(text):
    """-U0 の diff の @@ 行を [(旧の開始, 旧の行数, 新の開始, 新の行数)] で返す。"""
    return [(int(m.group(1)), int(m.group(2) or 1), int(m.group(3)), int(m.group(4) or 1)) for m in HUNK_RE.finditer(text)]


def to_head(repo, c, head, path_c, path, n):
    """コミット c の時点の n 行目（の直後の位置）が head で何行目に当たるか。c より後の変更でずれた分を足す。
    c の時点のパス（path_c）が head と違う（後でリネームした）ときは、両方のパスで diff を取る。"""
    shift = 0
    paths = [path_c, path] if path_c != path else [path]
    for o, ol, nn, nl in hunks(git(repo, *DIFF0, c, head, "--", *paths).stdout):
        if (o + ol - 1 if ol else o) <= n:
            shift += nl - ol
    return n + shift


def file_log(repo, mb, head, path):
    """mb..head でこのファイル（リネーム前の名前も辿る）を変えたマージ以外のコミットを、新しい順に
    [(sha, そのコミットでのパス, [(旧開始, 旧行数, 新開始, 新行数, 消えた行, 足した行)])] で返す。
    マージは除く（「Update branch」で下の PR を取り込んだマージは、第 1 親との差に下の PR の変更が出る）。"""
    out = git(repo, "log", "--follow", "--no-merges", "-M", "-p", "-U0", "--no-color", "--no-ext-diff", "--no-textconv",
              "--inter-hunk-context=0", "--src-prefix=a/", "--dst-prefix=b/", "--format=%x00%H",
              f"{mb}..{head}", "--", path).stdout
    res = []
    for blk in out.split("\0")[1:]:
        lines = blk.split("\n")
        sha, pc, hs, cur, in_hunk = lines[0].strip(), path, [], None, False
        for ln in lines[1:]:
            if ln.startswith("diff --git "):
                in_hunk = False
            elif not in_hunk and ln.startswith("+++ "):
                x = ln[4:].rstrip("\t")
                if x.startswith("b/"):
                    pc = x[2:]
            elif ln.startswith("@@"):
                m = HUNK_RE.match(ln)
                if m:
                    cur = [int(m.group(1)), int(m.group(2) or 1), int(m.group(3)), int(m.group(4) or 1), [], []]
                    hs.append(cur)
                    in_hunk = True
            elif in_hunk and cur is not None and ln and ln[0] in "-+":
                cur[4 if ln[0] == "-" else 5].append(ln[1:].strip())
        res.append((sha, pc, hs))
    return res


def deleters(repo, mb, head, path, q, gone):
    """head で q 行目の直後（q=0 は先頭）にある削除だけのハンクを作ったコミット。
    新しい順にファイルの履歴を辿り、head に直すと同じ位置になる削除だけのハンクで、base にあった行（gone）を
    消したものを数える。同じ位置に base の行を足し直したコミット（削除を戻したもの）に着いたら、そこで止める
    （それより古い削除は戻されているので数えない）。base に無い行を足して消しただけのコミットは数えない。"""
    found = []
    for sha, pc, hs in file_log(repo, mb, head, path):
        restored = False
        for o, ol, nn, nl, minus, plus in hs:
            if nl == 0 and (not gone or gone & set(minus)) and to_head(repo, sha, head, pc, path, nn) == q:
                found.append(sha)
            elif ol == 0 and gone and gone & set(plus) and to_head(repo, sha, head, pc, path, nn - 1) == q:
                restored = True
        if restored:
            break
    return found


def overlaps(spans, a, b):
    return [sp for sp in spans if sp[0] <= b and a <= sp[1]]


def fmt_spans(spans):
    return ", ".join(f"{sp[0]}" if sp[0] == sp[1] else f"{sp[0]}-{sp[1]}" for sp in spans)


def attribute(repo, mb, head, prs, path, a, b, st=None, spans=()):
    """見る場所の行（行が無ければファイル）を入れたコミットを、それを含む一番下の PR に割り当てる。
    削除ファイルは削除したコミットで、削除だけのハンク（head に行が無い）はその削除をしたコミット（deleters）で割り当てる。
    戻り値は ({PR ラベル: 行数 or コミット数}, エラー文)。"""
    if st == "D":
        commits = git(repo, "log", "--no-merges", "--diff-filter=D", "-n1", "--format=%H", f"{mb}..{head}", "--", path).stdout.split()
    elif a is not None:
        commits = []
        # head にある行だけを blame する（ファイルを空にした・末尾を削除したときは、範囲が head の行数を超える）
        n = count_lines(git(repo, "cat-file", "blob", f"{head}:{path}", raw=True).stdout)
        if a <= n:
            r = git(repo, "blame", "--porcelain", "--no-textconv", "--no-ignore-revs-file", "-L", f"{a},{min(b, n)}", head, "--", path, check=False)
            if r.returncode != 0:
                return {}, f"blame できない（{r.stderr.strip().splitlines()[-1] if r.stderr.strip() else '行範囲がファイル外'}）"
            commits = [m.group(1) for m in re.finditer(r"^([0-9a-f]{40}) \d+ \d+(?: \d+)?$", r.stdout, re.M)]
        for sp in spans:
            if sp[2]:
                commits += deleters(repo, mb, head, path, sp[3], sp[4])
    else:
        # 行範囲が無いときは、リネーム前の名前で触ったコミットも数える（行範囲付きの blame と揃える）
        commits = git(repo, "log", "--follow", "--no-merges", "--format=%H", f"{mb}..{head}", "--", path).stdout.split()
    count = {}
    for c in commits:
        if is_ancestor(repo, c, mb):
            continue  # base にあった行
        label = next((lb for lb, ref in prs if is_ancestor(repo, c, ref)), "（どの PR head にも無い）")
        count[label] = count.get(label, 0) + 1
    return count, ""


def check_loc(repo, head, status, changed, key, path):
    """タグの照合。(レベル, 説明)。レベルは OK / 注意 / NG。"""
    p, a, b = split_loc(path)
    st = status.get(p)
    if st != "D" and git(repo, "cat-file", "-e", f"{head}:{p}", check=False).returncode != 0:
        return "NG", "head にこのファイルが無い（パスの書き間違いか、削除済み）"
    if a is not None and (a < 1 or a > b):
        return "NG", f"行範囲 {a}-{b} が不正（1 以上で、開始 ≤ 終了にする）"
    if a is not None and st != "D":
        n = count_lines(git(repo, "cat-file", "blob", f"{head}:{p}", raw=True).stdout)
        if b > max(n, 1):
            return "NG", f"行範囲 {a}-{b} がファイル外（{n} 行）"
    hit = overlaps(changed.get(p, []), a, b) if a is not None else []
    word = {"A": "追加", "M": "変更", "R": "リネーム", "D": "削除"}.get(st, "差分なし")
    if key == "🆕":
        if st == "A":
            return "OK", "この範囲で追加されたファイル"
        return "NG", f"追加ファイルではない（{word}）。{'✏️' if st else '📖'} にする"
    if key == "✏":
        if st is None:
            return "NG", "この範囲の差分に無い。📖 にする"
        if st == "A":
            return "NG", "この範囲で追加されたファイル。🆕 にする"
        if st == "D":
            return "OK", "削除（head に行が無いので変更行との照合は省略）"
        if a is None:
            return "注意", f"{word}（行範囲なしなので変更行との照合は省略）"
        if not hit:
            near = fmt_spans(changed.get(p, [])[:4])
            return "NG", f"行範囲 {a}-{b} に変更行が無い（変更行: {near or 'なし'}）。📖 にするか行範囲を直す"
        return "OK", f"変更行 {fmt_spans(hit)} に掛かる"
    if key == "📖":
        if st == "D":
            return "NG", "この範囲で削除されたファイル。✏️（削除）にする"
        if st == "A":
            return "NG", "この範囲で追加されたファイル。🆕 にする"
        if st and a is None:
            return "注意", f"ファイルは{word}されている。変更の無い行範囲を書くか ✏️ にする"
        if hit:
            return "NG", f"変更行 {fmt_spans(hit)} を含む。✏️ にするか行範囲を直す"
        return "OK", "差分なし" if not st else f"変更行に掛からない（ファイルは{word}）"
    if key == "🧪":
        if st is None:
            return "NG", "この範囲の差分に無いテスト。📖 にする"
        return "OK", f"テストの{word}"
    return "NG", "不明なタグ"


LEVEL = {"OK": "OK  ", "注意": "注意", "NG": "NG  "}


def check_tags(a):
    # --name-status のパスはリポジトリのルートからの相対なので、pathspec もルートで解釈させる
    repo = git(a.C, "rev-parse", "--show-toplevel").stdout.strip()
    md = open(a.md, encoding="utf-8").read()
    base = git(repo, "rev-parse", a.base).stdout.strip()
    head = git(repo, "rev-parse", a.head).stdout.strip()
    mb = git(repo, "merge-base", base, head).stdout.strip()
    prs = []
    for x in a.pr:
        lb, _, ref = x.partition("=")
        if not re.fullmatch(r"#\d+", lb) or not ref:
            sys.exit(f'error: --pr は "#21=<head ref>" の形で渡す: {x}')
        prs.append((lb, git(repo, "rev-parse", ref).stdout.strip()))
    for (lb, ref), (ub, uref) in zip(prs, prs[1:]):
        if not is_ancestor(repo, ref, uref):
            print(f"warning: {lb} の head {ref[:7]} が {ub} の head {uref[:7]} に含まれていない（スタックが揃っていない）。"
                  "帰属は下の PR から順に割り当てるので、揃えてから照合し直すこと", file=sys.stderr)
    if prs and not is_ancestor(repo, prs[-1][1], head):
        print(f"warning: 一番上の {prs[-1][0]} の head がツアーの head に含まれていない", file=sys.stderr)
    status, changed = diff_index(repo, base, head)

    steps = [int(n) for n in re.findall(STEP_RE, md, flags=re.M)]
    if a.only is not None:
        steps = [k for k in steps if k == a.only]
        if not steps:
            sys.exit(f"error: plan.md に Step {a.only} が無い（照合していない）")
    checked = 0
    head_note = f"base={base[:7]} head={head[:7]}" + (" PR: " + ", ".join(f"{lb} {r[:7]}" for lb, r in prs) if prs else "")
    print(f"[check-tags] {head_note}")
    tally = {"OK": 0, "注意": 0, "NG": 0}
    for k in steps:
        locs, bad = parse_locations(md, k)
        if not locs and not bad:
            # --only で指定したステップは照合しないと合格に見えるので NG、全体の照合では注意
            lv = "NG" if a.only is not None else "注意"
            print(f"Step {k}:\n  {LEVEL[lv]} 見る場所を読めない（「- 見る場所:」欄が無いか、中身が空）")
            tally[lv] += 1
            continue
        print(f"Step {k}:")
        for r in bad:
            print(f"  {LEVEL['NG']} 読めない行: {r}")
            tally["NG"] += 1
        for key, path, declared, _ in locs or []:
            lv, msg = check_loc(repo, head, status, changed, key, path)
            checked += 1
            p, la, lb_ = split_loc(path)
            if prs and lv != "NG" and (p in status) and key != "📖":
                hit = overlaps(changed.get(p, []), la, lb_) if la is not None else []
                count, err = attribute(repo, mb, head, prs, p, la, lb_, status.get(p), hit)
                if err:
                    lv, msg = "NG", err
                else:
                    got = [x for x in [lb for lb, _ in prs] + ["（どの PR head にも無い）"] if x in count]
                    unit = "行" if la is not None and status.get(p) != "D" else "コミット"
                    msg += "。入った PR: " + (", ".join(f"{x}（{count[x]} {unit}）" for x in got) or "なし（base の行だけ）")
                    if declared and set(declared) != set(got):
                        lv, msg = "NG", msg + f"。書いてあるのは {' '.join(declared)}。直す"
                    elif not declared and got and lv == "OK":
                        lv, msg = "注意", msg + "。パスの後ろに " + " ".join(g for g in got if g.startswith("#")) + " を書く"
            tally[lv] += 1
            pr = (" " + " ".join(declared)) if declared else ""
            print(f"  {LEVEL[lv]} {TAGS[key][0]} `{path}`{pr} — {msg}")
    print(f"結果: NG {tally['NG']} / 注意 {tally['注意']} / OK {tally['OK']}")
    if not checked:
        where = f"Step {a.only} の" if a.only is not None else "plan.md の"
        print(f"error: {where}見る場所を 1 件も照合していない（「- [ ] Step k:」の行と「- 見る場所:」欄の書式を確かめる）", file=sys.stderr)
        return 1
    return 1 if tally["NG"] else 0


def set_class(t, k, cls):
    return re.sub(rf'<article class="step[^"]*" id="step-{k}">', f'<article class="{cls}" id="step-{k}">', t, count=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("md")
    ap.add_argument("html")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--step", type=int, help="解説を終えたステップ。現在位置をここにする")
    g.add_argument("--annotate", type=int, help="現在位置を変えずに追記するステップ")
    g.add_argument("--sync", action="store_true", help="全ステップの見る場所を plan.md から HTML に反映する")
    g.add_argument("--upgrade", action="store_true", help="見る場所・拡大表示・パスのコピーの仕組みをテンプレートから差し込む")
    g.add_argument("--check-tags", action="store_true", help="見る場所のタグと PR の帰属を git diff と照合する")
    ap.add_argument("--base", help="--check-tags: 比較の base（ref か SHA）")
    ap.add_argument("--head", help="--check-tags: 比較の head（ref か SHA）")
    ap.add_argument("--pr", action="append", default=[], help='--check-tags: "#21=<head ref>"。スタックの下の PR から順に繰り返す')
    ap.add_argument("--only", type=int, help="--check-tags: このステップだけ照合する")
    ap.add_argument("-C", default=".", help="--check-tags: git を実行するリポジトリ")
    ap.add_argument("--figure", nargs="+", help=f"fig.py の出力 HTML ファイル。{MAX_FIGURES} 枚まで")
    ap.add_argument("--topics", nargs="*", default=[])
    ap.add_argument("--findings", nargs="*", default=[], help="code-review の指摘。1 件 1 引数")
    ap.add_argument("--total-steps", type=int)
    ap.add_argument("--status", choices=["進行中", "完了"], default="進行中")
    a = ap.parse_args()
    if a.step is None and a.status == "完了":
        ap.error("--status 完了 は --step と一緒に使う")
    if a.figure and len(a.figure) > MAX_FIGURES:
        ap.error(f"図は 1 ステップ {MAX_FIGURES} 枚まで（渡されたのは {len(a.figure)} 枚）")

    if a.check_tags:
        if not (a.base and a.head):
            ap.error("--check-tags には --base と --head が要る")
        sys.exit(check_tags(a))

    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    t = open(a.html, encoding="utf-8").read()

    if a.upgrade:
        t = upgrade(t)
        open(a.html, "w", encoding="utf-8").write(t)
        print("ok upgrade（見る場所・拡大表示・パスのコピーのブロックを反映。ステップの状態は変更なし）")
        return
    miss = missing_blocks(t)
    if miss:
        print(f"warning: 古い HTML（{', '.join(miss)} が無い）。--upgrade で差し込める", file=sys.stderr)

    if a.sync:
        md = open(a.md, encoding="utf-8").read()
        steps = [int(n) for n in re.findall(STEP_RE, md, flags=re.M)]
        n = 0
        for k in steps:
            t, locs = sync_step(t, md, k)
            n += locs is not None
        open(a.html, "w", encoding="utf-8").write(t)
        print(f"ok sync（見る場所を {n}/{len(steps)} ステップに反映）")
        return

    if a.annotate is not None:
        t, _ = sync_step(t, open(a.md, encoding="utf-8").read(), a.annotate)
        t = update_explain(t, a.annotate, a.figure, a.findings, a.topics)
        open(a.html, "w", encoding="utf-8").write(t)
        print(f"ok annotate step={a.annotate}（現在位置・完了状態は変更なし）")
        return

    md = open(a.md, encoding="utf-8").read()
    md, n1 = re.subn(r"^- 現在のステップ: \d+$", f"- 現在のステップ: {a.step}", md, count=1, flags=re.M)
    md, _ = re.subn(rf"^- \[ \] Step {a.step}([:：])", rf"- [x] Step {a.step}\1", md, count=1, flags=re.M)
    if a.status == "完了":
        md = re.sub(r"^- 状態: .*$", f"- 状態: 完了（{now}）", md, count=1, flags=re.M)
    elif re.search(r"^- 状態: 未開始$", md, flags=re.M):
        md = re.sub(r"^- 状態: 未開始$", "- 状態: 進行中", md, count=1, flags=re.M)
    md, deferred = take_deferred(md, a.step)
    open(a.md, "w", encoding="utf-8").write(md)
    if not n1:
        print("warning: 「- 現在のステップ:」行が見つからない", file=sys.stderr)

    steps = [int(n) for n in re.findall(STEP_RE, md, flags=re.M)]
    done = {int(n) for n in re.findall(r"^- \[[xX]\] Step (\d+)[:：]", md, flags=re.M)}
    total = a.total_steps or len(steps) or a.step
    pct = int(round(100 * len(done) / total)) if total else 0

    # done は Markdown の [x] と同期する。飛ばしたステップは done にせず、巻き戻しても先の done を残す
    for k in sorted(set(steps) | set(range(1, total + 1))):
        t = set_class(t, k, "step done" if k in done else "step")
    if a.status != "完了":
        t = set_class(t, a.step, "step current")
    t = re.sub(r"(\.progress > div \{[^}]*width: )\d+%", rf"\g<1>{pct}%", t, count=1)

    t, locs = sync_step(t, md, a.step, confirm=True)
    if a.figure or a.topics or a.findings:
        t = update_explain(t, a.step, a.figure, a.findings, a.topics)

    state = f"状態: 完了（全 {total} ステップ）" if a.status == "完了" else f"現在: Step {a.step} を解説中"
    t, n3 = re.subn(r"更新: [0-9\- :]+ ／ [^<]*", f"更新: {now} ／ {state}", t, count=1)
    if not n3:
        print("warning: footer の「更新: … ／ …」が見つからない", file=sys.stderr)
    open(a.html, "w", encoding="utf-8").write(t)
    print(f"ok step={a.step} done={len(done)}/{total} pct={pct} status={a.status}")
    if locs:
        print("\n--- チャットの「見る場所」（このまま貼る） ---")
        print(chat_block(locs))
    if deferred:
        print("\n--- 先送りした論点（このステップの冒頭で回収する。plan.md では [x] にした） ---")
        for x in deferred:
            print(f"- {x}")


if __name__ == "__main__":
    main()
