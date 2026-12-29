#!/usr/bin/env python3
"""D-15 은유 낱말, D-16 바꿔 쓴 낱말 탐지기: 사용자 지정 금지어 (LLM 콜 0).

이 스킬을 만든 교사가 AI 말투로 정한 낱말을 찾는다.
  - D-15: 자리, 길, 문, 기대다, 건네다, 씨름, 새다, 발 딛다. 추상적인 뜻으로 쓴 비유만 찾는다.
  - D-16: 재다, 견주다, 가르다, 짚다, 까닭, 물음, 따지다, 비추어, 엮다, ~하는 힘. 비유가 아니라
    평범한 한자어를 괜히 바꿔 쓴 말이다. 파고들다와 흔들리다는 찾지 않는다.

낱말 하나하나는 평범한 말이라 글자 그대로 쓴 경우(옆자리, 교실 문, 길을 건너다,
벽에 기대다, 서류를 건네다, 씨름 경기)는 빼고 추상적인 뜻으로 쓴 것만 센다.
판정이 애매한 것은 잡되 `ambiguous=True`로 표시한다 — 고칠지는 윤문 단계가 정한다.

CLI:
    python3 scripts/banned_metaphor.py <파일> [<파일> ...] [--json] [--author human]
    함께 모은 제안(community/*.json, 개인 폴더)도 더한다: scripts/community.py
    --author human: 사람이 직접 쓴 글. 모든 항목을 「필자가 고른 말일 수 있음, 그대로 둔다」로
    보여 주고 종료 코드는 0이다.
    종료 코드: 0 = 0건(또는 --author human), 1 = 1건 이상, 3 = 파일 없음
라이브러리:
    from banned_metaphor import find_hits, count_hits
"""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import asdict, dataclass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # community.py를 찾게

# ── 글자 그대로의 뜻(제외) ────────────────────────────────────────────────
# 바로 앞 어절이 이 목록이면 글자 그대로의 문·길·기대다로 본다.
_DOOR_LITERAL_PREV = {
    "교실", "현관", "방", "방문", "창", "창문", "대", "대문", "철", "출입", "교문", "정",
    "후", "뒷", "앞", "냉장고", "차", "차량", "화장실", "교무실", "강당", "버스", "옷장",
    "가게", "집", "건물", "엘리베이터", "자동",
}
_ROAD_LITERAL_PREV = {
    "동네", "산", "골목", "숲", "도로", "찻", "등굣", "하굣", "출근", "퇴근", "시골",
    "눈", "빗", "밤", "산책", "자전거", "흙", "돌", "큰", "좁은", "넓은", "학교",
}
_LEAN_LITERAL_PREV = {
    "벽", "벽에", "의자", "의자에", "어깨", "어깨에", "등받이", "등받이에", "난간",
    "난간에", "기둥", "기둥에", "나무", "나무에", "문", "문에", "책상", "책상에",
    "소파", "소파에", "침대", "침대에", "베개", "베개에",
}
# 건네다는 말·질문 같은 '말 덩어리'를 건넬 때만 은유로 본다(물건을 건네는 것은 제외).
_SPEECH_OBJ = r"(?:말|질문|물음|한마디|한\s마디|인사|문장|위로|조언|격려|피드백|메시지|프롬프트|이야기|농담|당부|칭찬|부탁|제안|안부)"


@dataclass
class Hit:
    family: str      # D-15 자리 / 문 / 길 / 기대다 / 건네다 / 씨름 / 새다 / 발딛다
                     # D-16 재다 / 견주다 / 가르다 / 짚다 / 까닭 / 물음
                     #      따지다 / 비추어 / 엮다 / ~하는 힘
    match: str       # 걸린 글자
    context: str     # 앞뒤 문맥
    start: int
    ambiguous: bool = False
    fix: str = ""    # 바꿀 말(함께 모은 제안에서만 채운다)


def _prev_word(text: str, idx: int) -> str:
    left = text[max(0, idx - 20):idx].rstrip()
    m = re.search(r"([가-힣A-Za-z]+)$", left)
    return m.group(1) if m else ""


