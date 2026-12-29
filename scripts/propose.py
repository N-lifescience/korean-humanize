#!/usr/bin/env python3
"""윤문하다 찾은 표현을 제안 파일 하나로 만들어, 사용자가 동의했을 때만 GitHub PR로 보낸다.

보내는 것은 낱말과 새로 지은 예문뿐이다. 고친 글 원문은 보내지 않는다.
외부 패키지 없음, Python 3.9부터. 파일은 늘 UTF-8로 읽고 쓴다.

하위 명령
  preview <제안.json> --source <글 파일이나 폴더> [--source …] [--names 이름.txt]
      검사를 통과하면 동의 안내(보내는 것 전문 포함)와 「확인 번호」를 출력한다.
  send <제안.json> --source … --code <확인 번호> --consent "<사용자가 한 대답>"
      검사를 다시 하고 확인 번호와 대답을 본 뒤 gh API로 PR을 만든다.
  mine <제안.json>          보내지 않고 개인 폴더에만 저장한다
  ask off | on | status     「앞으로 묻지 않기」 설정
  update [--apply] [--force] 스킬 폴더가 이 저장소의 git clone이면 새 제안을 확인한다
  inbox                     저장소 주인용. 열린 PR을 읽어 표로 보인다(읽기만)

선택
  --guide <파일>   동의 안내 문구 파일(기본 references/feedback.md,
                   환경 변수 KOREAN_HUMANIZE_FEEDBACK_MD로도 바꿀 수 있다)

종료 코드: 0 성공, 2 검사에 걸림, 3 실행 오류, 4 묻지 않도록 설정됨
"""

from __future__ import annotations

import argparse
import base64
import datetime as _dt
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import community as C  # noqa: E402
from console import force_utf8_console  # noqa: E402

OK, BLOCKED, ERROR, ASK_OFF = 0, 2, 3, 4
UPSTREAM = C.UPSTREAM
OWNER = UPSTREAM.split("/")[0]
ISSUE_URL = f"https://github.com/{UPSTREAM}/issues/new"
GUIDE_START, GUIDE_END = "<!-- 동의 안내 시작 -->", "<!-- 동의 안내 끝 -->"
KEYS = ("kind", "find", "to", "bad", "good", "not", "why", "genre", "by", "date")
REQUIRED = ("kind", "find", "to", "bad", "good", "why", "genre")


class Stop(Exception):
    """실행을 멈추고 code로 끝낸다."""

    def __init__(self, msg: str, code: int = ERROR):
        super().__init__(msg)
        self.code = code


def today() -> str:
    return _dt.date.today().isoformat()


# ── 제안 다루기 ────────────────────────────────────────────────────────
def norm(d: dict) -> dict:
    """문자열은 NFC로, 칸 차례는 KEYS 차례로 맞춘다. 모르는 칸도 남겨 검사에서 걸리게 한다."""
    def fix(v):
        if isinstance(v, str):
            return C.nfc(v)
        if isinstance(v, list):
            return [fix(x) for x in v]
        return v
    out = {k: fix(d[k]) for k in KEYS if k in d}
    for k in d:
        if k not in out:
            out[k] = fix(d[k])
    out.setdefault("not", [])
    return out


def content_hash(d: dict, n: int = 8, with_by: bool = False) -> str:
    skip = () if with_by else ("by", "date")
    body = {k: v for k, v in d.items() if k not in skip}
    raw = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:n]


def file_name(d: dict) -> str:
    first = d["find"][0] if d.get("find") else "제안"
    slug = re.sub(r"[^가-힣0-9A-Za-z]+", "-", first).strip("-") or "제안"
    return C.nfc(f"{d.get('date') or today()}-{slug}-{content_hash(d, 6, with_by=True)}.json")


def dump(d: dict) -> str:
    return json.dumps(d, ensure_ascii=False, indent=2) + "\n"


