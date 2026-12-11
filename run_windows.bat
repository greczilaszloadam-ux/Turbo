@echo off
REM ESG-jelentes asszisztens inditasa Docker nelkul (Windows)
REM Elofeltetel: Python 3.11+ (python.org). OCR-hez: Tesseract magyar nyelvvel (UB Mannheim).
cd /d %~dp0backend
set PY=python
where python >nul 2>nul || set PY=py
if not exist .venv (
  echo Virtualis kornyezet letrehozasa...
  %PY% -m venv .venv || goto :err
)
call .venv\Scripts\activate.bat || goto :err
echo Csomagok telepitese (elso inditaskor 1-3 perc)...
python -m pip install -r requirements.txt || goto :err
echo.
echo Inditas... a bongeszo par masodperc mulva megnyilik: http://localhost:8000
start "" cmd /c "timeout /t 6 >nul & start http://localhost:8000"
python -m uvicorn app.web.main:app --port 8000
goto :eof
:err
echo.
echo HIBA tortent. Kerlek, keszits kepernyokepet errol az ablakrol.
pause
