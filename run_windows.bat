@echo off
REM ESG-jelentes asszisztens inditasa Docker nelkul (Windows)
REM Elofeltetel: Python 3.11+ (python.org, "Add to PATH" bepipalva)
REM OCR-hez (szkennelt dokumentumok): Tesseract magyar nyelvvel - https://github.com/UB-Mannheim/tesseract/wiki
cd /d %~dp0backend
if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
echo.
echo Megnyitas: http://localhost:8000
start http://localhost:8000
python -m uvicorn app.web.main:app --port 8000