def load_proposal(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except OSError as e:
        raise Stop(f"제안 파일을 열 수 없습니다: {path} ({e})")
    except ValueError as e:
        raise Stop(f"제안 파일이 JSON 형식이 아닙니다: {path} ({e})", BLOCKED)
    if not isinstance(d, dict):
        raise Stop("제안 파일은 { } 로 묶은 하나의 제안이어야 합니다.", BLOCKED)
    return norm(d)


# ── 4. 검사 ───────────────────────────────────────────────────────────
_ALLOWED = re.compile(r"^[가-힣0-9A-Za-z .,!?'\"()~:;%\-「」『』…]*$")
_URL = re.compile(r"https?://|www\.|\b[A-Za-z0-9-]+\.(?:com|kr|net|org|io|ai|me|co|dev|app)\b", re.I)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+")
_LONG_NUM = re.compile(r"\d{4,}")
_PHONE = re.compile(r"\d{2,3}\s*[-.)]\s*\d{3,4}\s*[-.]\s*\d{4}")
_SCHOOL = re.compile(r"[가-힣]{1,12}(?:여자)?(?:고등학교|중학교|초등학교|대학교)")
_SURNAMES = ("김이박최정강조윤장임한오서신권황안송류유전홍고문양손배백허남심노하곽성차주우구민진나지엄채원천방공현함변염여추도소석선설마길연위표명기반왕금옥육인맹제모탁국어은편용예봉경사")
_PERSON = re.compile(rf"(?<![가-힣])[{_SURNAMES}][가-힣]{{2}}\s?(?:학생|군|양|선생님|교사)")
_ENGLISH_WORD = re.compile(r"[A-Za-z]+")
_GH_LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
MAX_ENGLISH_WORDS = 3


def _text_fields(d: dict) -> list[tuple[str, str]]:
    out = []
    for k in ("find", "to", "not"):
        v = d.get(k)
        if isinstance(v, list):
            out.extend((f"{k}[{i}]", x) for i, x in enumerate(v) if isinstance(x, str))
    for k in ("bad", "good", "why", "genre"):
        if isinstance(d.get(k), str):
            out.append((k, d[k]))
    return out


def check_format(d: dict) -> list[str]:
    err = []
    extra = [k for k in d if k not in KEYS]
    if extra:
        err.append(f"모르는 칸이 있습니다: {', '.join(extra)} (adopted는 저장소 주인만 붙입니다)")
    for k in REQUIRED:
        if k not in d:
            err.append(f"「{k}」 칸이 없습니다.")
    if err:
        return err
    kind = d["kind"]
    if kind not in ("fix", "keep"):
        err.append("kind는 fix나 keep이어야 합니다.")
        return err
    for k in ("find", "to", "not"):
        if not isinstance(d.get(k), list) or not all(isinstance(x, str) for x in d.get(k, [])):
            err.append(f"「{k}」는 글자들의 목록이어야 합니다.")
    for k in ("bad", "good", "why", "genre"):
        if not isinstance(d.get(k), str):
            err.append(f"「{k}」는 글자여야 합니다.")
    if err:
        return err
    if not 1 <= len(d["find"]) <= 5:
        err.append("find는 1~5개입니다.")
    for x in d["find"]:
        if not 2 <= len(x) <= 20:
            err.append(f"find 「{x}」는 2~20자여야 합니다.")
    if len(d["not"]) > 3:
        err.append("not은 3개까지입니다.")
    for x in d["not"]:
        if not 2 <= len(x) <= 20:
            err.append(f"not 「{x}」는 2~20자여야 합니다.")
    for k, n in (("bad", 60), ("good", 60), ("why", 80)):
        if len(d[k]) > n:
            err.append(f"{k}는 {n}자까지입니다(지금 {len(d[k])}자).")
    if not d["good"].strip():
        err.append("good 예문이 비었습니다.")
    if not d["why"].strip():
        err.append("why가 비었습니다.")
    if d["genre"] not in C.GENRES:
        err.append("genre는 " + ", ".join(C.GENRES) + " 가운데 하나입니다.")
    if d.get("by") and not _GH_LOGIN.match(str(d["by"])):
        err.append("by는 GitHub 아이디 꼴이어야 합니다.")
    if d.get("date") and not re.match(r"^\d{4}-\d{2}-\d{2}$", str(d["date"])):
        err.append("date는 2026-12-29 꼴입니다.")
    for name, v in _text_fields(d):
        if "\n" in v or "\r" in v:
            err.append(f"{name}: 줄바꿈은 쓸 수 없습니다.")
        if "`" in v or "<" in v or ">" in v:
            err.append(f"{name}: 백틱과 꺾쇠는 쓸 수 없습니다.")
        if _URL.search(v):
            err.append(f"{name}: 인터넷 주소는 넣을 수 없습니다.")
        if _EMAIL.search(v):
            err.append(f"{name}: 이메일 주소는 넣을 수 없습니다.")
        if not _ALLOWED.match(v):
            bad = sorted({c for c in v if not _ALLOWED.match(c)})
            err.append(f"{name}: 쓸 수 없는 글자가 있습니다: {' '.join(bad)}")
        if len(_ENGLISH_WORD.findall(v)) > MAX_ENGLISH_WORDS:
            err.append(f"{name}: 영문 낱말은 {MAX_ENGLISH_WORDS}개까지입니다. 이 글은 다른 사람의 AI가 읽으므로 지시문처럼 보일 글은 넣지 않습니다.")
    if err:
        return err
    if kind == "fix":
        if not d["to"]:
            err.append("fix는 to에 바꿀 말이 있어야 합니다.")
        elif len(d["to"]) not in (1, len(d["find"])):
            err.append("to는 1개이거나 find와 같은 개수여야 합니다.")
        for x in d["to"]:
            if not 1 <= len(x) <= 20:
                err.append(f"to 「{x}」는 1~20자여야 합니다.")
        if len(d["to"]) == len(d["find"]):
            for a, b in zip(d["find"], d["to"]):
                if a == b:
                    err.append(f"「{a}」를 같은 말로 바꾸고 있습니다.")
        if not any(C.literal_spans(d["bad"], f) for f in d["find"]):
            err.append("bad 예문에 find 가운데 하나가 들어 있어야 합니다.")
        if any(f in d["good"] for f in d["find"]):
            err.append("good 예문에는 find의 말이 없어야 합니다.")
    else:
        if d["to"]:
            err.append("keep은 to를 빈 목록 []으로 둡니다.")
        if d["bad"]:
            err.append("keep은 bad를 빈 글자 \"\"로 둡니다.")
        if d["not"]:
            err.append("keep은 not을 쓰지 않습니다.")
        if not any(C.literal_spans(d["good"], f) for f in d["find"]):
            err.append("keep의 good 예문에 find의 표현이 그대로 들어 있어야 합니다.")
    return err


def read_names(path: str | None) -> list[str]:
    if not path:
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            return [C.nfc(x.strip()) for x in fh if x.strip()]
    except OSError as e:
        raise Stop(f"이름 파일을 열 수 없습니다: {path} ({e})")


def check_privacy(d: dict, names: list[str]) -> list[str]:
    err = []
    for name, v in _text_fields(d):
        if _PHONE.search(v):
            err.append(f"{name}: 전화번호처럼 보이는 숫자가 있습니다.")
        elif _LONG_NUM.search(v):
            err.append(f"{name}: 네 자리 이상 숫자(학번, 연도 등)는 넣지 않습니다.")
        m = _SCHOOL.search(v)
        if m:
            err.append(f"{name}: 학교 이름(「{m.group(0)}」)은 넣지 않습니다.")
        m = _PERSON.search(v)
        if m:
            err.append(f"{name}: 사람 이름(「{m.group(0)}」)처럼 보입니다.")
        for n in names:
            if n and n in v:
                err.append(f"{name}: 이름 명단의 「{n}」이 들어 있습니다.")
    return err


# 원문 읽기
_TEXT_EXT = (".txt", ".md", ".json", ".html", ".htm")


def _json_strings(v, out):
    if isinstance(v, str):
        out.append(v)
    elif isinstance(v, list):
        for x in v:
            _json_strings(x, out)
    elif isinstance(v, dict):
        for x in v.values():
            _json_strings(x, out)


def _read_one(path: str) -> str:
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    low = path.lower()
    if low.endswith(".json"):
        try:
            out: list[str] = []
            _json_strings(json.loads(raw), out)
            return "\n".join(out)
        except ValueError:
            return raw
    if low.endswith((".html", ".htm")):
        raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
        return html.unescape(re.sub(r"<[^>]+>", " ", raw))
    return raw


def read_sources(paths: list[str]) -> list[str]:
    out = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = [x for x in dirs if not x.startswith(".")]
                for f in sorted(files):
                    if f.startswith("._") or not f.lower().endswith(_TEXT_EXT):
                        continue
                    out.append(_read_one(os.path.join(root, f)))
        elif os.path.isfile(p):
            if not p.lower().endswith(_TEXT_EXT):
                raise Stop(f"--source의 이 파일은 글자를 읽을 수 없습니다: {p}\n  한글, 워드, 엑셀, PDF는 글만 꺼내 .txt로 저장한 뒤 넣어 주세요. 읽지 못하면 예문이 원문과 겹치는지 검사할 수 없습니다.", BLOCKED)
            out.append(_read_one(p))
        else:
            raise Stop(f"--source를 찾을 수 없습니다: {p}")
    if not any(_keep_hangul_digits(x) for x in out):
        raise Stop("--source에서 읽은 한글이 없습니다. 고친 글을 .txt로 저장해 넣어 주세요. 읽지 못하면 예문이 원문과 겹치는지 검사할 수 없습니다.", BLOCKED)
    return out


def _keep_hangul_digits(s: str) -> str:
    return re.sub(r"[^가-힣0-9]", "", C.nfc(s))


OVERLAP_MIN = 10


def check_overlap(d: dict, sources: list[str]) -> list[str]:
    src = "\n".join(_keep_hangul_digits(s) for s in sources)
    if not src:
        return []
    grams = {src[i:i + OVERLAP_MIN] for i in range(len(src) - OVERLAP_MIN + 1)}
    err = []
    fields = [("bad", d.get("bad", "")), ("good", d.get("good", "")), ("why", d.get("why", ""))]
    fields += [(f"{k}[{i}]", x) for k in ("find", "to", "not") for i, x in enumerate(d.get(k, []))]
    for name, v in fields:
        f = _keep_hangul_digits(v)
        i = 0
        while i + OVERLAP_MIN <= len(f):
            if f[i:i + OVERLAP_MIN] in grams:
                j = i + OVERLAP_MIN
                while j < len(f) and f[i:j + 1] in src:
                    j += 1
                err.append(f"{name}: 고친 글과 「{f[i:j]}」({j - i}자)가 겹칩니다. 원문을 옮기지 말고 예문을 새로 지어 주세요.")
                i = j
            else:
                i += 1
    return err


def _spans_overlap(spans_a, spans_b) -> bool:
    return any(s < b and a < e for s, e in spans_a for a, b in spans_b)


def check_rules(d: dict, groups: list | None = None, login: str | None = None) -> tuple[list[str], list[str]]:
    """지금 규칙과 비교해 막을 것(err)과 알릴 것(note)을 돌려준다."""
    from banned_metaphor import find_hits  # noqa: PLC0415
    err, note = [], []
    if groups is None:
        groups = C.load_groups()
    me = (login or d.get("by") or "").strip().lower()
    finds = d["find"]
    if d["kind"] == "fix":
        spans = [sp for f in finds for sp in C.literal_spans(d["bad"], f)]
        base = find_hits(d["bad"], community=False)
        if _spans_overlap(spans, [(h.start, h.start + max(1, len(h.match))) for h in base]):
            err.append("이미 규칙에 있음: 지금 탐지기가 이 말을 잡습니다.")
            return err, note
    same = [g for g in groups if g.kind == d["kind"] and set(g.finds) & set(finds)]
    for g in same:
        if me and me in g.voters:
            err.append("같은 아이디로 이미 낸 제안입니다.")
        elif g.adopted:
            if d["kind"] == "fix":
                err.append("이미 규칙에 있음: 함께 모은 제안으로 채택되어 있습니다.")
            else:
                err.append("이미 채택된 keep 제안입니다.")
        else:
            note.append(f"같은 제안 {len(g.proposals)}건, 한 표를 더합니다.")
    if err:
        return err, note
    if d["kind"] == "keep":
        spans = [sp for f in finds for sp in C.literal_spans(d["good"], f)]
        hits = C.apply(d["good"], find_hits(d["good"], community=False), groups, use_keep=False)
        if not _spans_overlap(spans, [(h.start, h.start + max(1, len(h.match))) for h in hits]):
            err.append("지금 규칙이 이 표현을 잡지 않습니다. keep은 규칙이 잘못 잡는 말에만 냅니다.")
    return err, note


def run_checks(d: dict, sources: list[str], names: list[str], login: str | None = None,
               groups=None, use_source: bool = True) -> tuple[list[str], list[str]]:
    err = check_format(d)
    if err:
        return err, []
    err = check_privacy(d, names)
    if use_source:
        err += check_overlap(d, sources)
    if err:
        return err, []
    return check_rules(d, groups, login)


# ── gh ────────────────────────────────────────────────────────────────
def gh(args: list[str], body: dict | None = None, timeout: int = 60) -> tuple[int, str, str]:
    exe = shutil.which("gh")
    if not exe:
        return 127, "", "gh 없음"
    try:
        r = subprocess.run([exe] + args, input=json.dumps(body, ensure_ascii=False) if body is not None else None,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)
    return r.returncode, r.stdout, r.stderr


def gh_json(args: list[str], body: dict | None = None):
    code, out, errs = gh(args, body)
    if code != 0:
        return None, (errs or out).strip()[-300:]
    try:
        return json.loads(out or "null"), ""
    except ValueError:
        return None, "gh가 JSON이 아닌 답을 돌려주었습니다."


def gh_user() -> dict | None:
    """gh가 있고 로그인했으면 {"login", "id"}를, 아니면 None을 돌려준다."""
    if not shutil.which("gh"):
        return None
    code, _, _ = gh(["auth", "status"])
    if code != 0:
        return None
    u, _ = gh_json(["api", "user"])
    if not isinstance(u, dict) or not u.get("login") or u.get("id") is None:
        return None
    return {"login": str(u["login"]), "id": int(u["id"])}


def retry_wait() -> float:
    try:
        return float(os.environ.get("KOREAN_HUMANIZE_RETRY_SEC", "3"))
    except ValueError:
        return 3.0


# ── 보내는 글 ──────────────────────────────────────────────────────────
def pr_title(d: dict) -> str:
    if d["kind"] == "fix":
        return f"규칙 제안(fix): {d['find'][0]} → {d['to'][0]}"
    return f"규칙 제안(keep): {d['find'][0]} 그대로 두기"


def pr_body(d: dict, fname: str) -> str:
    lines = [f"community/{fname} 파일 하나를 더하는 제안입니다.", ""]
    if d["kind"] == "fix":
        lines += [f"- 고칠 말: {', '.join(d['find'])}", f"- 바꿀 말: {', '.join(d['to'])}",
                  f"- 고치기 전: {d['bad']}", f"- 고친 뒤: {d['good']}"]
        if d.get("not"):
            lines.append(f"- 그대로 둘 꼴: {', '.join(d['not'])}")
    else:
        lines += [f"- 그대로 둘 표현: {', '.join(d['find'])}", f"- 예문: {d['good']}"]
    lines += [f"- 이유: {d['why']}", f"- 글 종류: {d['genre']}", "",
              "scripts/propose.py로 만들었고, 보내기 전에 보낸 사람이 이 내용을 보고 동의했습니다."]
    return "\n".join(lines)


def sent_block(d: dict, fname: str) -> str:
    return "\n".join([
        f"PR 제목: {pr_title(d)}", "", "PR 본문:", pr_body(d, fname), "",
        f"파일: community/{fname}", dump(d).rstrip("\n"),
    ])


def guide_path(arg: str | None) -> str:
    return arg or os.environ.get("KOREAN_HUMANIZE_FEEDBACK_MD") or os.path.join(C.SKILL_DIR, "references", "feedback.md")


def consent_text(path: str, block: str) -> str:
    try:
        with open(path, encoding="utf-8") as fh:
            raw = fh.read()
    except OSError:
        raise Stop(f"동의 안내 문구 파일을 찾지 못했습니다: {path}")
    a, b = raw.find(GUIDE_START), raw.find(GUIDE_END)
    if a < 0 or b < a:
        raise Stop(f"동의 안내 문구의 시작과 끝 표시를 찾지 못했습니다: {path}")
    tmpl = raw[a + len(GUIDE_START):b].strip("\n")
    if "{보내는 것}" not in tmpl:
        raise Stop("동의 안내 문구에 {보내는 것} 칸이 없습니다.")
    return tmpl.replace("{보내는 것}", block)


# ── 설정 ──────────────────────────────────────────────────────────────
def settings_path() -> str:
    return os.path.join(C.home_dir(), "settings.json")


def read_settings() -> dict:
    try:
        with open(settings_path(), encoding="utf-8") as fh:
            d = json.load(fh)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def write_settings(d: dict) -> None:
    os.makedirs(C.home_dir(), exist_ok=True)
    with open(settings_path(), "w", encoding="utf-8") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=2)


