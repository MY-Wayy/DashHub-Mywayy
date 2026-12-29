# AI Session Handoff

## Metadata
- Last Updated: 2026-12-29 20:41 (KST)
- Last OS / Tool: macOS / Antigravity
- Branch / Git Status: `custom` (`origin/custom` 추적; `companion/gradle/wrapper/gradle-wrapper.properties` 타임스탬프 변경분만 로컬 미커밋)

## 1. Current Goal
- `custom` 브랜치에서 DashHub를 Windows/macOS/iPhone 실기기 환경에서 안정적으로 상시 실행하면서, 커스텀 기능(에이전트 선택지/승인 3/4 위젯 & 주황색 테두리 하이라이트, 중복 팝업 배너 제거, SSE `build` 자동 리로드, 빠른 게임 감지·게이머 프로필 자동 전환/홈 복귀, 덱 내 화면 대기·밝기 설정 시트, Antigravity/Kilo 브리지, 유동 우선순위 모드, 활성화된 독 기기 조회, macOS 전용 기능)을 유지·확장함.

## 2. Current State (Done vs In Progress)
- **완료된 작업 (에이전트 3/4 승인/질문 위젯 + 주황색 테두리 + 중복 팝업 제거 + SSE `build` 자동 리로드 + macOS 스크롤·슬라이더·날씨·프로필 시트 통합 포함)**:
  - **macOS 스크롤 방향 수정 (`server/dashhub/macos/input.py`, `server/test_macos.py`)**:
    - `scroll(notches)`가 `CFPreferencesCopyAppValue("com.apple.swipescrolldirection", kCFPreferencesAnyApplication)`으로 macOS 자연스러운 스크롤 설정을 읽어 켜져 있을 때(기본 `True`) `notches` 부호를 반전하도록 수정 (`test_macos.py` 통과)
  - **채우기(`fill`) 볼륨 슬라이더 드래그 개선 (`web/src/widgets/core.tsx`, `web/src/styles/deck.css`)**:
    - 가로형 `fill` 슬라이더에 투명 `<input type="range" class="slider-range" data-noswipe>` 오버레이를 적용해 마우스·모바일 터치 모두에서 탭 이동과 드래그가 네이티브로 동작하도록 개선(`.slider-tap` 음소거 버튼은 `z-index: 1` 유지)
    - 세로형·기타 커스텀 슬라이더에도 `.slider-fill` `pointer-events: none`, `-webkit-user-select: none`, `window` 포인터 추적, 드래그 중 트랜지션 해제 적용
  - **아이폰 날씨 전체화면 시트 반응형·스크롤 개선 (`plugins/weather/widget.css`)**:
    - `.wf` 세로 스크롤(`overflow-y: auto`), `@media (max-width: 760px)`에서 `.wf-head` 줄바꿈, `.wf-hours` 가로 스크롤 스냅, `.wf-days` 유연 컬럼 및 최소 행 높이(`52px`) 적용 (`test_weather.py` 통과)
  - **레일 공간 확보 — 프로필 시트 통합 + 3손가락 위/아래 스와이프 (`web/src/deck/Deck.tsx`, `web/src/styles/deck.css`, `web/src/i18n/{ko,en}/hub.json`)**:
    - 레일 하단 `rail-standby`(달)·`rail-prio`(번개) 버튼 제거(프로필 없는 구성에서만 `rail-controls` 예외 표시), `ProfileSheet`에 `StandbyControls` 통합 + `.pf-sheet` 스크롤·모바일 반응형 적용
    - 세 손가락 아래로 스와이프 → `ScreenControlsSheet`(`화면 제어`: 유동 우선순위·어두워지지 않음 빠른 토글 + 대기/밝기 설정) 열기, 세 손가락 위로 스와이프 → 열린 시트 닫기 추가 (`npm --prefix web run build` 통과)
  - **에이전트 선택지/명령어 승인 위젯 3/4 레이아웃 & 중복 배너 제거 & 주황색 테두리 (`web/src/deck/{priority.ts,Deck.tsx}`, `web/src/core/store.ts`, `web/src/styles/deck.css`, `plugins/agents/widget.css`)**:
    - `agents_approvals`(질문·명령어 승인) 및 선택지 대기 세션(`waiting` + `choices`) 발생 시, 유동 우선순위 토글 여부와 무관하게 **오른쪽 3/4 영역**(가로 `16×10` 기준 `x: 4, y: 0, w: 12, h: 10`; 왼쪽 1/4은 원래 위치 유지, 경계 걸친 타일만 클리핑)을 비우고 `agents.questions` 위젯을 배치(`clearHeroArea`); 세로 스택에서는 상단 75% 높이로 표시
    - 에이전트 승인/질문용 팝업 배너(`approval_id` 또는 `until: "agents.attention"`)를 SSE 수신 및 `Banner` 렌더링 양쪽에서 차단해 중복 팝업 제거
    - 배경 주황색 틴트 없이 **2px 주황색 테두리(`#ff8a00`) + 은은한 내부 펄스(`3.6s`) + 얇은 회전 광선(`4.5s`, `opacity: 0.72`, `mask-composite: exclude`)** 적용(iPhone Safari 실기기 테스트 완료: `딱 좋아요! (완벽)`)
    - `server/dashhub/web.py`: SSE 20초 `time` 틱마다 `web/dist/index.html`의 `st_mtime` 변경을 감지해 `build` 이벤트를 전송하도록 개선(재빌드 후 서버 재시작 없이도 열린 아이폰/브라우저 탭 자동 리로드)
  - **Windows `custom`(`159fc33d`) 반영 확인**: 작업 스케줄러 `DashHub` 재시작 및 `~/.gemini/config/hooks.json`에서 `PreToolUse` 자동 제거 확인(`PostToolUse`/`PreInvocation`/`Stop` 유지)
  - **Antigravity `PreToolUse` 훅 동기화 & Auto 모드 복구 (`plugins/agents/install.py`, `plugins/agents/plugin.py`)**:
    - `approval_hook.py`가 비승인 경로/`PreToolUse`에서 항상 `{"decision": "ask"}`를 반환해 Antigravity Auto 모드를 덮어쓰고 내장 `ask_question` 오류(`unexpected user interaction type: not permission`)까지 유발하던 원인 확인
    - `install.ANTIGRAVITY_APPROVALS`(기본값 `False`) 추가 및 `plugin.py` `start()`/`configure()`에서 `antigravity_approvals` 설정값에 따라 `desired_key()`의 `PreToolUse` 포함 여부를 동기화하도록 수정(옵션 OFF 시 `refresh()`가 `PreToolUse`를 재주입하지 않음; `test_hooks.py`, `test_more_agents.py`, `test_questions.py` 통과)
    - macOS 로컬: `origin/custom`(`05b5cd08`) pull 반영(`npm --prefix web run build`로 `web/dist` 재빌드, `com.dashhub.dev` 재시작 — Vite `:5173` / 서버 `:42176`), `data/plugins/agents.json` `antigravity_approvals: false` 적용 및 `~/.gemini/config/hooks.json`에서 `PreToolUse` 제거(`PostToolUse`/`PreInvocation`/`Stop` 및 `dashhub-ask` MCP 유지)
  - **Windows 독립 상시 실행 환경**: Windows 작업 스케줄러 `DashHub`(로그인 시 자동 실행, 숨김 창, 자동 재시작) 등록 및 로컬 스크립트(`data/run-dashhub.ps1`, `data/stop-dashhub.ps1`, 로그 `data/dashhub-win.log`)로 에디터/서버 재시작과 무관하게 포트 `47725` 상시 실행 중
  - **게임 자동 감지 & 게이머 프로필/홈 복귀 (`plugins/game_launcher/{plugin.py,launchers.py}`, 로컬 `data/`)**:
    - `plugin.py`: 전체 라이브러리 스캔(30초)과 별개로 실행 중인 게임만 4초마다 감시하는 경량 루프(`_watch_running`) 추가
    - `launchers.py`: Vanguard/BattlEye/EA AntiCheat 등으로 `exe` 경로 읽기가 막힐 때 프로세스 이름 폴백(`find_running`, `GENERIC_EXES` 제외) 추가
    - 로컬 `data/` 설정(Git 외부): `ea`, `battlenet`, `riot`, `ubisoft`, `rockstar`, `xbox`, `gog` 런처 활성화 + `data/plugins/steam-libraries.json`에 독립 실행 게임 9개 등록(총 62개 감지 확인), `게이머` 프로필 `hold: 5`, `일상` `defaultPage: 홈`, `게임 종료 시 홈으로 돌아가기` 자동화(`games.playing == false`, `hold: 6`) 추가
  - **덱 내 화면 대기·밝기 설정 UI (`server/dashhub/routes/editor.py`, `web/src/core/store.ts`, `web/src/deck/Deck.tsx`, `web/src/styles/deck.css`, `web/src/i18n/{ko,en}/hub.json`)**:
    - `POST /api/idle` 엔드포인트 추가(`control`/`admin` 권한 허용, `seconds`/`level`/`wake_only` 검증 및 `deck.json` 저장 + 전체 화면 SSE 브로드캐스트)
    - 덱 레일 끝쪽 달(`moon`) 버튼 → `StandbySheet` 추가(프리셋 `안 함/1분/3분/5분/10분/30분`, `-30s/+30s` 미세 조정, 네이티브 `<input type="range">` 어두울 때 밝기 슬라이더, 첫 터치 깨우기 토글; 보기 전용 화면은 `localStorage` 폴백); 로컬 `data/deck.json` `idle.seconds`를 `300`초(5분)로 조정
  - **Windows 개발/에이전트 환경**: Python 3.11.9 `server/.venv`, `web/dist` 빌드 완료, `plugins/agents/install.py --antigravity-mcp` 및 `--agent kilo` 등록 완료
  - **개발/실기기 테스트 환경 (macOS)**: `server/.venv`(Python 3.11), `web/node_modules`, `web/dist` 빌드 완료, macOS LaunchAgent(`com.dashhub.dev`)로 `server/dev.py` 상시 실행 중(Vite `:5173`, LAN `:42176`, `data/settings.json` `others: "control"`)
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
  - 없음 (iPhone 실기기에서 `dashhub-ask` MCP `ask_user_dashhub` 실호출·응답, 오른쪽 3/4 배치, 중복 팝업 제거, 주황색 테두리 애니메이션 모두 검증 완료)

