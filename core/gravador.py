# -*- coding: utf-8 -*-
"""
gravador.py - Motor de captura.

Alvos possiveis (cfg["alvo"]):
    "tela"    -> monitor inteiro (cfg["monitor"])
    "regiao"  -> retangulo em cfg["regiao"]
    "janela"  -> UMA janela especifica (cfg["janela_hwnd"]), capturada mesmo
                 sem estar na frente. Nesse modo o mouse NAO e desenhado,
                 porque a captura e do conteudo da janela, nao da tela.
"""
import os
import sys
import time
import shutil
import threading
import subprocess
from datetime import datetime

try:
    import numpy as np
except ImportError:
    np = None

try:
    import cv2
except ImportError:
    cv2 = None

try:
    import mss
except ImportError:
    mss = None

EH_WINDOWS = sys.platform.startswith("win")

from .audio import CapturaAudio
from .destaque_mouse import DestaqueMouse
from .validacao import ValidadorGravacao
from .captura_tela import CapturaTela
from .espaco import ReservaDisco
from .segmentos import EscritorSegmentado, juntar
from .cadencia import CadenciaCFR
from .codec import validar_offset_audio

if EH_WINDOWS:
    from .janelas import CapturaJanela
else:
    CapturaJanela = None


def tem_ffmpeg():
    return shutil.which("ffmpeg") is not None


