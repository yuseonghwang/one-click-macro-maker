# 원클릭 매크로 메이커 (One-Click Macro Maker) v1.0.0

마우스 클릭·이동과 키보드 입력을 **녹화**하고, 목록과 **타임라인**에서 고친 뒤, 원하는 횟수·시간만큼 **반복 실행**하는 Windows 10/11용 데스크톱 매크로 프로그램입니다.
Python과 PySide6로 만들었으며, 모든 데이터는 내 컴퓨터에만 저장되는 **100% 오프라인** 도구입니다.

- 매크로 파일 확장자: **`.ocmacro`** (JSON 텍스트)
- 지원 OS: Windows 10 / Windows 11 (64비트) · 일반 사용자 권한으로 실행
- GUI: PySide6 (다크 테마 기본, 라이트 테마 전환)
- 입력 녹화·전역 단축키: `pynput` · 자동 입력 재생: `PyAutoGUI` · 이미지 처리: `Pillow` · 패키징: `PyInstaller`

---

## 1. 주요 기능

### 녹화
- **마우스**: 이동(기록 간격·최소 이동 거리로 짧은 움직임 합치기), 왼쪽·오른쪽·가운데 클릭, 더블클릭, 버튼 누르기/놓기(길게 누르거나 끌기), 휠 스크롤
- **키보드**: 문자·숫자·기능키·방향키·Enter/Space/Tab/Backspace/Delete·조합키(Ctrl+C 등)
- **연속 글자 묶기**: 연속으로 친 글자는 하나의 ‘텍스트 입력’ 동작으로 저장(한글 자모 조합 지원: `ㅇㅏㄴㄴㅕㅇ` → `안녕`)
- **클릭 동작만 기록(간소화 모드)**, 마우스 이동 기록 끄기, 녹화에서 제외할 키 지정(단축키로 쓰는 키는 자동 제외)
- **민감정보 보호**: 녹화 중에 보호 버튼(기본 `F12`)을 누르면 그동안의 입력은 기록하지 않고, 멈춘 시간은 대기시간에 넣지 않습니다. 비밀번호를 입력할 때 사용하세요.

### 재생·반복
- **별도 작업 스레드**(`PlaybackWorker`)에서 실행해 GUI가 멈추지 않습니다. 진행 상태는 Qt Signal/Slot으로 화면에 표시됩니다.
- 전체 동작 실행 / **선택한 동작부터 실행**
- 일시정지·다시 시작(`F9`), 중지(`F10`), **긴급 중지(`ESC`)**
- 반복 방식: **1회 / 지정 횟수 / 무한 반복(경고 + 안전 한도 100,000회) / 시간 동안 반복**
- 반복 간격, 실행 속도(0.25~4배), 예상 실행 시간 표시
- 실행 전 미리보기: 전체 동작 수, 예상 시간, 반복 횟수, 클릭·키 입력 수, 사용 좌표, 동작 순서
- **안전장치**: 비정상 좌표 감지, 화면 밖 좌표 경고, PyAutoGUI 안전 기능(마우스를 화면 모서리로 옮기면 중지), 오류 시 누르고 있던 키·버튼 자동 해제

### 편집·타임라인
- 목록: 동작 추가/편집/삭제/복제/복사/붙여넣기/위·아래 이동, 다중 선택 후 일괄 삭제
- 편집 항목: 좌표(X·Y), 마우스 버튼, 스크롤 양, 키·조합키, 텍스트, 대기시간, 이름
- **타임라인**: 시간 비율로 동작 블록 표시, 클릭·Ctrl/Shift 다중 선택, **끌어서 순서 변경**, 선택 구간 삭제, Ctrl+휠 확대/축소, 재생 위치 표시

### 해상도 보정
- 녹화 당시 해상도를 매크로에 저장하고, 실행할 때 현재 해상도와 비교해 경고
- 좌표 **비율 보정**과 보정 전후 좌표 **미리보기** 표시(보정 사용 여부 선택 가능)