## 3. Key Decisions & Constraints
- 모든 커스텀 작업은 `main`이 아닌 `custom` 브랜치(`origin/custom`)에서 진행함.
- 에이전트 선택지/명령어 승인 위젯은 유동 우선순위 ON/OFF와 무관하게 P0 `hero` 규칙으로 항상 오른쪽 3/4 영역을 비우고 표시하며, `approval_id`/`until: "agents.attention"` 배너는 중복이므로 표시하지 않음. 테두리 애니메이션은 배경 틴트 없이 2px 주황 테두리와 은은한 회전 광선으로 유지.
- Antigravity `agy` 바이너리 제약으로 MCP `ask_user_dashhub`는 DashHub 전용(VS Code 미표시)이며, `approval_hook.py`가 `PreToolUse`에 `{"decision": "ask"}`를 반환하므로 Auto 모드를 방해하지 않도록 `antigravity_approvals: false`일 때는 `PreToolUse` 훅을 등록하지 않는 방식을 채택함(`{}`/`"allow"` 반환으로의 변경은 위험 명령까지 자동 허용될 우려가 있어 보류). Kilo Code는 `permission.asked`/`question.asked` 비동기 미러링으로 VS Code와 DashHub에 동시 표시됨.
- macOS 14+ TCC 제약을 우회하기 위해 Apple 미리 알림은 `__TEXT,__info_plist` 내장 Obj-C 헬퍼(`data/apple_reminders_helper`)를 사용함.
- 외부 모니터 DDC/CI 실패 시 소프트웨어 감마(`0.15`~`1.0`)로 폴백하며, 종료 시 `CGDisplayRestoreColorSyncSettings()`로 원복함.

