# AI Session Handoff

## Metadata
- Last Updated: 2026-12-27 04:19 (KST)
- Last OS / Tool: macOS / Kilo Code
- Branch / Git Status: `custom` (`origin/custom` 추적, 워킹 트리 clean)

## 1. Current Goal
- `custom` 브랜치에서 DashHub를 Mac/iPhone 실기기 테스트 가능한 상태로 유지하면서, 커스텀 기능(Antigravity 사용량/MCP 질문, Kilo Code 브리지, Apple 미리 알림, 유동 우선순위 모드, AirPods 3유닛 배터리, macOS 외부 모니터 밝기·전면 앱 프로필 자동 전환)을 안정화하고 다음 작업(실기기 검증·추가 커스터마이징)으로 이어감.

## 2. Current State (Done vs In Progress)
- **완료된 작업 (`b1ddb51c` 커밋 & `origin/custom` 푸시 완료)**:
  - **개발/실기기 테스트 환경**: `server/.venv`(Python 3.11), `web/node_modules`, `web/dist` 빌드 완료, macOS LaunchAgent(`com.dashhub.dev`)로 `server/dev.py` 상시 실행 중(Vite `:5173`, LAN `:42176`, `data/settings.json` `others: "control"`)
  - **Antigravity 사용량 위젯 (`plugins/agents/quotas.py`, `plugin.py`, `widget.js`, `sample.json`)**: 크로스OS `antigravity_path()`, 다중 그룹/버킷/span 파싱(`antigravity_parse()`), `agents.usage` `only` 필터 및 4개 윈도우 표시
  - **Apple 미리 알림 (`plugins/apple_reminders/`)**: macOS EventKit 네이티브 헬퍼(`native/DashHubReminders.m` + `Info.plist` → `data/apple_reminders_helper`), 6개 목록·색상·순서 구분, 빠른 목록 필터 필 & `list` 고정 필터, 완료 체크 + 5초 실행 취소
  - **Antigravity MCP 질문 브리지 (`plugins/agents/mcp_ask.py`)**: stdlib stdio MCP 서버(`dashhub-ask` → `ask_user_dashhub`), `approvals.ASKING` 허용, `~/.gemini/config/mcp_config.json` 등록 완료
  - **Kilo Code 브리지 & 전용 질문 위젯 (`plugins/agents/bridges/opencode.js`, `plugin.py`, `widget.js`, `AgentHooks.tsx`)**: `kilo` 정식 등록, Kilo 로컬 서버(`4096`) Basic 인증(`KILO_SERVER_PASSWORD`) + SDK `client.question.reply`/`permission.reply` + 비동기 `permission.ask` 미러링(`~/.config/kilo/plugins/dashhub.js` 설치), `agents.questions` 위젯 및 **`질문 & 승인`** 페이지 배치
  - **유동 우선순위 모드 & 3손가락 스와이프 네비게이션 토글 (`web/src/deck/priority.ts`, `Deck.tsx`, `store.ts`, `deck.css`)**:
    - P0~P5 위계, 배터리 1:1 코너 도킹, 미리 알림/캘린더/질문 50% 리밸런싱 + 절반 분할, 1회성 목록색 테두리 애니메이션, 번개(`bolt`) ON/OFF 토글
    - 플로팅 페이지 열기 버튼(`.nav-show`) 제거 및 **세 손가락 스와이프(오른쪽=목록 열기, 왼쪽=목록 숨기기)** + 데스크톱 `Cmd/Ctrl + \` 단축키 추가 (`dashhub.hideNav` 저장)
  - **활성화된 독 기기 실시간 조회 (`server/dashhub/{web.py,routes/preferences.py,devices.py}`, `web/src/edit/{Access.tsx,Connection.tsx,Settings.tsx}`)**:
    - `GET /api/admin/access`에 `active_docks` 추가 (`editing=False`인 모든 실시간 SSE 독 세션 + Companion/Cast 집계, OS/브라우저 판별, 권한/화면 수/미등록 기기 1클릭 등록 지원), `devices.listed()` 브라우저 `online` 상태 실제 판별 보완
    - Editor → **설정 → 기기 및 화면 → 활성화된 독 기기** 섹션에서 실시간(2초 폴링) 확인 가능; `표시 중`/`활성화됨`/`연결됨` 상태 텍스트 파란색(`#60a5fa`) 하이라이트 적용 (`DeviceMap.tsx`, `edit.css`)
  - **AirPods 3유닛 배터리 (`server/dashhub/macos/hardware.py`, `plugins/battery/*`)**: `left`/`right`/`case` 개별 잔량(`parts`) 추출 및 Apple 스타일 3열 원형 게이지 표시
  - **macOS 외부 모니터 밝기 & 전면 앱 전환 (`server/dashhub/builtin/brightness.py`, `server/dashhub/focus.py`)**: DDC/CI 무응답(`6e80be`) 시 CoreGraphics 감마 폴백(`CGSetDisplayTransferByFormula`), `lsappinfo_pid()` 따옴표 없는 `pid = ...` 파싱 수정으로 `system.focus` 복구
- **진행 중 / 미완료 작업**:
  - Antigravity(`google.google-antigravity`)의 `ask_user_dashhub` 실호출 및 전역 룰 연동 확인 대기