# ── 준비(preview와 send가 함께 씀) ─────────────────────────────────────
def prepare(a, user: dict | None) -> tuple[dict, str, list[str]]:
    if not a.source:
        raise Stop("--source에 고친 글 파일이나 폴더를 하나 이상 주어야 합니다. 예문이 원문과 겹치지 않는지 보려는 것입니다.", BLOCKED)
    d = load_proposal(a.proposal)
    if user:
        d["by"] = user["login"]
    if not d.get("date"):
        d["date"] = today()
    d = norm(d)
    err, note = run_checks(d, read_sources(a.source), read_names(a.names), user["login"] if user else None)
    if err:
        raise Stop("검사에 걸렸습니다.\n" + "\n".join(f"  - {e}" for e in err), BLOCKED)
    return d, content_hash(d), note


def cmd_preview(a) -> int:
    if read_settings().get("ask") is False:
        print("묻지 않도록 설정되어 있음")
        return ASK_OFF
    user = gh_user()
    d, code, note = prepare(a, user)
    if not user:
        d.pop("by", None)
    fname = file_name(d) if user else f"{d['date']}-…(보낼 때 아이디로 이름을 짓습니다).json"
    print(consent_text(guide_path(a.guide), sent_block(d, fname)))
    print()
    print(f"보낼 GitHub 아이디: {user['login']}" if user else
          "보낼 GitHub 아이디: 아직 모릅니다. 보낼 때 gh 로그인 아이디로 채웁니다(gh가 없으면 이슈 주소를 드립니다).")
    for n in note:
        print(n)
    print(f"확인 번호: {code}")
    return OK