def _ctx(text: str, s: int, e: int, pad: int = 24) -> str:
    a, b = max(0, s - pad), min(len(text), e + pad)
    return text[a:b].replace("\n", " ").strip()


# ── 자리 ─────────────────────────────────────────────────────────────
_SEAT = re.compile(r"(빈)?자리(?!\s*(?:잡|매김))")
_SEAT_LITERAL = (
    re.compile(r"(?:옆|앞|뒷|맨\s*앞|맨\s*뒤|창가|통로|제|술|잠|일|돗|노른|명당|한|가장|별|보금|못)자리"),
    re.compile(r"(?:소수점|소수)\s*(?:[가-힣]+\s*)?자리"),
    re.compile(r"(?:일|십|백|천|만)의\s*자리|[가-힣]+째\s*자리\s*(?:수|까지|에서|로|를)"),
    re.compile(r"자리\s*(?:배치|표|이동|바꾸기|를\s*(?:비우|옮기|바꾸|뜨|지키|떠나)|에서\s*일어|에\s*앉아\s*(?:있|계|수업))"),
    re.compile(r"그\s*자리에서\s*(?:바로|곧바로|즉시|곧)"),
    re.compile(r"자리\s*\("),          # 필자가 정의한 용어: 자리(좌석 배치)
    re.compile(r"[‘'\"“「]자리[’'\"”」]"),  # 따옴표로 든 낱말 자체
    re.compile(r"자릿"),
)


def _seat_hits(text: str) -> list[Hit]:
    hits = []
    for m in _SEAT.finditer(text):
        s, e = m.start(), m.end()
        a = max(0, s - 8)
        local = text[a:min(len(text), e + 16)]
        # 예외 패턴이 바로 이 '자리'를 덮을 때만 뺀다 (근처 다른 자리 때문에 빠지지 않게)
        literal = False
        for rx in _SEAT_LITERAL:
            for lm in rx.finditer(local):
                if lm.start() + a <= s + (1 if m.group(1) else 0) and lm.end() + a >= e - 1:
                    literal = True
                    break
            if literal:
                break
        if literal:
            continue
        # 사람이 실제로 앉는 자리일 수도 있는 꼴(… 자리에 앉아)은 확인으로 돌린다
        amb = bool(re.match(r"\s*(?:에|를)?\s*앉아\s*(?:있|계|수업|공부)", text[e:e + 12]))
        # 「자리를 내주다」는 널리 쓰는 관용 표현이라 확인으로 돌린다
        amb = amb or bool(re.match(r"\s*(?:를|을)?\s*내(?:어\s*)?(?:주|줄|준|줬|줍)", text[e:e + 12]))
        hits.append(Hit("자리", m.group(0), _ctx(text, s, e), s, amb))
    return hits


# ── 문·문턱 ──────────────────────────────────────────────────────────
_DOOR = re.compile(r"(?<![가-힣])문(?:을|이|은|도)\s*(?:활짝\s*)?(?:열|엽|연다|닫|두드리|두드려|두드립|넘|여)|문턱")


def _door_hits(text: str) -> list[Hit]:
    hits = []
    for m in _DOOR.finditer(text):
        prev = _prev_word(text, m.start())
        if prev in _DOOR_LITERAL_PREV:
            continue
        # 집이나 교실 이야기 속의 문은 실제 문일 수 있어 확인으로 돌린다
        amb = bool(re.search(r"현관|초인종|노크|교실|복도|댁|가정|어르신|이웃|택배", text[max(0, m.start() - 40):m.start()]))
        hits.append(Hit("문", m.group(0), _ctx(text, m.start(), m.end()), m.start(), amb))
    return hits


