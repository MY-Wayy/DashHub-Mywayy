# AI Session Handoff

## Metadata
- Last Updated: 2026-12-27 02:48 (KST)
- Last OS / Tool: macOS / Kilo Code
- Branch / Git Status: `custom` (branched from `main` at `e23f68a3`, `origin/custom` 커밋·푸시 완료), `companion/gradle/wrapper/gradle-wrapper.properties`만 세션 이전 미커밋 변경으로 남아 있음

## 1. Current Goal
- `custom` 브랜치에서 DashHub를 Mac/iPhone 실기기 테스트 가능한 상태로 유지하면서, (1) Antigravity 사용량 위젯, (2) macOS EventKit 기반 Apple 미리 알림 위젯, (3) Antigravity 로컬 MCP 질문 브리지(방법 2) + Kilo Code 플러그인 브리지(방법 3) 및 전용 **질문 & 승인 위젯(`agents.questions`)** 을 모두 구현·연동·검증함.

## 2. Current State (Done vs In Progress)
- **완료된 작업**:
  - `custom` 브랜치 개발/LAN(iPhone Safari) 테스트 환경 구성 (`server/.venv`, `web/node_modules`, `web/dist` 빌드, `server/dev.py` 실행, `data/settings.json` `others: "control"`)
  - **Antigravity 사용량 위젯 (`plugins/agents/`)**: `antigravity_path()` 크로스OS 탐색, `antigravity_parse()` 다중 그룹/버킷 ID/span 파싱, `agents.usage` `only` 필터 및 4개 윈도우 표시
  - **Apple 미리 알림 플러그인 (`plugins/apple_reminders/`)**: macOS EventKit 네이티브 헬퍼(`native/DashHubReminders.m` + `Info.plist` → `data/apple_reminders_helper` 자동 빌드), 6개 목록·색상·순서 구분 표시, 빠른 목록 필터 필 & `list` 고정 필터, 완료 체크 + 5초 실행 취소
  - **방법 2 — Antigravity MCP 질문 브리지 (`plugins/agents/mcp_ask.py`)**:
    - stdlib 전용 로컬 stdio MCP 서버(`dashhub-ask`)로 `ask_user_dashhub` 도구 제공 (다중/단일 선택지·직접입력 지원)
    - `approvals.ASKING`에 `antigravity` 추가, `plugin.py` `_approval()`에서 `AskUserQuestion`은 `antigravity_approvals` 설정과 무관하게 허용
    - `install.py --antigravity-mcp`로 `~/.gemini/config/mcp_config.json`에 `dashhub-ask` 등록 완료
  - **방법 3 — Kilo Code 에이전트 지원 (`plugins/agents/`, `web/src/edit/AgentHooks.tsx`)**:
    - `kilo` ("Kilo Code")를 `AGENTS`, `APPROVERS`, `ASKING`, `NAMES`, `UNWAITED`, `AgentHooks.tsx`에 추가하고 `approvals.py`에서 `lists` 응답 및 세션 단위 허용(`always`) 지원
    - `bridges/opencode.js`에 Kilo 로컬 서버(`127.0.0.1:4096`)의 `Basic` 인증(`KILO_SERVER_PASSWORD`/`OPENCODE_SERVER_PASSWORD`), `client.question.reply` / `client.permission.reply` SDK 호출, `?directory=` 쿼리, 비동기 동시 표시(`permission.ask` 블로킹 해제 -> `permission.asked` 미러링) 지원 추가
    - `install.py --agent kilo`로 `~/.config/kilo/plugins/dashhub.js` 설치 및 구문 검증 완료
  - **전용 질문 & 승인 위젯 (`agents.questions`)**:
    - `plugin.py`, `widget.js`, `widget.css`에 `agents.questions` 위젯 추가 — 대기 중인 선택지 질문·승인 요청을 `<Approval id=... expanded />`로 바로 펼쳐 원탭 응답 지원 (`only` 필터로 `Antigravity` / `Kilo Code` / `All agents` 선택 가능)
    - `data/deck.json`에 **`질문 & 승인`** 페이지 추가 (왼쪽: Antigravity 전용, 오른쪽: Kilo Code 전용)
  - **유동 우선순위 모드 (`web/src/deck/priority.ts`, `Deck.tsx`, `store.ts`, `deck.css`)**:
    - P0~P5 위젯 위계 및 실시간 트리거(`agents_approvals`, `apple_reminders` 정시 도래, `calendar` 진행/10분 전, `battery` 20% 미만) 구현
    - 1:1 컴팩트 위젯(배터리 등)은 넓은 타일에서 전체 하단을 자르지 않고 우하단 1:1(`2×2`) 코너 슬롯만 도킹(스트립 타일은 비겹침 분할), P0/P1 카드(미리 알림·캘린더·AI 질문)는 세로 50% 초과 인접 P3 위젯을 50%선으로 리밸런싱한 뒤 P4 위젯 하단 절반을 분할 주입
    - 중복 위젯은 주입 대신 기존 타일 테두리만 1회 하이라이트, 등장 시 목록/카테고리 고유색(`--prio-c`) 1회성 테두리 페이드 아웃 애니메이션 + 수동 닫기(`×`) + 네비게이션 레일/프로필 시트 ON/OFF 토글(`localStorage` 영구 저장) 적용
    - 일반 프로필에서도 왼쪽/사이드 페이지 목록(레일)을 바로 접고 다시 열 수 있는 토글 버튼(`panel-left`/`panel-right` ↔ 우상단 `.nav-show` 메뉴 버튼, `dashhub.hideNav` 저장) 추가
    - `plugins/battery/widget.js`(`onlyLow`) 및 `plugins/apple_reminders/widget.js`(`focusDue`) 집중 모드 지원 및 `web/dist` 재빌드 완료
  - **AirPods 왼쪽·오른쪽·본체(케이스) 개별 배터리 표시 (`server/dashhub/macos/hardware.py`, `plugins/battery/*`)**:
    - `profiler_batteries()`가 `device_batteryLevelLeft`, `device_batteryLevelRight`, `device_batteryLevelCase`를 버리지 않고 `parts: { left?, right?, case? }`로 보존하도록 수정 (미보고/절전 유닛은 UI에서 `—`로 구분 표시)
    - `plugins/battery/widget.js`, `widget.css`, `locales/*.json`: 왼쪽/오른쪽 유닛·충전 케이스 SVG 아이콘 + 개별 원형 게이지/퍼센트 3열 표시 구현, `priority.ts`에서도 개별 유닛 기준(`< 20%`) 저전력 트리거 감지 반영
  - **macOS 외부 디스플레이 밝기 슬라이더 폴백 (`server/dashhub/builtin/brightness.py`, `server/test_brightness.py`)**:
    - 외부 모니터(`LG ULTRAGEAR` 등)가 DDC/CI에 빈 응답(`6e80be`)을 반환해 `brightness.levels.all`이 `null`이 되던 문제 해결 — 하드웨어 DDC 실패 시 CoreGraphics 소프트웨어 감마 스케일링(`CGSetDisplayTransferByFormula`, 최소 `0.15` 하한)으로 자동 폴백하고 종료 시 `CGDisplayRestoreColorSyncSettings()`로 원복
  - **macOS 전면 앱 기반 프로필 자동 전환 버그 수정 (`server/dashhub/focus.py`, `server/test_focus.py`)**:
    - macOS 27 `lsappinfo info -only pid`가 따옴표 없는 `pid = 47781` 형식으로 출력해 `lsappinfo_pid()`가 `0`을 반환하고 `system.focus`가 항상 빈 문자열(`''`)이 되던 문제 해결 (`"?pid"?\s*=\s*(\d+)` 정규식 보완, 라이브 `system.focus: 'google chrome'` 확인)
  - 전체 단위 테스트(`test_focus.py`, `test_focus_follow.py`, `test_brightness.py`, `test_macos.py`, `priority.ts`, `test_questions.py`, `test_more_agents.py`, `test_hooks.py`, `test_approvals.py`, `test_apple_reminders.py`, `server/test_i18n.py`) 및 `web` 타입체크·프로덕션 빌드(`npm run check`, `npm run build`) 통과
