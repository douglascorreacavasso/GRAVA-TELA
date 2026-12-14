# -*- coding: utf-8 -*-
"""
bootstrap.py - Verificacao e instalacao automatica de dependencias.

Este modulo e chamado ANTES de qualquer outro do GravadorPro.
Ele verifica cada componente necessario e tenta instalar o que falta,
sem depender de nada que nao esteja na stdlib do Python.

Funciona em Windows E Linux. Cada verificacao devolve um resultado
claro (ok/aviso/erro) pra mostrar ao usuario antes de abrir a interface.
"""
import os
import sys
import shutil
import platform
import subprocess
import importlib

EH_WINDOWS = sys.platform.startswith("win")
EH_LINUX = sys.platform.startswith("linux")
EH_MAC = sys.platform == "darwin"

PASTA_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_VENV = os.path.join(PASTA_BASE, "venv")


class ResultadoVerificacao:
    def __init__(self, componente, status, mensagem, detalhe=""):
        self.componente = componente
        self.status = status  # "ok", "aviso", "erro"
        self.mensagem = mensagem
        self.detalhe = detalhe

    def __repr__(self):
        icone = {"ok": "✔", "aviso": "⚠", "erro": "✘"}.get(self.status, "?")
        return f"[{icone}] {self.componente}: {self.mensagem}"


def _executar(cmd, timeout=120):
    try:
        r = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW if EH_WINDOWS else 0)
        return r.returncode == 0, r.stdout + r.stderr
    except FileNotFoundError:
        return False, "comando nao encontrado"
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as e:
        return False, str(e)


def _python_do_venv():
    if EH_WINDOWS:
        return os.path.join(PASTA_VENV, "Scripts", "python.exe")
    return os.path.join(PASTA_VENV, "bin", "python3")


def _pip_do_venv():
    py = _python_do_venv()
    return [py, "-m", "pip"]


# ============================================================
# 1. Verificar Python
# ============================================================
def verificar_python():
    versao = platform.python_version()
    major, minor = sys.version_info[:2]

    if major < 3 or (major == 3 and minor < 9):
        return ResultadoVerificacao(
            "Python", "erro",
            f"Python {versao} muito antigo. Minimo: 3.9.",
            "Instale de https://www.python.org/downloads/")

    return ResultadoVerificacao(
        "Python", "ok", f"Python {versao} ({sys.executable})")


# ============================================================
# 2. Verificar/criar venv
# ============================================================
def verificar_venv():
    py_venv = _python_do_venv()

    if os.path.exists(py_venv):
        ok, saida = _executar([py_venv, "-c", "import sys; print(sys.version)"])
        if ok:
            return ResultadoVerificacao("venv", "ok", "Ambiente virtual existente OK.")
        # venv corrompido: apaga e recria
        try:
            shutil.rmtree(PASTA_VENV, ignore_errors=True)
        except Exception:
            pass

    # cria o venv
    try:
        subprocess.run(
            [sys.executable, "-m", "venv", PASTA_VENV],
            check=True, capture_output=True, text=True, timeout=120)
    except Exception as e:
        return ResultadoVerificacao(
            "venv", "erro", f"Nao consegui criar o venv: {e}",
            f"Tente manualmente: {sys.executable} -m venv venv")

    if not os.path.exists(py_venv):
        return ResultadoVerificacao(
            "venv", "erro", "venv criado mas python nao encontrado dentro.",
            "O Python pode ser um stub da Microsoft Store. Instale o Python real.")

    return ResultadoVerificacao("venv", "ok", "Ambiente virtual criado.")


# ============================================================
# 3. Verificar/instalar pip
# ============================================================
def verificar_pip():
    pip = _pip_do_venv()
    ok, _ = _executar(pip + ["--version"])
    if ok:
        # atualiza pip silenciosamente
        _executar(pip + ["install", "--upgrade", "pip", "--quiet"])
        return ResultadoVerificacao("pip", "ok", "pip disponivel.")

    # tenta instalar pip via ensurepip
    py = _python_do_venv()
    ok2, _ = _executar([py, "-m", "ensurepip", "--upgrade"])
    if ok2:
        return ResultadoVerificacao("pip", "ok", "pip instalado via ensurepip.")

    return ResultadoVerificacao(
        "pip", "erro", "pip nao disponivel e nao consegui instalar.",
        "Reinstale o Python marcando a opcao pip.")