_REFUSE = re.compile(r"아니|싫|안\s*보|보내지|말아|하지\s*마|나중|취소|\bno\b|\bnot\b|\bdon'?t\b|\bnope\b", re.I)


# 분명한 동의만 받는다. 「음…」, 「글쎄」처럼 애매한 대답은 동의가 아니다.
_AGREE = re.compile(r"보내|보냄|동의|좋아|좋습|그래|그렇게|괜찮|올려|^\s*(?:네|넵|넹|예|응|어|ㅇㅇ|ㅇㅋ|오케이|1|1번)(?![가-힣0-9])|\b(?:yes|ok|okay|sure|send)\b", re.I)


def consent_ok(s: str | None) -> bool:
    s = C.nfc((s or "").strip())
    return bool(s) and bool(_AGREE.search(s)) and not _REFUSE.search(s)


def cmd_send(a) -> int:
    if not consent_ok(a.consent):
        raise Stop("분명하게 동의하는 대답이 없어 보내지 않았습니다.", BLOCKED)
    user = gh_user()
    d, code, note = prepare(a, user)
    if not a.code or a.code.strip() != code:
        raise Stop("확인 번호가 지금 내용과 다릅니다. 미리 본 내용과 보낼 내용이 달라 보내지 않았습니다. preview를 다시 해 주세요.", BLOCKED)
    for n in note:
        print(n)
    if not user:
        return send_by_issue(d)
    return send_by_pr(d, user)


