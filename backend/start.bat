@echo off
REM Copy env if missing
IF NOT EXIST ".env" (
  copy .env.example .env
)
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000