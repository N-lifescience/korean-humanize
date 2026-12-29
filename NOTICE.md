# 출처와 변경 사항

이 스킬의 윤문 지침, 진단 참조 자료와 Python 실행 도구는 [epoko77-ai/im-not-ai](https://github.com/epoko77-ai/im-not-ai)를 바탕으로 한다.

- 기준 커밋: [b37e0206d31fffd9149bf57168d4d62eb2086bee](https://github.com/epoko77-ai/im-not-ai/commit/b37e0206d31fffd9149bf57168d4d62eb2086bee)
- 원본 라이선스: MIT. 저작권과 라이선스 전문은 [LICENSE](LICENSE)에 포함했다.
- 원본에서 가져온 범위: Codex 윤문 절차, 공통 references 자료, Codex 실행에 필요한 Python scripts.
- 기존 Codex SKILL.md의 윤문 절차는 `references/humanize-workflow.md`로 옮기고 통합 스킬의 리소스 경로, 표시 이름과 가독성 요청의 적용 범위를 조정했다.
- 한국어 웹앱의 띄어쓰기, 의미 단위 줄바꿈, 가운데점 최소화, 반응형 배치와 화면 검증은 N-lifescience의 개인 규칙을 통합한 부분이다.
- `references/concise-korean.md`는 김정선의 『내 문장이 그렇게 이상한가요?』에 소개된 간결화의 관점과 사용자가 제공한 글쓰기 요령을 참고해 추가한 문맥 판단 지침이다. 적용 조건과 보존 기준, 예문을 새로 작성하고 진단, 윤문과 최종 검토 역할에서 읽도록 연결했다. 도서 정보와 자료 구분은 해당 참조 파일의 출처에 기록했다.
- D-15와 D-16 금지어, 여러 편 윤문 도구(`scripts/neon_polish.py`, `scripts/polish_compare.py`), 금지어 탐지기(`scripts/banned_metaphor.py`), 제안을 모으는 기능(`community/`, `scripts/community.py`, `scripts/propose.py`, `references/feedback.md`)은 N-lifescience가 더한 부분이다.
- 직접 쓴 글과 AI 초안을 나누는 기준(`references/author-voice.md`), 뜻과 말맛 검사(`scripts/voice_checks.py`), `--author` 옵션도 N-lifescience가 더한 부분이다.
- 외부 humanize-korean 스킬이나 특정 사용자의 전역 설정을 설치하지 않아도 이 저장소의 파일만으로 동작한다.

이 저장소는 해당 원본 커밋을 바탕으로 관리하는 별도 통합 스킬이다. 원본의 변경 사항을 자동으로 내려받지는 않는다.
