# -*- coding: utf-8 -*-
"""
remoto_cliente.py -> RODA NA SUA MAQUINA.

Conecta no agente remoto, recebe os frames da tela dele e grava em MP4.
"""
import os
import socket
import struct
import time
import threading
from datetime import datetime

try:
    import numpy as np
except ImportError:
    np = None

try:
    import cv2
except ImportError:
    cv2 = None

TAMANHO_MAX_FRAME = 64 * 1024 * 1024


class ClienteRemoto:
    def __init__(self, host, porta, senha, pasta_saida, fps=15, on_status=None):
        self.host = host
        self.porta = porta
        self.senha = senha
        self.pasta_saida = pasta_saida
        self.fps = fps
        self.on_status = on_status or (lambda m: None)
        self.gravando = False
        self._thread = None
        self._sock = None
        self.arquivo_final = None

    def _log(self, m):
        print("[cliente]", m)
        self.on_status(m)

    def _recv_exato(self, sock, n):
        buf = b""
        while len(buf) < n:
            parte = sock.recv(n - len(buf))
            if not parte:
                return None
            buf += parte
        return buf

    def iniciar(self):
        if self.gravando:
            return
        if np is None or cv2 is None:
            raise RuntimeError("numpy ou opencv ausente. Instale via iniciar.bat/sh.")
        self.gravando = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def parar(self):
        self.gravando = False
        sock = self._sock
        if sock:
            # destrava um recv pendente para o video ser fechado a tempo
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if self._thread:
            self._thread.join(timeout=10)
        return self.arquivo_final

    def _abrir_writer(self, w, h):
        for codec in ("mp4v", "XVID", "MJPG"):
            out = cv2.VideoWriter(self.arquivo_final,
                                  cv2.VideoWriter_fourcc(*codec),
                                  self.fps, (w, h))
            if out.isOpened():
                return out
            out.release()
        return None

    def _loop(self):
        try:
            sock = socket.create_connection((self.host, self.porta), timeout=10)
            sock.settimeout(30)
            self._sock = sock
        except Exception as e:
            self._log(f"Nao conectou em {self.host}:{self.porta} ({e})")
            self.gravando = False
            return

        out = None
        recebeu_frame = False
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        arquivo = os.path.join(self.pasta_saida, f"REMOTO_{ts}.mp4")

        try:
            sock.sendall((self.senha + "\n").encode())
            resp = self._recv_exato(sock, 3)
            if resp != b"OK\n":
                self._log("Autenticacao recusada (senha errada?).")
                return

            self._log(f"Conectado em {self.host}. Gravando tela remota...")
            self.arquivo_final = arquivo
            while self.gravando:
                cab = self._recv_exato(sock, 4)
                if not cab:
                    break
                tam = struct.unpack(">I", cab)[0]
                if tam == 0 or tam > TAMANHO_MAX_FRAME:
                    self._log(f"Frame remoto com tamanho invalido ({tam} bytes).")
                    break
                dados = self._recv_exato(sock, tam)
                if not dados:
                    break
                frame = cv2.imdecode(np.frombuffer(dados, np.uint8), cv2.IMREAD_COLOR)
                if frame is None:
                    continue
                if out is None:
                    h, w = frame.shape[:2]
                    w -= w % 2; h -= h % 2
                    out = self._abrir_writer(w, h)
                    if out is None:
                        self._log("Nenhum codec abriu o arquivo de video remoto.")
                        break
                    self._dim = (w, h)
                if (frame.shape[1], frame.shape[0]) != self._dim:
                    frame = cv2.resize(frame, self._dim)
                out.write(frame)
                recebeu_frame = True
        except Exception as e:
            if self.gravando:
                self._log(f"Erro na transmissao: {e}")
        finally:
            if out:
                out.release()
            self._sock = None
            sock.close()
            if recebeu_frame:
                self._log(f"Remoto salvo: {self.arquivo_final}")
            else:
                self.arquivo_final = None
                self._log("Nenhum frame remoto recebido; nada foi salvo.")
            self.gravando = False
