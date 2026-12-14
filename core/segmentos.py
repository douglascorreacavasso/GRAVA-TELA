"""Grava partes MP4 fechadas independentemente, para recuperacao local."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


class EscritorSegmentado:
    def __init__(self, pasta, fabrica, fps, tamanho, segundos):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=False)
        self.fabrica = fabrica
        self.fps = fps
        self.tamanho = tamanho
        self.limite = max(1, round(fps * segundos))
        self.numero = 0
        self.frames = 0
        self.writer = None
        self.codec = None
        for codec in ('mp4v', 'XVID', 'MJPG'):
            self.codec = codec
            self.writer = self._abrir()
            if self.writer.isOpened():
                break
            self.writer.release()
            self.writer = None
            self.parcial.unlink(missing_ok=True)

    @property
    def parcial(self):
        return self.pasta / f'parte_{self.numero:08d}.partial.mp4'

    @property
    def completa(self):
        return self.pasta / f'parte_{self.numero:08d}.mp4'

    def _abrir(self):
        return self.fabrica(str(self.parcial), self.codec, self.fps, self.tamanho)

    def isOpened(self):
        return self.writer is not None and self.writer.isOpened()

    def _fechar(self):
        if self.writer is None:
            return
        writer, self.writer = self.writer, None
        writer.release()
        if self.frames:
            if self.parcial.stat().st_size <= 0:
                raise OSError('Segmento vazio; partes anteriores preservadas.')
            os.replace(self.parcial, self.completa)
        else:
            self.parcial.unlink(missing_ok=True)
        self.frames = 0

    def write(self, frame):
        if self.frames >= self.limite:
            self._fechar()
            self.numero += 1
            self.writer = self._abrir()
        if not self.isOpened():
            raise OSError('Nao foi possivel abrir novo segmento.')
        self.writer.write(frame)
        self.frames += 1

    def release(self):
        self._fechar()


def partes_concluidas(pasta):
    """Apenas nomes produzidos pelo gravador, nunca arquivos parciais."""
    return sorted(p for p in Path(pasta).iterdir()
                  if re.fullmatch(r'parte_\d{8}\.mp4', p.name)
                  and p.is_file() and not p.is_symlink())


def juntar(pasta, destino, audio=None):
    """Concatena partes e opcionalmente integra WAV, sem alterar as fontes."""
    pasta, destino = Path(pasta).resolve(), Path(destino).absolute()
    partes = partes_concluidas(pasta)
    if not partes:
        raise ValueError('Nenhum segmento concluido.')
    if destino.exists() or destino.is_symlink():
        raise FileExistsError(destino)
    if destino.suffix.lower() != '.mp4':
        raise ValueError('Destino deve terminar em .mp4')
    if not shutil.which('ffmpeg'):
        raise RuntimeError('FFmpeg indisponivel; segmentos preservados.')
    if audio is not None:
        audio = Path(audio).absolute()
        if not audio.is_file() or audio.is_symlink() or not audio.stat().st_size:
            raise ValueError("WAV indisponivel ou vazio; tente recuperar somente video.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    lista = temporario = None
    reservado = False
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='ascii', dir=pasta,
                                         suffix='.txt', delete=False) as f:
            lista = Path(f.name)
            f.writelines(f"file '{p.name}'\n" for p in partes)
        fd, nome = tempfile.mkstemp(dir=destino.parent, suffix='.mp4')
        os.close(fd)
        temporario = Path(nome)
        kwargs = {'check': True, 'capture_output': True}
        if sys.platform.startswith('win'):
            kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
        cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-y',
               '-f', 'concat', '-safe', '1', '-i', str(lista)]
        if audio is not None:
            cmd += ['-i', str(audio), '-map', '0:v:0', '-map', '1:a:0',
                    '-c:v', 'copy', '-c:a', 'aac', '-af', 'apad', '-shortest']
        else:
            cmd += ['-map', '0:v:0', '-c', 'copy']
        cmd += ['-movflags', '+faststart', str(temporario)]
        subprocess.run(cmd, **kwargs)
        if temporario.stat().st_size == 0:
            raise OSError('Concatenacao vazia.')
        with destino.open('xb'):
            reservado = True
        os.replace(temporario, destino)
        reservado = False
        return str(destino)
    finally:
        if reservado:
            destino.unlink(missing_ok=True)
        for p in (lista, temporario):
            if p is not None:
                p.unlink(missing_ok=True)
