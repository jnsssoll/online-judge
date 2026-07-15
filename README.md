# 코드채점 - 고등학교 정보 수업용 온라인저지

Gemini API가 학생의 Python 코드를 읽고 채점(정답/부분정답/오답 + 점수 + 피드백)해주는
수행평가용 웹앱입니다. codeup.kr처럼 코드를 서버에서 직접 실행하지 않고,
AI가 코드를 트레이싱하며 채점하는 방식이라 별도의 실행 샌드박스 없이 안전하게 운영할 수 있습니다.

## 주요 기능

- **교사**: 학급 생성(참여 코드 자동 발급) → 문제 출제(모범답안/채점기준 선택 입력) → 학급에 문제 배정
- **학생**: 참여 코드로 가입 → 문제 목록 확인 → 코드 제출 → Gemini AI 채점 결과(점수/잘한 점/개선점/스타일 피드백) 즉시 확인
- **교사**: 학급별 성적표 한눈에 보기, AI 채점 점수 수동 수정(오버라이드), CSV로 성적 내보내기(엑셀 호환)

## 로컬에서 실행하기

```bash
# 1. 패키지 설치
pip install -r requirements.txt

# 2. 환경변수 설정
cp .env.example .env
# .env 파일을 열어 GEMINI_API_KEY 입력 (https://aistudio.google.com/apikey 에서 발급)

# 3. 서버 실행
python app.py
# http://localhost:5000 접속

# 4. 교사 계정 생성 (최초 1회, 별도 터미널에서)
python create_teacher.py kimteacher mypassword123 "김정보"
```

교사 계정으로 로그인 → 학급 생성 → 문제 출제 → 참여 코드를 학생들에게 공유하면 됩니다.

## Render에 무료로 배포하기

1. 이 코드를 GitHub 저장소에 올립니다.
2. [Render](https://render.com)에 가입 후 "New +" → "Blueprint"를 선택하고 저장소를 연결합니다.
   (`render.yaml`이 이미 포함되어 있어 웹서비스 + 무료 PostgreSQL DB가 자동으로 구성됩니다.)
3. 배포 중 `GEMINI_API_KEY` 환경변수를 입력하라는 항목이 나오면 Google AI Studio에서 발급받은 키를 입력합니다.
4. 배포가 끝나면 Render 대시보드의 **Shell** 탭에서 아래 명령으로 교사 계정을 만듭니다.
   ```
   python create_teacher.py kimteacher mypassword123 "김정보"
   ```
5. 발급된 주소(`https://your-app.onrender.com`)로 접속해 로그인하면 끝입니다.

### 무료 플랜 관련 참고사항

- Render 무료 웹서비스는 일정 시간 요청이 없으면 슬립 모드로 전환되어, 다음 접속 시 첫 로딩이
  느릴 수 있습니다(약 30초~1분). 수행평가 시간에는 미리 한 번 접속해 깨워두는 것을 추천합니다.
- 무료 웹서비스는 파일 시스템이 재배포 시 초기화되므로, 반드시 `render.yaml`에 포함된 무료
  PostgreSQL DB(`DATABASE_URL`)를 사용해야 학생 데이터와 제출 기록이 유지됩니다. (별도 설정 없이
  Blueprint 배포 시 자동 연결됩니다.)
- Gemini API는 무료 등급에도 분당/일일 요청 한도가 있습니다. 한 학급 전체가 동시에 제출하면
  지연되거나 일부 요청이 실패할 수 있으니, 수행평가 시 제출 시간을 다소 여유 있게 안내하는 것을
  권장합니다.

## 폴더 구조

```
app.py              # Flask 라우트 (로그인, 교사/학생 대시보드, 제출/채점)
models.py           # DB 모델 (User, ClassRoom, Problem, ProblemAssignment, Submission)
gemini_grader.py     # Gemini API 호출 및 채점 프롬프트
create_teacher.py    # 교사 계정 생성 CLI
templates/           # 화면 (Jinja2)
static/style.css     # 디자인
render.yaml          # Render 배포 설정 (Blueprint)
```

## 채점 방식에 대한 안내 (교사용)

Gemini는 코드를 **직접 실행하지 않고 읽어서(트레이싱)** 채점합니다. 대부분의 간단한 로직 문제에서는
정확하지만, 복잡한 알고리즘이나 미묘한 엣지케이스에서는 실제 실행 결과와 다를 수 있습니다. 따라서:

- 문제 출제 시 **모범답안**과 **채점 기준**을 함께 입력하면 채점 정확도가 크게 올라갑니다.
- 모든 제출은 "채점 현황" 페이지에서 교사가 점수를 확인하고 필요시 직접 수정(오버라이드)할 수 있습니다.
  수행평가 등 공식 성적에 반영하기 전에는 AI 채점 결과를 검수하는 것을 권장합니다.

## 다음에 추가하면 좋을 기능 (선택)

- 문제별 제출 횟수 제한
- 학생 코드 유사도(표절) 검사
- 문제 마감 기한 알림