- **진행 중 / 미완료 작업**:
  - `custom` 브랜치 커밋/푸시는 사용자 요청 전까지 보류
  - 기존 미커밋 변경(`companion/gradle/wrapper/gradle-wrapper.properties`) 유지/원복 여부 미확정

## 3. Key Decisions & Constraints
- 모든 커스텀 작업은 `main`이 아닌 `custom` 브랜치에서 진행함.
- Antigravity 훅(`PreToolUse`) 스키마 제약과 무관하게 확실한 양방향 선택지 응답을 구현하기 위해 stdio MCP 브리지(`mcp_ask.py` → `POST /p/agents/antigravity-approval`)를 채택했고, 포트 변경에도 자동 대응하도록 `data/settings.json`에서 포트를 동적으로 읽음.
- Kilo Code는 `~/.config/kilo/plugins/*.js`에 OpenCode 호환 플러그인을 자동 로드하므로 `bridges/opencode.js`를 재사용하고 `approvals.py`의 `opencode` 분기(`always`, `lists`)를 `("opencode", "kilo")`로 확장함.
- 신규 i18n 키 없이 기존 키(`agents.question`, `agents.agents`, `agents.all_agents`, `agents.no_sessions_running`)를 재사용해 16개 로케일 정합성을 유지함.

## 4. Touched Files
- `plugins/agents/mcp_ask.py`: Antigravity용 로컬 stdio MCP 질문 브리지(`ask_user_dashhub`)
- `server/dashhub/focus.py`, `server/test_focus.py`: macOS `lsappinfo_pid()` 따옴표 없는 `pid = ...` 파싱 수정으로 전면 앱 프로필 자동 전환 복구
- `server/dashhub/builtin/brightness.py`, `server/test_brightness.py`: macOS 외부 모니터 DDC/CI 무응답 시 CoreGraphics 소프트웨어 밝기(`CGSetDisplayTransferByFormula`) 폴백 추가
- `server/dashhub/macos/hardware.py`, `server/test_macos.py`, `plugins/battery/{widget.js,widget.css,locales/*.json}`: AirPods 왼쪽/오른쪽/본체(케이스) 개별 배터리(`parts`) 추출 및 Apple 스타일 3유닛 위젯 표시
- `web/src/deck/priority.ts`, `Deck.tsx`, `web/src/core/store.ts`, `web/src/styles/deck.css`, `web/src/i18n/*/hub.json`: 유동 우선순위 모드(P0~P5 위계, 1:1 코너 분할, 50% 리밸런싱, 1회성 목록색 테두리, ON/OFF 토글)
- `plugins/agents/approvals.py`, `approval_hook.py`, `install.py`, `plugin.py`: `kilo` 에이전트 지원, `antigravity` `AskUserQuestion` 허용, `agents.questions` 위젯 등록, `--antigravity-mcp` 설치기
- `plugins/agents/widget.js`, `widget.css`: `Questions` 위젯(`agents.questions`) 구현 및 `kilo` 표시명 추가
- `plugins/agents/test_questions.py`: MCP JSON-RPC, Antigravity/Kilo Code 질문 라운드트립, MCP 설정 설치 단위 테스트
- `web/src/edit/AgentHooks.tsx`: Editor 훅 관리 화면에 `Kilo Code` 항목 추가 및 `Antigravity` 승인 가능 표시
- `plugins/agents/{quotas.py,test_more_agents.py}`, `web/src/edit/sample.json`: Antigravity 사용량 위젯 지원
- `plugins/apple_reminders/`: macOS EventKit 기반 Apple 미리 알림 플러그인 및 테스트 일체
- `AI_HANDOFF.md`: 세션 핸드오프 상태 최신화
- `companion/gradle/wrapper/gradle-wrapper.properties`: (이전부터 존재하던 미커밋 변경) Gradle `8.14.3` → `9.7.1`, `distributionSha256Sum` 미갱신

