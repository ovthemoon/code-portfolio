# code-portfolio

실제 프로젝트에서 겪은 문제와 해결을 사례별로 떼어 낸 코드 모음입니다. 원본 레포는 비공개라서, 사례마다 핵심 코드만 발췌하거나 의존성을 걷어내 혼자 실행되게 다시 구성했습니다. 폴더마다 README에 문제, 해결, 확인 방법, 원본과 다른 점을 적었습니다.

기획, 아키텍처 설계, 검증은 제가 맡고, 구현은 AI 코딩 도구(Claude Code, Codex)를 레버리지 삼아 개발합니다.

## 바로 체험하기

- [이어그림 LIVE](https://ieogeulim-live-portfolio.opendesk.page): 교실 실시간 단어 릴레이(외주). 비밀번호 없이 한 기기 모드로 체험할 수 있습니다.
- [반반](https://banban.opendesk.page): 밴드 소개 사이트와 관객 한마디 벽(외주)
- [OpenDesk](https://opendesk.ai.kr): AI 업무 데스크톱 앱 웹페이지
- [포트폴리오 사이트](https://seungmoon-choi.opendesk.page)

## 이력서 문장과 코드

이력서에 쓴 결과와 그 근거 코드입니다. 숫자는 원본 프로젝트에서 잰 값이고, 측정 조건을 괄호에 짧게 붙였습니다.

| 프로젝트 | 이력서에 쓴 결과 | 코드 폴더 |
|---|---|---|
| 무림 히어로즈 | 자동 전투에서 영웅이 적 앞을 왕복만 하던 문제를 상태와 위치 기록으로 원인을 찾아 해결. 접근↔공격 왕복 160→0회, 한 적에게 몰림 68%→9%(자동 전투 2분 기록) | [unity/combat-engagement-hysteresis](unity/combat-engagement-hysteresis) |
| 무림 히어로즈 | 우편 1,000개 스크롤 20→59 FPS(가상 스크롤, Android 에뮬레이터, 전후 각 3회) | [unity/virtual-scroll-window](unity/virtual-scroll-window) |
| 무림 히어로즈 | 스킬은 작은 동작(Action)을 조합해 새 코드 없이 추가 제작(Action 40여 종, 캐릭터 15명) | [unity/composable-skill-actions](unity/composable-skill-actions) |
| 무림 히어로즈 | 영웅 교체 뒤 지속 효과가 14초에 1,428번 내던 오류를 0건으로(Unity 파괴 객체 판정, 에뮬레이터) | [unity/fake-null-guard](unity/fake-null-guard) |
| 무림 히어로즈 | 월드 UI 체력바가 안 그려지던 문제를 카메라 동기화 시점으로 확정해 수정 | [unity/render-order-health-bar](unity/render-order-health-bar) |
| OpenDesk | 질문을 기다리는 AI가 '쉬는 중'으로 보이던 문제를 실제 대기 목록 기준 재계산으로 바로잡음(같은 계열 5번, 원인별) | [unity/approval-state-recount](unity/approval-state-recount) |
| OpenDesk | 동료 만들기 화면 진입 100% 멈춤(Windows 1대)의 진짜 원인을 번역 데이터 대기 교착으로 규명하고 수정 | [unity/localization-deadlock-guard](unity/localization-deadlock-guard) |
| OpenDesk | Timeline으로 동료 캐릭터에게 연기를 지시해 실제 앱 화면으로 홍보 영상을 찍는 에디터 도구 | [unity/timeline-cue-track](unity/timeline-cue-track) |
| OpenDesk | 노션 도구 20개의 설명이 30,689토큰으로 기본 프롬프트(9,297토큰)의 3배 이상임을 측정. 도구 이름과 요약만 먼저 주고 필요할 때 전체 설명을 불러오도록 바꿔 초기 토큰 30,689→612개(시험 환경, 약 98% 감소) | [python/deferred-tool-schema](python/deferred-tool-schema) |
| OpenDesk | AI 3D 캐릭터 제작 흐름: Genspark 파츠 이미지 → Tripo 3D → Blender 변환 스크립트(공통 뼈대 스킨 웨이트, 헤어 셰이프키, FBX 규칙) → Unity 의상 파츠 교체, 장신구 슬롯 3종 | [blender/accessory-part-export](blender/accessory-part-export) (Blender 단계) |
| OpenDesk | 원격이 끊은 연결에 걸려 AI 작업이 무한 대기하던 것을 시간 제한과 세션 폐기로 막고, 다시 해도 안전한 읽기 작업만 한 번 재시도 | [python/mcp-read-only-retry](python/mcp-read-only-retry) |
| OpenDesk | 파일 도구 4종이 따로 쓰던 경로 검사를 한 함수로 모아, 옆 폴더 우회와 맥의 한글 폴더 거부를 한 번에 고침 | [python/path-boundary-guard](python/path-boundary-guard) |
| OpenDesk | 예약 작업이 PC가 꺼진 동안의 회차를 기록 없이 버리던 것을, 살아 있던 시각을 남기고 부팅 때 놓친 회차를 계산해 실행하거나 기록 | [python/missed-schedule-recovery](python/missed-schedule-recovery) |
| OpenDesk | 도구 종류 단위로 주던 "알아서 해도 됨" 허락을 호출 하나의 무게(되돌릴 수 있나, 누가 받나, 얼마인가, 해 본 일인가)로 판정 | [python/tool-call-weight](python/tool-call-weight) |
| OpenDesk | 동시 요청 때 크레딧 예치가 DB 잠김으로 실패하던 원인을 AI가 찾았고, 그 원인을 검토해 트랜잭션을 처음부터 쓰기로 시작하고 실패 시 통째로 다시 하도록 정함(SQLite 경로, 예치 10개 동시 요청 테스트) | [python/sqlite-begin-immediate](python/sqlite-begin-immediate) |
| OpenDesk | 결제 확정 경로 세 곳이 서로 다른 중복 방지 키를 써서 겹치면 두 번 적립되던 것을, 결제 기록 행을 먼저 잠근 뒤 판정하게 고침(리뷰에서 재현한 경로, 실제 결제 0건) | [python/payment-confirm-row-lock](python/payment-confirm-row-lock) |
| 이어그림 LIVE | 개발 중 부하 시험에서 하루 21만 회 요청을 지표로 찾아, 0.8초 폴링을 상태가 바뀔 때만 알리는 WebSocket 구조로 전환. 별도 시험에서 7문제 완주, 대기 90초 조회 0회(자동 참가자 28명 + 교사 + 중계, 30연결 시험) | [js/ws-push-hibernation](js/ws-push-hibernation) |
| 이어그림 LIVE | 교사 대시보드, 학생 휴대폰, 공용 중계 화면에 역할별 진행 상태를 서버 한 곳에서 잘라 전달 | [js/server-side-view-projection](js/server-side-view-projection) |
| 이어그림 LIVE | 재접속해도 같은 제출은 한 번만 반영, 마감 뒤 제출 거부 | [js/idempotent-room-actions](js/idempotent-room-actions) |
| 이어그림 LIVE | 교사용 8쪽 진행 안내서(수업 전에 전달)와 수업 뒤 방 자동 정리로 원격 지원 없이 쓰게 납품 | [js/room-lifecycle-expiry](js/room-lifecycle-expiry) (방 자동 정리) |
| 반반 | 접속한 모든 화면에 글을 실시간 반영. 글 50자, 최근 200장 상한, 같은 제출을 다시 보내도 한 번만 등록, 신고는 횟수만 모으고 삭제는 운영자가 결정 | [js/note-submit-receipts](js/note-submit-receipts) |
| 반반 | 한마디 벽 읽기 전용 WebSocket과 숨김 탭, 재연결, HTTP 대체 조회 구현 | [js/realtime-wall-feed](js/realtime-wall-feed) |

## 게임 클라이언트 (Unity, C#)

| 폴더 | 문제 | 실행 |
|---|---|---|
| [unity/combat-engagement-hysteresis](unity/combat-engagement-hysteresis) | 사거리 경계에서 전투와 접근 상태가 매 프레임 뒤집힘 | 테스트 |
| [unity/dash-stop-distance](unity/dash-stop-distance) | 돌진 스킬이 상대 몸 안까지 파고듦 | 테스트 |
| [unity/virtual-scroll-window](unity/virtual-scroll-window) | 우편 1,000개 목록을 보이는 줄만 만들어 재사용 | 테스트 |
| [unity/fake-null-guard](unity/fake-null-guard) | 파괴된 시전자가 인터페이스 참조에서 null 검사를 통과 | 발췌 |
| [unity/composable-skill-actions](unity/composable-skill-actions) | 스킬을 작은 동작의 조합으로 만들고 씬 없이 테스트 | 발췌 |
| [unity/render-order-health-bar](unity/render-order-health-bar) | 카메라 설정 시점 때문에 체력바가 그려지지 않음 | 발췌 |
| [unity/approval-state-recount](unity/approval-state-recount) | 질문을 기다리는 AI 캐릭터가 쉬는 중으로 보임 | 발췌 |
| [unity/localization-deadlock-guard](unity/localization-deadlock-guard) | 불러오지 않은 번역 표를 동기 조회하다 화면이 멈춤 | 발췌 |
| [unity/timeline-cue-track](unity/timeline-cue-track) | 실제 앱 화면으로 영상을 찍는 Timeline 커스텀 트랙 | 발췌 |

## AI 에이전트 데몬과 서버 (Python)

| 폴더 | 문제 | 실행 |
|---|---|---|
| [python/mcp-read-only-retry](python/mcp-read-only-retry) | 끊긴 연결에 걸린 외부 도구 호출이 끝나지 않음 | 테스트 |
| [python/path-boundary-guard](python/path-boundary-guard) | 폴더 경계 검사가 옆 폴더를 통과시키고 한글 폴더를 거부 | 테스트 |
| [python/tool-call-weight](python/tool-call-weight) | AI가 물어볼 일과 알아서 할 일을 호출 하나 단위로 판정 | 테스트 |
| [python/missed-schedule-recovery](python/missed-schedule-recovery) | PC가 꺼진 동안 놓친 반복 작업 회차 복구 | 테스트 |
| [python/truncated-json-repair](python/truncated-json-repair) | 토큰 상한에 잘린 모델 JSON 응답 복구 | 테스트 |
| [python/sqlite-begin-immediate](python/sqlite-begin-immediate) | 동시 요청에서 SQLite "database is locked" | 테스트 |
| [python/payment-confirm-row-lock](python/payment-confirm-row-lock) | 결제 확정 경로 세 곳이 겹쳐 두 번 적립 | 테스트 |
| [python/deferred-tool-schema](python/deferred-tool-schema) | 도구 설명 전체를 매 요청마다 싣던 것을 이름과 요약만 먼저 주고 필요할 때 불러오게 바꿈 | 테스트 |

## 실시간 웹 (JavaScript)

| 폴더 | 문제 | 실행 |
|---|---|---|
| [js/ws-push-hibernation](js/ws-push-hibernation) | 짧은 주기 폴링을 바뀔 때만 보내는 WebSocket으로 전환 | 테스트 |
| [js/idempotent-room-actions](js/idempotent-room-actions) | 재접속 뒤 같은 요청이 점수를 두 번 올림 | 테스트 |
| [js/server-side-view-projection](js/server-side-view-projection) | 교사, 학생, 중계 화면에 보는 사람별로 다른 정보 | 테스트 |
| [js/room-lifecycle-expiry](js/room-lifecycle-expiry) | 수업이 끝난 방을 자동으로 정리 | 테스트 |
| [js/realtime-wall-feed](js/realtime-wall-feed) | 끊기기 쉬운 모바일에서 실시간 벽 유지 | 테스트 |
| [js/note-submit-receipts](js/note-submit-receipts) | 재전송과 연타로 같은 글이 여러 번 올라감 | 테스트 |

## 3D 제작 도구 (Blender Python)

| 폴더 | 문제 | 실행 |
|---|---|---|
| [blender/accessory-part-export](blender/accessory-part-export) | 생성한 3D 의상 파츠를 공통 뼈대에 맞춰 Unity용으로 내보냄 | 테스트 |

## 실행

```bash
cd python && python3 -m pytest
```

```bash
cd js && node --test
```

```bash
cd unity && dotnet test
```

```bash
cd blender && python3 -m pytest
```

Python 3.14와 pytest 9, Node 22, .NET SDK 10에서 확인했습니다. C# 테스트는 net8.0 대상이라 .NET 8 이상이 필요합니다. 외부 패키지는 pytest와 C# 테스트용 NUnit뿐입니다.

## 참고

- 보안 임계값과 남용 제한 값은 원본 값이 아니라 예시값입니다. 해당 README에 표시했습니다.
- 숫자는 측정 조건과 함께 적었습니다. 조건이 확인되지 않은 숫자는 넣지 않았습니다.