## 4. Touched Files
- `AI_HANDOFF.md`: macOS 스크롤 방향, 채우기 슬라이더 드래그, 날씨 모바일 시트, 프로필 시트 통합·3손가락 제스처 및 에이전트 3/4 위젯 통합 핸드오프 반영
- `server/dashhub/macos/input.py`, `server/test_macos.py`: macOS 자연스러운 스크롤(`com.apple.swipescrolldirection`) 반영 및 단위 테스트 추가
- `web/src/widgets/core.tsx`, `web/src/styles/deck.css`: 가로 `fill` 슬라이더 네이티브 `<input type="range">` 적용 및 드래그 안정화, `.pf-sheet`·모바일 반응형 스타일 추가
- `plugins/weather/widget.css`: 모바일·가로 화면 전체화면 날씨 시트 반응형·스크롤 레이아웃 적용
- `web/src/deck/Deck.tsx`, `web/src/i18n/{ko,en}/hub.json`: `ProfileSheet`에 대기/밝기 통합, `ScreenControlsSheet` 및 세 손가락 위/아래 스와이프 추가
- `web/src/deck/{priority.ts,Deck.tsx}`, `web/src/core/store.ts`, `web/src/styles/deck.css`, `plugins/agents/widget.css`: 에이전트 질문/승인 오른쪽 3/4 영역 치환(`clearHeroArea`), 중복 배너 차단, 2px 주황 테두리 + 회전 광선 애니메이션(`@property --prio-angle`)
- `server/dashhub/web.py`: SSE 20초 틱마다 `web/dist/index.html` `st_mtime` 변경 감지 시 `build` 이벤트 자동 전송
- `plugins/agents/install.py`: `ANTIGRAVITY_APPROVALS`(기본값 `False`) 추가, `desired_key()`가 해당 플래그일 때만 `PreToolUse` 훅 포함
- `plugins/agents/plugin.py`: `start()`/`configure()`에서 `install.ANTIGRAVITY_APPROVALS`를 설정값과 동기화하고 변경 시 `_refresh_hooks()` 실행
- `plugins/game_launcher/{plugin.py,launchers.py}`: 4초 경량 실행 게임 감시(`_watch_running`) 및 안티치트 프로세스명 폴백(`find_running`)
- `server/dashhub/routes/editor.py`: 덱에서 대기/밝기 설정을 저장·동기화하는 `POST /api/idle` 추가
- `web/src/core/store.ts`, `web/src/deck/Deck.tsx`, `web/src/styles/deck.css`, `web/src/i18n/{ko,en}/hub.json`: 덱 내 `StandbySheet` 및 레일 달 버튼, `effectiveIdle`/`saveIdle`, 네이티브 슬라이더 스타일 추가
- `companion/gradle/wrapper/gradle-wrapper.properties`: Gradle 배포 URL `8.14.3` → `9.7.1` 변경 (참고: `distributionSha256Sum`은 이전 값 그대로 유지됨)
- `plugins/agents/{mcp_ask.py,approvals.py,approval_hook.py,install.py,plugin.py,quotas.py,widget.js,widget.css,test_more_agents.py,test_questions.py}`, `plugins/agents/bridges/opencode.js`: Antigravity/Kilo Code 사용량·질문·승인 지원 일체
- `plugins/apple_reminders/`: macOS EventKit 기반 Apple 미리 알림 플러그인 및 테스트 일체
- `plugins/battery/{widget.js,widget.css,locales/*.json}`, `server/dashhub/macos/hardware.py`, `server/test_macos.py`: AirPods 왼쪽/오른쪽/본체 개별 배터리 지원
- `server/dashhub/builtin/brightness.py`, `server/test_brightness.py`: macOS 외부 모니터 소프트웨어 감마 밝기 폴백
- `server/dashhub/focus.py`, `server/test_focus.py`: macOS `lsappinfo_pid()` 파싱 수정

