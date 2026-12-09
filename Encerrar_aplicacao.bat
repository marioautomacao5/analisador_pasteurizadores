@echo off
echo Encerrando Industrial Analytics...

taskkill /FI "WINDOWTITLE eq Industrial Analytics - Interface*" /IM python.exe

timeout /t 5 /nobreak >nul

taskkill /FI "WINDOWTITLE eq Industrial Analytics - Servico*" /IM python.exe

pause