def send_by_issue(d: dict) -> int:
    d = dict(d)
    d.pop("by", None)
    fname = file_name(d)
    title, body = pr_title(d), pr_body(d, fname) + "\n\n```json\n" + dump(d) + "```\n"
    url = ISSUE_URL + "?" + urllib.parse.urlencode({"title": title, "body": body})
    print("gh가 없거나 로그인하지 않아 PR을 만들지 못했습니다. 아래 주소를 열면 제목과 본문이 채워진 이슈 쓰기 화면이 나옵니다.")
    print(url)
    print()
    print("주소가 너무 길어 열리지 않으면 아래 글을 그대로 복사해 붙여 주세요.")
    print(f"제목: {title}")
    print(body)
    return OK


def _wait_fork(fork: str) -> str:
    """막 만든 포크는 준비가 늦을 수 있다. 여섯 번까지 다시 본다. main의 sha를 돌려준다."""
    last = ""
    for i in range(6):
        repo, e1 = gh_json(["api", f"repos/{fork}"])
        if isinstance(repo, dict):
            parent = (repo.get("parent") or {}).get("full_name", "")
            if not repo.get("fork") or parent.lower() != UPSTREAM.lower():
                raise Stop(f"{fork}는 {UPSTREAM}의 포크가 아닙니다. 같은 이름의 저장소가 있으면 이름을 바꾼 뒤 다시 해 주세요.")
            ref, e2 = gh_json(["api", f"repos/{fork}/git/ref/heads/main"])
            if isinstance(ref, dict) and (ref.get("object") or {}).get("sha"):
                return ref["object"]["sha"]
            last = e2
        else:
            last = e1
        if i < 5:
            time.sleep(retry_wait())
    raise Stop(f"포크가 준비되지 않았습니다. 잠시 뒤 다시 해 주세요. ({last})")


