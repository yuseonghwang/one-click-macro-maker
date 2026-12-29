@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ==================================================
echo   원클릭 매크로 메이커 - Windows EXE 빌드
echo ==================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [오류] Python을 찾지 못했습니다.
    echo        https://www.python.org/downloads/ 에서 Python 3.10 이상을 설치하고
    echo        설치 첫 화면에서 "Add python.exe to PATH" 를 꼭 체크해 주세요.
    pause
    exit /b 1
)

echo [1/3] 필요한 패키지 설치 중 (PySide6, pynput, PyAutoGUI, Pillow, PyInstaller) ...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo [오류] 패키지 설치에 실패했습니다. 인터넷 연결을 확인해 주세요.
    pause
    exit /b 1
)

echo.
echo [2/3] 아이콘 생성 및 EXE 빌드 중 ...
python scripts\make_icon.py
python -m PyInstaller --noconfirm --clean macro_maker.spec
if errorlevel 1 (
    echo [오류] PyInstaller 빌드에 실패했습니다.
    pause
    exit /b 1
)

echo.
echo [3/3] 완료!
echo   결과 파일 : dist\OneClickMacroMaker.exe
echo   참고       : 이 EXE 하나로 Python 없이 실행됩니다. 저장한 매크로(.ocmacro)와 설정은
echo                %%APPDATA%%\OneClickMacroMaker 폴더에 보관됩니다.
echo.
pause
endlocal