# ── 길 ───────────────────────────────────────────────────────────────
_ROAD = re.compile(
    r"(?<![가-힣])(?:지름|갈림|오솔)?길(?!이(?:가|를|는|와|도|로|에|의|만|보다|까지))(?:을|이|로|은|도|에)\s*"  # 길이가, 길이를 = 재는 길이
    r"(?:열|엽|연다|여|찾|잃|트|내|낸|만들|막|걷|가|간|갑|있|없|보이|나|되|된|됩|제시|잡|들어서|접어|돌아|이어|이끌|값을|풀)"
    r"|(?:가는|오는|나아가는|이르는|향하는|하는)\s*길(?:이|은|을|입니다|이다|이기도|도|로)"
    r"|지름길|갈림길"
)
_ROAD_LITERAL_AFTER = re.compile(r"길(?:을|이)\s*(?:건너|막혀|막히|미끄러|좁|넓|험)")


def _road_hits(text: str) -> list[Hit]:
    hits = []
    for m in _ROAD.finditer(text):
        s = m.start()
        seg = text[s:m.end() + 4]
        if _ROAD_LITERAL_AFTER.search(seg):
            continue
        if re.search(r"(?:가는|오는)\s*길에", text[max(0, s - 2):m.end() + 2]):
            continue  # "집에 가는 길에" — 글자 그대로
        prev = _prev_word(text, s)
        if prev in _ROAD_LITERAL_PREV:
            continue
        hits.append(Hit("길", m.group(0), _ctx(text, s, m.end()), s))
    return hits


# ── 기대다 (기대=expectation 명사와 구별) ──────────────────────────────
_LEAN = re.compile(
    r"(에|에게|에만|에도|에게만|데|께)\s*"
    r"(기(?:대(?:고|는|어|며|면|지|야|었|왔|온|올|오|게|기)|댄|댈|댑|댔))"
)
_LEAN_NOUN = re.compile(r"기대는\s*(?:크|컸|작|높|낮|많|없|있|모두|여전)")


def _lean_hits(text: str) -> list[Hit]:
    hits = []
    for m in _LEAN.finditer(text):
        s = m.start(2)
        if _LEAN_NOUN.match(text, s):
            continue
        prev = _prev_word(text, m.start(1)) + m.group(1)
        if prev in _LEAN_LITERAL_PREV or _prev_word(text, m.start(1)) in _LEAN_LITERAL_PREV:
            continue
        hits.append(Hit("기대다", m.group(2), _ctx(text, s, m.end()), s))
    # 제목·캡션처럼 '~에' 없이 쓴 꼴: "학생들이 기대는 근거 세 가지"
    for m in re.finditer(r"(?:이|가)\s*(기대는|기댄|기댈)\s+(?:서로|다른|근거|단서|곳|것|바)", text):
        hits.append(Hit("기대다", m.group(1), _ctx(text, m.start(1), m.end()), m.start(1)))
    return hits


# ── 건네다 (말 덩어리일 때만) ───────────────────────────────────────────
_HAND = re.compile(r"건네(?!받)(?:고|는|며|면|어|요|준|주|줄|기|지|야|었|왔)?|건넬|건넨|건넵|건넸")


def _hand_hits(text: str) -> list[Hit]:
    hits = []
    for m in _HAND.finditer(text):
        s, e = m.start(), m.end()
        before = text[max(0, s - 14):s]
        after = text[e:e + 14]
        speech_before = re.search(_SPEECH_OBJ + r"[을를도만]?\s*$", before) or \
            re.search(_SPEECH_OBJ + r"[을를도]\s*[가-힣]{0,6}\s*$", before)
        speech_after = re.match(r"\s*[‘'\"“「]?\s*(?:다음\s*)?" + _SPEECH_OBJ, after)
        ai_target = re.search(r"(?:AI|챗봇|모델|GPT|Claude|제미나이)\s*(?:에게|한테)\s*$", before)
        if speech_before or speech_after or ai_target:
            hits.append(Hit("건네다", m.group(0), _ctx(text, s, e), s))
        else:
            # 목적어가 안 보이면 애매함으로 표시 (물건일 수도)
            hits.append(Hit("건네다", m.group(0), _ctx(text, s, e), s, ambiguous=True))
    return hits