# ============================================================
# 4. Verificar/instalar dependencias Python
# ============================================================
_DEPS_OBRIGATORIAS = [
    ("mss", "mss>=9.0.1"),
    ("cv2", "opencv-python>=4.8.0"),
    ("numpy", "numpy>=1.24.0"),
    ("PIL", "pillow>=10.0.0"),
]

_DEPS_OPCIONAIS_WINDOWS = [
    ("soundcard", "soundcard>=0.4.3", "captura de audio do sistema"),
    ("soundfile", "soundfile>=0.12.1", "gravacao de audio em WAV"),
    ("keyboard", "keyboard>=0.13.5", "atalhos globais (precisa de admin)"),
]

_DEPS_OPCIONAIS_LINUX = [
    ("soundfile", "soundfile>=0.12.1", "gravacao de audio em WAV"),
    ("keyboard", "keyboard>=0.13.5", "atalhos globais (precisa de root)"),
]

_DEPS_OPCIONAIS_EXTRAS = [
    ("dxcam", "dxcam", "captura GPU (so Windows, opcional)"),
]


def _verificar_modulo(nome_import):
    try:
        importlib.import_module(nome_import)
        return True
    except ImportError:
        return False


def _instalar_pacote(pacote):
    pip = _pip_do_venv()
    ok, saida = _executar(pip + ["install", pacote, "--quiet"], timeout=300)
    return ok, saida


def verificar_dependencias():
    resultados = []
    py = _python_do_venv()

    # obrigatorias
    faltando = []
    for modulo, pacote in _DEPS_OBRIGATORIAS:
        ok, _ = _executar([py, "-c", f"import {modulo}"])
        if not ok:
            faltando.append(pacote)

    if faltando:
        resultados.append(ResultadoVerificacao(
            "deps", "aviso", f"Instalando {len(faltando)} dependencia(s)..."))
        for pacote in faltando:
            ok, saida = _instalar_pacote(pacote)
            if ok:
                resultados.append(ResultadoVerificacao(
                    pacote.split(">=")[0], "ok", f"{pacote} instalado."))
            else:
                resultados.append(ResultadoVerificacao(
                    pacote.split(">=")[0], "erro",
                    f"Falha ao instalar {pacote}.",
                    saida[:200] if saida else ""))
    else:
        resultados.append(ResultadoVerificacao(
            "deps", "ok", "Todas as dependencias obrigatorias OK."))

    # opcionais por plataforma
    opcionais = _DEPS_OPCIONAIS_WINDOWS if EH_WINDOWS else _DEPS_OPCIONAIS_LINUX
    for modulo, pacote, descricao in opcionais:
        ok, _ = _executar([py, "-c", f"import {modulo}"])
        if not ok:
            ok2, _ = _instalar_pacote(pacote)
            if ok2:
                resultados.append(ResultadoVerificacao(
                    modulo, "ok", f"{modulo} instalado ({descricao})."))
            else:
                resultados.append(ResultadoVerificacao(
                    modulo, "aviso",
                    f"{modulo} nao instalou ({descricao}).",
                    "O programa funciona sem, mas com funcionalidade reduzida."))
        else:
            resultados.append(ResultadoVerificacao(
                modulo, "ok", f"{modulo} OK ({descricao})."))

    # dxcam so no Windows
    if EH_WINDOWS:
        ok, _ = _executar([py, "-c", "import dxcam"])
        if not ok:
            ok2, _ = _instalar_pacote("dxcam")
            if ok2:
                resultados.append(ResultadoVerificacao(
                    "dxcam", "ok", "dxcam instalado (captura GPU)."))
            else:
                resultados.append(ResultadoVerificacao(
                    "dxcam", "aviso",
                    "dxcam nao instalou (captura GPU desabilitada).",
                    "O programa usa MSS (captura padrao)."))

    return resultados


# ============================================================
# 5. Verificar ffmpeg
# ============================================================
def verificar_ffmpeg():
    if shutil.which("ffmpeg"):
        ok, saida = _executar(["ffmpeg", "-version"])
        if ok:
            primeira = saida.split("\n")[0] if saida else "?"
            return ResultadoVerificacao(
                "ffmpeg", "ok", f"ffmpeg encontrado: {primeira[:60]}")

    # tenta instalar automaticamente
    if EH_WINDOWS:
        # tenta via winget
        ok, _ = _executar(["winget", "install", "ffmpeg", "--accept-source-agreements",
                           "--accept-package-agreements", "--silent"], timeout=300)
        if ok and shutil.which("ffmpeg"):
            return ResultadoVerificacao(
                "ffmpeg", "ok", "ffmpeg instalado via winget.")

    elif EH_LINUX:
        # tenta via apt, dnf, pacman
        for cmd in (["sudo", "apt-get", "install", "-y", "ffmpeg"],
                    ["sudo", "dnf", "install", "-y", "ffmpeg"],
                    ["sudo", "pacman", "-S", "--noconfirm", "ffmpeg"]):
            ok, _ = _executar(cmd, timeout=300)
            if ok and shutil.which("ffmpeg"):
                return ResultadoVerificacao(
                    "ffmpeg", "ok", "ffmpeg instalado via gerenciador de pacotes.")

    return ResultadoVerificacao(
        "ffmpeg", "aviso",
        "ffmpeg nao encontrado. Video grava normal, mas audio nao sera juntado ao MP4.",
        "Windows: winget install ffmpeg  |  Linux: sudo apt install ffmpeg")


