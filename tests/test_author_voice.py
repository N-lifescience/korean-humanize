"""사람이 직접 쓴 글 모드와 뜻과 말맛 검사(voice_checks)를 본다.

python3 -m unittest discover -s tests

시험 문장은 모두 이 파일을 위해 새로 지은 것이다(남의 원고, 사람 이름, 학교 이름 없음).
"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import banned_metaphor as B  # noqa: E402
import prepare_monolith_input as P  # noqa: E402
import reassemble_chunks as R  # noqa: E402
import verify_gates as G  # noqa: E402
import voice_checks as V  # noqa: E402


def kinds(shifts, gate=None):
    return [s.kind for s in shifts if gate is None or s.gate == gate]


def _quiet(fn, *a, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        code = fn(*a, **kw)
    return code, buf.getvalue()


class NegationContrast(unittest.TestCase):
    def test_exclusion_to_addition(self):
        b = "이 실험의 목적은 답을 외우는 것이 아니라 원리를 설명하는 것입니다."
        a = "이 실험의 목적은 답을 외우는 데 그치지 않고 원리를 설명하는 것입니다."
        for author in ("ai", "human"):
            s = V.find_shifts(b, a, author=author)
            self.assertEqual(kinds(s, gate=True), ["부정 대비"], author)

    def test_addition_to_exclusion(self):
        b = "그 가게는 빵을 굽는 데 그치지 않고 이웃에게 나눠 주었다."
        a = "그 가게는 빵을 굽기만 한 것이 아니라 이웃에게 나눠 주었다."
        self.assertIn("부정 대비", kinds(V.find_shifts(b, a)))

    def test_neoseo_is_addition(self):
        b = "운동장에서 공을 차는 것이 아니라 공을 고치는 시간이었다."
        a = "운동장에서 공을 차는 것을 넘어 공을 고치는 시간이었다."
        self.assertIn("부정 대비", kinds(V.find_shifts(b, a)))

    def test_manina_not_exclusion(self):
        # 「만이 아니라」, 「뿐 아니라」 속의 「아니라」는 배제가 아니다
        b = "학생만이 아니라 교사도 함께 배웁니다."
        a = "학생뿐 아니라 교사도 함께 배웁니다."
        self.assertEqual(kinds(V.find_shifts(b, a, author="human")), [])

    def test_unchanged_exclusion(self):
        b = "숙제를 내주는 것이 아니라 함께 푸는 것이 중요합니다."
        a = "숙제를 내주기보다 함께 푸는 것이 중요합니다."
        self.assertNotIn("부정 대비", kinds(V.find_shifts(b, a)))


class OrderWords(unittest.TestCase):
    def test_ordinal_to_time(self):
        b = "화분을 고를 때 볼 것은 둘인데, 첫 번째는 햇빛이고 두 번째는 물 빠짐입니다."
        a = "화분을 고를 때는 먼저 햇빛을 보고, 그다음 물 빠짐을 봅니다."
        for author in ("ai", "human"):
            self.assertEqual(kinds(V.find_shifts(b, a, author=author), gate=True),
                             ["순서 말"], author)

    def test_cheotjjae_comma_to_neun_is_fine(self):
        b = "첫째, 물을 자주 갈아 줍니다."
        a = "첫째는 물을 자주 갈아 주는 것입니다."
        self.assertEqual(kinds(V.find_shifts(b, a, author="human")), [])

    def test_hana_dareun_hana(self):
        b = "방법은 두 가지다. 하나는 미리 읽는 것이고 다른 하나는 나중에 묻는 것이다."
        a = "방법은 두 가지다. 처음에는 미리 읽고 이어서 묻는다."
        self.assertIn("순서 말", kinds(V.find_shifts(b, a)))


class SplitSentence(unittest.TestCase):
    def test_change_in_second_piece(self):
        # 한 문장이 둘로 나뉘고, 시간 말은 뒤 조각에 들어간 경우
        b = "첫 번째 단계는 씨앗을 고르는 것이고 두 번째 단계는 흙을 고르는 것이다."
        a = "씨앗을 고르는 것이 첫 단계다. 그다음에는 흙을 고른다."
        self.assertIn("순서 말", kinds(V.find_shifts(b, a)))

    def test_split_with_negation_kept(self):
        b = "그날은 비가 와서 운동장에 나가지 않았고 교실에서 책을 읽었다."
        a = "그날은 비가 와서 운동장에 나가지 않았다. 교실에서 책을 읽었다."
        self.assertEqual(kinds(V.find_shifts(b, a, author="human")), [])


class NegationLost(unittest.TestCase):
    def test_lost_is_report_only(self):
        b = "그는 그날 아무 말도 하지 않았다."
        a = "그는 그날 침묵했다."
        s = V.find_shifts(b, a, author="human")
        self.assertEqual(kinds(s), ["부정 사라짐"])
        self.assertFalse(s[0].gate)

    def test_daesin_is_fine(self):
        b = "그는 그날 아무 말도 하지 않았다."
        a = "그는 그날 말 대신 고개만 끄덕였다."
        self.assertEqual(kinds(V.find_shifts(b, a)), [])


class Quotes(unittest.TestCase):
    B = "이 현상을 사람들은 착시라고 부른다."
    A = "이 현상을 사람들은 ‘착시’라고 부른다."

    def test_new_quote_human_gates(self):
        s = [x for x in V.find_shifts(self.B, self.A, author="human") if x.kind == "따옴표"]
        self.assertEqual(len(s), 1)
        self.assertTrue(s[0].gate)
        self.assertIn("착시", s[0].detail)

    def test_new_quote_ai_reports(self):
        s = [x for x in V.find_shifts(self.B, self.A, author="ai") if x.kind == "따옴표"]
        self.assertEqual(len(s), 1)
        self.assertFalse(s[0].gate)

    def test_same_quotes(self):
        self.assertEqual(kinds(V.find_shifts(self.A, self.A, author="human")), [])

    def test_apostrophe_is_not_quote(self):
        b = "그 노래 제목은 don't stop이었다."
        a = "그 노래 제목은 don't stop이었다고 한다."
        self.assertNotIn("따옴표", kinds(V.find_shifts(b, a, author="human")))


class EnDash(unittest.TestCase):
    def test_en_dash_lost(self):
        b = "오늘은 산–염기 반응을 관찰했다."
        a = "오늘은 산 염기 반응을 관찰했다."
        for author in ("ai", "human"):
            s = [x for x in V.find_shifts(b, a, author=author) if x.kind == "이음 부호"]
            self.assertEqual(len(s), 1, author)
            self.assertTrue(s[0].gate)
            self.assertIn("산–염기", s[0].detail)

    def test_em_dash_ignored(self):
        b = "결과는 — 놀랍게도 — 같았다."
        a = "결과는 놀랍게도 같았다."
        self.assertNotIn("이음 부호", kinds(V.find_shifts(b, a)))


class MetaphorAndApprox(unittest.TestCase):
    def test_metaphor_lost_human_only(self):
        b = "나는 친구의 조언에 기대어 계획을 세웠다."
        a = "나는 친구의 조언을 참고해 계획을 세웠다."
        self.assertEqual(kinds(V.find_shifts(b, a, author="human"), gate=True), ["비유와 낱말"])
        self.assertNotIn("비유와 낱말", kinds(V.find_shifts(b, a, author="ai")))

    def test_metaphor_kept(self):
        b = "나는 친구의 조언에 기대어 계획을 세웠다."
        a = "나는 그때 친구의 조언에 기대어 계획을 세웠다."
        self.assertEqual(kinds(V.find_shifts(b, a, author="human")), [])

    def test_idiom_jari_counts_as_author_word(self):
        # 「자리를 내주다」는 확인으로 돌렸지만, 사람 글에서 사라지면 알린다
        b = "종이 사전은 결국 휴대폰에 자리를 내주었다."
        a = "종이 사전은 결국 휴대폰으로 바뀌었다."
        self.assertIn("비유와 낱말", kinds(V.find_shifts(b, a, author="human")))

    def test_approx_lost_human_only(self):
        b = "결국 하루를 통째로 숙제에 쓴 셈이다."
        a = "결국 하루를 통째로 숙제에 썼다."
        self.assertEqual(kinds(V.find_shifts(b, a, author="human"), gate=True), ["어림말"])
        self.assertEqual(kinds(V.find_shifts(b, a, author="ai")), [])

    def test_approx_kept(self):
        b = "결국 하루를 통째로 숙제에 쓴 셈입니다."
        a = "결국 하루를 몽땅 숙제에 쓴 셈입니다."
        self.assertEqual(kinds(V.find_shifts(b, a, author="human")), [])

    def test_bad_author(self):
        with self.assertRaises(ValueError):
            V.find_shifts("가.", "가.", author="robot")


class VoiceCli(unittest.TestCase):
    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            bp, ap = os.path.join(d, "b.txt"), os.path.join(d, "a.txt")
            with open(bp, "w", encoding="utf-8") as f:
                f.write("결국 하루를 통째로 숙제에 쓴 셈이다.")
            with open(ap, "w", encoding="utf-8") as f:
                f.write("결국 하루를 통째로 숙제에 썼다.")
            self.assertEqual(_quiet(V.main, ["--before", bp, "--after", ap])[0], 0)
            code, out = _quiet(V.main, ["--before", bp, "--after", ap, "--author", "human", "--json"])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)["shifts"][0]["kind"], "어림말")
            missing = os.path.join(d, "없음.txt")
            self.assertEqual(_quiet(V.main, ["--before", missing, "--after", ap])[0], 3)


def _gate(before, after, *extra):
    with tempfile.TemporaryDirectory() as d:
        bp, ap = os.path.join(d, "b.txt"), os.path.join(d, "a.txt")
        with open(bp, "w", encoding="utf-8") as f:
            f.write(before)
        with open(ap, "w", encoding="utf-8") as f:
            f.write(after)
        code, out = _quiet(G.main, ["--before", bp, "--after", ap, "--json", *extra])
    report = json.loads(out[out.index("\n{") + 1:])
    return code, report, out


BODY = (
    "아침에 화분에 물을 주었다. 오후에는 도서관에서 책을 두 권 빌렸다. "
    "저녁에는 동생과 함께 산책을 했다. "
)


class VerifyGatesAuthor(unittest.TestCase):
    def test_default_p6_remaining_unchanged(self):
        text = "나는 친구의 조언에 기대어 계획을 세웠다. " + BODY
        code, rep, out = _gate(text, text)
        self.assertEqual(rep["author"], "ai")
        self.assertEqual(rep["d15_banned_metaphor"]["verdict"], "FAIL — 잔존")
        self.assertEqual(code, 1)
        self.assertIn("[P7 뜻과 말맛]", out)
        self.assertEqual(rep["voice_shifts"], [])

    def test_default_p6_injected_unchanged(self):
        before = BODY
        after = BODY + "새로운 가능성의 문을 열었다."
        code, rep, _ = _gate(before, after)
        self.assertEqual(rep["d15_banned_metaphor"]["verdict"], "FAIL — 주입(원문보다 늘어남)")
        self.assertEqual(code, 1)

    def test_human_p6_remaining_is_report_only(self):
        text = "나는 친구의 조언에 기대어 계획을 세웠다. " + BODY
        code, rep, out = _gate(text, text, "--author", "human")
        self.assertEqual(rep["author"], "human")
        self.assertTrue(rep["d15_banned_metaphor"]["verdict"].startswith("OK"))
        self.assertIn("그대로 둔 말", out)
        self.assertEqual(code, 0)

    def test_human_p6_injected_warns(self):
        before = "나는 친구의 조언에 기대어 계획을 세웠다. " + BODY
        after = before + "새로운 가능성의 문을 열었다."
        code, rep, _ = _gate(before, after, "--author", "human")
        self.assertEqual(rep["d15_banned_metaphor"]["injected"], {"문": 1})
        self.assertEqual(code, 1)

    def test_human_p7_gates(self):
        before = BODY + "결국 하루를 통째로 숙제에 쓴 셈이다."
        after = BODY + "결국 하루를 통째로 숙제에 썼다."
        code_ai, rep_ai, _ = _gate(before, after)
        code_h, rep_h, _ = _gate(before, after, "--author", "human")
        self.assertEqual(rep_ai["voice_shifts"], [])
        self.assertEqual([s["kind"] for s in rep_h["voice_shifts"]], ["어림말"])
        self.assertEqual(code_h, 1)
        self.assertEqual(code_ai, 0)


class HedgeForms(unittest.TestCase):
    def test_formal_and_polite(self):
        for s in ("내일은 비가 올 것 같습니다.", "내일은 비가 올 것 같아요.",
                  "비가 올 것 같은 하늘이다.", "결과가 좋을 것으로 기대됩니다.",
                  "원인은 습도로 추정됩니다.", "결과는 달리 해석됩니다.",
                  "피해가 우려됩니다.", "곧 끝날 듯합니다.", "곧 끝날 듯해요.",
                  "값이 오를 것으로 예상됩니다.", "수요가 늘 것으로 전망됩니다.",
                  "누구나 할 수 있어요.", "그때는 더 잘할 수 있었다.",
                  "그때는 더 잘할 수 있었습니다.", "그게 답일지도 모른다.",
                  "그게 답일지도 모릅니다."):
            self.assertGreaterEqual(G.count_modality(s)[1], 1, s)

    def test_sem_is_not_hedge(self):
        self.assertEqual(G.count_modality("결국 하루를 다 쓴 셈이다.")[1], 0)


class JariIdiom(unittest.TestCase):
    def test_naejuda_ambiguous(self):
        for s in ("종이 사전은 휴대폰에 자리를 내주었다.", "새 방식에 자리를 내줄 때가 됐다.",
                  "옛 제도가 자리를 내어 주었다."):
            hits = [h for h in B.find_hits(s, community=False) if h.family == "자리"]
            self.assertEqual(len(hits), 1, s)
            self.assertTrue(hits[0].ambiguous, s)

    def test_other_jari_still_sure(self):
        hits = [h for h in B.find_hits("토론에서 그 생각이 중요한 자리를 차지했다.", community=False)
                if h.family == "자리"]
        self.assertEqual(len(hits), 1)
        self.assertFalse(hits[0].ambiguous)

    def test_cli_author_human_exit_zero(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.txt")
            with open(p, "w", encoding="utf-8") as f:
                f.write("새로운 가능성의 문을 열었다.")
            self.assertEqual(_quiet(B.main, [p])[0], 1)
            code, out = _quiet(B.main, [p, "--author", "human"])
            self.assertEqual(code, 0)
            self.assertIn("필자가 고른 말일 수 있음, 그대로 둔다", out)


HUMAN_TEXT = (
    "나는 친구의 조언에 기대어 계획을 세웠다. 새로운 가능성의 문을 열었다. "
    "그 생각이 토론에서 중요한 자리를 차지했다. 실험 결과를 견줘 보니 두 값이 달랐다. "
    + BODY
)


class PrepareAuthor(unittest.TestCase):
    def _run(self, *extra):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        with open(os.path.join(d.name, "01_input.txt"), "w", encoding="utf-8") as f:
            f.write(HUMAN_TEXT)
        code, _ = _quiet(P.main, ["--run-dir", d.name, "--genre", "column", *extra])
        self.assertEqual(code, 0)
        with open(os.path.join(d.name, "01_input_with_metrics.txt"), encoding="utf-8") as f:
            combined = f.read()
        with open(os.path.join(d.name, "00_metrics.json"), encoding="utf-8") as f:
            metrics = json.load(f)
        return combined, metrics

    def test_human_block_and_route(self):
        combined, metrics = self._run("--author", "human")
        self.assertTrue(combined.startswith("[글쓴이] 사람이 직접 쓴 글\n"))
        self.assertIn("references/author-voice.md를 먼저 읽고", combined)
        self.assertIn("[글쓴이 끝]", combined)
        self.assertEqual(metrics["author"], "human")
        self.assertEqual(metrics["route_hint"], "light")
        self.assertIn("직접 쓴 글", metrics["route_reason"])

    def test_default_no_block(self):
        combined, metrics = self._run()
        self.assertNotIn("[글쓴이]", combined)
        self.assertEqual(metrics["author"], "ai")
        self.assertNotIn("직접 쓴 글", metrics["route_reason"])

    def test_route_hint_banned_not_counted(self):
        base = {"metrics": {}, "v2_metrics": {}, "char_count": 300,
                "risk_band": "low", "_text": HUMAN_TEXT}
        ai = P.compute_route_hint(dict(base))
        human = P.compute_route_hint(dict(base), author="human")
        self.assertGreater(ai["route_signals"]["lexical_tell_count"],
                           human["route_signals"]["lexical_tell_count"])
        self.assertEqual(human["route_hint"], "light")

    def test_human_long_text_still_heavy(self):
        base = {"metrics": {}, "v2_metrics": {}, "char_count": 20000, "risk_band": "low"}
        self.assertEqual(P.compute_route_hint(base, author="human")["route_hint"], "heavy")

    def test_chunk_mode_block_per_chunk_and_reassemble(self):
        text = "# 첫 장\n\n" + HUMAN_TEXT + "\n\n# 둘째 장\n\n" + BODY + "\n"
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "01_input.txt"), "w", encoding="utf-8") as f:
                f.write(text)
            code, _ = _quiet(P.main, ["--run-dir", d, "--chunk", "--author", "human"])
            self.assertEqual(code, 0)
            with open(os.path.join(d, "chunk_manifest.json"), encoding="utf-8") as f:
                man = json.load(f)
            self.assertEqual(man["author"], "human")
            body = [c for c in man["chunks"] if not c["passthrough"]]
            self.assertGreaterEqual(len(body), 2)
            with open(os.path.join(d, "01_input.txt"), encoding="utf-8") as f:
                src = f.read()
            for c in body:
                with open(os.path.join(d, c["input_file"]), encoding="utf-8") as f:
                    self.assertTrue(f.read().startswith("[글쓴이] 사람이 직접 쓴 글\n"))
                # 윤문 결과 파일에 원문 조각을 그대로 두고 재조립해 본다
                with open(os.path.join(d, c["rewritten_file"]), "w", encoding="utf-8") as f:
                    f.write(src[c["start"]:c["end"]])
            code, _ = _quiet(R.main, ["--run-dir", d])
            self.assertEqual(code, 0)
            with open(os.path.join(d, "03_reassembled.md"), encoding="utf-8") as f:
                out = f.read()
            self.assertNotIn("[글쓴이]", out)
            self.assertEqual(out, src)


class ReviewFixes(unittest.TestCase):
    """검토하며 더한 경우"""

    def test_jalmot_is_not_negation(self):
        from voice_checks import find_shifts
        got = find_shifts("화분에 물을 잘못 주었다.", "화분에 물을 많이 주었다.")
        self.assertEqual([x.kind for x in got], [])

    def test_anigo_is_exclusion(self):
        from voice_checks import find_shifts
        got = find_shifts("청소는 버리는 일이 아니고 고르는 일이다.",
                          "청소는 버리는 데 그치지 않고 고르는 일이다.")
        self.assertEqual([(x.kind, x.gate) for x in got], [("부정 대비", True)])


if __name__ == "__main__":
    unittest.main()
