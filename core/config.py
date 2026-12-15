# -*- coding: utf-8 -*-
"""
config.py - Estado/configuracao central do GravadorPro.

Todas as pastas sao relativas a PASTA_BASE (onde fica o main.py).
Nenhum caminho absoluto de usuario e salvo no config.json.
"""
import os
import sys
import copy
import json
import tempfile

EH_WINDOWS = sys.platform.startswith("win")

PASTA_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_SAIDA = os.path.join(PASTA_BASE, "gravacoes")
PASTA_TEMP = os.path.join(PASTA_BASE, "_temp")
ARQ_CONFIG = os.path.join(PASTA_BASE, "config.json")

for _pasta in (PASTA_SAIDA, PASTA_TEMP):
    try:
        os.makedirs(_pasta, exist_ok=True)
    except PermissionError:
        _fallback = os.path.join(tempfile.gettempdir(), "GravadorPro",
                                 os.path.basename(_pasta))
        os.makedirs(_fallback, exist_ok=True)
        if _pasta == PASTA_SAIDA:
            PASTA_SAIDA = _fallback
        else:
            PASTA_TEMP = _fallback

PADRAO = {
    "fps": 20,
    "segmento_segundos": 30,  # 0 desativa a gravacao segmentada
    "reserva_disco_mib": 512,  # minimo livre para captura local
    "qualidade": 80,
    "monitor": 1,
    "regiao": None,

    # alvo da captura: "tela" | "regiao" | "janela"
    "alvo": "tela",
    "janela_hwnd": None,      # preenchido ao escolher uma janela

    # motor de captura de tela: "auto" (GPU->GDI) | "dxgi" (GPU) | "mss" (GDI)
    "backend_captura": "auto",

    # formato final do video: "h264" (menor) | "h265" (menor ainda) | "mp4v" (compativel)
    "formato_video": "h264",
    "qualidade_video": 23,     # crf: menor = melhor qualidade e arquivo maior

    # ---- webcam ----
    "webcam_ativa": False,
    "webcam_indice": 0,
    "webcam_pos": "inferior_direito",
    "webcam_escala": 0.20,

    # ---- audio ----
    # modo: "nenhum" | "mic" | "sistema" | "ambos"
    "audio_modo": "mic",
    "audio_mic_nome": None,
    "audio_offset_ms": 0,  # ajuste manual local: + atrasa, - adianta
    "audio_ganho_mic": 1.0,
    "audio_ganho_sistema": 1.0,
    "audio_processo_alvo": None,   # nome do .exe pro modo "processo"
    "audio_processo_pid": None,    # PID (preferido) pro modo "processo"

    # ---- multi (ate 3 abas, cada uma num arquivo) ----
    "multi_audio_por_janela": True,  # captura o audio isolado de cada aba

    # ---- destaque do mouse ----
    "mouse": {
        "ativo": True,
        "formato": "circulo",     # circulo|anel|quadrado|triangulo|losango|mira
        "cor": "amarelo",
        "tamanho": 28,
        "espessura": 3,
        "opacidade": 0.55,
        "preenchido": False,
        "halo": True,
        "flash_clique": True,
        "desenhar_cursor": True,
    },

    # ---- validacao de qualidade ----
    "validacao_ativa": True,
    "validacao_intervalo": 8,

    "atalhos": {
        "iniciar_parar": "f9",
        "pausar": "f10",
        "regiao": "f4",
        "webcam": "f8",
        "mouse": "f7",
        "disparo_rapido": "f6",
    },

    "remoto_porta": 50007,
    "remoto_senha": "",
}


def _valor_valido(padrao, v):
    """Devolve (aceito, valor). Numero aceita int<->float; bool so aceita bool."""
    if padrao is None:
        return True, v
    if isinstance(padrao, bool) or isinstance(v, bool):
        return isinstance(padrao, bool) and isinstance(v, bool), v
    if isinstance(padrao, (int, float)) and isinstance(v, (int, float)):
        if v != v or v in (float("inf"), float("-inf")):
            return False, v
        if isinstance(padrao, float):
            return True, float(v)
        return (True, int(v)) if float(v).is_integer() else (False, v)
    return isinstance(v, type(padrao)), v


def _mesclar(padrao, salvo):
    """Mescla recursivo pra nao perder chaves novas em config antigo."""
    saida = copy.deepcopy(padrao)
    for k, v in salvo.items():
        if k not in padrao:
            continue
        if isinstance(padrao[k], dict):
            if isinstance(v, dict):
                saida[k] = _mesclar(padrao[k], v)
            continue
        aceito, valor = _valor_valido(padrao[k], v)
        if aceito:
            saida[k] = valor
    return saida


def carregar():
    cfg = copy.deepcopy(PADRAO)
    if os.path.exists(ARQ_CONFIG):
        try:
            with open(ARQ_CONFIG, "r", encoding="utf-8") as f:
                salvo = json.load(f)
            cfg = _mesclar(PADRAO, salvo)
        except Exception as e:
            print("[config] erro ao ler config.json, usando padrao:", e)
    return cfg


def salvar(cfg):
    try:
        temporario = ARQ_CONFIG + ".tmp"
        with open(temporario, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
        os.replace(temporario, ARQ_CONFIG)
    except Exception as e:
        print("[config] erro ao salvar:", e)
