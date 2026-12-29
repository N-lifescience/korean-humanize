#!/usr/bin/env python3
"""함께 모은 표현(community 제안)을 탐지기 규칙에 더한다. 외부 패키지 없음, Python 3.9부터.

읽는 곳
  - 저장소의 community/*.json (환경 변수 KOREAN_HUMANIZE_COMMUNITY로 바꿀 수 있다. 시험용)
  - 개인 폴더 ~/.config/korean-humanize/mine/*.json
    (KOREAN_HUMANIZE_HOME이 있으면 $KOREAN_HUMANIZE_HOME/mine)

채택과 후보
  - find가 하나라도 겹치는 제안은 같은 제안(묶음)으로 본다.
  - 서로 다른 by가 2명 이상이거나 "adopted": true가 있으면 채택, 1명이면 후보다.
  - 개인 폴더의 제안은 그 컴퓨터에서 늘 채택이다.

탐지기에 미치는 것
  - fix 채택: ambiguous=False로 잡는다(고칠 것). fix 후보: ambiguous=True(확인할 것).
  - keep 채택: 그 표현이 덮는 곳의 hit을 뺀다. keep 후보: 그 hit을 ambiguous=True로 돌린다.
  - 폴더가 없거나 비어 있으면 탐지기 결과는 전과 완전히 같다.

CLI:
    python3 scripts/community.py          불러온 제안 묶음을 보여 준다
"""

from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
UPSTREAM = "N-lifescience/korean-humanize"
GENRES = ("생활기록부", "안내문", "화면 문구", "칼럼", "보고서", "대본", "기타")
FAMILY_PREFIX = "함께: "

_HANGUL = re.compile(r"[가-힣]")


def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def home_dir() -> str:
    env = os.environ.get("KOREAN_HUMANIZE_HOME")
    if env:
        return env
    return os.path.join(os.path.expanduser("~"), ".config", "korean-humanize")


def community_dir() -> str:
    return os.environ.get("KOREAN_HUMANIZE_COMMUNITY") or os.path.join(SKILL_DIR, "community")


def mine_dir() -> str:
    return os.path.join(home_dir(), "mine")


# ── 글자 그대로 찾기 ─────────────────────────────────────────────────────
def literal_spans(text: str, phrase: str) -> list[tuple[int, int]]:
    """phrase를 글자 그대로 찾는다. 바로 앞이 한글이면 다른 낱말로 보고 뺀다."""
    out = []
    if not phrase:
        return out
    i = text.find(phrase)
    while i >= 0:
        if i == 0 or not _HANGUL.match(text[i - 1]):
            out.append((i, i + len(phrase)))
        i = text.find(phrase, i + 1)
    return out


# ── 불러오기 ───────────────────────────────────────────────────────────
@dataclass
class Proposal:
    data: dict
    path: str
    mine: bool = False

    @property
    def kind(self) -> str:
        return self.data.get("kind", "")

    @property
    def finds(self) -> list[str]:
        return [nfc(x) for x in self.data.get("find", []) if isinstance(x, str) and x]

    @property
    def by(self) -> str:
        return str(self.data.get("by", "")).strip().lower()


@dataclass
class Group:
    kind: str
    proposals: list = field(default_factory=list)

    @property
    def finds(self) -> list[str]:
        seen, out = set(), []
        for p in self.proposals:
            for f in p.finds:
                if f not in seen:
                    seen.add(f)
                    out.append(f)
        return out

    @property
    def voters(self) -> set:
        return {p.by for p in self.proposals if p.by}

    @property
    def adopted(self) -> bool:
        return (len(self.voters) >= 2
                or any(p.data.get("adopted") is True for p in self.proposals)
                or any(p.mine for p in self.proposals))

    @property
    def label(self) -> str:
        return self.finds[0] if self.finds else ""

    def fix_for(self, phrase: str) -> str:
        for p in self.proposals:
            fs, ts = p.finds, [nfc(x) for x in p.data.get("to", []) if isinstance(x, str)]
            if phrase in fs and ts:
                i = fs.index(phrase)
                return ts[i] if len(ts) == len(fs) else ts[0]
        return ""

    def nots(self) -> list[str]:
        out = []
        for p in self.proposals:
            out.extend(nfc(x) for x in p.data.get("not", []) if isinstance(x, str) and x)
        return out


def _warn(msg: str) -> None:
    try:
        print(f"[community] {msg}", file=sys.stderr)
    except Exception:  # noqa: BLE001
        pass