## 5. OS / Environment Notes
- **로컬 에이전트 설정 적용됨 (Mac 기준, Git 외부)**:
  - Antigravity MCP: `~/.gemini/config/mcp_config.json`에 `dashhub-ask` 등록됨 (Antigravity 재시작 시 활성화)
  - Kilo Code 플러그인: `~/.config/kilo/plugins/dashhub.js` 설치됨 (Kilo Code / VS Code 확장 재시작 시 활성화)
  - Windows 전환 시 `python plugins/agents/install.py --antigravity-mcp` 및 `--agent kilo`를 Windows 환경에서 재실행해 경로를 맞춰야 함.
- **실행 중인 개발 서버 (VS Code 독립 실행)**: macOS `launchd` 사용자 서비스(`com.dashhub.dev`, 홈 `Library/LaunchAgents/com.dashhub.dev.plist`)로 `server/dev.py` 상시 실행 중 (로그: `data/dev.log`, Vite `http://localhost:5173/`, 백엔드 LAN `http://192.168.0.13:42176/`). VS Code/Kilo를 종료해도 서버가 유지되며, `launchctl bootout gui/501/com.dashhub.dev`로 중지 가능. `web/` 수정 시 iPhone(`:42176`) 반영을 위해 `npm --prefix web run build` 필요; `plugins/*` 수정은 빌드 없이 자동 반영.

