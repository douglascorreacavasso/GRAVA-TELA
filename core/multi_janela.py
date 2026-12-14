# -*- coding: utf-8 -*-
"""
multi_janela.py - Grava ate 3 janelas/abas AO MESMO TEMPO, cada uma num
arquivo MP4 PROPRIO, com seu audio isolado por processo (WASAPI process
loopback nativo).

Ideia do Doug:
    - marcar ate 3 janelas/abas (cada uma numa instancia/perfil separado)
    - gravar o VIDEO de cada uma, isolado, num arquivo so dela
    - capturar o AUDIO de cada uma isolado (por processo), na mesma faixa
    - enquanto isso, assistir um filme numa 4a aba que NAO entra em NENHUMA
      das 3 gravacoes (porque e outro processo)

Saida:
    gravacoes/
        ABA1_<titulo>_<ts>.mp4
        ABA2_<titulo>_<ts>.mp4
        ABA3_<titulo>_<ts>.mp4

Limites honestos (Windows):
    - o audio e isolado por PROCESSO (.exe). Duas abas do MESMO Chrome
      compartilham audio -> nao da pra separar. A saida e abrir cada aba
      num PERFIL/instancia diferente (perfil = arvore de processos separada),
      ou em navegadores diferentes (Chrome, Edge, Brave, Firefox).
    - conteudo com DRM (Netflix e cia) pode sair preto na captura de janela.
"""
import os
import re
import time
import threading
from datetime import datetime

try:
    import cv2
except Exception:
    cv2 = None

from .janelas import CapturaJanela
from .audio import CapturaAudio


def _nome_seguro(texto, limite=24):
    """Transforma o titulo da janela em pedaco de nome de arquivo valido."""
    limpo = re.sub(r"[^0-9A-Za-z_-]+", "_", texto).strip("_")
    return (limpo[:limite] or "aba")


class _GravacaoUnica:
    """Grava UMA janela (video + audio isolado) num arquivo proprio."""

    def __init__(self, indice, alvo, cfg, pasta_temp, pasta_saida, on_status):
        self.indice = indice
        self.alvo = alvo
        self.cfg = cfg
        self.pasta_temp = pasta_temp
        self.pasta_saida = pasta_saida
        self._log = on_status

        self.gravando = False
        self.pausado = False
        self._thread = None
        self._cap = None
        self._audio = None
        self._arq_video = None
        self.arquivo_final = None

    def preparar(self, ts):
        etiqueta = _nome_seguro(self.alvo.get("titulo", ""))
        base = f"ABA{self.indice + 1}_{etiqueta}_{ts}"
        self._arq_video = os.path.join(self.pasta_temp, base + "_raw.mp4")
        self.arquivo_final = os.path.join(self.pasta_saida, base + ".mp4")
        self._cap = CapturaJanela(self.alvo["hwnd"])

        # audio isolado por processo (se o usuario quis audio por janela)
        if self.cfg.get("multi_audio_por_janela", True):
            arq_audio = os.path.join(self.pasta_temp, base + "_audio.wav")
            self._audio = CapturaAudio(
                modo="processo", arquivo=arq_audio,
                processo_alvo=self.alvo.get("processo"),
                processo_pid=self.alvo.get("pid"),
                on_status=self._log)

    def iniciar(self):
        self.gravando = True
        if self._audio:
            try:
                self._audio.iniciar()
            except Exception as e:
                self._log(f"[ABA{self.indice+1}] audio falhou: {e}")
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        fps = max(1, int(self.cfg.get("fps", 20)))
        intervalo = 1.0 / fps

        primeiro = self._cap.frame()
        tentativas = 0
        while primeiro is None and tentativas < 15 and self.gravando:
            time.sleep(0.1)
            primeiro = self._cap.frame()
            tentativas += 1
        if primeiro is None:
            self._log(f"[ABA{self.indice+1}] nao capturou a janela "
                      "(DRM ou GPU exclusiva).")
            self.gravando = False
            return

        altura, largura = primeiro.shape[:2]
        largura -= largura % 2
        altura -= altura % 2

        out = None
        for codec_tentativa in ["mp4v", "XVID", "MJPG"]:
            out = cv2.VideoWriter(self._arq_video,
                                  cv2.VideoWriter_fourcc(*codec_tentativa),
                                  fps, (largura, altura))
            if out.isOpened():
                break
            out.release()
            out = None
        if out is None:
            self._log(f"[ABA{self.indice+1}] nenhum codec abriu o VideoWriter.")
            self.gravando = False
            return

        prox = time.time()
        try:
            while self.gravando:
                if self.pausado:
                    time.sleep(0.05)
                    prox = time.time()
                    continue
                frame = self._cap.frame()
                if frame is None:
                    frame = primeiro
                else:
                    primeiro = frame
                if frame.shape[1] != largura or frame.shape[0] != altura:
                    frame = cv2.resize(frame, (largura, altura))
                out.write(frame)

                prox += intervalo
                dorme = prox - time.time()
                if dorme > 0:
                    time.sleep(dorme)
                else:
                    prox = time.time()
        finally:
            out.release()

    def parar(self):
        self.gravando = False
        if self._thread:
            self._thread.join(timeout=15)
        faixa_audio = None
        if self._audio:
            try:
                faixa_audio = self._audio.parar()
            except Exception:
                faixa_audio = None
        return self._finalizar(faixa_audio)

    def _finalizar(self, faixa_audio):
        import shutil
        from . import codec

        if not self._arq_video or not os.path.exists(self._arq_video):
            return None
        try:
            shutil.move(self._arq_video, self.arquivo_final)
        except Exception:
            self.arquivo_final = self._arq_video

        try:
            self.arquivo_final = codec.recodificar(
                self.arquivo_final,
                formato=self.cfg.get("formato_video", "h264"),
                crf=int(self.cfg.get("qualidade_video", 23)),
                arquivo_audio=faixa_audio, on_status=self._log)
        except Exception as e:
            self._log(f"[ABA{self.indice+1}] codec falhou ({e}).")

        # Preserva a faixa original para recuperacao caso o mux falhe.
        try:
            if faixa_audio and os.path.isfile(faixa_audio):
                destino = os.path.splitext(self.arquivo_final)[0] + "_audio_original.wav"
                shutil.move(faixa_audio, destino)
                self._log(f"Audio original preservado: {destino}")
        except OSError as e:
            self._log(f"Audio preservado em {faixa_audio}: {e}")
        return self.arquivo_final


