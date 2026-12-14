"""Telemetria local: não confunde FPS configurado com frames entregues."""
import os
import shutil
import time
from .gpu import MonitorGPU, texto_gpu

try:
    import psutil
except (ImportError, OSError):
    psutil = None


class MonitorDesempenho:
    def __init__(self):
        self.gpu = MonitorGPU()
        self.anterior = None
        self.video_anterior = None
        self.processo = psutil.Process(os.getpid()) if psutil else None

    def amostrar(self, pasta, gravador=None):
        agora, cpu = time.monotonic(), time.process_time()
        porcentagem = None
        if self.anterior:
            t, c = self.anterior
            if agora > t:
                porcentagem = max(0.0, (cpu - c) / (agora - t) * 100)
        self.anterior = agora, cpu
        ram = disco = fps = alvo = desvio = compensados = None
        try:
            if self.processo:
                ram = self.processo.memory_info().rss / 1048576
        except Exception:
            pass
        try:
            disco = shutil.disk_usage(pasta).free / 1073741824
        except OSError:
            pass
        if gravador is not None and gravador.gravando and not gravador.pausado:
            frames = gravador.frames_entregues
            alvo = gravador.fps_captura
            compensados = getattr(gravador, "frames_compensados", None)
            if alvo and hasattr(gravador, "tempo_decorrido"):
                desvio = gravador.tempo_decorrido() - frames / alvo
            if self.video_anterior:
                g, t, n = self.video_anterior
                if g is gravador and agora > t and frames >= n:
                    fps = (frames - n) / (agora - t)
            self.video_anterior = gravador, agora, frames
        else:
            self.video_anterior = None
        return dict(cpu=porcentagem, ram=ram, disco=disco, fps=fps, alvo=alvo,
                    desvio=desvio, gpu=self.gpu.amostrar(), compensados=compensados)


def texto(m):
    def fmt(chave, unidade, casas=1):
        v = m[chave]
        return '--' if v is None else f'{v:.{casas}f}{unidade}'
    fps = fmt('fps', '')
    if m['alvo'] is not None:
        fps += f" / {m['alvo']}"
    return (f"CPU processo: {fmt('cpu', '%')}  |  RAM: {fmt('ram', ' MiB', 0)}\n"
            f"FPS entregue: {fps}  |  Disco livre: {fmt('disco', ' GiB')}\n"
            f"Desvio estimado do video: {fmt('desvio', ' s')}  |  {texto_gpu(m['gpu'])}\n"
            f"Frames repetidos para compensacao: {fmt('compensados', '', 0)}")
