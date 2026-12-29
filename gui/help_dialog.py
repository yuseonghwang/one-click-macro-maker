"""도움말 대화상자(사용법·단축키·FAQ·오류 해결)."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout

from core.hotkey_manager import hotkey_display
from models.config import APP_NAME, APP_VERSION, DEFAULT_HOTKEYS, HOTKEY_ACTION_LABELS, HOTKEY_ORDER
from . import theme


def _hotkey_table_rows(hotkeys: dict[str, str] | None = None) -> str:
    hk = hotkeys or DEFAULT_HOTKEYS
    rows = []
    for action in HOTKEY_ORDER:
        rows.append(
            f"<tr><td>{HOTKEY_ACTION_LABELS[action]}</td><td><b>{hotkey_display(hk.get(action, ''))}</b></td></tr>"
        )
    return "".join(rows)


def build_help_html(hotkeys: dict[str, str] | None = None) -> str:
    pal = theme.current_palette()
    accent = pal["accent"]
    muted = pal["text_muted"]
    warn = pal["warning"]
    return f"""
<html><body>
<h3 style="color:{accent};">{APP_NAME} 사용 설명서 <span style="color:{muted}; font-size:11px;">v{APP_VERSION}</span></h3>
<p>마우스 클릭과 키보드 입력을 녹화해서 원하는 만큼 반복 실행하는 Windows용 매크로 프로그램입니다.
모든 데이터는 내 컴퓨터에만 저장되며 인터넷으로 보내지 않습니다.</p>

<p style="color:{muted};">
<a href="#start">1. 빠른 시작</a> ·
<a href="#record">2. 녹화하기</a> ·
<a href="#play">3. 실행하기</a> ·
<a href="#edit">4. 동작 편집</a> ·
<a href="#file">5. 저장·불러오기</a> ·
<a href="#hotkey">6. 단축키</a> ·
<a href="#resolution">7. 해상도 보정</a> ·
<a href="#faq">8. FAQ</a> ·
<a href="#error">9. 오류 해결</a>
</p>

<h4 id="start" style="color:{accent};">1. 빠른 시작 (3단계)</h4>
<ol>
<li><b>녹화 시작</b>(F6)을 누르고 평소처럼 마우스와 키보드로 작업합니다.</li>
<li><b>녹화 중지</b>(F7)를 누르면 동작 목록과 타임라인이 만들어집니다.</li>
<li>반복 횟수와 간격을 정하고 <b>실행</b>(F8)을 누르면 확인 창 뒤에 그대로 반복됩니다.</li>
</ol>
<p>처음이라면 <b>매크로 라이브러리</b>에서 ‘반복 클릭’ 같은 기본 템플릿을 불러와 실행해 보는 것이 가장 쉽습니다.</p>

<h4 id="record" style="color:{accent};">2. 녹화하기</h4>
<ul>
<li><b>마우스 이동</b>: 설정한 기록 간격(기본 50ms)과 최소 이동 거리(기본 5px)로 짧은 움직임을 합쳐 기록합니다. 움직임이 너무 많아지면 설정에서 간격을 늘리거나 ‘클릭 동작만 기록’을 켜세요.</li>
<li><b>클릭·더블클릭·누르기/놓기·휠</b>: 짧게 누르고 떼면 클릭, 오래 누르고 있으면 누르기/놓기로 기록합니다. 같은 자리를 빠르게 두 번 클릭하면 더블클릭이 됩니다.</li>
<li><b>키보드</b>: 글자는 연속으로 친 내용을 하나의 ‘텍스트 입력’으로 묶습니다(한글은 자모를 조합해 ‘안녕’처럼 저장). Ctrl+C 같은 조합키는 Ctrl 누르기 → C 누르기 → C 떼기 → Ctrl 떼기로 기록합니다.</li>
<li><b>민감정보 보호</b>: 녹화 중에 <b>민감정보 보호</b> 버튼(기본 F12)을 누르면 비밀번호를 입력하는 동안 녹화가 잠시 멈춥니다. 다시 누르면 이어서 기록되며, 멈춘 시간은 대기시간에 들어가지 않습니다.</li>
<li><b>녹화에서 제외할 키</b>: 설정 &gt; 녹화에서 지정할 수 있고, 단축키로 쓰는 키(F6~F10, Esc 등)는 자동으로 기록하지 않습니다.</li>
</ul>
<p style="color:{warn};"><b>주의:</b> 녹화 중에는 F7(녹화 중지)과 F12(민감정보 보호)만 단축키로 동작합니다.</p>