## 6. Exact Next Steps
1. **Antigravity / Kilo Code 재시작** 후 대시보드(`http://localhost:5173/` 또는 iPhone `http://192.168.0.13:42176/`)의 **`질문 & 승인`** 페이지에서:
   - Antigravity가 `ask_user_dashhub` MCP 도구를 호출할 때 왼쪽 위젯에 선택지가 뜨고 탭으로 답변이 돌아가는지 확인
   - Kilo Code가 `question` 도구 또는 권한 요청을 띄울 때 오른쪽 위젯에 선택지/승인 버튼이 뜨고 탭으로 응답되는지 확인
2. 원한다면 Antigravity 전역 룰/워크플로에 "사용자에게 선택지를 물을 때 `ask_user_dashhub` MCP 도구를 우선 사용하라"는 지침 추가.
3. `companion/gradle/wrapper/gradle-wrapper.properties` 처리 방향 확정 후 `custom` 브랜치 정리 및 커밋.

## 7. Open Questions / Blockers
- Kilo Code VS Code 확장의 내부 로컬 서버 URL(`serverUrl`) 전달 및 `/question/{id}/reply` 엔드포인트 호환성은 확장 재시작 후 첫 실제 `question` 호출 시 실기기 확인 필요.
- **VS Code 동시 표시 제약**:
  - **Kilo Code (`kilo`)**: `question.asked`와 `permission.asked`가 비동기 이벤트이므로 VS Code UI와 DashHub 위젯에 동시에 뜨고 먼저 답한 쪽이 반대쪽을 닫음 (`permission.ask` 블로킹 해제 반영 완료).
  - **Google Antigravity (`google.google-antigravity` + `agy`)**: `agy` 바이너리에 내장 질문 이벤트 API와 `PreToolUse` `updatedInput`이 없어 MCP `ask_user_dashhub`는 DashHub 전용(VS Code 미표시), `run_command` 훅은 동기 블로킹(아이폰 응답 대기 중 VS Code 미표시; `only_away` 설정 또는 55초 타임아웃/Defer 시 VS Code 폴백)으로만 동작함.
- `companion/gradle/wrapper/gradle-wrapper.properties`의 `distributionUrl`(`gradle-9.7.1-bin.zip`)과 기존 `distributionSha256Sum` 불일치 미해결.

## 8. Session Log (최근 5개만 유지)
- [2026-12-27 | macOS | Kilo Code] macOS `lsappinfo_pid()` 파싱 오류(`system.focus=''`) 수정으로 앱 기반 프로필 자동 전환 복구
- [2026-12-27 | macOS | Kilo Code] 외부 모니터 DDC/CI 무응답(`6e80be`)으로 밝기 슬라이더가 숨겨지던 문제 해결 (`brightness.py` CoreGraphics 감마 폴백 추가)
- [2026-12-27 | macOS | Kilo Code] 덱 화면 왼쪽 페이지 목록(네비게이션 레일) 숨김/복원 버튼 일반 프로필 확장 및 `dashhub.hideNav` 영구 저장
- [2026-12-27 | macOS | Kilo Code] AirPods 왼쪽·오른쪽·본체(케이스) 개별 배터리(`parts`) 추출 및 Apple 스타일 3유닛 위젯 표시 구현·검증
- [2026-12-27 | macOS | Kilo Code] 유동 우선순위 모드 구현(`web/src/deck/priority.ts`, `Deck.tsx`, `deck.css`, `store.ts`, `battery`/`apple_reminders` 집중 모드, 1:1 코너 슬롯·50% 리밸런싱·1회성 목록색 테두리·ON/OFF 토글) 및 빌드/테스트 통과
