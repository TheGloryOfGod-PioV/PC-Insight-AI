# PC Insight AI

두 PC의 실제 부품을 채팅에서 비교하고, 선택한 구성을 수량과 단가가 있는 견적으로 저장하는 Python 웹 앱입니다. Windows에서는 사용자가 허용하면 이 PC의 사양을 읽을 수 있습니다. 온라인 배포 시에는 호스트 장치 수집을 비활성화해야 합니다.

## 실행 방법

Python 3.12 이상에서 압축을 풀고 launcher.py가 있는 폴더를 엽니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe launcher.py --open
```

다음부터 Windows에서는 start-web.cmd로 시작합니다. 기본 접속 주소는 http://127.0.0.1:8765/ 입니다. 포트가 사용 중이면 `--port 8766`을 추가합니다. 수집 기능을 끄려면 `--no-hardware`를 추가합니다. macOS와 Linux는 .venv/bin/python을 사용합니다.

## 예시로 확인하기

1. 설정의 AI 항목에서 본인의 OpenAI API 키를 등록합니다. API 호출 요금이 발생할 수 있습니다. 이 저장소에는 키가 포함되어 있지 않습니다.
2. AI 상담에서 ‘예시 PC 두 대 비교’를 누른 뒤 ‘아니 실제 부품명으로’라고 요청합니다.
3. 원하는 구성 아래 ‘견적으로 열기’를 누릅니다. 이미 비교 구성이 있으면 변경 내용을 확인한 뒤 적용합니다.
4. 수량과 개당 가격을 입력하고 ‘견적 저장’을 누릅니다. 입력한 가격만 합계에 들어갑니다.
5. ‘분석·비교’에서 저장한 견적을 선택합니다. 테스트 가격이나 성능 등급은 실제 판매가와 실측 프레임을 의미하지 않습니다.

## 코드와 데이터

- launcher.py는 로컬 서버를 시작합니다. pcinsight/webapp.py는 브라우저별 작업 공간을 관리합니다.
- pcinsight/assistant.py와 commands.py에서 대화 맥락을 바탕으로 실행할 작업을 정합니다. estimates.py는 견적과 작성 중인 내용을 관리합니다.
- pcinsight/web/index.html은 빌드된 화면입니다. 실행에 Node.js는 필요하지 않습니다. 화면을 수정하려면 frontend에서 `npm ci`와 `npm run build`를 차례대로 실행합니다.
- data/parts와 data/games에는 비교에 필요한 공개 사양과 출처를 정리했습니다. [게임 자료 설명](docs/game-sources.md)과 [제삼자 고지](THIRD_PARTY_NOTICES.txt)를 참고하세요.

Windows에서 실행 데이터는 사용자별 로컬 앱 데이터의 PCInsightAI-Web 폴더에 보관합니다. 키는 설정 화면에만 입력합니다. 저장소에 인증 정보, 환경 파일, 개인 자료, 백업, 사용 기록을 올리지 마세요. 하루 기본 65,000토큰을 모든 AI 기능이 공유합니다.