def send_by_pr(d: dict, user: dict) -> int:
    login, uid = user["login"], user["id"]
    fname = file_name(d)
    owner_path = login.lower() == OWNER.lower()
    if owner_path:
        repo = UPSTREAM
        ref, e = gh_json(["api", f"repos/{repo}/git/ref/heads/main"])
        if not isinstance(ref, dict):
            raise Stop(f"main 브랜치를 읽지 못했습니다. ({e})")
        sha = ref["object"]["sha"]
    else:
        code, out, errs = gh(["repo", "fork", UPSTREAM, "--clone=false"])
        if code != 0 and "already exists" not in (out + errs):
            raise Stop(f"포크를 만들지 못했습니다. ({(errs or out).strip()[-200:]})")
        repo = f"{login}/{UPSTREAM.split('/')[1]}"
        _wait_fork(repo)
        _, e = gh_json(["api", "-X", "POST", f"repos/{repo}/merge-upstream", "--input", "-"], {"branch": "main"})
        if e:
            raise Stop(f"포크를 원래 저장소에 맞추지 못했습니다. GitHub에서 포크의 main을 Sync fork로 맞춘 뒤 다시 해 주세요. ({e})")
        ref, e = gh_json(["api", f"repos/{repo}/git/ref/heads/main"])
        if not isinstance(ref, dict):
            raise Stop(f"포크의 main을 읽지 못했습니다. ({e})")
        sha = ref["object"]["sha"]
    branch = None
    base_name = f"community-{content_hash(d, 6, with_by=True)}"
    for n in range(5):
        name = base_name if n == 0 else f"{base_name}-{n + 1}"
        _, e = gh_json(["api", "-X", "POST", f"repos/{repo}/git/refs", "--input", "-"],
                       {"ref": f"refs/heads/{name}", "sha": sha})
        if not e:
            branch = name
            break
        if "already exists" not in e and "Reference already exists" not in e:
            raise Stop(f"브랜치를 만들지 못했습니다. ({e})")
    if not branch:
        raise Stop("브랜치 이름이 모두 쓰이고 있습니다.")
    who = {"name": login, "email": f"{uid}+{login}@users.noreply.github.com"}
    path = urllib.parse.quote(f"community/{fname}", safe="/")
    _, e = gh_json(["api", "-X", "PUT", f"repos/{repo}/contents/{path}", "--input", "-"], {
        "message": pr_title(d),
        "content": base64.b64encode(dump(d).encode("utf-8")).decode("ascii"),
        "branch": branch, "author": who, "committer": who,
    })
    if e:
        raise Stop(f"파일을 올리지 못했습니다. ({e})")
    pr, e = gh_json(["api", "-X", "POST", f"repos/{UPSTREAM}/pulls", "--input", "-"], {
        "title": pr_title(d), "body": pr_body(d, fname), "base": "main",
        "head": branch if owner_path else f"{login}:{branch}", "maintainer_can_modify": True,
    })
    if not isinstance(pr, dict) or not pr.get("html_url"):
        raise Stop(f"PR을 만들지 못했습니다. 브랜치 {branch}에 파일은 올라가 있습니다. ({e})")
    print("보냈습니다. 고맙습니다.")
    print(pr["html_url"])
    return OK


