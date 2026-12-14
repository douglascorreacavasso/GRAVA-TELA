"""Cadência CFR com relógio ativo e compensação limitada de atraso."""
import math


class AtrasoExcessivo(RuntimeError):
    pass


class CadenciaCFR:
    def __init__(self, fps):
        self.fps = float(fps)
        if not math.isfinite(self.fps) or self.fps <= 0:
            raise ValueError('FPS invalido')
        self.limite = min(120, max(1, int(self.fps * 2)))
        self.total = 0
        self.repetidos = 0
        self.anterior = None

    def entregar(self, frame, segundos, escrever):
        """Emite frames para os slots decorridos; mantém no máximo uma imagem anterior."""
        if not math.isfinite(segundos) or segundos < 0:
            raise ValueError('Tempo ativo invalido')
        alvo = math.floor(segundos * self.fps + 1e-7) + 1
        faltam = alvo - self.total
        if faltam <= 0:
            return
        if faltam - 1 > self.limite:
            raise AtrasoExcessivo('Atraso de captura excedeu limite de compensacao; '
                                  'gravacao interrompida para preservar o material.')
        anterior = self.anterior if self.anterior is not None else frame
        for _ in range(faltam - 1):
            escrever(anterior)
            self.total += 1
            self.repetidos += 1
        escrever(frame)
        self.total += 1
        self.anterior = frame.copy()
