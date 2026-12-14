# -*- coding: utf-8 -*-
"""
Simulacoes de estresse do GravadorPro. Executa o codigo real do programa.

Uso:  venv\\Scripts\\python tests\\simulacao_estresse.py [semente] [--sem-captura]

--sem-captura pula os testes que gravam a tela e abrem janelas.
"""
import contextlib
import copy
import io
import json
import math
import os
import random
import shutil
import socket
import struct
import sys
import tempfile
import threading
import time
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import cv2
import numpy as np

from core import config, gravador, legendas, multi_janela, validacao
from core.remoto_cliente import ClienteRemoto

SEMENTE = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 2026
SEM_CAPTURA = "--sem-captura" in sys.argv
rng = random.Random(SEMENTE)
falhas = Counter()
exemplos = {}
totais = Counter()


def falhar(grupo, motivo, entrada):
    chave = (grupo, motivo[:150])
    falhas[chave] += 1
    exemplos.setdefault(chave, repr(entrada)[:300])


def executar(grupo, qtd, caso):
    inicio = time.time()
    for _ in range(qtd):
        entrada = None
        try:
            entrada = caso()
        except AssertionError as e:
            falhar(grupo, f"assert: {e}", e)
        except Exception as e:
            falhar(grupo, f"{type(e).__name__}: {e}", e)
        totais[grupo] += 1
    erros = sum(v for k, v in falhas.items() if k[0] == grupo)
    print(f"{grupo:<26} {qtd:>7} casos  {erros:>6} falhas  {time.time()-inicio:6.1f}s",
          flush=True)


# ---------- A) config.json corrompido ou editado a mao ----------
VALORES = [None, True, False, 0, 1, -1, 7, 2.5, 1.0, 20.0, float("nan"), float("inf"),
           "", "abc", "20", [], [1, 2], {}, {"x": 1}, {"ativo": "sim"}, 10 ** 12]
PADRAO_INTACTO = copy.deepcopy(config.PADRAO)


def conferir_tipos(padrao, saida):
    assert set(padrao) == set(saida), "chaves diferentes"
    for k, p in padrao.items():
        v = saida[k]
        if p is None:
            continue
        assert type(v) is type(p), f"{k}: {type(v).__name__} != {type(p).__name__}"
        if isinstance(p, dict):
            conferir_tipos(p, v)
        if isinstance(p, float):
            assert math.isfinite(v), f"{k} nao finito"


def caso_config():
    def sortear(padrao):
        salvo = {}
        for k, p in padrao.items():
            if rng.random() < 0.5:
                salvo[k] = sortear(p) if isinstance(p, dict) and rng.random() < 0.5 \
                    else rng.choice(VALORES)
        if rng.random() < 0.2:
            salvo["chave_estranha"] = rng.choice(VALORES)
        return salvo
    saida = config._mesclar(config.PADRAO, sortear(config.PADRAO))
    conferir_tipos(config.PADRAO, saida)
    saida["mouse"]["ativo"] = "alterado"
    assert config.PADRAO == PADRAO_INTACTO, "PADRAO foi alterado"


# ---------- B) webcam sobre frames de qualquer tamanho ----------
def lado():
    sorte = rng.random()
    if sorte < 0.25:
        return rng.randint(1, 100)
    if sorte < 0.9:
        return rng.randint(100, 800)
    return rng.choice([1280, 1920])


def caso_webcam():
    g = gravador.Gravador.__new__(gravador.Gravador)
    g.cfg = {"webcam_escala": rng.choice([0.0, 0.01, 0.1, 0.2, 0.5, 1.0, 3.0]),
             "webcam_pos": rng.choice(["inferior_direito", "inferior_esquerdo",
                                       "superior_direito", "superior_esquerdo", "x"])}
    g._lock_webcam = threading.Lock()
    g._frame_webcam = np.zeros((lado(), lado(), 3), np.uint8)
    frame = np.zeros((lado(), lado(), 3), np.uint8)
    forma = frame.shape
    saida = g._compor_webcam(frame)
    assert saida.shape == forma, f"forma mudou {forma} -> {saida.shape}"


# ---------- C) ida e volta de SRT ----------
PASTA = tempfile.mkdtemp(prefix="gravadorpro_sim_")
ARQ_SRT = os.path.join(PASTA, "t.srt")
TRECHOS = ["ola", "ação ñ ü", "日本語", "a --> b", "1", "00:00:01,000", "tem  espaco",
           "linha1\nlinha2", "!?;:'\"", ""]