### 파일·라이브러리·설정
- 새 매크로, 저장, 다른 이름으로 저장, 열기, 최근 파일, 가져오기/내보내기
- `.ocmacro` 검증: 파일 크기(최대 2MB), UTF-8·엄격 JSON(NaN/Infinity 거부), 허용된 동작 유형·항목만, 좌표 0~16,384, 반복 횟수 1~9,999, 시간값 범위, 알 수 없는 항목·코드 차단 — 어떤 문자열도 실행하지 않습니다
- **매크로 라이브러리**: 기본 템플릿 6종(반복 클릭, 특정 키 반복, 페이지 스크롤, 문서 작성 보조, 순서 입력, 대기 후 클릭) + 기본 예제 + 내 라이브러리(저장·복제·이름 바꾸기·삭제)
- 설정: 단축키(변경 가능·중복 검사), 기본 저장 폴더, 테마, 녹화/재생 옵션, 안전 한도 안내
- 도움말: 사용법·단축키·FAQ·오류 해결

### 기본 전역 단축키 (설정에서 변경 가능)

| 기능 | 기본 단축키 |
|---|---|
| 녹화 시작 | F6 |
| 녹화 중지 | F7 |
| 매크로 실행 | F8 |
| 일시정지 / 다시 시작 | F9 |
| 실행 중지 | F10 |
| 긴급 중지 | ESC |
| 민감정보 보호 (녹화 일시 중지) | F12 |

> 단축키 칸을 클릭한 뒤 원하는 키를 누르면 등록됩니다. 수정자 없이 쓰는 단축키는 F1~F24, Esc, Pause, Print Screen, Insert, Delete, Home, End, Page Up/Down, 화살표 키만 가능하며, 조합키(Ctrl+F8 등)도 지원합니다. 겹치는 단축키는 설정 창에서 알려 줍니다.

---

## 2. 설치와 실행

### 소스로 실행 (Windows 10/11, Python 3.10 이상)

