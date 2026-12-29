"""함께 모은 제안(community)이 탐지기에 들어가는지 본다. python3 -m unittest discover -s tests"""

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import banned_metaphor as B  # noqa: E402
import community as C  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures", "fix_proposal.json")
KEEP = os.path.join(ROOT, "tests", "fixtures", "keep_proposal.json")

# 기존 탐지기 결과(이 기능을 넣기 전에 뜬 값). 글자 그대로의 뜻 포함.
BASELINE = [
    ("교실 문을 열고 들어가 옆자리에 앉았다.", []),
    ("새로운 가능성의 문을 열었다.", [("문", "문을 열", 9, False)]),
    ("실험 결과를 견줘 보니 두 값이 달랐다.", [("견주다", "견줘", 7, False)]),
    ("혈압을 재고 기록했다.", [("재다", "재고", 4, True)]),
    ("온도를 재보니 30도였다.", [("재다", "재보니", 4, False)]),
    ("벽에 기대어 쉬었다.", []),
    ("친구의 의견에 기대어 결론을 내렸다.", [("기대다", "기대어", 8, False)]),
    ("그 까닭을 찾으려 했다.", [("까닭", "까닭", 2, False)]),
    ("다음 물음에 답하시오.", []),
    ("스스로 생각하는 힘을 길렀다.", [("~하는 힘", "생각하는 힘", 4, False)]),
    ("바닥을 짚고 일어났다.", []),
    ("문제의 핵심을 짚어 냈다.", [("짚다", "짚", 8, False)]),
    ("학생에게 따뜻한 말을 건넸다.", [("건네다", "건넸", 12, False)]),
    ("책을 엮어 문집을 만들었다.", []),
]


def load(path, **kw):
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    d.update(kw)
    return d


class Env(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.comm = os.path.join(self.tmp.name, "community")
        self.home = os.path.join(self.tmp.name, "home")
        os.makedirs(self.comm)
        self._old = {k: os.environ.get(k) for k in ("KOREAN_HUMANIZE_COMMUNITY", "KOREAN_HUMANIZE_HOME")}
        os.environ["KOREAN_HUMANIZE_COMMUNITY"] = self.comm
        os.environ["KOREAN_HUMANIZE_HOME"] = self.home
        C.reset_cache()

    def tearDown(self):
        for k, v in self._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        C.reset_cache()
        self.tmp.cleanup()

    def put(self, d, name, folder=None):
        folder = folder or self.comm
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, name), "w", encoding="utf-8") as fh:
            json.dump(d, fh, ensure_ascii=False)
        C.reset_cache()

    def hits(self, text, **kw):
        return [(h.family, h.match, h.start, h.ambiguous) for h in B.find_hits(text, **kw)]


class Baseline(Env):
    def test_empty_community_same_as_before(self):
        for text, want in BASELINE:
            self.assertEqual(self.hits(text), want, text)

    def test_missing_folder_same_as_before(self):
        os.environ["KOREAN_HUMANIZE_COMMUNITY"] = os.path.join(self.tmp.name, "없는 폴더")
        C.reset_cache()
        for text, want in BASELINE:
            self.assertEqual(self.hits(text), want, text)

    def test_unrelated_proposal_keeps_baseline(self):
        self.put(load(FIX, by="a"), "a.json")
        self.put(load(FIX, by="b"), "b.json")
        for text, want in BASELINE:
            self.assertEqual(self.hits(text), want, text)

    def test_broken_and_dot_underscore_files_skipped(self):
        with open(os.path.join(self.comm, "broken.json"), "w", encoding="utf-8") as fh:
            fh.write("{망가짐")
        with open(os.path.join(self.comm, "._a.json"), "w", encoding="utf-8") as fh:
            fh.write("\x00\x01")
        C.reset_cache()
        for text, want in BASELINE:
            self.assertEqual(self.hits(text), want, text)