def caso_srt():
    t = 0.0
    segs = []
    for _ in range(rng.randint(0, 6)):
        ini = t + rng.random() * 5
        fim = ini + rng.random() * 5
        t = fim
        segs.append({"inicio": ini, "fim": fim, "texto": rng.choice(TRECHOS)})
    legendas.salvar_srt(segs, ARQ_SRT)
    lidos = legendas.carregar_srt(ARQ_SRT)
    validos = [s for s in segs if s["texto"]]
    assert len(lidos) == len(validos), f"{len(validos)} viraram {len(lidos)}"
    for a, b in zip(validos, lidos):
        assert abs(a["inicio"] - b["inicio"]) < 0.002, "inicio divergiu"
        assert abs(a["fim"] - b["fim"]) < 0.002, "fim divergiu"
        assert a["texto"].replace("\n", " ") == b["texto"], "texto divergiu"


# ---------- D) escape de caminho no filtro do ffmpeg ----------
def desfazer_token(s, terminadores=""):
    """Mesmas regras do av_get_token do ffmpeg."""
    saida, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            assert i + 1 < len(s), "barra solta no fim"
            saida.append(s[i + 1])
            i += 2
        elif c == "'":
            fim = s.find("'", i + 1)
            assert fim >= 0, "aspa sem fechar"
            saida.append(s[i + 1:fim])
            i = fim + 1
        else:
            assert c not in terminadores, f"terminador {c!r} sem escape"
            saida.append(c)
            i += 1
    return "".join(saida)


def caso_escape():
    letras = "ab1 ¨çã日'\\/:[],;=%.-"
    caminho = "".join(rng.choice(letras) for _ in range(rng.randint(1, 40)))
    filtro = "'" + legendas._escapar_filtro(caminho) + "'"
    grafo = desfazer_token(filtro, "[],;")
    opcao = desfazer_token(grafo, ":")
    assert opcao == caminho.replace("\\", "/"), f"{caminho!r} virou {opcao!r}"


