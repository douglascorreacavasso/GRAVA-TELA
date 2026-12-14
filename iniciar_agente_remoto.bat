@echo off
chcp 65001 >nul
title GravadorPro - Agente Remoto
cd /d "%~dp0"

echo ============================================
echo    AGENTE REMOTO - rode NA MAQUINA A SER GRAVADA
echo ============================================
echo.

REM =====================================================================
REM 1) Achar Python 3.9+ (mesma logica do iniciar.bat)
REM =====================================================================
set "PY="

py -3 -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>nul
if not errorlevel 1 set "PY=py -3"

if not defined PY (
    for /f "delims=" %%i in ('where python 2^>nul') do (
        echo %%i | find /i "WindowsApps" >nul
        if errorlevel 1 (
            if not defined PY (
                "%%i" -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>nul
                if not errorlevel 1 set "PY=%%i"
            )
        )
    )
)

if not defined PY (
    for %%p in (
        "%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
        "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
        "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
        "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
        "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
        "%LOCALAPPDATA%\Programs\Python\Python39\python.exe"
        "C:\Python314\python.exe"
        "C:\Python313\python.exe"
        "C:\Python312\python.exe"
        "C:\Python311\python.exe"
        "C:\Python310\python.exe"
        "C:\Python39\python.exe"
    ) do (
        if exist %%p (
            if not defined PY (
                %%p -c "import sys; assert sys.version_info >= (3, 9)" >nul 2>nul
                if not errorlevel 1 set "PY=%%~p"
            )
        )
    )
)

if not defined PY (
    echo [ERRO] Python 3.9+ nao foi encontrado.
    echo.
    echo   O "python" que abre a Microsoft Store NAO serve.
    echo   Instale em https://www.python.org/downloads/
    echo   e marque a caixa "Add python.exe to PATH".
    echo.
    pause
    exit /b 1
)
echo [*] Python encontrado: %PY%
echo.

REM =====================================================================
REM 2) Verificar venv saudavel
REM =====================================================================
if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" -c "import sys; print(sys.version)" >nul 2>nul
    if errorlevel 1 (
        echo [*] venv corrompido. Recriando...
        rmdir /s /q venv >nul 2>nul
    )
)

REM =====================================================================
REM 3) Criar venv e instalar o minimo (so precisa de mss, opencv, numpy)
REM =====================================================================
if not exist "venv\Scripts\python.exe" (
    echo [*] Criando ambiente virtual...
    %PY% -m venv venv
    if not exist "venv\Scripts\python.exe" (
        echo [ERRO] O venv nao foi criado. Verifique a instalacao do Python.
        pause
        exit /b 1
    )
    echo [*] Instalando dependencias do agente remoto...
    call "venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
    call "venv\Scripts\python.exe" -m pip install mss opencv-python numpy --quiet
    if errorlevel 1 (
        echo [ERRO] Falha ao instalar dependencias.
        pause
        exit /b 1
    )
    echo [OK] Pronto.
    echo.
) else (
    "venv\Scripts\python.exe" -c "import cv2, mss, numpy" >nul 2>nul
    if errorlevel 1 (
        echo [*] Dependencias do agente faltando. Reinstalando...
        call "venv\Scripts\python.exe" -m pip install mss opencv-python numpy --quiet
    )
)

REM =====================================================================
REM 4) Perguntar configuracao
REM =====================================================================
set /p SENHA="Defina uma senha para esta sessao: "
set /p PORTA="Porta (Enter = 50007): "
if "%PORTA%"=="" set PORTA=50007

echo.
echo [*] Anote o IP desta maquina (rode 'ipconfig' em outra janela).
echo [*] Iniciando agente na porta %PORTA%...
echo.

call "venv\Scripts\python.exe" core\remoto_agente.py --porta %PORTA% --senha "%SENHA%" --fps 15

echo.
pause