# ============================================================
# 6. Verificar tkinter
# ============================================================
def verificar_tkinter():
    try:
        import tkinter
        return ResultadoVerificacao("tkinter", "ok", "tkinter disponivel.")
    except ImportError:
        if EH_LINUX:
            return ResultadoVerificacao(
                "tkinter", "erro",
                "tkinter ausente. A interface grafica nao vai abrir.",
                "Instale: sudo apt install python3-tk  (ou equivalente da sua distro)")
        return ResultadoVerificacao(
            "tkinter", "erro", "tkinter ausente.",
            "Reinstale o Python marcando a opcao tkinter/tk.")


# ============================================================
# 7. Verificar dependencias de sistema no Linux
# ============================================================
def verificar_sistema_linux():
    resultados = []
    if not EH_LINUX:
        return resultados

    # xdotool ou xdg-utils pra abrir pasta
    if shutil.which("xdg-open"):
        resultados.append(ResultadoVerificacao(
            "xdg-open", "ok", "xdg-open disponivel."))
    else:
        resultados.append(ResultadoVerificacao(
            "xdg-open", "aviso", "xdg-open nao encontrado.",
            "Instale: sudo apt install xdg-utils"))

    # PulseAudio / PipeWire pra audio
    if shutil.which("pactl") or shutil.which("pw-cli"):
        resultados.append(ResultadoVerificacao(
            "audio", "ok", "Sistema de audio detectado (Pulse/PipeWire)."))
    else:
        resultados.append(ResultadoVerificacao(
            "audio", "aviso",
            "PulseAudio/PipeWire nao detectado.",
            "A captura de audio do sistema pode nao funcionar."))

    return resultados


# ============================================================
# Executar tudo
# ============================================================
def executar_bootstrap(on_status=None):
    """
    Roda todas as verificacoes em sequencia.
    on_status(str) e chamado a cada passo.
    Retorna (ok: bool, resultados: list[ResultadoVerificacao]).
    ok=True se nao ha erros fatais.
    """
    log = on_status or print
    resultados = []

    passos = [
        ("Verificando Python...", verificar_python),
        ("Verificando tkinter...", verificar_tkinter),
        ("Verificando ambiente virtual...", verificar_venv),
        ("Verificando pip...", verificar_pip),
        ("Verificando dependencias...", verificar_dependencias),
        ("Verificando ffmpeg...", verificar_ffmpeg),
    ]

    if EH_LINUX:
        passos.append(("Verificando sistema Linux...", verificar_sistema_linux))

    for msg, func in passos:
        log(msg)
        try:
            resultado = func()
            if isinstance(resultado, list):
                resultados.extend(resultado)
                for r in resultado:
                    log(repr(r))
            else:
                resultados.append(resultado)
                log(repr(resultado))
        except Exception as e:
            r = ResultadoVerificacao("bootstrap", "erro", f"Erro inesperado: {e}")
            resultados.append(r)
            log(repr(r))

    erros = [r for r in resultados if r.status == "erro"]
    avisos = [r for r in resultados if r.status == "aviso"]

    log("")
    if erros:
        log(f"*** {len(erros)} ERRO(S) encontrado(s). O programa pode nao funcionar. ***")
        for e in erros:
            log(f"  {repr(e)}")
            if e.detalhe:
                log(f"    -> {e.detalhe}")
    elif avisos:
        log(f"Tudo pronto ({len(avisos)} aviso(s) — funcionalidade parcial).")
    else:
        log("Tudo pronto. Nenhum problema.")

    return len(erros) == 0, resultados


if __name__ == "__main__":
    ok, _ = executar_bootstrap()
    if not ok:
        input("\nPressione ENTER pra sair...")
        sys.exit(1)
