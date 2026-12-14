# -*- coding: utf-8 -*-
"""
navegador.py - Abre janelas de navegador ISOLADAS (cada uma num processo
proprio), pra que o áudio de cada uma possa ser gravado separado.

Por que isso existe:
    O Windows separa áudio por PROCESSO (.exe), não por aba. Todas as abas de
    UMA janela do Chrome/Edge caem no mesmo processo -> som misturado. Abrindo
    cada conteúdo numa instância com "--user-data-dir" diferente, cada uma vira
    um processo separado -> o GravadorPro consegue capturar o som de cada uma
    isolado (WASAPI process loopback).

Só navegadores baseados em Chromium (Edge, Chrome, Brave, Opera, Vivaldi)
aceitam "--user-data-dir". Firefox usa "-P/--no-remote" (perfis nomeados).
"""
import os
import sys
import subprocess

import shutil

EH_WINDOWS = sys.platform.startswith("win")
EH_LINUX = sys.platform.startswith("linux")

# nome amigavel -> nome do executavel no App Paths do registro (Windows)
_EXES_WIN = {
    "Edge": "msedge.exe",
    "Chrome": "chrome.exe",
    "Brave": "brave.exe",
    "Opera": "opera.exe",
    "Vivaldi": "vivaldi.exe",
    "Firefox": "firefox.exe",
}

# nome amigavel -> nomes de comando no Linux
_EXES_LINUX = {
    "Chrome": ["google-chrome", "google-chrome-stable"],
    "Chromium": ["chromium", "chromium-browser"],
    "Firefox": ["firefox"],
    "Brave": ["brave-browser", "brave-browser-stable"],
    "Edge": ["microsoft-edge", "microsoft-edge-stable"],
    "Vivaldi": ["vivaldi", "vivaldi-stable"],
    "Opera": ["opera"],
}

_CHROMIUM = {"msedge.exe", "chrome.exe", "brave.exe", "opera.exe", "vivaldi.exe",
             "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
             "brave-browser", "brave-browser-stable", "microsoft-edge",
             "microsoft-edge-stable", "vivaldi", "vivaldi-stable", "opera"}


def _do_registro(exe):
    """Caminho do executavel via App Paths do Windows, ou None."""
    if not EH_WINDOWS:
        return None
    try:
        import winreg
    except ImportError:
        return None
    base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, base + "\\" + exe) as k:
                valor, _ = winreg.QueryValueEx(k, None)
                caminho = valor.strip('"')
                if os.path.exists(caminho):
                    return caminho
        except (FileNotFoundError, OSError):
            continue
    return None


def _do_path_linux(nomes):
    """Procura executavel no PATH do Linux."""
    for nome in nomes:
        caminho = shutil.which(nome)
        if caminho:
            return nome, caminho
    return None, None


def navegadores_instalados():
    """Lista [(nome_amigavel, exe, caminho)] dos navegadores encontrados."""
    achados = []
    if EH_WINDOWS:
        for nome, exe in _EXES_WIN.items():
            caminho = _do_registro(exe)
            if caminho:
                achados.append((nome, exe, caminho))
    elif EH_LINUX:
        for nome, nomes_cmd in _EXES_LINUX.items():
            exe, caminho = _do_path_linux(nomes_cmd)
            if caminho:
                achados.append((nome, exe, caminho))
    return achados


def abrir_isolado(caminho_exe, exe, pasta_perfis, indice, url=None):
    """
    Abre uma janela isolada (processo próprio) do navegador.

    caminho_exe   -> caminho completo do .exe
    exe           -> nome do executavel (pra saber se é chromium)
    pasta_perfis  -> pasta onde ficam os perfis isolados
    indice        -> 1,2,3... (cada índice = um perfil/processo)
    url           -> abre já nesse endereço (opcional)

    Retorna o subprocess.Popen, ou levanta excecao.
    """
    exe_base = os.path.basename(exe).lower()
    perfil = os.path.join(pasta_perfis, f"rec{indice}")
    os.makedirs(perfil, exist_ok=True)

    if exe_base in _CHROMIUM:
        cmd = [caminho_exe,
               f"--user-data-dir={perfil}",
               "--new-window",
               "--no-first-run",
               "--no-default-browser-check"]
        if url:
            cmd.append(url)
    elif exe_base in ("firefox.exe", "firefox"):
        cmd = [caminho_exe, "-no-remote", "-profile", perfil]
        if url:
            cmd.append(url)
    else:
        cmd = [caminho_exe]
        if url:
            cmd.append(url)

    try:
        return subprocess.Popen(cmd)
    except FileNotFoundError:
        raise FileNotFoundError(
            f"Executavel nao encontrado: {caminho_exe}")
    except PermissionError:
        raise PermissionError(
            f"Sem permissao pra executar: {caminho_exe}")
