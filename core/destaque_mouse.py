# -*- coding: utf-8 -*-
"""
destaque_mouse.py - Desenha um simbolo em volta do cursor DENTRO do video.

Formatos: circulo, anel, quadrado, triangulo, losango, mira
Voce escolhe cor, tamanho, espessura e transparencia.

Extras:
    - halo suave (opcional) pra destacar sem tampar a tela
    - flash ao clicar (o simbolo pulsa quando voce clica)
    - o cursor em si e desenhado, porque o mss NAO captura o ponteiro

Tudo e desenhado no frame gravado, entao nao atrapalha sua tela real.
"""
import sys

try:
    import numpy as np
except ImportError:
    np = None
try:
    import cv2
except ImportError:
    cv2 = None

FORMATOS = ["circulo", "anel", "quadrado", "triangulo", "losango", "mira"]

# cores em BGR (jeito do OpenCV)
CORES = {
    "amarelo":  (0, 220, 255),
    "vermelho": (60, 60, 255),
    "verde":    (80, 255, 80),
    "azul":     (255, 180, 0),
    "ciano":    (255, 229, 0),
    "magenta":  (255, 0, 220),
    "laranja":  (0, 140, 255),
    "branco":   (255, 255, 255),
    "preto":    (0, 0, 0),
}


def posicao_cursor():
    """Posicao global do mouse (x, y). None se nao der pra ler."""
    if sys.platform.startswith("win"):
        try:
            import ctypes

            class PONTO(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            p = PONTO()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
            return int(p.x), int(p.y)
        except Exception:
            return None
    # fallback multiplataforma
    try:
        from Xlib import display
        d = display.Display().screen().root.query_pointer()
        return int(d.root_x), int(d.root_y)
    except Exception:
        return None


def botao_pressionado():
    """True se o botao esquerdo esta apertado (usado pro flash de clique)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            return bool(ctypes.windll.user32.GetKeyState(0x01) & 0x8000)
        except Exception:
            return False
    return False


class DestaqueMouse:
    """
    cfg esperado:
        ativo, formato, cor, tamanho, espessura,
        opacidade (0..1), preenchido, halo, flash_clique, desenhar_cursor
    """

    def __init__(self, cfg):
        self.cfg = cfg
        self._pulso = 0.0   # animacao do flash de clique

    # ---------- desenho dos formatos ----------
    def _desenhar_forma(self, camada, cx, cy, raio, cor, espessura, preenchido):
        f = self.cfg.get("formato", "circulo")
        preenche = -1 if preenchido else espessura

        if f == "circulo":
            cv2.circle(camada, (cx, cy), raio, cor, preenche, cv2.LINE_AA)

        elif f == "anel":
            cv2.circle(camada, (cx, cy), raio, cor, espessura, cv2.LINE_AA)
            cv2.circle(camada, (cx, cy), max(2, raio // 3), cor,
                       espessura, cv2.LINE_AA)

        elif f == "quadrado":
            cv2.rectangle(camada, (cx - raio, cy - raio),
                          (cx + raio, cy + raio), cor, preenche, cv2.LINE_AA)

        elif f == "triangulo":
            pts = np.array([
                [cx, cy - raio],
                [cx - raio, cy + raio],
                [cx + raio, cy + raio],
            ], np.int32)
            if preenchido:
                cv2.fillPoly(camada, [pts], cor, cv2.LINE_AA)
            else:
                cv2.polylines(camada, [pts], True, cor, espessura, cv2.LINE_AA)

        elif f == "losango":
            pts = np.array([
                [cx, cy - raio], [cx + raio, cy],
                [cx, cy + raio], [cx - raio, cy],
            ], np.int32)
            if preenchido:
                cv2.fillPoly(camada, [pts], cor, cv2.LINE_AA)
            else:
                cv2.polylines(camada, [pts], True, cor, espessura, cv2.LINE_AA)

        elif f == "mira":
            cv2.circle(camada, (cx, cy), raio, cor, espessura, cv2.LINE_AA)
            b = raio + 8
            cv2.line(camada, (cx - b, cy), (cx - raio // 2, cy), cor,
                     espessura, cv2.LINE_AA)
            cv2.line(camada, (cx + raio // 2, cy), (cx + b, cy), cor,
                     espessura, cv2.LINE_AA)
            cv2.line(camada, (cx, cy - b), (cx, cy - raio // 2), cor,
                     espessura, cv2.LINE_AA)
            cv2.line(camada, (cx, cy + raio // 2), (cx, cy + b), cor,
                     espessura, cv2.LINE_AA)

    def _desenhar_ponteiro(self, frame, cx, cy):
        """Desenha uma setinha, ja que o mss nao captura o cursor real."""
        pts = np.array([
            [cx, cy], [cx, cy + 17], [cx + 4, cy + 13],
            [cx + 7, cy + 20], [cx + 10, cy + 18],
            [cx + 7, cy + 11], [cx + 12, cy + 11],
        ], np.int32)
        cv2.fillPoly(frame, [pts], (255, 255, 255), cv2.LINE_AA)
        cv2.polylines(frame, [pts], True, (0, 0, 0), 1, cv2.LINE_AA)

    # ---------- aplicacao no frame ----------
    def aplicar(self, frame, deslocamento=(0, 0)):
        """
        frame: imagem BGR ja capturada
        deslocamento: (left, top) da regiao, pra converter coordenada global
                      da tela em coordenada dentro do frame
        """
        if cv2 is None or np is None:
            return frame
        if not self.cfg.get("ativo"):
            return frame

        pos = posicao_cursor()
        if pos is None:
            return frame

        cx = pos[0] - deslocamento[0]
        cy = pos[1] - deslocamento[1]
        H, W = frame.shape[:2]
        if not (0 <= cx < W and 0 <= cy < H):
            return frame   # cursor fora da area gravada

        cor = CORES.get(self.cfg.get("cor", "amarelo"), (0, 220, 255))
        raio = int(self.cfg.get("tamanho", 28))
        espessura = int(self.cfg.get("espessura", 3))
        opacidade = float(self.cfg.get("opacidade", 0.55))
        preenchido = bool(self.cfg.get("preenchido", False))

        # flash ao clicar: aumenta o simbolo e a opacidade por um instante
        if self.cfg.get("flash_clique", True):
            if botao_pressionado():
                self._pulso = 1.0
            else:
                self._pulso = max(0.0, self._pulso - 0.15)
            if self._pulso > 0:
                raio = int(raio * (1 + 0.45 * self._pulso))
                opacidade = min(1.0, opacidade + 0.35 * self._pulso)

        camada = frame.copy()

        # halo suave por tras (opcional)
        if self.cfg.get("halo", True):
            aux = frame.copy()
            cv2.circle(aux, (cx, cy), int(raio * 1.7), cor, -1, cv2.LINE_AA)
            camada = cv2.addWeighted(aux, 0.18, camada, 0.82, 0)

        self._desenhar_forma(camada, cx, cy, raio, cor, espessura, preenchido)

        frame = cv2.addWeighted(camada, opacidade, frame, 1 - opacidade, 0)

        if self.cfg.get("desenhar_cursor", True):
            self._desenhar_ponteiro(frame, cx, cy)

        return frame