## 3. Key Decisions & Constraints
- 모든 커스텀 작업은 `main`이 아닌 `custom` 브랜치(`origin/custom`)에서 진행함.
- Antigravity `agy` 바이너리 제약으로 MCP `ask_user_dashhub`는 DashHub 전용(VS Code 미표시), `run_command` 훅은 동기 블로킹(55초/Defer/only_away)으로 동작하며, Kilo Code는 `permission.asked`/`question.asked` 비동기 미러링으로 VS Code와 DashHub에 동시 표시됨.
- macOS 14+ TCC 제약을 우회하기 위해 Apple 미리 알림은 `__TEXT,__info_plist` 내장 Obj-C 헬퍼(`data/apple_reminders_helper`)를 사용함.
- 외부 모니터 DDC/CI 실패 시 소프트웨어 감마(`0.15`~`1.0`)로 폴백하며, 종료 시 `CGDisplayRestoreColorSyncSettings()`로 원복함.

## 4. Touched Files
- `AI_HANDOFF.md`: 크로스 OS/도구 핸드오프 스냅샷 최신화
- `plugins/agents/{mcp_ask.py,approvals.py,approval_hook.py,install.py,plugin.py,quotas.py,widget.js,widget.css,test_more_agents.py,test_questions.py}`, `plugins/agents/bridges/opencode.js`: Antigravity/Kilo Code 사용량·질문·승인 지원 일체
- `plugins/apple_reminders/`: macOS EventKit 기반 Apple 미리 알림 플러그인 및 테스트 일체
- `plugins/battery/{widget.js,widget.css,locales/*.json}`, `server/dashhub/macos/hardware.py`, `server/test_macos.py`: AirPods 왼쪽/오른쪽/본체 개별 배터리 지원
- `server/dashhub/builtin/brightness.py`, `server/test_brightness.py`: macOS 외부 모니터 소프트웨어 감마 밝기 폴백
- `server/dashhub/focus.py`, `server/test_focus.py`: macOS `lsappinfo_pid()` 파싱 수정
- `web/src/deck/{priority.ts,Deck.tsx}`, `web/src/core/store.ts`, `web/src/styles/deck.css`, `web/src/edit/{AgentHooks.tsx,sample.json}`, `web/src/i18n/*/hub.json`: 유동 우선순위 모드, 레일 숨김/복원, 훅 UI, 프리뷰 데이터

## 5. OS / Environment Notes
- **실행 중인 개발 서버 (VS Code 독립)**: macOS LaunchAgent `com.dashhub.dev` (`~/Library/LaunchAgents/com.dashhub.dev.plist`, 로그 `data/dev.log`)가 `server/dev.py` 상시 실행 중 (Vite `http://localhost:5173/` & LAN `http://192.168.0.13:42176/`). `web/` 수정 후 아이폰(`:42176`) 반영에는 `npm --prefix web run build` 필요; `plugins/*` 수정은 빌드 없이 자동 반영.
- **로컬 에이전트 설정 (Mac 기준, Git 외부)**: `~/.gemini/config/mcp_config.json`(`dashhub-ask`), `~/.config/kilo/plugins/dashhub.js`(Kilo Code 브리지). Windows 전환 시 `python plugins/agents/install.py --antigravity-mcp` 및 `--agent kilo` 재실행 필요.
- **OS별 동작 차이**: `plugins/apple_reminders/`와 `brightness.py` 감마 폴백/`focus.py` `lsappinfo` 수정은 macOS 전용 경로이며 Windows/Linux 실행에는 영향 없음.

## 6. Exact Next Steps
1. Antigravity(`google.google-antigravity`) 재시작 후 `ask_user_dashhub` 실호출 및 필요 시 Antigravity 전역 룰 안내 추가.
2. iPhone Safari(`http://192.168.0.13:42176/`)에서 유동 우선순위 모드·AirPods 3유닛·밝기 슬라이더·프로필 자동 전환 실사용 점검.

## 7. Open Questions / Blockers
- 없음 (이전 `companion/gradle/wrapper/gradle-wrapper.properties` 미커밋 변경도 정리됨; Antigravity `agy`의 VS Code 동시 질문/승인 미지원만 엔진 제약으로 기록 유지).

## 8. Session Log (최근 5개만 유지)
- [2026-12-27 | macOS | Kilo Code] `표시 중` / 활성 상태 텍스트 파란색(`#60a5fa`) 하이라이트 적용 (`DeviceMap.tsx`, `edit.css`)
- [2026-12-27 | macOS | Kilo Code] Editor 설정(기기 및 화면)에 실시간 `활성화된 독 기기(active_docks)` 목록 구현 및 브라우저 온라인 상태 표시 보완
- [2026-12-27 | macOS | Kilo Code] 플로팅 페이지 열기 버튼(`.nav-show`) 제거 및 세 손가락 스와이프(오른쪽 열기/왼쪽 닫기)·`Cmd/Ctrl+\` 단축키 구현
- [2026-12-27 | macOS | Kilo Code] `custom` 브랜치 커밋(`b1ddb51c`, `39a3bced`)·`origin/custom` 푸시 및 `.kilocode/rules/handoff.md` 기반 `AI_HANDOFF.md` 스냅샷 저장
- [2026-12-27 | macOS | Kilo Code] macOS `lsappinfo_pid()` 파싱 오류(`system.focus=''`) 수정으로 앱 기반 프로필 자동 전환 복구