<h4 id="play" style="color:{accent};">3. 실행하기</h4>
<ul>
<li><b>반복 방식</b>: 1회 실행 / 지정 횟수 반복 / 무한 반복 / 시간 동안 반복 중에서 고릅니다. 무한 반복은 중지할 때까지 계속되며, 안전을 위해 최대 100,000회에서 자동으로 멈춥니다.</li>
<li><b>반복 간격·실행 속도</b>: 반복 간격은 회차 사이의 쉬는 시간, 실행 속도는 대기시간을 나누는 배수입니다(2배 = 두 배 빠르게).</li>
<li><b>선택한 동작부터 실행</b>: 목록이나 타임라인에서 동작을 고른 뒤 마우스 오른쪽 버튼 &gt; ‘선택한 동작부터 실행’을 쓰거나, 미리보기 창에서 시작 위치를 확인하세요.</li>
<li><b>일시정지/다시 시작</b>(F9), <b>중지</b>(F10), <b>긴급 중지</b>(ESC): 실행 중에는 언제든 멈출 수 있습니다. ESC는 다른 키보다 우선해서 즉시 멈춥니다.</li>
<li><b>안전 기능</b>: PyAutoGUI 안전 기능이 켜져 있어 마우스를 화면 모서리로 옮기면 실행이 멈춥니다. 실행 중 오류가 나면 누르고 있던 키와 마우스 버튼을 모두 뗀 뒤 멈춥니다.</li>
</ul>

<h4 id="edit" style="color:{accent};">4. 동작 편집과 타임라인</h4>
<ul>
<li>목록에서 동작을 더블클릭하거나 오른쪽 버튼 &gt; <b>동작 편집</b>으로 좌표·키·대기시간·이름을 바꿉니다.</li>
<li>Ctrl/Shift+클릭으로 여러 동작을 고른 뒤 한꺼번에 삭제하거나 복사·붙여넣기·복제할 수 있습니다.</li>
<li>타임라인에서는 동작 블록을 <b>끌어서 순서를 바꾸고</b>, 선택 구간을 삭제할 수 있습니다. Ctrl+휠로 확대/축소합니다.</li>
<li>동작 추가 대화상자에서는 ‘현재 커서 위치’ 버튼으로 좌표를 바로 채울 수 있습니다.</li>
</ul>

<h4 id="file" style="color:{accent};">5. 저장·불러오기·공유</h4>
<ul>
<li>매크로 파일 확장자는 <b>.ocmacro</b> 이고 내용은 JSON 텍스트입니다. 이름·녹화 해상도·동작 목록·반복 설정이 들어갑니다.</li>
<li><b>내보내기</b>로 파일을 만들어 다른 사람에게 건네고, 받은 파일은 <b>가져오기</b>로 엽니다. 가져온 파일은 내용 요약을 보여 준 뒤 확인을 받습니다.</li>
<li>외부 파일은 크기(최대 2MB)·JSON 형식·허용된 동작 유형·좌표 범위·반복 횟수·시간값을 검사하고, 알 수 없는 항목이나 코드는 거부합니다.</li>
<li>파일을 공유할 때는 비밀번호나 개인정보가 텍스트 입력 동작에 들어 있지 않은지 꼭 확인하세요.</li>
</ul>

<h4 id="hotkey" style="color:{accent};">6. 단축키 (설정 &gt; 단축키에서 변경)</h4>
<table cellspacing="4" cellpadding="4">
<tr><th align="left">기능</th><th align="left">기본 단축키</th></tr>
{_hotkey_table_rows(hotkeys)}
</table>
<p>다른 프로그램이 같은 키를 쓰고 있으면 그 키는 동작하지 않을 수 있습니다. 그럴 때는 Ctrl+F8 같은 조합키로 바꿔 주세요.
겹치는 단축키가 있으면 설정 창에서 알려 줍니다.</p>

