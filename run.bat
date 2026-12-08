@echo off
set "APP_NAME=Blue Recorder"
title %APP_NAME% - Inicializador

echo ==========================================
echo    %APP_NAME% - System Check
echo ==========================================

:: 1. Verificar instalacao do Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERRO] Python nao encontrado no PATH do sistema.
    echo Por favor, instale o Python 3.10 ou superior.
    pause
    exit /b
)

:: 2. Gerenciar Ambiente Virtual (.venv)
if not exist .venv (
    echo [INFO] Ambiente virtual nao encontrado. Criando venv...
    python -m venv .venv
)

:: Valida se o interpretador do venv realmente funciona (venv pode estar quebrado/obsoleto)
.venv\Scripts\python.exe --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [AVISO] Ambiente virtual corrompido ou apontando para Python inexistente.
    echo [INFO] Recriando venv limpo...
    rmdir /s /q .venv
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo [ERRO] Falha ao criar o ambiente virtual.
        pause
        exit /b
    )
)

echo [INFO] Ativando ambiente virtual...
call .venv\Scripts\activate

:: 3. Sincronizar dependencias
echo [INFO] Verificando e instalando bibliotecas...
python -m pip install --upgrade pip --quiet
pip install -r requirements.txt --quiet

:: 4. Testes Iniciais: Validar FFmpeg (Essencial para o motor)
echo [INFO] Testando presenca do FFmpeg...
ffmpeg -version >nul 2>&1
if %errorlevel% neq 0 (
    echo [AVISO] FFmpeg nao encontrado. O motor de gravacao nao ira funcionar.
    echo Baixe em ffmpeg.org e adicione ao PATH do Windows.
)

:: 5. Testes Iniciais: Validar DLLs do PyQt6 (Prevencao de erros de import)
python -c "from PyQt6.QtCore import QCoreApplication" >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERRO] Falha de integridade nas DLLs do PyQt6. 
    echo Tentando correcao automatica via reinstall...
    pip install --force-reinstall PyQt6 PyQt6-Qt6 --quiet
)

:: 6. Carregar Aplicacao
echo [INFO] Carregando interface principal...
python main.py

if %errorlevel% neq 0 (
    echo.
    echo [!] O aplicativo encerrou com erro (Code: %errorlevel%).
    pause
)