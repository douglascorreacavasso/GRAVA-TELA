"""Prévia visual sob demanda, com uma única consulta ativa por editor."""
import base64
import math
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk


def instante_previa(posicao, duracao):
    t, d = float(posicao), float(duracao)
    if not math.isfinite(t) or not math.isfinite(d) or d <= 0 or not 0 <= t <= d:
        raise ValueError('Posição fora da duração do vídeo.')
    # O fim do contêiner não é necessariamente um frame decodificável.
    return min(t, max(0.0, d - 0.25))


def extrair_frame(caminho, posicao, duracao):
    p = Path(caminho)
    if not p.is_file() or p.is_symlink():
        raise OSError('Original indisponível.')
    t = instante_previa(posicao, duracao)
    exe = shutil.which('ffmpeg')
    if not exe:
        raise RuntimeError('FFmpeg não encontrado.')
    kw = dict(check=True, capture_output=True, timeout=8)
    if sys.platform.startswith('win'):
        kw['creationflags'] = subprocess.CREATE_NO_WINDOW
    png = subprocess.run([exe, '-nostdin', '-v', 'error', '-ss', f'{t:.6f}',
        '-i', str(p), '-map', '0:v:0', '-frames:v', '1', '-vf',
        'scale=480:270:force_original_aspect_ratio=decrease', '-threads', '1',
        '-f', 'image2pipe', '-vcodec', 'png', '-'], **kw).stdout
    if not png.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('Sem frame decodificável nesta posição.')
    return png, t


class LinhaTempo(tk.Frame):
    def __init__(self, pai, caminho, duracao, inicio, fim):
        super().__init__(pai, bg='#121418')
        self.caminho, self.duracao = caminho, duracao
        self.inicio, self.fim = inicio, fim
        self.resultados = queue.Queue()
        self.ocupado = False
        self.desejado = None
        self.geracao = 0
        self.foto = None
        self.posicao = tk.DoubleVar(value=0)
        self.texto = tk.StringVar(value='Carregando prévia...')
        quadro = tk.Frame(self, bg='#1a1e26', width=480, height=270)
        quadro.pack(fill='x')
        quadro.pack_propagate(False)
        self.imagem = tk.Label(quadro, bg='#1a1e26', fg='#eaeef4', text='Prévia visual')
        self.imagem.pack(fill='both', expand=True)
        self.slider = tk.Scale(self, from_=0, to=duracao, resolution=-1, digits=12,
            orient='horizontal', variable=self.posicao, showvalue=False,
            command=self.mover, bg='#121418', fg='#eaeef4', troughcolor='#262c38',
            highlightthickness=0, activebackground='#00d4f5')
        self.slider.pack(fill='x')
        tk.Label(self, textvariable=self.texto, bg='#121418', fg='#00d4f5',
                 anchor='w').pack(fill='x')
        acoes = tk.Frame(self, bg='#121418')
        acoes.pack(fill='x', pady=4)
        for titulo, var in [('Marcar início', inicio), ('Marcar fim', fim)]:
            tk.Button(acoes, text=titulo, command=lambda v=var: self.marcar(v),
                      bg='#262c38', fg='#eaeef4', relief='flat').pack(side='left', padx=(0, 8))
        self.mover(0)
        self._poll = self.after(80, self.consultar)

    def marcar(self, var):
        var.set(f'{self.posicao.get():.6f}')

    def mover(self, valor):
        t = float(valor)
        self.geracao += 1
        self.desejado = (self.geracao, t)
        self.texto.set(f'Posição: {t:.3f} s / {self.duracao:.3f} s — buscando prévia')

    def consultar(self):
        try:
            g, resultado, erro = self.resultados.get_nowait()
        except queue.Empty:
            pass
        else:
            self.ocupado = False
            if g == self.geracao:
                if erro:
                    self.foto = None
                    self.imagem.config(image='', text='Prévia indisponível')
                    self.texto.set(f'Posição: {self.posicao.get():.3f} s — {erro}')
                else:
                    png, t = resultado
                    try:
                        self.foto = tk.PhotoImage(data=base64.b64encode(png).decode('ascii'))
                        self.imagem.config(image=self.foto, text='')
                        self.texto.set(f'Posição: {self.posicao.get():.3f} s | Busca: {t:.3f} s (aprox.)')
                    except tk.TclError:
                        self.foto = None
                        self.imagem.config(image='', text='Prévia indisponível')
                        self.texto.set('Não foi possível exibir a imagem.')
        if not self.ocupado and self.desejado is not None:
            g, t = self.desejado
            self.desejado = None
            self.ocupado = True
            threading.Thread(target=self.trabalho, args=(g, t), daemon=True).start()
        self._poll = self.after(80, self.consultar)

    def trabalho(self, g, t):
        try:
            self.resultados.put((g, extrair_frame(self.caminho, t, self.duracao), None))
        except Exception as e:
            self.resultados.put((g, None, str(e)))

    def destroy(self):
        self.after_cancel(self._poll)
        super().destroy()
