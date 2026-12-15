"""Recorte não destrutivo de gravações, com áudio opcional e saída MP4."""
import json
import math
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from .codec import _temporario_exportacao, _publicar_exportacao, _remover_exportacao
from .linha_tempo import LinhaTempo
from .exportacao import executar_cancelavel, verificar_cancelamento, ExportacaoCancelada, percentual


def _run(cmd, timeout):
    kw = dict(check=True, capture_output=True, timeout=timeout)
    if sys.platform.startswith('win'):
        kw['creationflags'] = subprocess.CREATE_NO_WINDOW
    return subprocess.run(cmd, **kw).stdout


def duracao_video(caminho):
    exe = shutil.which('ffprobe')
    if not exe:
        raise RuntimeError('FFprobe não encontrado.')
    dados = json.loads(_run([exe, '-v', 'error', '-select_streams', 'v:0',
        '-show_entries', 'stream=duration:format=duration', '-of', 'json', str(caminho)], 15))
    streams = dados.get('streams', [])
    if not streams:
        raise ValueError('Arquivo sem faixa de vídeo.')
    for valor in (streams[0].get('duration'), dados.get('format', {}).get('duration')):
        try:
            d = float(valor)
            if math.isfinite(d) and d > 0:
                return d
        except (ValueError, TypeError):
            pass
    raise ValueError('Duração do vídeo indisponível.')


def validar_intervalo(inicio, fim, duracao):
    a, b, d = map(float, (inicio, fim, duracao))
    if not all(map(math.isfinite, (a, b, d))) or not 0 <= a < b <= d + 1e-6:
        raise ValueError('Informe 0 ≤ início < fim ≤ duração do vídeo.')
    if b - a < .1:
        raise ValueError('O trecho deve ter pelo menos 0,1 segundo.')
    return a, min(b, d)


def recortar(entrada, destino, inicio, fim, incluir_audio=True, cancelamento=None, progresso=None):
    verificar_cancelamento(cancelamento)
    entrada, destino = Path(entrada).absolute(), Path(destino).absolute()
    if not entrada.is_file() or entrada.is_symlink():
        raise OSError('Vídeo original indisponível.')
    if destino.suffix.lower() != '.mp4':
        raise ValueError('O destino deve terminar em .mp4.')
    if os.path.lexists(destino):
        raise FileExistsError('Destino já existe; escolha outro nome.')
    exe = shutil.which('ffmpeg')
    if not exe:
        raise RuntimeError('FFmpeg não encontrado.')
    stat = entrada.stat()
    a, b = validar_intervalo(inicio, fim, duracao_video(entrada))
    temporario = _temporario_exportacao(str(destino))
    try:
        cmd = [exe, '-nostdin', '-v', 'error', '-xerror', '-y', '-ss', f'{a:.6f}',
               '-i', str(entrada), '-t', f'{b-a:.6f}', '-map', '0:v:0']
        if incluir_audio:
            cmd += ['-map', '0:a:0?', '-c:a', 'aac', '-b:a', '192k']
        else:
            cmd += ['-an']
        cmd += ['-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-c:v', 'libx264',
                '-preset', 'fast', '-crf', '20', '-pix_fmt', 'yuv420p',
                '-movflags', '+faststart', temporario]
        if progresso is not None:
            cmd[1:1] = ['-progress', 'pipe:1', '-nostats']
            executar_cancelavel(cmd, 3600, cancelamento,
                                lambda segundos: progresso(percentual(segundos, b-a)))
        elif cancelamento is None:
            _run(cmd, 3600)
        else:
            executar_cancelavel(cmd, 3600, cancelamento)
        duracao_video(temporario)
        atual = entrada.stat()
        if (atual.st_size, atual.st_mtime_ns) != (stat.st_size, stat.st_mtime_ns):
            raise OSError('Original alterado durante a exportação; tente novamente.')
        verificar_cancelamento(cancelamento)
        return _publicar_exportacao(temporario, str(destino), False)
    finally:
        _remover_exportacao(temporario)


