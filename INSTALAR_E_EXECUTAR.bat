@echo off
title QTS - Instalar e Executar
cd /d "%~dp0"

echo ==========================================
echo        SISTEMA QTS - CONFIGURACAO
echo ==========================================
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo ERRO: Python nao foi encontrado.
    pause
    exit /b 1
)

echo [1/4] Instalando dependencias...
py -m pip install -r requirements.txt
if errorlevel 1 goto erro

echo.
echo [2/4] Criando migrations...
py manage.py makemigrations core
if errorlevel 1 goto erro

echo.
echo [3/4] Criando banco de dados...
py manage.py migrate
if errorlevel 1 goto erro

echo.
echo [4/4] Criando dados de demonstracao...
py manage.py setup_demo
if errorlevel 1 goto erro

echo.
echo ==========================================
echo QTS configurado com sucesso!
echo.
echo Professor:
echo   E-mail: professor@qts.local
echo   Senha:  123456
echo.
echo Gestao:
echo   E-mail: gestao@qts.local
echo   Senha:  123456
echo.
echo Abrindo servidor...
echo ==========================================
echo.

py manage.py runserver
pause
exit /b 0

:erro
echo.
echo ==========================================
echo OCORREU UM ERRO DURANTE A CONFIGURACAO.
echo ==========================================
pause
exit /b 1
