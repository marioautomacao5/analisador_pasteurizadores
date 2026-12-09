@echo off
cd /d "%~dp0"

start "Industrial Analytics - Servico" .venv-1\Scripts\python.exe -m central_service

timeout /t 5 /nobreak >nul

start "Industrial Analytics - Interface" .venv-1\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8501