class Editor(tk.Toplevel):
    def __init__(self, pai, caminho, duracao, ao_exportar):
        super().__init__(pai)
        self.caminho, self.duracao, self.ao_exportar = caminho, duracao, ao_exportar
        self.ocupado = False
        self.cancelamento = threading.Event()
        self.resultados = queue.Queue()
        self.atualizacoes = queue.SimpleQueue()
        self.title('GRAVA-TELA | Editor de cortes')
        self.geometry('760x720')
        self.minsize(620, 690)
        self.configure(bg='#121418')
        self.transient(pai)
        self.protocol('WM_DELETE_WINDOW', self.fechar)
        tk.Label(self, text='EDITOR DE CORTES', bg='#121418', fg='#00d4f5',
                 font=('TkDefaultFont', 17, 'bold')).pack(anchor='w', padx=16, pady=12)
        tk.Label(self, text=f'{Path(caminho).name}\nDuração: {duracao:.3f} s',
                 bg='#121418', fg='#eaeef4', wraplength=540, justify='left').pack(anchor='w', padx=16)
        linha = tk.Frame(self, bg='#121418')
        linha.pack(fill='x', padx=16, pady=12)
        self.inicio = tk.StringVar(value='0')
        self.fim = tk.StringVar(value=f'{duracao:.6f}')
        self.timeline = LinhaTempo(self, caminho, duracao, self.inicio, self.fim)
        self.timeline.pack(fill='x', padx=16, before=linha)
        for titulo, var in [('Início (s)', self.inicio), ('Fim (s)', self.fim)]:
            tk.Label(linha, text=titulo, bg='#121418', fg='#eaeef4').pack(side='left', padx=(0, 6))
            tk.Entry(linha, textvariable=var, width=12, bg='#262c38', fg='#eaeef4',
                     insertbackground='#00d4f5', relief='flat').pack(side='left', padx=(0, 12), ipady=5)
        self.audio = tk.BooleanVar(value=True)
        tk.Checkbutton(self, text='Manter áudio original no trecho', variable=self.audio,
                       bg='#121418', fg='#eaeef4', selectcolor='#262c38',
                       activebackground='#121418', activeforeground='#00d4f5').pack(anchor='w', padx=16)
        self.status = tk.StringVar(value='O original será preservado. Exporte um novo MP4.')
        tk.Label(self, textvariable=self.status, bg='#121418', fg='#eaeef4',
                 wraplength=540, justify='left').pack(anchor='w', padx=16, pady=12)
        acoes = tk.Frame(self, bg='#121418')
        acoes.pack(fill='x', padx=16, pady=8)
        self.btn = tk.Button(acoes, text='Exportar trecho', command=self.exportar,
                             bg='#00d4f5', fg='#121418', activebackground='#8cefff',
                             relief='flat', padx=16, pady=7)
        self.btn.pack(side='left')
        self.btn_cancelar = tk.Button(acoes, text='Cancelar exportação', command=self.cancelar,
            bg='#262c38', fg='#eaeef4', relief='flat', padx=10, pady=7, state='disabled')
        self.btn_cancelar.pack(side='left', padx=8)
        self.progresso = ttk.Progressbar(self, mode='determinate', maximum=100)
        self.progresso.pack(fill='x', padx=16, pady=(0, 8))
        tk.Button(acoes, text='Fechar', command=self.fechar, bg='#262c38',
                  fg='#eaeef4', activebackground='#384351', activeforeground='#ffffff',
                  relief='flat', padx=16, pady=7).pack(side='right')
        self.grab_set()

    def exportar(self):
        if self.ocupado:
            return
        try:
            a, b = validar_intervalo(self.inicio.get().replace(',', '.'),
                                     self.fim.get().replace(',', '.'), self.duracao)
        except ValueError as e:
            self.status.set(str(e))
            return
        p = Path(self.caminho)
        destino = filedialog.asksaveasfilename(parent=self, initialdir=str(p.parent),
            initialfile=p.stem + '_corte.mp4', defaultextension='.mp4',
            filetypes=[('Vídeo MP4', '*.mp4')])
        if not destino:
            return
        self.cancelamento.clear()
        self.ocupado = True
        self.btn.config(state='disabled')
        self.btn_cancelar.config(state='normal')
        self.progresso['value'] = 0
        self.atualizacoes = queue.SimpleQueue()
        self.status.set('Preparando exportação... 0%')
        threading.Thread(target=self.trabalho, args=(destino, a, b, self.audio.get())).start()
        self.after(100, self.consultar)

    def trabalho(self, destino, a, b, audio):
        try:
            self.resultados.put((recortar(self.caminho, destino, a, b, audio, self.cancelamento,
                                         self.atualizacoes.put), None))
        except Exception as e:
            self.resultados.put((None, e))

    def consultar(self):
        while True:
            try:
                valor = self.atualizacoes.get_nowait()
            except queue.Empty:
                break
            if not self.cancelamento.is_set():
                self.progresso['value'] = valor
                fase = 'Validando / finalizando' if valor == 99 else 'Exportando trecho'
                self.status.set(f'{fase}... {valor}%')
        try:
            arquivo, erro = self.resultados.get_nowait()
        except queue.Empty:
            self.after(100, self.consultar)
            return
        self.ocupado = False
        self.btn.config(state='normal')
        self.btn_cancelar.config(state='disabled')
        self.progresso['value'] = 0 if erro else 100
        if isinstance(erro, ExportacaoCancelada):
            self.status.set('Exportação cancelada. Original preservado.')
        elif erro:
            self.status.set(f'Falha: {erro}. Original preservado.')
        else:
            self.status.set(f'100% — Exportado: {Path(arquivo).name}. Original preservado.')
            self.ao_exportar(arquivo)

    def cancelar(self):
        if self.ocupado:
            self.cancelamento.set()
            self.btn_cancelar.config(state='disabled')
            self.status.set('Cancelamento solicitado; encerrando exportação...')

    def fechar(self):
        if self.ocupado:
            self.status.set('Exportação em andamento. Cancele ou conclua antes de fechar.')
            return False
        pai = self.master
        self.destroy()
        pai.grab_set()
        return True