class GravacaoMultiJanela:
    """
    alvos: lista de dicts, cada um:
        {"hwnd": int, "titulo": str, "processo": str, "pid": int}
    Maximo 3. Cada um vira um arquivo MP4 separado.
    """

    def __init__(self, alvos, cfg, pasta_temp, pasta_saida, on_status=None):
        self.alvos = alvos[:3]
        self.cfg = cfg
        self.pasta_temp = pasta_temp
        self.pasta_saida = pasta_saida
        self.on_status = on_status or (lambda m: None)

        self.gravando = False
        self._pausado = False
        self._t_inicio = 0.0
        self._pausa_acumulada = 0.0
        self._pausa_inicio = 0.0
        self._itens = []
        self.arquivos_finais = []

    def _log(self, m):
        print("[multi]", m)
        self.on_status(m)

    def tempo_decorrido(self):
        if not self.gravando:
            return 0.0
        base = time.time() - self._t_inicio - self._pausa_acumulada
        if self._pausado:
            base -= (time.time() - self._pausa_inicio)
        return max(0.0, base)

    @property
    def pausado(self):
        return self._pausado

    @pausado.setter
    def pausado(self, valor):
        self._pausado = bool(valor)
        for item in self._itens:
            item.pausado = self._pausado
            if item._audio:
                item._audio.pausado = self._pausado

    def pausar(self):
        if self._pausado:
            self._pausa_acumulada += time.time() - self._pausa_inicio
        self.pausado = not self.pausado
        if self._pausado:
            self._pausa_inicio = time.time()
        self._log("Pausado." if self.pausado else "Retomado.")

    def iniciar(self):
        if self.gravando or cv2 is None:
            if cv2 is None:
                self._log("ERRO: opencv ausente.")
            return
        if not self.alvos:
            self._log("Nenhuma janela selecionada.")
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self._itens = [
            _GravacaoUnica(i, a, self.cfg, self.pasta_temp,
                           self.pasta_saida, self._log)
            for i, a in enumerate(self.alvos)]
        for item in self._itens:
            item.preparar(ts)

        self.gravando = True
        self._t_inicio = time.time()
        for item in self._itens:
            item.iniciar()
        self._log(f"Gravando {len(self._itens)} aba(s), cada uma num arquivo.")

    def parar(self):
        if not self.gravando:
            return None
        self.gravando = False
        self.arquivos_finais = []
        for item in self._itens:
            try:
                arq = item.parar()
                if arq:
                    self.arquivos_finais.append(arq)
            except Exception as e:
                self._log(f"Falha ao finalizar {item.alvo.get('titulo','?')}: {e}")
        self._log(f"Pronto: {len(self.arquivos_finais)} arquivo(s) gerado(s).")
        return self.arquivos_finais