# ── 씨름 ─────────────────────────────────────────────────────────────
_WRESTLE = re.compile(r"씨름(?!\s*(?:경기|선수|대회|판|장|부|단))")


def _wrestle_hits(text: str) -> list[Hit]:
    return [Hit("씨름", m.group(0), _ctx(text, m.start(), m.end()), m.start())
            for m in _WRESTLE.finditer(text)]


# ── 새다 (정보·시간·주의가 샌다) ─────────────────────────────────────────
_LEAK = re.compile(
    r"샌다|샙니다|샜다|새어\s*나|새나가|새\s*나가"
    r"|(?:어디서|어디로|틈으로|밖으로|사이로|곳에서|데서)\s*(새(?:는|고|지|ㄴ|면))"
    r"|새는\s*(?:곳|지점|구멍|자리|틈|부분|데)"
)


# 물, 색소, 가스, 빛처럼 실제로 새는 것은 뺀다
_LEAK_LITERAL_PREV = re.compile(
    r"(?:물|빗물|색소|용액|액체|수액|즙|기름|혈액|피|가스|기체|공기|바람|빛|불빛|전류|냄새|소리|수분|내용물|세포질)[이가은는도]?\s*(?:[가-힣]+\s*)?$")


def _leak_hits(text: str) -> list[Hit]:
    return [Hit("새다", m.group(0), _ctx(text, m.start(), m.end()), m.start())
            for m in _LEAK.finditer(text) if not _LEAK_LITERAL_PREV.search(text[max(0, m.start() - 14):m.start()])]


# ── 발 딛다 (근거를 몸짓으로) ──────────────────────────────────────────
_STEP = re.compile(r"발\s*(?:을\s*)?딛(?:고|은|는|을)|발판(?:을|이|으로|삼)")


def _step_hits(text: str) -> list[Hit]:
    return [Hit("발딛다", m.group(0), _ctx(text, m.start(), m.end()), m.start())
            for m in _STEP.finditer(text)]