# ── mine, ask ─────────────────────────────────────────────────────────
def cmd_mine(a) -> int:
    d = load_proposal(a.proposal)
    if not d.get("by"):
        d["by"] = "mine"
    if not d.get("date"):
        d["date"] = today()
    d = norm(d)
    err = check_format(d)
    if err:
        raise Stop("형식 검사에 걸렸습니다.\n" + "\n".join(f"  - {e}" for e in err), BLOCKED)
    os.makedirs(C.mine_dir(), exist_ok=True)
    out = os.path.join(C.mine_dir(), file_name(d))
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(dump(d))
    print(f"개인 폴더에 저장했습니다. 이 컴퓨터에서는 바로 채택으로 씁니다: {out}")
    return OK


def cmd_ask(a) -> int:
    s = read_settings()
    if a.mode == "off":
        s["ask"] = False
        write_settings(s)
        print("앞으로 제안을 보낼지 묻지 않습니다. 다시 물으려면 ask on을 쓰세요.")
    elif a.mode == "on":
        s["ask"] = True
        write_settings(s)
        print("제안을 보낼 때마다 다시 묻습니다.")
    else:
        print("묻지 않도록 설정되어 있음" if s.get("ask") is False else "보낼 때마다 묻습니다.")
    return OK


# ── update ────────────────────────────────────────────────────────────
def git(args: list[str], cwd: str, timeout: int = 30) -> tuple[int, str]:
    try:
        r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""
    return r.returncode, r.stdout.strip()


def cmd_update(a) -> int:
    skill = C.SKILL_DIR
    code, top = git(["rev-parse", "--show-toplevel"], skill)
    _, origin = git(["remote", "get-url", "origin"], skill)
    same = code == 0 and os.path.realpath(top) == os.path.realpath(skill)
    if not same or UPSTREAM.lower() not in origin.lower().replace(".git", ""):
        print(f"이 스킬 폴더는 git clone이 아닙니다. 새 버전은 여기서 받습니다: https://github.com/{UPSTREAM}")
        return OK
    stamp = os.path.join(C.home_dir(), "update-check.json")
    if not a.force and not a.apply:
        try:
            with open(stamp, encoding="utf-8") as fh:
                if json.load(fh).get("date") == today():
                    return OK
        except (OSError, ValueError):
            pass
    code, _ = git(["fetch", "--quiet", "origin"], skill, timeout=20)
    if code != 0:
        return OK  # 인터넷이 없으면 조용히 끝낸다
    try:
        os.makedirs(C.home_dir(), exist_ok=True)
        with open(stamp, "w", encoding="utf-8") as fh:
            json.dump({"date": today()}, fh)
    except OSError:
        pass
    code, up = git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], skill)
    up = up if code == 0 and up else "origin/main"
    _, n = git(["rev-list", "--count", f"HEAD..{up}"], skill)
    count = int(n) if n.isdigit() else 0
    if not count:
        print("새로 들어온 것이 없습니다.")
        return OK
    print(f"새 커밋 {count}개가 있습니다.")
    _, added = git(["diff", "--name-only", "--diff-filter=A", f"HEAD...{up}", "--", "community/"], skill)
    for path in [x for x in added.splitlines() if x.endswith(".json")]:
        _, raw = git(["show", f"{up}:{path}"], skill)
        try:
            d = json.loads(raw)
            to = ", ".join(d.get("to") or [])
            print(f"  새 제안 {d.get('kind')}: {', '.join(d.get('find') or [])}" + (f" → {to}" if to else ""))
        except ValueError:
            print(f"  새 제안 {path}")
    if not a.apply:
        print(f"받으려면: cd \"{skill}\" && git pull --ff-only  (또는 propose.py update --apply)")
        return OK
    _, dirty = git(["status", "--porcelain", "--untracked-files=no"], skill)
    if dirty:
        print("고친 파일이 있어 받지 않았습니다. 고친 것을 정리한 뒤 git pull --ff-only를 해 주세요.")
        return OK
    code, out = git(["pull", "--ff-only"], skill, timeout=60)
    print("받았습니다." if code == 0 else f"받지 못했습니다: {out[-200:]}")
    return OK if code == 0 else ERROR