class Gravador:
    def __init__(self, cfg, pasta_temp, pasta_saida, on_status=None):
        self.cfg = cfg
        self._audio_offset_ms = validar_offset_audio(cfg.get("audio_offset_ms", 0))
        self.pasta_temp = pasta_temp
        self.pasta_saida = pasta_saida
        self.on_status = on_status or (lambda msg: None)

        self.gravando = False
        self.pausado = False

        self._thread_video = None
        self._thread_webcam = None
        self._frame_webcam = None
        self._lock_webcam = threading.Lock()
        self._webcam_cap = None

        self.audio = None
        self.validador = None
        self.destaque = DestaqueMouse(cfg.get("mouse", {}))

        self._arq_video = None
        self._arq_audio = None
        self.arquivo_final = None
        self.arquivo_relatorio = None

        self._t_inicio = 0.0
        self._pausa_acumulada = 0.0
        self._pausa_inicio = 0.0
        self.motivo_encerramento = None
        self._reserva = None
        self._pasta_segmentos = None
        self.frames_entregues = 0
        self.frames_compensados = 0
        self.fps_captura = None

    def _log(self, msg):
        print("[gravador]", msg)
        self.on_status(msg)

    def tempo_decorrido(self):
        if not self.gravando:
            return 0.0
        base = time.monotonic() - self._t_inicio - self._pausa_acumulada
        if self.pausado:
            base -= (time.monotonic() - self._pausa_inicio)
        return max(0.0, base)

    def _interromper(self, motivo):
        self.motivo_encerramento = motivo
        self.gravando = False
        if self.audio:
            self.audio.pausado = True
        self._log(motivo)

    def _verificar_disco(self):
        if self._reserva:
            motivo = self._reserva.verificar()
            if motivo:
                self._interromper(motivo)
                return False
        return True

    def _executar_captura(self, loop):
        try:
            loop()
        except Exception as e:
            self._interromper(f"Falha na captura: {e}")
        finally:
            self.gravando = False

    # ---------- controle ----------
    def iniciar(self):
        if self.gravando or self._thread_video is not None:
            return
        if cv2 is None:
            self._log("ERRO: falta opencv-python. Rode o iniciar.bat/sh pra instalar.")
            return
        if np is None:
            self._log("ERRO: falta numpy. Rode o iniciar.bat/sh pra instalar.")
            return

        alvo = self.cfg.get("alvo", "tela")

        if alvo == "janela" and CapturaJanela is None:
            self._log("Captura de janela indisponivel neste sistema. "
                      "Escolha tela ou regiao explicitamente.")
            return

        if alvo != "janela" and mss is None:
            try:
                from PIL import ImageGrab
                self._log("mss ausente, usando PIL como fallback.")
            except ImportError:
                self._log("ERRO: falta mss e pillow. "
                          "Rode o iniciar.bat/sh pra instalar.")
                return

        self.motivo_encerramento = None
        try:
            for pasta in (self.pasta_temp, self.pasta_saida):
                os.makedirs(pasta, exist_ok=True)
            self._reserva = ReservaDisco((self.pasta_temp, self.pasta_saida),
                                         self.cfg.get("reserva_disco_mib", 512))
            motivo = self._reserva.verificar(forcar=True)
        except (OSError, ValueError, TypeError) as e:
            motivo = f"Falha preparando armazenamento: {e}"
        if motivo:
            self._interromper(motivo)
            return

        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self._arq_video = os.path.join(self.pasta_temp, f"video_{ts}.mp4")
        self._pasta_segmentos = None
        self.frames_entregues = 0
        self.frames_compensados = 0
        self.fps_captura = None
        self._arq_audio = os.path.join(self.pasta_temp, f"audio_{ts}.wav")
        self.arquivo_final = os.path.join(self.pasta_saida, f"GRAVACAO_{ts}.mp4")

        self.audio = None
        self.arquivo_relatorio = None
        self._frame_webcam = None
        self.gravando = True
        self.pausado = False
        self._pausa_acumulada = 0.0
        self._t_inicio = time.monotonic()

        if self.cfg.get("validacao_ativa", True):
            self.validador = ValidadorGravacao(
                intervalo_amostra=self.cfg.get("validacao_intervalo", 8),
                on_alerta=self._log)
        else:
            self.validador = None

        if self.cfg.get("webcam_ativa"):
            self._iniciar_webcam()

        modo_audio = self.cfg.get("audio_modo", "mic")
        if modo_audio != "nenhum":
            self.audio = CapturaAudio(
                modo=modo_audio,
                arquivo=self._arq_audio,
                nome_mic=self.cfg.get("audio_mic_nome"),
                ganho_mic=self.cfg.get("audio_ganho_mic", 1.0),
                ganho_sistema=self.cfg.get("audio_ganho_sistema", 1.0),
                processo_alvo=self.cfg.get("audio_processo_alvo"),
                processo_pid=self.cfg.get("audio_processo_pid"),
                on_status=self._log)
            self.audio.iniciar()

        if alvo == "janela":
            self._thread_video = threading.Thread(
                target=self._executar_captura, args=(self._loop_janela,), daemon=True)
        else:
            self._thread_video = threading.Thread(
                target=self._executar_captura, args=(self._loop_tela,), daemon=True)
        self._log("Iniciando captura...")
        self._thread_video.start()

    def pausar(self):
        if not self.gravando:
            return
        agora = time.monotonic()
        if self.pausado:
            self._pausa_acumulada += agora - self._pausa_inicio
            self.pausado = False
        else:
            self._pausa_inicio = agora
            self.pausado = True
        if self.audio:
            self.audio.pausado = self.pausado
        self._log("Pausado." if self.pausado else "Retomado.")

    def parar(self):
        if not self.gravando and self._thread_video is None:
            return None
        self.gravando = False
        self.pausado = False
        if self.audio:
            self.audio.pausado = True
        self._log("Finalizando...")

        if self._thread_video:
            self._thread_video.join(timeout=15)
            if self._thread_video.is_alive():
                self._log("Captura ainda encerrando; temporarios preservados. Tente STOP novamente.")
                return None
            self._thread_video = None
        self._parar_webcam()

        try:
            self._arq_audio = self.audio.parar() if self.audio else None
        except Exception as e:
            self._log(f"Erro ao parar audio: {e}")
            self._arq_audio = None

        final = self._finalizar()

        if self.validador and final:
            self.arquivo_relatorio = self.validador.salvar(final)
            self._log(f"Pronto. Saude: {self.validador.nota_saude()}/100")
        else:
            self._log(f"Pronto: {final}" if final else "Nenhum video valido produzido.")
        return final

    def _abrir_writer(self, fps, largura, altura):
        tamanho = (largura, altura)

        def fabrica(caminho, codec, taxa, dimensoes):
            return cv2.VideoWriter(caminho, cv2.VideoWriter_fourcc(*codec),
                                   taxa, dimensoes)

        segundos = max(0, min(3600, int(self.cfg.get("segmento_segundos", 30))))
        if segundos and tem_ffmpeg():
            self._pasta_segmentos = os.path.splitext(self._arq_video)[0] + "_segmentos"
            out = EscritorSegmentado(self._pasta_segmentos, fabrica, fps,
                                     tamanho, segundos)
            if out.isOpened():
                self._log(f"Protecao por segmentos de {segundos}s de video ativa.")
                return out
            out.release()
            return None
        if segundos:
            self._log("FFmpeg ausente: gravacao sem protecao por segmentos.")
        for codec in ("mp4v", "XVID", "MJPG"):
            out = fabrica(self._arq_video, codec, fps, tamanho)
            if out.isOpened():
                return out
            out.release()
        return None

    # ---------- captura de TELA / REGIAO ----------
    def _regiao_ou_monitor(self, sct):
        if self.cfg.get("alvo") == "regiao" and self.cfg.get("regiao"):
            reg = self.cfg["regiao"]
            return {"left": reg["left"], "top": reg["top"],
                    "width": reg["width"], "height": reg["height"]}
        idx = self.cfg.get("monitor", 1)
        try:
            return sct.monitors[idx]
        except IndexError:
            return sct.monitors[1]

    def _loop_tela(self):
        fps = max(1, int(self.cfg.get("fps", 20)))
        self.fps_captura = fps
        cadencia = CadenciaCFR(fps)
        intervalo = 1.0 / fps
        mostrar_mouse = self.cfg.get("mouse", {}).get("ativo", True)

        # monta a regiao (ou None p/ monitor inteiro)
        regiao = None
        deslocamento = (0, 0)
        if self.cfg.get("alvo") == "regiao" and self.cfg.get("regiao"):
            r = self.cfg["regiao"]
            regiao = r
            deslocamento = (r["left"], r["top"])

        preferir = self.cfg.get("backend_captura", "auto")   # auto|dxgi|mss
        cap = CapturaTela(regiao=regiao, monitor=self.cfg.get("monitor", 1),
                          preferir=preferir, on_status=self._log)

        w0, h0 = cap.tamanho()
        if w0 < 2 or h0 < 2:
            cap.fechar()
            self._interromper("ERRO: tamanho de captura de tela invalido.")
            return

        largura = w0 - (w0 % 2)
        altura = h0 - (h0 % 2)

        try:
            out = self._abrir_writer(fps, largura, altura)
        except Exception:
            cap.fechar()
            raise
        if out is None:
            cap.fechar()
            self._interromper("ERRO: nenhum codec conseguiu abrir o VideoWriter.")
            return

        self._log("Gravando...")
        ultimo = None
        pretos_seguidos = 0
        ja_trocou = False
        prox = time.monotonic()
        try:
            while self.gravando:
                if not self._verificar_disco():
                    break
                if self.pausado:
                    time.sleep(0.05); prox = time.monotonic(); continue

                frame = cap.grab()
                if frame is None:
                    # dxcam devolve None quando a tela nao mudou -> repete
                    if ultimo is None:
                        time.sleep(0.005)
                        prox = time.monotonic()
                        continue
                    frame = ultimo
                else:
                    # detecta tela preta persistente e tenta trocar de backend
                    # UMA vez (DXGI -> MSS). Se continuar preto, e DRM mesmo.
                    if not ja_trocou and cap.backend == "dxgi" \
                            and cap.esta_preto(frame):
                        pretos_seguidos += 1
                        if pretos_seguidos >= fps:   # ~1s de preto
                            ja_trocou = True
                            if cap.trocar_para_mss():
                                self._log("Tela preta no DXGI: troquei pro MSS. "
                                          "Se continuar preto, e conteudo "
                                          "protegido (DRM) e nao ha o que fazer.")
                            continue
                    else:
                        pretos_seguidos = 0

                    if frame.shape[1] != largura or frame.shape[0] != altura:
                        frame = cv2.resize(frame, (largura, altura))
                    ultimo = frame

                if self.validador:
                    try:
                        self.validador.registrar_frame(frame, self.tempo_decorrido())
                    except Exception:
                        pass

                frame = frame.copy()
                if mostrar_mouse:
                    try:
                        frame = self.destaque.aplicar(frame, deslocamento)
                    except Exception:
                        pass

                if self.cfg.get("webcam_ativa"):
                    frame = self._compor_webcam(frame)

                try:
                    if not self.gravando or self.pausado:
                        continue
                    try:
                        cadencia.entregar(frame, self.tempo_decorrido(), out.write)
                    finally:
                        self.frames_entregues = cadencia.total
                        self.frames_compensados = cadencia.repetidos
                except Exception as e:
                    self._interromper(f"Erro ao gravar frame: {e}")
                    break

                prox += intervalo
                dorme = prox - time.monotonic()
                if dorme > 0:
                    time.sleep(dorme)
                else:
                    prox = time.monotonic()
        finally:
            try:
                out.release()
            finally:
                cap.fechar()

    # ---------- captura de JANELA especifica ----------
    def _loop_janela(self):
        fps = max(1, int(self.cfg.get("fps", 20)))
        self.fps_captura = fps
        cadencia = CadenciaCFR(fps)
        intervalo = 1.0 / fps
        hwnd = self.cfg.get("janela_hwnd")
        cap = CapturaJanela(hwnd)

        # captura um frame pra descobrir o tamanho
        primeiro = cap.frame()
        tentativas = 0
        while primeiro is None and tentativas < 10 and self.gravando:
            time.sleep(0.1); primeiro = cap.frame(); tentativas += 1
        if primeiro is None:
            self._log("Nao consegui capturar a janela (pode ser conteudo "
                      "protegido ou GPU exclusiva). Tente gravar por regiao.")
            self.gravando = False
            return

        altura, largura = primeiro.shape[:2]
        largura -= largura % 2
        altura -= altura % 2

        if min(largura, altura) < 2:
            self._interromper("ERRO: tamanho de janela invalido.")
            return
        out = self._abrir_writer(fps, largura, altura)
        if out is None:
            self._interromper("ERRO: nenhum codec abriu o VideoWriter.")
            return

        self._log("Gravando...")
        # no modo janela o mouse NAO e desenhado (voce pediu isso)
        prox = time.monotonic()
        try:
            while self.gravando:
                if not self._verificar_disco():
                    break
                if self.pausado:
                    time.sleep(0.05); prox = time.monotonic(); continue

                frame = cap.frame()
                if frame is None:
                    frame = primeiro
                else:
                    primeiro = frame
                if frame.shape[1] != largura or frame.shape[0] != altura:
                    frame = cv2.resize(frame, (largura, altura))

                if self.validador:
                    try:
                        self.validador.registrar_frame(frame, self.tempo_decorrido())
                    except Exception:
                        pass

                if self.cfg.get("webcam_ativa"):
                    frame = self._compor_webcam(frame.copy())

                try:
                    if not self.gravando or self.pausado:
                        continue
                    try:
                        cadencia.entregar(frame, self.tempo_decorrido(), out.write)
                    finally:
                        self.frames_entregues = cadencia.total
                        self.frames_compensados = cadencia.repetidos
                except Exception as e:
                    self._interromper(f"Erro ao gravar frame de janela: {e}")
                    break

                prox += intervalo
                dorme = prox - time.monotonic()
                if dorme > 0:
                    time.sleep(dorme)
                else:
                    prox = time.monotonic()
        finally:
            out.release()

    # ---------- webcam ----------
    def _iniciar_webcam(self):
        try:
            self._webcam_cap = cv2.VideoCapture(self.cfg.get("webcam_indice", 0))
            if not self._webcam_cap.isOpened():
                self._log("Webcam nao abriu -> overlay off.")
                self._webcam_cap = None
                return
            self._thread_webcam = threading.Thread(target=self._loop_webcam, daemon=True)
            self._thread_webcam.start()
        except Exception as e:
            self._log(f"Erro webcam: {e}")
            self._webcam_cap = None

    def _loop_webcam(self):
        while self.gravando and self._webcam_cap is not None:
            ok, fr = self._webcam_cap.read()
            if ok:
                with self._lock_webcam:
                    self._frame_webcam = fr
            time.sleep(0.03)

    def _compor_webcam(self, frame):
        with self._lock_webcam:
            cam = None if self._frame_webcam is None else self._frame_webcam.copy()
        if cam is None:
            return frame
        H, W = frame.shape[:2]
        escala = float(self.cfg.get("webcam_escala", 0.20))
        margem = min(20, (min(H, W) - 1) // 2)
        max_w, max_h = W - 2 * margem, H - 2 * margem
        proporcao = min(max(1, int(W * max(0.0, escala))) / cam.shape[1],
                        max_w / cam.shape[1], max_h / cam.shape[0])
        cw = max(1, min(max_w, int(cam.shape[1] * proporcao)))
        ch = max(1, min(max_h, int(cam.shape[0] * proporcao)))
        cam = cv2.resize(cam, (cw, ch))
        pos = self.cfg.get("webcam_pos", "inferior_direito")
        if pos == "inferior_direito":
            x, y = W - cw - margem, H - ch - margem
        elif pos == "inferior_esquerdo":
            x, y = margem, H - ch - margem
        elif pos == "superior_direito":
            x, y = W - cw - margem, margem
        else:
            x, y = margem, margem
        x = max(0, min(x, W - cw)); y = max(0, min(y, H - ch))
        if y + ch > H:
            ch = H - y
            cam = cam[:ch, :]
        if x + cw > W:
            cw = W - x
            cam = cam[:, :cw]
        cv2.rectangle(frame, (max(0, x-2), max(0, y-2)),
                      (min(W-1, x+cw+2), min(H-1, y+ch+2)),
                      (255, 255, 255), 2)
        frame[y:y+ch, x:x+cw] = cam
        return frame

    def _parar_webcam(self):
        cap = self._webcam_cap
        self._webcam_cap = None
        if self._thread_webcam:
            self._thread_webcam.join(timeout=3)
        if cap is not None:
            cap.release()

    # ---------- finalizacao (codec + audio) ----------
    def _finalizar(self):
        from . import codec

        if self._pasta_segmentos:
            try:
                juntar(self._pasta_segmentos, self._arq_video)
            except Exception as e:
                self._log(f"Falha ao juntar segmentos ({e}). Recuperacao: {self._pasta_segmentos}")
                self.arquivo_final = None
                return None

        # verifica se o video cru existe
        if not self._arq_video or not os.path.exists(self._arq_video):
            self._log("AVISO: arquivo de video temporario nao encontrado.")
            self.arquivo_final = None
            return None

        # verifica se o video tem tamanho > 0
        try:
            if os.path.getsize(self._arq_video) == 0:
                self._log("AVISO: video vazio (0 bytes). Nada foi capturado.")
                self.arquivo_final = None
                return None
        except Exception:
            pass

        # move o video cru pro destino final
        try:
            os.makedirs(os.path.dirname(self.arquivo_final), exist_ok=True)
            shutil.move(self._arq_video, self.arquivo_final)
        except Exception as e:
            self._log(f"Nao movi pra saida ({e}), usando arquivo temp.")
            self.arquivo_final = self._arq_video

        formato = self.cfg.get("formato_video", "h264")
        crf = int(self.cfg.get("qualidade_video", 23))
        audio = self._arq_audio if (self._arq_audio and
                                    os.path.exists(self._arq_audio)) else None

        # tenta recodificar; se falhar, o arquivo cru esta salvo
        try:
            final = codec.recodificar(
                self.arquivo_final, formato=formato, crf=crf,
                arquivo_audio=audio, on_status=self._log,
                audio_offset_ms=self._audio_offset_ms)
            self.arquivo_final = final
        except Exception as e:
            self._log(f"Erro na finalizacao ({e}) -> arquivo cru mantido.")

        # Preserva WAV de recuperacao: mux pode falhar ou ffmpeg estar ausente.
        if audio and os.path.isfile(audio):
            destino_audio = os.path.splitext(self.arquivo_final)[0] + "_audio_original.wav"
            try:
                shutil.move(audio, destino_audio)
                self._arq_audio = None
                self._log(f"Audio original preservado: {destino_audio}")
            except OSError as e:
                self._log(f"Audio preservado em {audio}: {e}")
        self._limpar_temp()
        if (self._pasta_segmentos and self.arquivo_final
                and os.path.isfile(self.arquivo_final)
                and os.path.getsize(self.arquivo_final) > 0):
            # Se o encerramento foi anormal, preserve inclusive a parte incompleta.
            if not self.motivo_encerramento:
                try:
                    shutil.rmtree(self._pasta_segmentos)
                except OSError as e:
                    self._log(f"Segmentos preservados: {e}")
            else:
                self._log(f"Segmentos preservados: {self._pasta_segmentos}")
        return self.arquivo_final

    def _limpar_temp(self):
        for p in (self._arq_video,):
            try:
                if p and os.path.exists(p) and os.path.dirname(p) == self.pasta_temp:
                    if p != self.arquivo_final:
                        os.remove(p)
            except Exception:
                pass