# ---------- E) validador com imagens de todo tipo ----------
def caso_validador():
    v = validacao.ValidadorGravacao(intervalo_amostra=1)
    w, h = rng.randint(2, 640), rng.randint(2, 480)
    fixo = np.full((h, w, 3), 90, np.uint8)
    for n in range(rng.randint(1, 10)):
        tipo = rng.choice("pbrfm")
        if tipo == "p":
            frame = np.zeros((h, w, 3), np.uint8)
        elif tipo == "b":
            frame = np.full((h, w, 3), 255, np.uint8)
        elif tipo == "r":
            frame = np.random.randint(0, 255, (h, w, 3), np.uint8)
        elif tipo == "f":
            frame = fixo
        else:
            frame = fixo.copy()
            frame[: max(1, h // 2), : max(1, w // 2)] = 0
        v.registrar_frame(frame, n * rng.random() * 3)
    assert 0 <= v.nota_saude() <= 100, "nota fora da faixa"
    assert "SAUDE" in v.gerar_relatorio("x.mp4"), "relatorio incompleto"


# ---------- F) cronometro com pausas ----------
class RelogioFalso:
    agora = 1000.0

    def time(self):
        return RelogioFalso.agora

    def sleep(self, _):
        pass


def caso_cronometro():
    if rng.random() < 0.5:
        g = multi_janela.GravacaoMultiJanela([], {}, PASTA, PASTA)
    else:
        g = gravador.Gravador.__new__(gravador.Gravador)
        g.pausado = False
        g.audio = None
        g.on_status = lambda m: None
    g.gravando = True
    g._t_inicio = RelogioFalso.agora
    g._pausa_acumulada = 0.0
    g._pausa_inicio = 0.0
    esperado = 0.0
    for _ in range(rng.randint(1, 12)):
        passo = rng.random() * 10
        RelogioFalso.agora += passo
        if not g.pausado:
            esperado += passo
        if rng.random() < 0.4:
            g.pausar()
        assert abs(g.tempo_decorrido() - esperado) < 1e-6, "cronometro errado"


# ---------- G) cliente remoto contra servidor local de verdade ----------
def jpeg(w=320, h=240):
    img = np.random.randint(0, 255, (h, w, 3), np.uint8)
    return cv2.imencode(".jpg", img)[1].tobytes()


def teste_remoto(cenario):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    porta = srv.getsockname()[1]
    liberar = threading.Event()

    def servidor():
        con, _ = srv.accept()
        try:
            con.recv(100)
            if cenario == "senha_errada":
                con.sendall(b"NO\n")
                return
            if cenario == "fecha_na_hora":
                return
            con.sendall(b"OK\n")
            if cenario == "tamanho_invalido":
                con.sendall(struct.pack(">I", 0xFFFFFFFF))
                return
            if cenario == "lixo":
                dados = b"nao sou jpeg"
                for _ in range(5):
                    con.sendall(struct.pack(">I", len(dados)) + dados)
                return
            if cenario == "corta_no_meio":
                d = jpeg()
                con.sendall(struct.pack(">I", len(d)) + d)
                con.sendall(struct.pack(">I", len(d)) + d[:50])
                return
            for i in range(20):
                d = jpeg(321, 241) if cenario == "muda_resolucao" and i > 9 else jpeg()
                con.sendall(struct.pack(">I", len(d)) + d)
            if cenario == "silencio":
                liberar.wait(20)
        except OSError:
            pass
        finally:
            con.close()
            srv.close()

    threading.Thread(target=servidor, daemon=True).start()
    pasta = tempfile.mkdtemp(dir=PASTA)
    c = ClienteRemoto("127.0.0.1", porta, "s", pasta, fps=10)
    c.iniciar()
    inicio = time.time()
    if cenario == "silencio":
        time.sleep(1.0)
    else:
        while c.gravando and time.time() - inicio < 15:
            time.sleep(0.02)
        assert not c.gravando, "cliente nao terminou sozinho"
    t = time.time()
    arquivo = c.parar()
    liberar.set()
    assert time.time() - t < 3, "parar demorou demais"
    assert not c._thread.is_alive(), "thread continuou viva"
    espera_video = cenario in ("normal", "muda_resolucao", "silencio", "corta_no_meio")
    if espera_video:
        assert arquivo and os.path.exists(arquivo), "video nao salvo"
        cap = cv2.VideoCapture(arquivo)
        ok, _ = cap.read()
        cap.release()
        assert ok, "video salvo nao abre"
    else:
        assert arquivo is None, f"arquivo fantasma: {arquivo}"


# ---------- H) ffmpeg de verdade com nome de arquivo dificil ----------
def teste_ffmpeg_legenda():
    pasta = tempfile.mkdtemp(dir=PASTA)
    nome = os.path.join(pasta, "a'b [c], d;e ¨ç %f")
    os.makedirs(nome)
    video = os.path.join(nome, "v.mp4")
    srt = os.path.join(nome, "l'g, [1].srt")
    out = cv2.VideoWriter(video, cv2.VideoWriter_fourcc(*"mp4v"), 10, (320, 240))
    for _ in range(20):
        out.write(np.full((240, 320, 3), 80, np.uint8))
    out.release()
    legendas.salvar_srt([{"inicio": 0.0, "fim": 2.0, "texto": "teste"}], srt)
    logs = []
    saida = legendas.embutir_legendas(video, srt, on_status=logs.append)
    assert saida != video and os.path.getsize(saida) > 0, f"falhou: {logs}"
    assert not any("metodo 2" in m for m in logs), f"so o metodo 2 passou: {logs}"


# ---------- I) captura real: GDI, tela, janela e multi-janela ----------
def teste_gdi_e_captura():
    import ctypes
    import tkinter as tk
    from core.janelas import CapturaJanela

    raiz = tk.Tk()
    raiz.title("simulacao GravadorPro")
    raiz.geometry("320x240")
    tk.Label(raiz, text="simulacao").pack()
    raiz.update()
    hwnd = ctypes.windll.user32.GetParent(raiz.winfo_id()) or raiz.winfo_id()

    def bombear(segundos):
        fim = time.time() + segundos
        while time.time() < fim:
            raiz.update()
            time.sleep(0.01)

    def parar_bombeando(objeto):
        # PrintWindow depende da janela responder, entao o Tk segue ativo
        resultado = []
        t = threading.Thread(target=lambda: resultado.append(objeto.parar()))
        t.start()
        while t.is_alive():
            bombear(0.05)
        return resultado[0] if resultado else None

    try:
        k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        u32.GetGuiResources.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        contar = lambda: u32.GetGuiResources(k32.GetCurrentProcess(), 0)
        cap = CapturaJanela(hwnd)
        for _ in range(5):
            cap.frame()
        antes = contar()
        boas = sum(cap.frame() is not None for _ in range(2000))
        depois = contar()
        print(f"  GDI: {antes} -> {depois} em 2000 frames ({boas} capturados)")
        assert boas > 1900, f"so {boas} frames capturados"
        assert depois - antes < 10, f"vazou {depois - antes} objetos GDI"

        pasta = tempfile.mkdtemp(dir=PASTA)
        for alvo in ("tela", "janela"):
            cfg = copy.deepcopy(config.PADRAO)
            cfg.update(audio_modo="nenhum", alvo=alvo, janela_hwnd=hwnd, fps=10)
            g = gravador.Gravador(cfg, pasta, pasta)
            g.iniciar()
            assert g.gravando, f"{alvo}: nao iniciou"
            bombear(1.0)
            g.pausar()
            bombear(0.5)
            assert g.tempo_decorrido() < 1.3, f"{alvo}: pausa no cronometro"
            g.pausar()
            bombear(1.0)
            final = parar_bombeando(g)
            assert final and os.path.exists(final), f"{alvo}: sem arquivo final"
            v = cv2.VideoCapture(final)
            ok, _ = v.read()
            v.release()
            assert ok, f"{alvo}: video nao abre"

        cfg = copy.deepcopy(config.PADRAO)
        cfg.update(fps=10, multi_audio_por_janela=False)
        m = multi_janela.GravacaoMultiJanela(
            [{"hwnd": hwnd, "titulo": "sim'ula/cao", "processo": "", "pid": 0}],
            cfg, pasta, pasta)
        m.iniciar()
        bombear(1.5)
        arquivos = parar_bombeando(m)
        assert arquivos and os.path.exists(arquivos[0]), "multi sem arquivo"
    finally:
        raiz.destroy()


def teste_avulso(grupo, funcao, *args):
    inicio = time.time()
    try:
        funcao(*args)
        situacao = "OK"
    except AssertionError as e:
        falhar(grupo, f"assert: {e}", args)
        situacao = f"FALHOU: {e}"
    except Exception as e:
        falhar(grupo, f"{type(e).__name__}: {e}", args)
        situacao = f"ERRO: {type(e).__name__}: {e}"
    totais[grupo] += 1
    print(f"{grupo:<26} {' '.join(map(str, args)):<18} {situacao}  "
          f"{time.time()-inicio:.1f}s", flush=True)


def principal():
    print(f"semente={SEMENTE}  python={sys.version.split()[0]}  "
          f"cv2={cv2.__version__}  numpy={np.__version__}\n")
    tempo_real = time

    def calado(caso):
        def rodar():
            with contextlib.redirect_stdout(io.StringIO()):
                return caso()
        return rodar

    executar("config", 40000, caso_config)
    executar("webcam", 40000, caso_webcam)
    executar("srt", 30000, caso_srt)
    executar("escape_ffmpeg", 20000, caso_escape)
    executar("validador", 5000, caso_validador)

    multi_janela.time = gravador.time = RelogioFalso()
    try:
        executar("cronometro", 20000, calado(caso_cronometro))
    finally:
        multi_janela.time = gravador.time = tempo_real
    sinteticos = sum(totais.values())

    print()
    for cenario in ("normal", "senha_errada", "fecha_na_hora", "tamanho_invalido",
                    "lixo", "corta_no_meio", "muda_resolucao", "silencio"):
        for _ in range(3):
            teste_avulso("remoto", teste_remoto, cenario)

    if shutil.which("ffmpeg"):
        teste_avulso("ffmpeg_legenda", teste_ffmpeg_legenda)
    else:
        print("ffmpeg_legenda: PULADO (ffmpeg nao esta no PATH)")

    if SEM_CAPTURA or not sys.platform.startswith("win"):
        print("captura real: PULADA")
    else:
        teste_avulso("captura_real", teste_gdi_e_captura)

    print(f"\nSimulacoes sinteticas: {sinteticos}   "
          f"Total com testes reais: {sum(totais.values())}")
    if falhas:
        print(f"FALHAS: {sum(falhas.values())}\n")
        for (grupo, motivo), n in falhas.most_common():
            print(f"[{grupo}] {n}x  {motivo}")
    else:
        print("NENHUMA FALHA.")
    shutil.rmtree(PASTA, ignore_errors=True)
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(principal())