```bat
cd macro-maker
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

### EXE 만들기 (Python이 없는 PC에서도 실행)

```bat
build.bat
```

- `build.bat` 이 아이콘을 만들고 PyInstaller로 `dist\OneClickMacroMaker.exe`(단일 파일)를 만듭니다.
- 결과 EXE 하나로 Python 설치 없이 실행됩니다. 처음 실행할 때 Windows SmartScreen이 뜨면 `추가 정보 → 실행`을 누르세요.
- 사용자 데이터(설정·내 매크로)는 `%APPDATA%\OneClickMacroMaker` 폴더에 저장됩니다. (환경변수 `OCM_DATA_DIR`로 위치 변경 가능)

### Linux 등에서 미리보기 렌더링(개발용)

```bash
QT_QPA_PLATFORM=offscreen python scripts/render_previews.py
```

---

## 3. 빠른 사용법

1. **녹화 시작(F6)** → 평소처럼 마우스·키보드로 작업 → **녹화 중지(F7)**
2. 동작 목록/타임라인에서 필요 없는 동작을 지우거나 좌표·대기시간을 고칩니다
3. 오른쪽에서 반복 방식·횟수·간격·속도를 정하고 **실행(F8)** → 미리보기 확인 → 실행
4. **저장(Ctrl+S)** 으로 `.ocmacro` 파일로 보관하거나 **내보내기**로 공유합니다

> 처음이라면 오른쪽의 **매크로 라이브러리**에서 ‘반복 클릭’ 템플릿을 불러와 실행해 보는 것이 가장 쉽습니다.

### 주의해서 사용하세요
- 한글 등 영문 외 텍스트 입력은 Windows에서 클립보드에 잠깐 복사한 뒤 `Ctrl+V`로 붙여넣는 방식으로 재생합니다.
- 실행 대상 프로그램을 ‘관리자 권한으로 실행’했다면 이 프로그램도 관리자 권한으로 실행해야 입력이 전달됩니다.
- 화면 해상도가 다를 때의 비율 보정은 창 위치까지 똑같이 맞춰 주지는 않습니다. 미리보기의 보정 좌표를 확인하세요.
- 온라인 게임 부정행위, 다른 사람의 PC 무단 조작, 보안 우회 등에는 사용하지 마세요. 이 프로그램은 일반적인 개인·사무용 반복 작업 자동화를 위한 도구입니다.
- 프로그램은 어떤 사용 기록도 수집하거나 외부로 전송하지 않습니다.

---

## 4. `.ocmacro` 파일 형식

UTF-8 JSON 한 개의 객체입니다. 예시:

```json
{
  "format": "ocmacro",
  "schema_version": 1,
  "file_version": "1.0.0",
  "name": "반복 클릭",
  "description": "화면 가운데를 1초 간격으로 10번 클릭합니다.",
  "created_at": "2026-12-29T10:00:00",
  "modified_at": "2026-12-29T10:00:00",
  "screen_width": 1920,
  "screen_height": 1080,
  "action_count": 1,
  "actions": [
    {
      "id": "a1b2c3d4e5",
      "type": "click",
      "time_ms": 0,
      "delay_ms": 0,
      "x": 960,
      "y": 540,
      "button": "left"
    }
  ],
  "playback": {
    "repeat_mode": "count",
    "repeat_count": 10,
    "repeat_interval_ms": 1000,
    "speed": 1.0,
    "start_index": 0,
    "duration_ms": 0
  },
  "recording_options": {}
}
```

### 동작 유형(`type`)

| type | 의미 | 주요 필드 |
|---|---|---|
| `move` | 마우스 이동 | x, y |
| `click` / `double_click` | 클릭 / 더블클릭 | x, y, button |
| `mouse_down` / `mouse_up` | 버튼 누르기 / 놓기 | x, y, button |
| `scroll` | 휠 스크롤 | x, y, scroll_amount(양수 위, 음수 아래) |
| `key_down` / `key_up` | 키 누르기 / 떼기 | key, modifiers |
| `key_press` | 키 한 번 누르기(조합키 포함) | key, modifiers |
| `key_type` | 텍스트 입력(붙여넣기) | text |
| `wait` | 대기 | delay_ms |

### 검증 규칙 (`storage/validator.py`)
- 파일 크기 최대 **2MB**, UTF-8(필요 시 BOM 허용), NaN/Infinity 거부, 최상위는 객체
- `format == "ocmacro"`, `schema_version <= 1`
- 최상위·재생·동작·녹화 옵션에 **정해진 항목만** 허용(알 수 없는 항목·코드 문자열 거부)
- 동작 최대 20,000개, 동작 ID 중복 금지, 좌표 **0~16,384**(정수), 대기 최대 1시간, `time_ms` 0 이상
- 버튼은 `left/right/middle`, 키는 단일 출력 가능 문자 또는 허용된 특수키(`enter, tab, space, backspace, delete, esc, insert, home, end, pageup, pagedown, 방향키, capslock, f1~f24` 등)
- 조합키는 `ctrl/alt/shift/win`, 반복 방식은 `once/count/infinite/duration`, 반복 횟수 **1~9,999**, 속도 **0.25~4배**, 시간 반복은 100ms 이상, 최대 24시간

---

## 5. 폴더 구조

```
macro-maker/
├── main.py                  프로그램 진입점
├── requirements.txt
├── README.md
├── build.bat                Windows EXE 빌드 스크립트
├── macro_maker.spec         PyInstaller 설정
├── assets/                  아이콘(icon.ico/png), 스타일 이미지(체크·화살표)
├── data/
│   ├── settings.json        기본 설정값
│   └── macros/              기본 예제 매크로(.ocmacro)
├── models/
│   ├── action.py            동작(Action) 모델·표시 문구
│   ├── macro.py             매크로·재생 옵션 모델
│   └── config.py            녹화 옵션·단축키·앱 설정 모델
├── core/
│   ├── recorder.py          녹화 통합(이벤트 → 동작 목록, 민감정보 보호)
│   ├── mouse_recorder.py    마우스 이동 필터·클릭/더블클릭/누르기·놓기·휠
│   ├── keyboard_recorder.py 키 정규화·조합키·텍스트 묶기·한글 자모 조합
│   ├── playback.py          재생 작업 스레드·반복·일시정지·안전 해제
│   ├── macro_engine.py      Qt 신호/슬롯 래퍼(녹화·재생·단축키)
│   ├── backends.py          입력 백엔드 추상화(PyAutoGUI / Mock), pynput 리스너
│   ├── hotkey_manager.py    전역 단축키 파싱·충돌 검사·리스너
│   ├── safety_manager.py    실행 전 점검(좌표·반복·경고)
│   ├── resolution.py        해상도 비교·좌표 비율 보정·미리보기
│   ├── action_manager.py    동작 편집 도구(추가/삭제/복사/붙여넣기/이동/수정)
│   └── templates.py         기본 매크로 템플릿 6종
├── storage/
│   ├── macro_file.py        .ocmacro 저장·불러오기·내보내기·라이브러리
│   ├── validator.py         파일 검증(보안 규칙)
│   ├── settings.py          설정 저장(JSON)
│   └── paths.py             데이터 폴더 경로
├── gui/
│   ├── main_window.py       메인 창(목록·타임라인·옵션·상태 표시줄)
│   ├── toolbar.py           도구 모음(녹화·실행·긴급 중지…)
│   ├── action_list.py       동작 목록 표
│   ├── timeline.py          타임라인 뷰(끌어서 순서 변경·확대/축소)
│   ├── editor_dialog.py     동작 편집/추가, 매크로 정보
│   ├── preview_dialog.py    실행 전 미리보기(요약·경고·해상도 보정)
│   ├── settings_dialog.py   설정(단축키·저장·테마·녹화·재생·안전)
│   ├── templates_dialog.py  매크로 라이브러리
│   ├── help_dialog.py       사용 설명서
│   ├── theme.py, icons.py, widgets.py
├── scripts/
│   ├── render_previews.py   오프스크린 화면 캡처(미리보기 PNG 생성)
│   ├── make_samples.py      기본 예제 매크로 생성
│   └── make_icon.py         아이콘 생성
├── tests/                   pytest 테스트 모음
└── preview_*.png            렌더링한 화면 미리보기
```

---

## 6. 테스트

```bash
pip install pytest
pytest tests -q
```

- 화면이 없는 리눅스에서는 `QT_QPA_PLATFORM=offscreen` 을 설정하세요(자동 기본값).
- PySide6의 Qt를 불러올 수 없는 환경에서는 GUI 테스트만 자동으로 건너뛰고, 나머지(녹화·재생·검증·저장·편집·안전·단축키) 테스트는 그대로 실행됩니다.
- 리눅스에서 `libxkbcommon.so.0` 등이 없어 Qt import가 실패하면 시스템 라이브러리를 설치하거나 해당 경로를 `LD_LIBRARY_PATH`에 추가한 뒤 실행하세요.

테스트 범위: 녹화 데이터 정리(이동 필터·클릭/더블클릭·조합키·텍스트 묶기·한글 조합·민감정보 보호·지연 계산), 재생 엔진(가상 시계로 지연·속도·반복·시간 반복·무한 안전 한도, 실제 스레드로 일시정지/재시작/중지, 오류 시 키 해제, 해상도 보정), 해상도 보정 계산, `.ocmacro` 저장/불러오기/보안 검증, 동작 편집, 안전 점검, 단축키, Qt 엔진·GUI 오프스크린 스모크.

---

## 7. 화면 미리보기

| 파일 | 내용 |
|---|---|
| `preview_main.png` | 메인 창(다크 테마) — 동작 목록 35개 + 타임라인 |
| `preview_main_light.png` | 메인 창(라이트 테마) |
| `preview_timeline.png` | 타임라인 확대 보기(선택 구간 강조) |
| `preview_editor.png` / `preview_editor_key.png` | 동작 편집 대화상자(클릭 / 조합키) |
| `preview_run_preview.png` | 실행 전 미리보기(해상도 차이 + 좌표 보정 표) |
| `preview_run_warning.png` | 실행 전 미리보기(화면 밖 좌표·무한 반복 경고) |
| `preview_settings.png` / `preview_settings_recording.png` | 설정(단축키 / 녹화 옵션) |
| `preview_library.png` | 매크로 라이브러리 |
| `preview_help.png` | 사용 설명서 |

---

## 8. 알려진 한계

- 실제 마우스·키보드 입력(녹화·재생·전역 단축키)은 Windows에서 `pynput`·`PyAutoGUI`가 설치되어 있어야 동작합니다. 두 패키지가 없으면 프로그램은 목록·편집·미리보기·파일 기능만 있는 상태로 열리고, 녹화·실행 시 한국어 안내를 보여 줍니다.
- 음악·영상 플레이어 전용 미디어 키, 일부 노트북 Fn 키는 키 이름이 다르게 들어올 수 있습니다.
- 화면 전체를 덮는 보안 프로그램(일부 금융·게임 보안)은 자동 입력을 차단할 수 있습니다.
- 매크로 파일은 실행 코드가 없는 순수 JSON 데이터만 담습니다. 외부에서 받은 `.ocmacro`는 항상 검증과 미리보기 확인을 거칩니다.