def _shape_ok(d) -> bool:
    if not isinstance(d, dict) or d.get("kind") not in ("fix", "keep"):
        return False
    f = d.get("find")
    if not isinstance(f, list) or not f or not all(isinstance(x, str) and x for x in f):
        return False
    for k in ("to", "not"):
        if k in d and not (isinstance(d[k], list) and all(isinstance(x, str) for x in d[k])):
            return False
    if d["kind"] == "fix" and not d.get("to"):
        return False
    return True


def load_dir(path: str, mine: bool = False) -> list[Proposal]:
    out: list[Proposal] = []
    try:
        names = sorted(os.listdir(path))
    except OSError:
        return out
    for n in names:
        if n.startswith("._") or n.startswith(".") or not n.endswith(".json"):
            continue
        p = os.path.join(path, n)
        try:
            with open(p, encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError, UnicodeDecodeError) as e:
            _warn(f"읽지 못해 건너뜀: {n} ({type(e).__name__})")
            continue
        if not _shape_ok(d):
            _warn(f"형식이 맞지 않아 건너뜀: {n}")
            continue
        out.append(Proposal(d, p, mine))
    return out


def group_proposals(props: list[Proposal]) -> list[Group]:
    """kind가 같고 find가 하나라도 겹치는 제안을 한 묶음으로 모은다."""
    groups: list[Group] = []
    for p in props:
        hit = [g for g in groups if g.kind == p.kind and set(g.finds) & set(p.finds)]
        if not hit:
            groups.append(Group(p.kind, [p]))
            continue
        first = hit[0]
        first.proposals.append(p)
        for g in hit[1:]:  # 이 제안이 두 묶음을 잇는 경우
            first.proposals.extend(g.proposals)
            groups.remove(g)
    return groups


_CACHE: dict = {}


def _stamp(path: str):
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return None


def load_groups(extra: list[Proposal] | None = None) -> list[Group]:
    cdir, mdir = community_dir(), mine_dir()
    key = (cdir, _stamp(cdir), mdir, _stamp(mdir))
    if extra is None and _CACHE.get("key") == key:
        return _CACHE["groups"]
    props = load_dir(cdir) + load_dir(mdir, mine=True)
    if extra:
        props = props + list(extra)
    groups = group_proposals(props)
    if extra is None:
        _CACHE["key"], _CACHE["groups"] = key, groups
    return groups


def reset_cache() -> None:
    _CACHE.clear()


# ── 탐지기에 더하기 ────────────────────────────────────────────────────
def apply(text: str, hits: list, groups: list[Group] | None = None,
          use_fix: bool = True, use_keep: bool = True) -> list:
    """기존 규칙의 hits에 함께 모은 규칙을 더한다. hits는 위치 순 Hit 목록이다."""
    if groups is None:
        groups = load_groups()
    if not groups:
        return hits
    from banned_metaphor import Hit, _ctx  # noqa: PLC0415 — 서로 부르는 것을 피하려고 늦게 부른다

    def span(h):
        return h.start, h.start + max(1, len(h.match))

    out = list(hits)
    if use_fix:
        taken = [span(h) for h in out]
        for g in groups:
            if g.kind != "fix":
                continue
            nots = [s for n in g.nots() for s in literal_spans(text, n)]
            for ph in g.finds:
                for s, e in literal_spans(text, ph):
                    if any(a <= s and e <= b for a, b in nots):
                        continue
                    if any(s < b and a < e for a, b in taken):
                        continue  # 이미 있는 규칙이 같은 곳을 잡았다
                    out.append(Hit(FAMILY_PREFIX + g.label, ph, _ctx(text, s, e), s,
                                   ambiguous=not g.adopted, fix=g.fix_for(ph)))
                    taken.append((s, e))
    if use_keep:
        for g in groups:
            if g.kind != "keep":
                continue
            covers = [sp for ph in g.finds for sp in literal_spans(text, ph)]
            if not covers:
                continue
            kept = []
            for h in out:
                s, e = span(h)
                inside = any(a <= s and e <= b for a, b in covers)
                if not inside:
                    kept.append(h)
                elif not g.adopted:
                    h.ambiguous = True
                    kept.append(h)
            out = kept
    out.sort(key=lambda h: h.start)
    return out


def main() -> int:
    from console import force_utf8_console  # noqa: PLC0415
    force_utf8_console()
    groups = load_groups()
    print(f"community: {community_dir()}")
    print(f"개인 폴더: {mine_dir()}")
    if not groups:
        print("불러온 제안이 없습니다.")
        return 0
    for g in groups:
        state = "채택" if g.adopted else "후보"
        to = ", ".join(t for t in (g.fix_for(f) for f in g.finds) if t)
        print(f"  [{state}] {g.kind} {', '.join(g.finds)}" + (f" → {to}" if to else "")
              + f"  ({len(g.voters)}명)")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    sys.exit(main())
