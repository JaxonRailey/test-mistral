@echo off
rem Avvia l'ascolto della casella e lo riavvia se si ferma (errore, rete, server del modello spento).
rem L'output va in data\listener.log. Per fermarlo: chiudi questa finestra o termina l'attivita pianificata.

cd /d "%~dp0"
if not exist data mkdir data
set PYTHONIOENCODING=utf-8

:loop
echo [%date% %time%] avvio >> data\listener.log
python -u main.py >> data\listener.log 2>&1
echo [%date% %time%] terminato con codice %errorlevel%, riavvio tra 60 secondi >> data\listener.log
timeout /t 60 /nobreak > nul
goto loop