# ── D-16 평범한 말을 괜히 바꿔 쓴 낱말 ────────────────────────────────────
# 재보니: 비교하거나 확인했다는 뜻으로 쓴 꼴은 바로 고친다. 「키를 재다」처럼 실제로 재는
# 말은 일상어라 「확인」으로만 돌린다(보고서와 생기부에서는 측정하다로 쓴다).
_MEASURE = re.compile(r"(?<![가-힣])(?:재\s?보(?:니|면|았|고|아|기|자|는)|재\s?봤|재\s?봐|재어\s?(?:보|봤|봐))")
_MEASURE_PLAIN = re.compile(r"(?:[을를]|번씩|마다)\s+(재(?:어|고|는|며|면|서|도록|기)|잰|잴|쟀)(?![가-힣]*걸음)|(?<![가-힣])(잰)\s")
_COMPARE = re.compile(r"견(?:주어|줘|준(?!\s?형)|줄|줬|줍|줌|주었)|(?:와|과|에|을|를|서로|나란히)\s*견주(?:는|고|며|면|지|기|다|자)")
_DIVIDE = re.compile(r"(?<![가-힣])(?:가른|가를|가름(?!마)|가르(?:는|고|며|면|지|기|다|자)|가릅|갈랐|갈라\s?(?:놓|보|낸|내))")
_DIVIDE_LITERAL_PREV = re.compile(r"(?<![가-힣])(?:편|패|승부|승패|배|머리|가르마|물살|공기|바람|허공|하늘|어둠|물)[을를]?\s*$")
_POINT = re.compile(r"(?<![가-힣])(?:되|헛)?짚(?!신|더미|단|불|가리|풀|으로\s?(?:엮|만든))")
_POINT_LITERAL_PREV = re.compile(r"(?:손|손바닥|팔|팔꿈치|무릎|땅|바닥|벽|난간|책상|이마|맥|맥박|지팡이|목발|허리|발)(?:[을를]|으로|로|에)?\s*(?:손을\s*)?$")
_WHY = re.compile(r"까닭")
_ASK = re.compile(r"(?<![가-힣])물음(?!표)(?!에\s*(?:답하시오|답하세요|답해))")
_ASK_LITERAL_PREV = re.compile(r"(?:다음|아래|위)\s*$")
# 따지다: 검토하고 분석한다는 뜻만. 다투는 뜻(따지고 들다, 따져 묻다)과 굳은 말(따지고 보면)은 뺀다.
_WEIGH = re.compile(r"(?<![가-힣])따(?:져(?!\s?(?:묻|물))|졌|지(?:고(?!\s?(?:들|보면))|며|면|는|기|지|자|려|던|도록)|진|질|짐|집)")
# 비추어: 「~에 비추어」(빛을 비추는 것과 거울에 비추는 것은 뺀다)
_LIGHT = re.compile(r"(?<=에)\s+비(?:추어|춰)")
_LIGHT_LITERAL_PREV = re.compile(r"(?:거울|수면|물|유리|유리창|햇빛|햇볕|달빛|불빛|조명|등불|형광등|손전등|전등|화면)에$|빛[을를]?\s[^.]{0,10}에$")
# 엮다: 생각이나 활동을 잇는다는 뜻만. 끈과 책을 엮는 것은 뺀다. 「엮이다」는 확인으로 돌린다.
_WEAVE = re.compile(r"(?<![가-힣])엮(?!은이)(이|여)?")
_WEAVE_LITERAL_PREV = re.compile(r"(?:끈|실|줄|밧줄|새끼|볏?짚|대나무|갈대|왕골|버들|싸리|가지|덩굴|꽃|바구니|돗자리|그물|매듭|머리|머리카락|굴비|책|시집|문집|작품집|원고|글|작품|한\s?권)(?:[을를]|으로|로)?\s*$")
# ~하는 힘: 능력이라는 뜻만. 물리의 힘과 「힘을 주다, 힘이 들다」는 뺀다.
_POWER = re.compile(r"(?<![가-힣])([가-힣]*(?:하|읽|보|묻|버티|견디|이끄|만드|찾|짓|듣|쓰|배우|다루|바꾸|키우|꿰뚫|나누|세우|고치|가|살피|헤아리|내|막|풀)는|[가-힣]*[할볼을을]\s?)\s*힘(?=[을이과은도으,.」'\"\s]|$)(?!(?:[을이은도]\s?)(?:주|준|줘|빼|뺀|쓰|써|쓴|모으|모아|모은|합|보태|쏟|들|드|든|세|센|작용|받|가하))")
_POWER_LITERAL = re.compile(r"(?:작용|가|미는|지탱|추진|회전|반발|마찰|압축|저항|인장|결합|수축|이완)하는$|^(?:나|너|우리|이|그)는$|가하는$|(?:밀어|끌어|당겨|들어|뿜어)\s?(?:내|올리|보)는$")
_POWER_GROW = re.compile(r"[을이도]?\s*(?:기르|기른|길러|길렀|키우|키운|키워|키웠|갖|얻|생기|생겨|잃)")


def _swap_hits(text: str) -> list[Hit]:
    hits = [Hit("재다", m.group(0), _ctx(text, m.start(), m.end()), m.start()) for m in _MEASURE.finditer(text)]
    sure = {h.start for h in hits}
    for m in _MEASURE_PLAIN.finditer(text):
        s = m.start(1) if m.group(1) else m.start(2)
        if s not in sure:
            hits.append(Hit("재다", m.group(1) or m.group(2), _ctx(text, s, m.end()), s, ambiguous=True))
    for name, rx, lit in (("견주다", _COMPARE, None), ("가르다", _DIVIDE, _DIVIDE_LITERAL_PREV),
                          ("짚다", _POINT, _POINT_LITERAL_PREV), ("까닭", _WHY, None),
                          ("물음", _ASK, _ASK_LITERAL_PREV), ("따지다", _WEIGH, None),
                          ("비추어", _LIGHT, _LIGHT_LITERAL_PREV), ("엮다", _WEAVE, _WEAVE_LITERAL_PREV)):
        for m in rx.finditer(text):
            if lit and lit.search(text[max(0, m.start() - 16):m.start()]):
                continue
            hits.append(Hit(name, m.group(0).strip(), _ctx(text, m.start(), m.end()), m.start(),
                            ambiguous=name == "엮다" and bool(m.group(1))))
    for m in _POWER.finditer(text):
        verb = m.group(1).strip()
        if _POWER_LITERAL.search(verb):
            continue
        # 「생각할 힘」 꼴은 기르다, 갖다가 뒤따를 때만 능력이라는 뜻이다
        if not verb.endswith("는") and not _POWER_GROW.match(text[m.end():]):
            continue
        hits.append(Hit("~하는 힘", m.group(0).strip(), _ctx(text, m.start(), m.end()), m.start()))
    return hits


