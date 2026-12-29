#!/usr/bin/env python3
"""뜻과 말맛 검사 — 윤문하면서 필자의 표현이 바뀐 곳을 찾는다 (LLM 콜 0).

금지어 게이트(P6)는 낱말이 0건이 되면 통과시킨다. 그런데 사람이 직접 쓴 글을 윤문하면
금지어를 없애는 과정에서 필자의 비유와 뜻이 함께 바뀐다. 실측에서 이런 변화가 경고 없이
지나갔다.

  - 「A가 아니라 B」(배제) → 「A에 그치지 않고 B」(추가): A도 맞다는 뜻이 섞인다
  - 「첫 번째」, 「둘째」(순서 말) → 「처음에는」, 「그다음」(시간 말): 열거가 시간 흐름이 된다
  - 필자가 고른 비유, 「~인 셈이다」 같은 어림말이 사라진다
  - 원문에 없던 따옴표가 붙거나, 「거리–시간」의 이음 부호가 빠진다

원문과 윤문본을 문장 짝으로 맞춰 보고(`restore_modality.align`), 짝 문장에 바로 옆의
「원문 짝이 없는 윤문 문장」을 붙인 묶음을 윤문 쪽으로 본다. 한 문장이 둘로 나뉘는 일이
흔하기 때문이다.

author:
    ai    — AI가 쓴 글. 뜻이 바뀐 것(부정 대비, 순서 말, 이음 부호)만 경고한다.
    human — 사람이 직접 쓴 글. 비유와 낱말, 어림말, 따옴표 변화도 경고한다.

CLI:
    python3 scripts/voice_checks.py --before A --after B [--author human|ai] [--json]
    종료 코드: 0 = 경고 없음, 1 = 경고 있음, 3 = 파일 없음 또는 실행 오류
라이브러리:
    from voice_checks import find_shifts, Shift
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
_PLUGIN_REFS = os.path.join(_ROOT, "skills", "humanize-korean", "references")
_REFS = _PLUGIN_REFS if os.path.isdir(_PLUGIN_REFS) else os.path.join(_ROOT, "references")
for _p in (_REFS, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

AUTHORS = ("ai", "human")


@dataclass
class Shift:
    kind: str     # 부정 대비 / 순서 말 / 부정 사라짐 / 따옴표 / 이음 부호 / 비유와 낱말 / 어림말
    before: str   # 원문 문장(문서 전체 축이면 원문 쪽 표현)
    after: str    # 윤문 묶음(문서 전체 축이면 윤문 쪽 표현)
    detail: str   # 무엇이 바뀌었는지
    gate: bool    # True = 경고(exit 1), False = 보고만


# ── 부정 대비 ─────────────────────────────────────────────────────────
# 배제: 「~이/가 아니라」, 「~것이 아니라」, 「~지 않고」.
# 「만이 아니라」, 「뿐이 아니라」의 「이 아니라」는 추가라서 배제로 세지 않는다.
# 「그치지 않고」의 「지 않고」도 추가다.
_EXCLUDE_RE = re.compile(
    r"(?<!만)(?<!뿐)(?:이|가)\s*아니(?:라|고|며)"
    r"|(?<!그치)지\s*않고"
)
_ADD_RE = re.compile(
    r"그치지\s*않(?:고|는)"
    r"|뿐(?:만)?\s*(?:이\s*)?아니라"
    r"|만이\s*아니라"
    r"|만\s*아니라"
    r"|에서\s*나아가"
    r"|[을를]\s*넘어(?:서)?(?=[\s,])"
)

# ── 순서 말과 시간 말 ──────────────────────────────────────────────────
_ORDINAL_RE = re.compile(
    r"(?:첫|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*번째"
    r"|첫째|둘째|셋째|넷째|다섯째"
    r"|(?<![가-힣])하나는|다른\s*하나는"
)
_TIME_RE = re.compile(
    r"처음에는|처음엔"
    r"|그\s*다음"
    r"|(?<![가-힣])이어서"
    r"|(?<![가-힣])우선(?:은)?(?![가-힣])"
    r"|(?<![가-힣])먼저"
    r"|(?<![가-힣])나중에"
    r"|마지막으로"
)

# ── 부정 ─────────────────────────────────────────────────────────────
_NEG_RE = re.compile(r"않|아니|못하|(?<!잘)못\s|없")
_NEG_REPHRASE_RE = re.compile(r"대신|보다|말고")

# ── 어림말 ───────────────────────────────────────────────────────────
_APPROX_RE = re.compile(r"셈이다|셈입니다|셈이에요")

# ── 따옴표 ───────────────────────────────────────────────────────────
_QUOTE_PAIRS = (("‘", "’"), ("“", "”"), ("「", "」"), ("『", "』"))
_QUOTED_RE = re.compile(
    r"‘([^’\n]{1,60})’|“([^”\n]{1,60})”|「([^」\n]{1,60})」|『([^』\n]{1,60})』"
    r"|\"([^\"\n]{1,60})\"|(?<![A-Za-z])'([^'\n]{1,60})'(?![A-Za-z])"
)
# 영어 낱말 안의 아포스트로피(don't)는 따옴표가 아니다
_APOSTROPHE_RE = re.compile(r"(?<=[A-Za-z])'(?=[A-Za-z])")

# ── 이음 부호 ────────────────────────────────────────────────────────
# 반각 줄표 U+2013이 글자 사이에 붙은 것만 센다(거리–시간). 긴 줄표 U+2014는 보지 않는다.
_EN_DASH_RE = re.compile(r"[^\s–]+–[^\s–]+")


def _count(rx: re.Pattern, text: str) -> int:
    return len(rx.findall(text))


def _short(s: str, n: int = 60) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def _bundles(before: str, after: str) -> list[tuple[str, str]]:
    """(원문 문장, 윤문 묶음) 목록. 원문 짝이 없는 이웃 윤문 문장을 묶음에 붙인다."""
    # 순환 import를 피하려고 늦게 불러온다(restore_modality → verify_gates → 이 파일).
    import metrics_v2 as _m  # noqa: PLC0415
    from restore_modality import align  # noqa: PLC0415

    pairs = align(_m._split_sentences(before), _m._split_sentences(after))
    out: list[tuple[str, str]] = []
    for idx, (b, a) in enumerate(pairs):
        b, a = b.strip(), a.strip()
        if not b or not a:
            continue
        parts = [a]
        if idx - 1 >= 0 and not pairs[idx - 1][0].strip() and pairs[idx - 1][1].strip():
            parts.insert(0, pairs[idx - 1][1].strip())
        if idx + 1 < len(pairs) and not pairs[idx + 1][0].strip() and pairs[idx + 1][1].strip():
            parts.append(pairs[idx + 1][1].strip())
        out.append((b, " ".join(parts)))
    return out


def _quote_pairs(text: str) -> int:
    n = 0
    for o, c in _QUOTE_PAIRS:
        n += min(text.count(o), text.count(c))
    n += text.count('"') // 2
    n += _APOSTROPHE_RE.sub("", text).count("'") // 2
    return n


def _quoted_words(text: str) -> Counter:
    text = _APOSTROPHE_RE.sub("\u0000", text)
    words = Counter()
    for m in _QUOTED_RE.finditer(text):
        w = next(g for g in m.groups() if g is not None)
        words[w.replace("\u0000", "'").strip()] += 1
    return words


def _pair_shifts(b: str, a: str, author: str) -> list[Shift]:
    out: list[Shift] = []
    # 부정 대비 — 배제가 추가로, 추가가 배제로
    ex_b, ex_a = _count(_EXCLUDE_RE, b), _count(_EXCLUDE_RE, a)
    add_b, add_a = _count(_ADD_RE, b), _count(_ADD_RE, a)
    if ex_b and add_a > add_b:
        new = [m.group(0) for m in _ADD_RE.finditer(a)]
        out.append(Shift("부정 대비", b, a,
                         f"배제(「아니라」, 「지 않고」)가 추가({', '.join(new)})로 바뀜", True))
    elif add_b and ex_a > ex_b:
        new = [m.group(0) for m in _EXCLUDE_RE.finditer(a)]
        out.append(Shift("부정 대비", b, a,
                         f"추가가 배제({', '.join(new)})로 바뀜", True))

    # 순서 말 → 시간 말
    ord_b, ord_a = _count(_ORDINAL_RE, b), _count(_ORDINAL_RE, a)
    t_b, t_a = _count(_TIME_RE, b), _count(_TIME_RE, a)
    if ord_b and ord_a < ord_b and t_a > t_b:
        gone = [m.group(0) for m in _ORDINAL_RE.finditer(b)]
        new = [m.group(0) for m in _TIME_RE.finditer(a)]
        out.append(Shift("순서 말", b, a,
                         f"순서 말({', '.join(gone)})이 시간 말({', '.join(new)})로 바뀜", True))

    # 부정 사라짐 — 「대신, 보다, 말고」로 푼 것은 뺀다
    if _NEG_RE.search(b) and not _NEG_RE.search(a) and not _NEG_REPHRASE_RE.search(a):
        out.append(Shift("부정 사라짐", b, a, "원문 문장의 부정이 윤문에서 사라짐", False))

    if author != "human":
        return out

    # 비유와 낱말 — 원문의 D-15, D-16 낱말이 묶음에서 사라짐(필자가 고른 말)
    from banned_metaphor import find_hits  # noqa: PLC0415
    hb = find_hits(b, community=False)
    ha = Counter(h.family for h in find_hits(a, community=False))
    per_b: dict[str, list[str]] = {}
    for h in hb:
        per_b.setdefault(h.family, []).append(h.match)
    for fam, matches in per_b.items():
        lost = len(matches) - ha.get(fam, 0)
        for _ in range(max(0, lost)):
            out.append(Shift("비유와 낱말", b, a,
                             f"윤문에서 사라진 말: {fam} 「{matches[0]}」", True))

    # 어림말
    if _count(_APPROX_RE, a) < _count(_APPROX_RE, b):
        out.append(Shift("어림말", b, a, "「~인 셈이다」가 윤문에서 사라짐", True))
    return out


def find_shifts(before: str, after: str, author: str = "ai") -> list[Shift]:
    """원문과 윤문본에서 뜻과 말맛이 바뀐 곳을 찾는다."""
    if author not in AUTHORS:
        raise ValueError(f"author는 {AUTHORS} 가운데 하나: {author!r}")
    shifts: list[Shift] = []
    for b, a in _bundles(before, after):
        shifts.extend(_pair_shifts(b, a, author))

    # 따옴표 — 문서 전체
    qb, qa = _quote_pairs(before), _quote_pairs(after)
    if qa > qb:
        new = _quoted_words(after) - _quoted_words(before)
        words = [f"「{w}」" for w in new.elements()]
        shifts.append(Shift(
            "따옴표", f"따옴표 {qb}쌍", f"따옴표 {qa}쌍",
            "새로 따옴표가 붙은 말: " + (", ".join(words) if words else "(내용을 찾지 못함)"),
            author == "human",
        ))

    # 이음 부호 — 문서 전체
    db, da = _EN_DASH_RE.findall(before), _EN_DASH_RE.findall(after)
    if len(da) < len(db):
        lost = Counter(db) - Counter(da)
        shifts.append(Shift(
            "이음 부호", ", ".join(db), ", ".join(da) or "(없음)",
            "반각 줄표(–)가 빠진 말: " + ", ".join(lost.elements()),
            True,
        ))
    return shifts


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="뜻과 말맛 검사")
    p.add_argument("--before", required=True, help="원문 경로")
    p.add_argument("--after", required=True, help="윤문본 경로")
    p.add_argument("--author", choices=AUTHORS, default="ai",
                   help="ai = AI가 쓴 글(기본), human = 사람이 직접 쓴 글")
    p.add_argument("--json", action="store_true", help="JSON으로 출력")
    args = p.parse_args(argv)

    for path in (args.before, args.after):
        if not os.path.exists(path):
            print(f"error: 파일 없음: {path}", file=sys.stderr)
            return 3
    import checks as _checks  # noqa: PLC0415
    with open(args.before, encoding="utf-8") as f:
        before = _checks.strip_summary_block(f.read())
    with open(args.after, encoding="utf-8") as f:
        after = _checks.strip_summary_block(f.read())

    shifts = find_shifts(before, after, author=args.author)
    gated = [s for s in shifts if s.gate]
    if args.json:
        print(json.dumps({"author": args.author, "shifts": [asdict(s) for s in shifts]},
                         ensure_ascii=False, indent=2))
    else:
        label = "직접 쓴 글" if args.author == "human" else "AI가 쓴 글"
        print(f"[뜻과 말맛] {label} — 경고 {len(gated)}건, 보고 {len(shifts) - len(gated)}건")
        for s in shifts:
            mark = "경고" if s.gate else "보고"
            print(f"  ({mark}) {s.kind}: {s.detail}")
            print(f"        원문: {_short(s.before)}")
            print(f"        윤문: {_short(s.after)}")
    return 1 if gated else 0


if __name__ == "__main__":
    import console as _console  # noqa: E402
    sys.exit(_console.run_gate(main))