class Fix(Env):
    TEXT = "결과를 톺아보니 차이가 컸다. 그래프를 톺아보면 알 수 있다."

    def test_one_person_is_candidate(self):
        self.put(load(FIX, by="a"), "a.json")
        hs = B.find_hits(self.TEXT)
        self.assertEqual([(h.family, h.match, h.ambiguous, h.fix) for h in hs],
                         [("함께: 톺아보니", "톺아보니", True, "살펴보니"),
                          ("함께: 톺아보니", "톺아보면", True, "살펴보면")])
        self.assertEqual(B.count_hits(self.TEXT), {})

    def test_two_people_adopted(self):
        self.put(load(FIX, by="a"), "a.json")
        self.put(load(FIX, by="b", find=["톺아보니"], to=["살펴보니"]), "b.json")
        hs = B.find_hits(self.TEXT)
        self.assertTrue(all(not h.ambiguous for h in hs))
        self.assertEqual(B.count_hits(self.TEXT), {"함께: 톺아보니": 2})

    def test_same_person_twice_still_candidate(self):
        self.put(load(FIX, by="a"), "a.json")
        self.put(load(FIX, by="A"), "b.json")
        self.assertTrue(all(h.ambiguous for h in B.find_hits(self.TEXT)))

    def test_adopted_flag(self):
        self.put(load(FIX, by="a", adopted=True), "a.json")
        self.assertTrue(all(not h.ambiguous for h in B.find_hits(self.TEXT)))

    def test_hangul_before_is_other_word(self):
        self.put(load(FIX, by="a", adopted=True), "a.json")
        self.assertEqual(B.find_hits("다시톺아보니 달랐다."), [])

    def test_not_phrase_blocks(self):
        self.put(load(FIX, by="a", adopted=True, find=["뜯어보니"], to=["살펴보니"],
                      bad="자료를 뜯어보니 달랐다.", good="자료를 살펴보니 달랐다.",
                      **{"not": ["포장을 뜯어보니"]}), "a.json")
        self.assertEqual(len(B.find_hits("자료를 뜯어보니 달랐다.")), 1)
        self.assertEqual(B.find_hits("상자 포장을 뜯어보니 책이 있었다."), [])

    def test_no_double_count_with_existing_rule(self):
        self.put(load(FIX, by="a", adopted=True, find=["견줘 보니"], to=["비교해 보니"],
                      bad="결과를 견줘 보니 달랐다.", good="결과를 비교해 보니 달랐다."), "a.json")
        hs = B.find_hits("실험 결과를 견줘 보니 두 값이 달랐다.")
        self.assertEqual([h.family for h in hs], ["견주다"])

    def test_mine_folder_always_adopted(self):
        self.put(load(FIX, by="me"), "m.json", os.path.join(self.home, "mine"))
        self.assertTrue(all(not h.ambiguous for h in B.find_hits(self.TEXT)))
        self.assertEqual(len(B.find_hits(self.TEXT)), 2)

    def test_community_false_ignores(self):
        self.put(load(FIX, by="a", adopted=True), "a.json")
        self.assertEqual(B.find_hits(self.TEXT, community=False), [])


class Keep(Env):
    TEXT = "혈압을 재고 기록했다."

    def test_adopted_keep_removes_hit(self):
        self.put(load(KEEP, by="a"), "a.json")
        self.put(load(KEEP, by="b"), "b.json")
        self.assertEqual(B.find_hits(self.TEXT), [])

    def test_candidate_keep_makes_ambiguous(self):
        self.put(load(KEEP, by="a"), "a.json")
        self.assertEqual(self.hits("새로운 가능성의 문을 열었다. 혈압을 재고 기록했다."),
                         [("문", "문을 열", 9, False), ("재다", "재고", 21, True)])

    def test_candidate_keep_on_sure_hit(self):
        self.put(load(KEEP, by="a", find=["의견에 기대어"], good="친구의 의견에 기대어 결론을 내렸다."), "a.json")
        self.assertEqual(self.hits("친구의 의견에 기대어 결론을 내렸다."), [("기대다", "기대어", 8, True)])

    def test_keep_only_covers_its_span(self):
        self.put(load(KEEP, by="a", adopted=True), "a.json")
        self.assertEqual(self.hits("혈압을 재고 온도를 재보니 30도였다."), [("재다", "재보니", 11, False)])


class FamilyCode(Env):
    def test_prepare_monolith_marks_community(self):
        import prepare_monolith_input as P
        self.put(load(FIX, by="a", adopted=True), "a.json")
        total, per = P.count_v26_tells("결과를 톺아보니 차이가 컸다.")
        self.assertIn("금지어(community 함께: 톺아보니)", per)


if __name__ == "__main__":
    unittest.main()
