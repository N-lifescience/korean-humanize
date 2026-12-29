# korean-humanize

AI가 쓴 한국어 글에서 AI 말투를 찾아 평범한 말로 고치는 Claude Code, Codex용 스킬입니다. 고등학교 교사가 생활기록부와 수업 자료를 윤문하며 만들었습니다.

**쓰는 분들이 찾은 표현이 모일수록 규칙이 나아집니다.** 규칙에 없는 AI 말투를 찾으면 AI가 먼저 왜 보내려는지와 보낼 내용을 보여 주고, 동의하신 경우에만 이 저장소에 제안(PR)을 보냅니다.

## 무엇을 고치나

| 고치기 전 | 고친 뒤 |
|---|---|
| 두 제품을 견줘보니 | 두 제품을 비교하니 |
| 한계를 짚고 | 한계를 지적하고 |
| 실패한 까닭을 찾는다 | 실패한 원인을 찾는다 |
| 이 결론은 표본 하나에 기대고 있다 | 이 결론은 표본 하나만 보고 내렸다 |

- 사실, 숫자, 인용, 말투는 그대로 둡니다. 고친 뒤에 원문과 비교해 달라진 곳을 검사합니다.
- 「특히」, 「이를 통해」처럼 여러 번 나오는 말은 고치지 않습니다. 반복은 AI 말투가 아닙니다.
- 「키를 재다」, 「교실 문을 열다」처럼 글자 그대로 쓴 말은 고치지 않습니다.
- 생활기록부처럼 여러 편의 글을 한꺼번에 고치고, 앞뒤 대조 화면을 만들 수 있습니다.
- 웹앱 문구의 띄어쓰기, 줄바꿈, 버튼 이름도 함께 다듬습니다.

## 설치

쓰고 있는 Claude Code나 Codex에 아래 문장을 그대로 붙여 넣으면 됩니다.

```text
https://github.com/N-lifescience/korean-humanize 를 내 스킬 폴더에 git clone으로 설치해 줘.
```

직접 설치하려면 다음 가운데 하나를 실행하면 됩니다. Git과 Python 3.9 이상이 필요합니다.

```bash
git clone https://github.com/N-lifescience/korean-humanize.git ~/.claude/skills/korean-humanize
```

```bash
git clone https://github.com/N-lifescience/korean-humanize.git ~/.codex/skills/korean-humanize
```

제안을 보내려면 GitHub 계정과 [GitHub CLI](https://cli.github.com)(`gh`) 로그인이 필요합니다. 없어도 윤문 기능은 똑같이 쓸 수 있습니다.

## 사용

```text
이 글에서 AI 말투만 고쳐 줘. 사실과 숫자는 그대로 둬.
```

```text
이 폴더의 생기부 초안을 한 편씩 윤문하고 앞뒤 대조 화면을 만들어 줘.
```

```text
이 웹앱의 한국어 문구와 줄바꿈을 다듬어 줘.
```

## 학생 글을 고칠 때

윤문할 글은 사용 중인 AI 회사의 서버로 전송됩니다. 이름, 학번, 학교 이름을 먼저 지우고, 학교와 교육청의 생성형 AI 지침을 확인한 뒤 쓰세요. 고친 글의 내용은 선생님이 직접 읽고 확인해야 합니다.

## 함께 규칙 키우기

1. 윤문이 끝나면 AI가 규칙에 없는 표현이나 잘못 고친 말이 있었는지 확인합니다.
2. 그런 표현이 있으면 **왜 보내려는지와 보낼 내용 전문**을 보여 주고 동의하시는지 묻습니다. 매번 새로 묻습니다.
3. 동의하시면 이 저장소에 PR을 보냅니다. 동의하지 않으시면 아무것도 보내지 않습니다. 내 컴퓨터에만 적용하거나, 앞으로 묻지 않게 할 수도 있습니다.
4. 만든 사람이 읽고 승인하면 규칙에 들어갑니다. 한 분이 제안한 말은 「확인할 것」으로, 두 분 이상이 제안한 말은 「고칠 것」으로 표시됩니다.
5. 다음에 스킬을 쓸 때 새 규칙이 있으면 받을지 묻습니다.

**보내는 것:** 어색한 낱말, 바꿀 말, 새로 지은 예문, 짧은 이유, GitHub 아이디

**보내지 않는 것:** 윤문한 글과 그 글이 든 파일, 이름, 학교

예문이 원문과 10자 이상 겹치거나 이름, 학교, 긴 숫자가 들어 있으면 보내기 전에 멈춥니다. 제안은 누구나 볼 수 있고, 닫은 뒤에도 기록이 남습니다. 자세한 절차는 [찾은 표현을 제안으로 보내기](references/feedback.md)에 있습니다.

## 구성

```text
SKILL.md                          실행 범위와 규칙
community/                        쓰는 분들이 보내 준 표현
references/feedback.md            동의를 묻고 제안을 보내는 차례
references/batch-polish.md        여러 편 윤문과 앞뒤 대조
references/humanize-workflow.md   글 한 편을 윤문하는 차례
references/ai-tell-taxonomy.md    AI 말투 분류표
references/web-layout.md          한국어 웹 화면 기준
scripts/propose.py                제안 미리 보기와 보내기, 새 규칙 받기
scripts/banned_metaphor.py        금지어 찾기
scripts/polish_compare.py         앞뒤 대조 화면 만들기
```

## 출처

윤문 엔진은 [epoko77-ai/im-not-ai](https://github.com/epoko77-ai/im-not-ai)를 바탕으로 만들었습니다. 간결한 문장 검토는 김정선의 『내 문장이 그렇게 이상한가요?』에서 소개하는 관점을 참고했습니다. 원본 커밋과 바꾼 범위는 [NOTICE.md](NOTICE.md), 이용 조건(MIT)은 [LICENSE](LICENSE)에 있습니다.
