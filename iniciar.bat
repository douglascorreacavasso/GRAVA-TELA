@echo off
chcp 65001 >nul
title GravadorPro
cd /d "%~dp0"

echo ============================================
echo             GravadorPro - iniciando
echo ============================================
echo.

REM =====================================================================
REM 1) Achar um Python 3 DE VERDADE (ignorando o stub da Microsoft Store)
REM    Tenta VARIAS formas ate achar um que funcione.
REM    Ordem: py -3 (launcher) -> python no PATH (fora de WindowsApps)
REM           -> caminhos comuns de instalacao manual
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

REM Tenta caminhos comuns caso nao esteja no PATH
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
    echo   e marque a caixa "Add python.exe to PATH". Depois rode de novo.
    echo.
    echo   Versao minima necessaria: Python 3.9
    echo.
    pause
    exit /b 1
)
echo [*] Python encontrado: %PY%
echo.

REM =====================================================================
REM 2) Verificar se o venv existente esta saudavel
REM    Se o venv foi criado por outra maquina ou outro Python, recria.
REM =====================================================================
if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" -c "import sys; print(sys.version)" >nul 2>nul
    if errorlevel 1 (
        echo [*] venv existente esta corrompido ou foi criado em outra maquina.
        echo [*] Recriando ambiente virtual...
        rmdir /s /q venv >nul 2>nul
    )
)

REM =====================================================================
REM 3) Ambiente virtual (venv). Cria so na 1a vez ou se precisou recriar.
REM =====================================================================
if not exist "venv\Scripts\python.exe" (
    echo [*] Criando ambiente virtual ^(1a vez^)...
    %PY% -m venv venv
    if not exist "venv\Scripts\python.exe" (
        echo [ERRO] O venv nao foi criado.
        echo        Possiveis causas:
        echo          - Python e um stub da Microsoft Store
        echo          - Sem permissao de escrita nesta pasta
        echo.
        echo        Tente rodar manualmente:
        echo            %PY% -m venv venv
        echo.
        pause
        exit /b 1
    )

    echo [*] Instalando dependencias ^(pode demorar alguns minutos^)...
    call "venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
    call "venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo [ERRO] Falha ao instalar dependencias. Veja as mensagens acima.
        echo.
        pause
        exit /b 1
    )

    echo [*] Instalando captura por GPU ^(dxcam, opcional^)...
    call "venv\Scripts\python.exe" -m pip install dxcam >nul 2>nul
    if errorlevel 1 (
        echo [AVISO] dxcam nao instalou. O programa usa a captura padrao ^(MSS^).
    )
    echo [OK] Ambiente pronto.
    echo.
) else (
    REM Verifica se as dependencias obrigatorias estao instaladas
    "venv\Scripts\python.exe" -c "import cv2, mss, numpy, PIL" >nul 2>nul
    if errorlevel 1 (
        echo [*] Dependencias faltando no venv. Reinstalando...
        call "venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet
    )
)

REM =====================================================================
REM 4) ffmpeg? (opcional, so avisa). O audio isolado por app NAO precisa.
REM =====================================================================
where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo [AVISO] ffmpeg nao encontrado. O video grava normal, mas juntar o
    echo         audio ao MP4 fica indisponivel. Para ter: winget install ffmpeg
    echo.
)

REM =====================================================================
REM 5) Roda o programa. Se ele fechar com erro, a janela FICA aberta.
REM =====================================================================
echo [*] Abrindo GravadorPro...
echo.
call "venv\Scripts\python.exe" main.py
set "SAIDA=%errorlevel%"

echo.
if not "%SAIDA%"=="0" (
    echo [ERRO] O programa terminou com codigo %SAIDA%.
    echo        Copie as mensagens acima se precisar de ajuda.
) else (
    echo Programa encerrado normalmente.
)
echo.
pause