<h4 id="resolution" style="color:{accent};">7. 화면 해상도가 다를 때</h4>
<ul>
<li>녹화할 때의 화면 해상도를 매크로에 저장합니다. 실행할 때 화면이 다르면 미리보기 창에서 경고와 함께 <b>좌표 비율 보정</b> 결과를 보여 줍니다.</li>
<li>보정을 켜면 모든 좌표를 현재 화면 비율에 맞게 바꾸고 화면 안으로 제한합니다.</li>
<li>비율 보정은 창 위치까지 똑같이 맞춰 주지는 않습니다. 미리보기 표의 보정 좌표를 확인한 뒤 실행하세요.</li>
</ul>

<h4 id="faq" style="color:{accent};">8. 자주 묻는 질문</h4>
<p><b>Q. 동작이 너무 많아요.</b><br>설정 &gt; 녹화에서 ‘이동 기록 간격’을 80~100ms로 늘리거나 ‘클릭 동작만 기록’을 켜고 다시 녹화하세요. 목록에서 필요 없는 동작을 골라 한꺼번에 삭제해도 됩니다.</p>
<p><b>Q. 한글이 입력되지 않아요.</b><br>한글 등 영문 외 텍스트는 Windows에서 클립보드에 잠깐 복사한 뒤 Ctrl+V로 붙여넣는 방식으로 입력합니다. 실행 중 클립보드를 쓰는 다른 프로그램이 있으면 잠시 멈춰 주세요.</p>
<p><b>Q. 무한 반복은 어떻게 멈추나요?</b><br>F10(중지) 또는 ESC(긴급 중지)를 누르면 멈춥니다. 프로그램 창이 활성화되어 있지 않아도 단축키가 동작합니다.</p>
<p><b>Q. 매크로를 다른 컴퓨터에서 쓰고 싶어요.</b><br>.ocmacro 파일을 내보내서 옮긴 뒤 ‘가져오기’로 불러오세요. 해상도가 다르면 좌표 비율 보정을 확인하세요.</p>
<p><b>Q. 인터넷으로 정보가 나가나요?</b><br>아니요. 이 프로그램은 100% 오프라인으로 동작하고 사용 기록을 수집하거나 외부로 전송하지 않습니다.</p>

<h4 id="error" style="color:{accent};">9. 오류 해결</h4>
<ul>
<li><b>“pynput 패키지가 필요합니다”</b>: 명령 프롬프트에서 <code>pip install -r requirements.txt</code> 를 실행한 뒤 다시 시작하세요.</li>
<li><b>“PyAutoGUI 패키지를 불러올 수 없습니다”</b>: <code>pip install pyautogui</code> 를 실행하세요.</li>
<li><b>녹화가 시작되지 않거나 입력이 안 들어옴</b>: 보안 프로그램이 키보드·마우스 감시를 막고 있는지 확인하세요. 일부 게임·보안 프로그램은 자동 입력을 차단합니다.</li>
<li><b>실행해도 클릭이 안 됨</b>: 실행 대상 창을 관리자 권한으로 열었다면 이 프로그램도 관리자 권한으로 실행해야 입력이 전달됩니다.</li>
<li><b>마우스가 화면 모서리로 갔다</b>: PyAutoGUI의 안전 기능입니다. 매크로 좌표가 화면 밖이 아닌지 확인하세요.</li>
<li><b>파일이 열리지 않음</b>: 파일이 손상되었거나 .ocmacro 형식이 아닐 수 있습니다. 오류 메시지에 적힌 항목을 확인하세요.</li>
</ul>
<p style="color:{muted}; font-size:11px;">이 프로그램은 일반적인 개인·사무용 반복 작업 자동화를 위한 도구입니다. 온라인 게임 부정행위, 다른 사람의 PC 무단 조작 등에는 사용하지 마세요.</p>
</body></html>
"""


class HelpDialog(QDialog):
    """사용 설명서 대화상자."""

    def __init__(self, hotkeys: dict[str, str] | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("도움말 · 사용 설명서")
        self.setModal(True)
        self.resize(760, 680)
        self.setMinimumSize(600, 480)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(8)
        self.browser = QTextBrowser(self)
        self.browser.setOpenExternalLinks(False)
        self.browser.setHtml(build_help_html(hotkeys))
        self.browser.setStyleSheet("QTextBrowser { padding: 10px; line-height: 150%; }")
        root.addWidget(self.browser, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        close_btn = buttons.button(QDialogButtonBox.StandardButton.Close)
        close_btn.setText("닫기")
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        close_btn.clicked.connect(self.accept)
        root.addWidget(buttons)