# ── inbox ─────────────────────────────────────────────────────────────
def _added_from_patch(patch: str) -> str:
    return "\n".join(l[1:] for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++"))


def cmd_inbox(a) -> int:
    user = gh_user()
    if not user:
        raise Stop("gh가 없거나 로그인하지 않았습니다. gh auth login 뒤 다시 해 주세요.")
    prs, e = gh_json(["api", f"repos/{UPSTREAM}/pulls?state=open&per_page=100"])
    if not isinstance(prs, list):
        raise Stop(f"열린 PR을 읽지 못했습니다. ({e})")
    groups = C.load_groups()
    rows, others = [], []
    parsed = []
    for pr in prs:
        num, who = pr.get("number"), (pr.get("user") or {}).get("login", "?")
        files, e = gh_json(["api", f"repos/{UPSTREAM}/pulls/{num}/files?per_page=100"])
        files = files if isinstance(files, list) else []
        ok_shape = (len(files) == 1 and files[0].get("status") == "added"
                    and re.match(r"^community/[^/]+\.json$", files[0].get("filename", "")))
        if not ok_shape:
            others.append((num, who, pr.get("title", "")))
            continue
        try:
            d = norm(json.loads(_added_from_patch(files[0].get("patch", ""))))
        except ValueError:
            others.append((num, who, "JSON으로 읽히지 않음"))
            continue
        parsed.append((num, who, d))
    for num, who, d in parsed:
        err, note = run_checks(d, [], [], who, groups, use_source=False)
        if d.get("by", "").lower() != who.lower():
            err = err + [f"by({d.get('by')})와 보낸 사람이 다름"]
        same = sum(len(g.proposals) for g in groups if g.kind == d.get("kind") and set(g.finds) & set(d.get("find", [])))
        same += sum(1 for n2, _, d2 in parsed if n2 != num and d2.get("kind") == d.get("kind")
                    and set(d2.get("find", [])) & set(d.get("find", [])))
        to = ", ".join(d.get("to") or []) or "(그대로)"
        ex = d.get("bad") + " → " + d.get("good") if d.get("bad") else d.get("good", "")
        rows.append((num, who, d.get("kind"), f"{', '.join(d.get('find', []))} → {to}", ex, same,
                     "통과" if not err else "걸림: " + "; ".join(err)))
    print("| 번호 | 보낸 사람 | kind | find → to | 예문 | 같은 제안 | 검사 |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        print("| " + " | ".join(str(x).replace("|", "/") for x in r) + " |")
    if not rows:
        print("| - | - | - | 규칙 제안 PR이 없습니다 | - | - | - |")
    ready = [r[0] for r in rows if r[-1] == "통과"]
    if ready:
        print("\n합칠 때는 main을 받은 폴더에서 아래 명령을 씁니다. GitHub의 합치기 단추는 합치는 사람의 개인 이메일을 기록에 남길 수 있습니다.")
        who = f"-c user.name={user['login']} -c user.email={user['id']}+{user['login']}@users.noreply.github.com"
        for num in ready:
            print(f"git pull --ff-only && git fetch origin pull/{num}/head && git {who} merge --no-ff -m '제안 {num}번을 합침' FETCH_HEAD && git push origin main")
    for num, who, title in others:
        print(f"#{num} {who}: 규칙 제안이 아님, 직접 검토 ({title})")
    return OK


# ── 진입 ──────────────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    P = argparse.ArgumentParser(prog="propose.py", description="표현 제안을 동의받고 PR로 보낸다.")
    S = P.add_subparsers(dest="cmd")
    for name in ("preview", "send"):
        s = S.add_parser(name)
        s.add_argument("proposal")
        s.add_argument("--source", action="append", default=[])
        s.add_argument("--names")
        s.add_argument("--guide")
        if name == "send":
            s.add_argument("--code")
            s.add_argument("--consent")
    s = S.add_parser("mine")
    s.add_argument("proposal")
    s = S.add_parser("ask")
    s.add_argument("mode", choices=("off", "on", "status"))
    s = S.add_parser("update")
    s.add_argument("--apply", action="store_true")
    s.add_argument("--force", action="store_true")
    S.add_parser("inbox")
    return P


def main(argv: list[str] | None = None) -> int:
    force_utf8_console()
    P = build_parser()
    try:
        a = P.parse_args(argv)
    except SystemExit as e:
        return OK if e.code == 0 else ERROR
    if not a.cmd:
        print(__doc__)
        return ERROR
    fn = {"preview": cmd_preview, "send": cmd_send, "mine": cmd_mine, "ask": cmd_ask,
          "update": cmd_update, "inbox": cmd_inbox}[a.cmd]
    try:
        return fn(a)
    except Stop as e:
        print(str(e), file=sys.stderr)
        return e.code
    except Exception as e:  # noqa: BLE001 — 예기치 못한 오류는 실행 오류 3으로
        print(f"실행 오류: {type(e).__name__}: {e}", file=sys.stderr)
        return ERROR


if __name__ == "__main__":
    sys.exit(main())
