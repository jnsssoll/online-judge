import json
import os

import requests

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-latest")
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["정답", "부분정답", "오답", "채점불가"]},
        "score": {"type": "integer"},
        "correctness_check": {"type": "string"},
        "strengths": {"type": "array", "items": {"type": "string"}},
        "improvements": {"type": "array", "items": {"type": "string"}},
        "style_feedback": {"type": "string"},
    },
    "required": ["verdict", "score", "correctness_check", "strengths", "improvements", "style_feedback"],
}


def build_prompt(problem, code, max_score):
    return f"""당신은 한국 고등학교 정보 교사를 돕는 프로그래밍 채점 보조원입니다.
학생이 제출한 파이썬 코드를 문제 요구사항에 맞춰 신중하게 "코드 트레이싱"(직접 손으로 읽으며 실행 순서를 따라가는 방식) 하여 채점하세요.
실제로 코드를 실행할 수는 없으니, 논리적으로 입력값을 대입해가며 출력이 맞는지 검증하세요.

[문제 제목]
{problem.title}

[문제 설명]
{problem.description}

[예시 입력]
{problem.sample_input or "(없음)"}

[예시 출력]
{problem.sample_output or "(없음)"}

[채점 기준 - 교사 지정, 참고용]
{problem.rubric or "(별도 기준 없음. 정확성과 코드 품질을 均衡있게 반영하세요)"}

[모범답안 - 교사 참고용, 학생에게 직접 공개되지 않음. 채점 참고 자료로만 사용]
{problem.model_answer or "(제공되지 않음)"}

[학생 제출 코드]
```python
{code}
```

채점 지침:
- score는 0~{max_score} 사이의 정수로, 정확성(로직/출력 일치)을 가장 크게 반영하고 코드 품질(가독성, 예외 처리 등)은 보조적으로 반영하세요.
- verdict는 "정답"(요구사항 완전 충족), "부분정답"(로직 일부만 맞거나 엣지케이스 누락), "오답"(요구사항을 충족 못함), "채점불가"(코드가 비어있거나 문제와 무관) 중 하나입니다.
- correctness_check에는 코드를 어떻게 트레이싱했는지, 예시 입력을 대입했을 때 어떤 출력이 나오는지 구체적으로 설명하세요.
- strengths, improvements는 학생이 이해하기 쉬운 한국어 문장 리스트로, 각각 1~4개 항목으로 작성하세요.
- style_feedback에는 변수명, 구조, 주석 등 코드 스타일에 대한 간단한 조언을 담으세요.
- 학생에게 직접 말하듯 다정하지만 명확한 톤으로 작성하세요.
"""


def grade_submission(problem, code):
    """Gemini API를 호출하여 학생 코드를 채점합니다.
    반환값: dict (verdict, score, correctness_check, strengths, improvements, style_feedback)
    실패 시 verdict='채점오류'와 함께 에러 메시지를 담아 반환합니다.
    """
    if not GEMINI_API_KEY:
        return {
            "verdict": "채점오류",
            "score": None,
            "correctness_check": "",
            "strengths": [],
            "improvements": [],
            "style_feedback": "",
            "error": "GEMINI_API_KEY가 설정되지 않았습니다. 서버 환경변수를 확인하세요.",
        }

    prompt = build_prompt(problem, code, problem.max_score or 100)

    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
            "temperature": 0.2,
        },
    }

    try:
        resp = requests.post(
            GEMINI_URL,
            headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY},
            json=payload,
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)

        score = parsed.get("score")
        max_s = problem.max_score or 100
        if isinstance(score, (int, float)):
            score = max(0, min(int(score), max_s))

        return {
            "verdict": parsed.get("verdict", "채점불가"),
            "score": score,
            "correctness_check": parsed.get("correctness_check", ""),
            "strengths": parsed.get("strengths", []),
            "improvements": parsed.get("improvements", []),
            "style_feedback": parsed.get("style_feedback", ""),
            "raw": json.dumps(parsed, ensure_ascii=False),
        }
    except requests.exceptions.RequestException as e:
        return {
            "verdict": "채점오류",
            "score": None,
            "correctness_check": "",
            "strengths": [],
            "improvements": [],
            "style_feedback": "",
            "error": f"Gemini API 요청 실패: {e}",
        }
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        return {
            "verdict": "채점오류",
            "score": None,
            "correctness_check": "",
            "strengths": [],
            "improvements": [],
            "style_feedback": "",
            "error": f"Gemini 응답 파싱 실패: {e}",
        }
