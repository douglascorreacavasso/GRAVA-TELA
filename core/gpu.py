"""Amostragem NVIDIA opcional, fora da thread da interface."""
import csv
import math
import shutil
import subprocess
import sys
import threading
import time


def interpretar(texto):
    placas = []
    for linha in csv.reader(texto.splitlines(), skipinitialspace=True):
        if len(linha) != 4:
            continue
        try:
            indice, uso, usada, total = map(float, linha)
        except ValueError:
            continue
        if (not all(map(math.isfinite, (indice, uso, usada, total)))
                or indice < 0 or not indice.is_integer()
                or not 0 <= uso <= 100 or not 0 <= usada <= total or total <= 0):
            continue
        placas.append((int(indice), uso, usada, total))
    return tuple(sorted(placas))


class MonitorGPU:
    def __init__(self):
        self._lock = threading.Lock()
        self._ocupado = False
        self._proxima = 0.0
        self._placas = ()

    def amostrar(self):
        with self._lock:
            placas = self._placas
            if not self._ocupado and time.monotonic() >= self._proxima:
                self._ocupado = True
                try:
                    threading.Thread(target=self._consultar, daemon=True).start()
                except RuntimeError:
                    self._ocupado = False
                    self._proxima = time.monotonic() + 30
            return placas

    def _consultar(self):
        placas = ()
        try:
            exe = shutil.which('nvidia-smi')
            if exe:
                kwargs = dict(capture_output=True, text=True, timeout=3, check=True)
                if sys.platform.startswith('win'):
                    kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
                r = subprocess.run([exe, '--query-gpu=index,utilization.gpu,memory.used,memory.total',
                                    '--format=csv,noheader,nounits'], **kwargs)
                placas = interpretar(r.stdout)
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
        finally:
            with self._lock:
                self._placas = placas
                self._proxima = time.monotonic() + (3 if placas else 30)
                self._ocupado = False


def texto_gpu(placas):
    if not placas:
        return 'GPU NVIDIA: --'
    partes = [f'GPU {i}: {uso:.0f}% | VRAM {usada:.0f}/{total:.0f} MiB'
              for i, uso, usada, total in placas[:2]]
    if len(placas) > 2:
        partes.append(f'+{len(placas)-2} GPU(s)')
    return '  /  '.join(partes)