_FAMILIES = (_seat_hits, _door_hits, _road_hits, _lean_hits, _hand_hits, _wrestle_hits,
             _leak_hits, _step_hits, _swap_hits)


def find_hits(text: str, include_ambiguous: bool = True, community: bool = True) -> list[Hit]:
    """community=False면 함께 모은 제안(community/, 개인 폴더)을 빼고 기존 규칙만 쓴다."""
    hits: list[Hit] = []
    for fn in _FAMILIES:
        hits.extend(fn(text))
    # 같은 위치 중복 제거
    seen, out = set(), []
    for h in sorted(hits, key=lambda h: h.start):
        key = (h.family, h.start)
        if key in seen:
            continue
        seen.add(key)
        out.append(h)
    if community:
        try:
            from community import apply as _community_apply  # noqa: PLC0415
        except ImportError:
            _community_apply = None
        if _community_apply is not None:
            out = _community_apply(text, out)
    if not include_ambiguous:
        out = [h for h in out if not h.ambiguous]
    return out


def count_hits(text: str, include_ambiguous: bool = False) -> dict[str, int]:
    per: dict[str, int] = {}
    for h in find_hits(text, include_ambiguous=include_ambiguous):
        per[h.family] = per.get(h.family, 0) + 1
    return per


def main(argv: list[str]) -> int:
    try:
        from console import force_utf8_console  # noqa: PLC0415
        force_utf8_console()
    except ImportError:
        pass
    as_json = "--json" in argv
    author = "ai"
    rest: list[str] = []
    it = iter(a for a in argv if a != "--json")
    for a in it:
        if a == "--author":
            author = next(it, "ai")
        elif a.startswith("--author="):
            author = a.split("=", 1)[1]
        else:
            rest.append(a)
    human = author == "human"
    files = rest
    if not files:
        print(__doc__)
        return 3
    total = 0
    report = {}
    for f in files:
        try:
            text = open(f, encoding="utf-8").read()
        except OSError as e:
            print(f"파일을 열 수 없음: {f} ({e})", file=sys.stderr)
            return 3
        hits = find_hits(text)
        total += sum(1 for h in hits if not h.ambiguous)
        report[f] = [asdict(h) for h in hits]
        if not as_json and human:
            print(f"[D-15, D-16] {f}: 직접 쓴 글 — {len(hits)}건 모두 필자가 고른 말일 수 있음, 그대로 둔다")
            for h in hits:
                print(f"  (그대로 둔다) {h.family:4} 「{h.match}」  …{h.context}…")
        elif not as_json:
            sure = [h for h in hits if not h.ambiguous]
            amb = [h for h in hits if h.ambiguous]
            print(f"[D-15, D-16] {f}: 고칠 것 {len(sure)}건, 확인할 것 {len(amb)}건")
            for h in sure:
                to = f" → {h.fix}" if h.fix else ""
                print(f"  {h.family:4} 「{h.match}」{to}  …{h.context}…")
            for h in amb:
                to = f" → {h.fix}" if h.fix else ""
                print(f"  (확인) {h.family:4} 「{h.match}」{to}  …{h.context}…")
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    if human:
        return 0
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