## 5. OS / Environment Notes
- **실행 중인 서버 (Windows)**: 작업 스케줄러 `DashHub`(`data/run-dashhub.ps1` / `data/stop-dashhub.ps1`, 로그 `data/dashhub-win.log`)가 `server/.venv`(Python 3.11.9)로 `python -m dashhub`를 에디터와 독립 상시 실행 중(포트 `47725`, `web/dist` 서빙). `web/` 변경 후 `npm --prefix web run build`만 해도 SSE `build` 자동 감지로 열린 탭이 20초 내 자동 새로고침됨(`server/` 변경 시에는 작업 스케줄러 재시작 필요). `apple_reminders` 확장은 macOS 전용이라 Windows 시작 시 정상적으로 건너뜀.
- **실행 중인 개발 서버 (macOS)**: LaunchAgent `com.dashhub.dev` (로그 `data/dev.log`)가 `server/dev.py` 상시 실행 중 (Vite `:5173`, LAN `:42176`).
- **Python 버전 주의 (Windows)**: Python 3.14에서는 `winsdk`·`quickjs` 빌드가 실패하므로 반드시 Python 3.11(`server/.venv`) 사용 필요.
- **로컬 데이터/에이전트 설정 (Git 외부)**: `data/settings.json`(런처 확장 활성화), `data/plugins/steam-libraries.json`(독립 실행 게임 9개), `data/plugins/agents.json`(macOS: `antigravity_approvals: false`), `data/deck.json`(게이머 `hold: 5`, `게임 종료 시 홈으로 돌아가기` 자동화, `idle.seconds: 300`), Antigravity MCP/훅(Windows·macOS 모두 `PreToolUse` 제거됨) 및 Kilo 브리지는 각 PC 로컬에 저장됨.
- **OS별 동작 차이**: `plugins/apple_reminders/`와 `brightness.py` 감마 폴백/`focus.py` `lsappinfo` 수정은 macOS 전용 경로이며 Windows/Linux 실행에는 영향 없음.

## 6. Exact Next Steps
1. 아이폰 Safari 새로고침 후 (1) 날씨 전체화면 시트 스크롤·레이아웃, (2) `웹 브라우저` 페이지 `PC 소리` 채우기 슬라이더 드래그, (3) 줄어든 레일 하단·프로필 시트 통합 및 세 손가락 아래 스와이프 실사용 확인.
2. Windows PC에서도 `custom` 브랜치 pull 후 `npm --prefix web run build`로 UI·슬라이더·날씨·프로필 시트 변경 반영(SSE `build` 이벤트로 자동 리로드).
3. Windows PC에서 실제 게임 실행·종료 시 `게이머` 프로필 자동 전환 및 종료 후 `홈` 복귀 동작 검증.
4. 필요 시 `companion/gradle/wrapper/gradle-wrapper.properties`의 `distributionSha256Sum`을 Gradle `9.7.1`용 체크섬으로 갱신하거나 `8.14.3`으로 복원 확인.

## 7. Open Questions / Blockers
- `companion/gradle/wrapper/gradle-wrapper.properties`가 `gradle-9.7.1-bin.zip`으로 변경되었으나 `distributionSha256Sum`은 기존 `8.14.3` 값이 남아 있어 Gradle 빌드 시 체크섬 불일치 가능성 있음.
- Antigravity `agy`의 VS Code 동시 질문/승인 미지원만 엔진 제약으로 기록 유지.

## 8. Session Log (최근 5개만 유지)
- [2026-12-29 | macOS | Antigravity] macOS 스크롤 방향 반전 수정(`test_macos.py` 통과), 채우기 슬라이더 드래그 개선, 날씨 모바일 시트 스크롤/반응형 수정, `ProfileSheet`에 대기/밝기 통합 + 세 손가락 위/아래 스와이프(`ScreenControlsSheet`) 구현 및 `web/dist` 빌드 완료
- [2026-12-29 | Windows | Antigravity] 에이전트 질문/승인 위젯 오른쪽 3/4 치환(`clearHeroArea`), 중복 팝업 배너 제거, 배경 틴트 없는 2px 주황 테두리·회전 광선 애니메이션, SSE `build` 자동 리로드 구현 및 iPhone 실기기 검증 완료
- [2026-12-29 | Windows | Antigravity] `origin/custom`(`159fc33d`) 반영: Windows `DashHub` 작업 재시작 및 `hooks.json` `PreToolUse` 자동 제거 확인
- [2026-12-29 | macOS | Antigravity] `origin/custom`(`05b5cd08`) pull 반영(`web/dist` 재빌드·`com.dashhub.dev` 재시작), `antigravity_approvals`에 맞춘 `PreToolUse` 훅 조건부 동기화 구현·검증(`test_hooks.py`/`test_more_agents.py`/`test_questions.py` 통과) 및 Auto 모드 복구
- [2026-12-28 | Windows | Antigravity] 덱 내 `StandbySheet`(대기 전환 시간 프리셋/±30s/밝기 슬라이더/첫 터치 깨우기) 및 `POST /api/idle` 구현·빌드·검증 완료
