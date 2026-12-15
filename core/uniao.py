"""União sequencial não destrutiva, com normalização de vídeo e áudio."""
import json
import os
from pathlib import Path
import queue
import shutil
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from .codec import _temporario_exportacao, _publicar_exportacao, _remover_exportacao
from .editor import _run, duracao_video
from .exportacao import executar_cancelavel, verificar_cancelamento, ExportacaoCancelada, percentual

LIMITE = 12


def unir(entradas, destino, audio=True, cancelamento=None, progresso=None):
    verificar_cancelamento(cancelamento)
    fontes = [Path(p).absolute() for p in entradas]
    destino = Path(destino).absolute()
    if not 2 <= len(fontes) <= LIMITE:
        raise ValueError('Selecione de 2 a 12 vídeos.')
    if destino.suffix.lower() != '.mp4' or os.path.lexists(destino):
        raise ValueError('Escolha um novo arquivo MP4, sem sobrescrever.')
    ffmpeg, ffprobe = shutil.which('ffmpeg'), shutil.which('ffprobe')
    if not ffmpeg or not ffprobe:
        raise RuntimeError('FFmpeg e FFprobe são necessários.')
    cmd = [ffmpeg, '-nostdin', '-v', 'error', '-xerror', '-y', '-filter_complex_threads', '2']
    filtros, ordem, estados = [], [], []
    total = 0.0
    for i, p in enumerate(fontes):
        verificar_cancelamento(cancelamento)
        if p.is_symlink() or not p.is_file():
            raise OSError(f'Original indisponível: {p.name}')
        estados.append(p.stat())
        d = duracao_video(p)
        total += d
        cmd += ['-threads', '1', '-i', str(p)]
        filtros.append(f'[{i}:v:0]setpts=PTS-STARTPTS,fps=30,scale=1280:720:'
                       'force_original_aspect_ratio=decrease:force_divisible_by=2,'
                       f'pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v{i}]')
        ordem.append(f'[v{i}]')
        if audio:
            meta = json.loads(_run([ffprobe, '-v', 'error', '-select_streams', 'a:0',
                                    '-show_entries', 'stream=index', '-of', 'json', str(p)], 15))
            if meta.get('streams'):
                fonte = (f'[{i}:a:0]asetpts=PTS-STARTPTS,aresample=48000,'
                         'aformat=sample_fmts=fltp:channel_layouts=stereo,apad,')
            else:
                fonte = 'anullsrc=r=48000:cl=stereo,'
            filtros.append(f'{fonte}atrim=duration={d:.6f}[a{i}]')
            ordem.append(f'[a{i}]')
    filtros.append(''.join(ordem) + f'concat=n={len(fontes)}:v=1:a={int(audio)}[v]' + ('[a]' if audio else ''))
    cmd += ['-filter_complex', ';'.join(filtros), '-map', '[v]']
    cmd += ['-map', '[a]', '-c:a', 'aac', '-b:a', '192k'] if audio else ['-an']
    cmd += ['-c:v', 'libx264', '-threads', '2', '-preset', 'fast', '-crf', '20', '-movflags', '+faststart']
    verificar_cancelamento(cancelamento)
    temporario = _temporario_exportacao(str(destino))
    try:
        cmd.append(temporario)
        if progresso is not None:
            cmd[1:1] = ['-progress', 'pipe:1', '-nostats']
        executar_cancelavel(cmd, 3600, cancelamento,
                            None if progresso is None else lambda t: progresso(percentual(t, total)))
        if abs(duracao_video(temporario) - total) > max(.15, len(fontes) / 15):
            raise OSError('Duração exportada diverge da soma dos vídeos.')
        for p, antes in zip(fontes, estados):
            depois = p.stat()
            if p.is_symlink() or (antes.st_size, antes.st_mtime_ns) != (depois.st_size, depois.st_mtime_ns):
                raise OSError('Original alterado durante a exportação.')
        verificar_cancelamento(cancelamento)
        return _publicar_exportacao(temporario, str(destino), False)
    finally:
        _remover_exportacao(temporario)


class Uniao(tk.Toplevel):
    def __init__(self, pai, pasta, inicial, ao_exportar):
        super().__init__(pai)
        self.pasta, self.ao_exportar = pasta, ao_exportar
        self.fontes = [inicial] if inicial else []
        self.ocupado = False
        self.evento = threading.Event()
        self.fila = queue.Queue()
        self.title('GRAVA-TELA | União de vídeos')
        self.geometry('780x490')
        self.minsize(650, 440)
        self.configure(bg='#121418')
        self.transient(pai)
        self.protocol('WM_DELETE_WINDOW', self.fechar)
        tk.Label(self, text='UNIÃO DE VÍDEOS', bg='#121418', fg='#00d4f5',
                 font=('TkDefaultFont', 17, 'bold')).pack(anchor='w', padx=16, pady=12)
        tk.Label(self, text='Organize de 2 a 12 vídeos. Saída: MP4, 720p, 30 FPS. Originais preservados.',
                 bg='#121418', fg='#eaeef4', wraplength=600).pack(anchor='w', padx=16)
        self.lista = tk.Listbox(self, bg='#1a1e26', fg='#eaeef4', selectbackground='#0d5060', selectforeground='#ffffff', height=8)
        self.lista.pack(fill='both', expand=True, padx=16, pady=10)
        linha = ttk.Frame(self, style='Biblioteca.TFrame')
        linha.pack(fill='x', padx=16)
        for titulo, acao in [('Adicionar', self.adicionar), ('Subir', lambda: self.mover(-1)),
                             ('Descer', lambda: self.mover(1)), ('Remover', self.remover)]:
            ttk.Button(linha, style='Biblioteca.TButton', text=titulo, command=acao).pack(side='left', padx=3)
        self.audio = tk.BooleanVar(value=True)
        tk.Checkbutton(self, text='Manter áudio (silêncio onde não houver)', variable=self.audio,
                       bg='#121418', fg='#eaeef4', selectcolor='#262c38',
                       activebackground='#121418', activeforeground='#00d4f5').pack(anchor='w', padx=16, pady=8)
        self.status = tk.StringVar(value='Adicione e ordene os vídeos.')
        tk.Label(self, textvariable=self.status, bg='#121418', fg='#00d4f5', wraplength=600).pack(anchor='w', padx=16)
        self.barra = ttk.Progressbar(self, maximum=100)
        self.barra.pack(fill='x', padx=16, pady=8)
        botoes = ttk.Frame(self, style='Biblioteca.TFrame')
        botoes.pack(fill='x', padx=16, pady=(0, 12))
        self.btn = ttk.Button(botoes, style='Biblioteca.TButton', text='Unir e exportar', command=self.exportar)
        self.btn.pack(side='left')
        self.cancelar = ttk.Button(botoes, style='Biblioteca.TButton', text='Cancelar', command=self.evento.set, state='disabled')
        self.cancelar.pack(side='left', padx=8)
        ttk.Button(botoes, style='Biblioteca.TButton', text='Fechar', command=self.fechar).pack(side='right')
        self.atualizar()
        self.grab_set()

    def atualizar(self, indice=None):
        self.lista.delete(0, 'end')
        for i, p in enumerate(self.fontes, 1):
            self.lista.insert('end', f'{i:02d} | {p}')
        if indice is not None:
            self.lista.selection_set(indice)
        self.btn.config(state='normal' if len(self.fontes) >= 2 and not self.ocupado else 'disabled')

    def adicionar(self):
        if self.ocupado:
            return
        novos = filedialog.askopenfilenames(parent=self, initialdir=self.pasta,
                    filetypes=[('Vídeos', '*.mp4 *.mkv *.webm *.avi *.mov'), ('Todos', '*')])
        if len(self.fontes) + len(novos) > LIMITE:
            self.status.set('Limite de 12 vídeos por união.')
            return
        self.fontes.extend(novos)
        self.atualizar()

    def mover(self, delta):
        ids = self.lista.curselection()
        if self.ocupado or not ids:
            return
        i, j = ids[0], ids[0] + delta
        if 0 <= j < len(self.fontes):
            self.fontes[i], self.fontes[j] = self.fontes[j], self.fontes[i]
            self.atualizar(j)

    def remover(self):
        ids = self.lista.curselection()
        if ids and not self.ocupado:
            self.fontes.pop(ids[0])
            self.atualizar()

    def exportar(self):
        if self.ocupado or len(self.fontes) < 2:
            return
        destino = filedialog.asksaveasfilename(parent=self, initialdir=self.pasta,
                    initialfile='video_unido.mp4', defaultextension='.mp4', filetypes=[('MP4', '*.mp4')])
        if not destino:
            return
        self.ocupado = True
        self.evento.clear()
        self.btn.config(state='disabled')
        self.cancelar.config(state='normal')
        self.barra['value'] = 0
        self.status.set('Analisando vídeos...')
        threading.Thread(target=self.trabalho, args=(tuple(self.fontes), destino, self.audio.get())).start()
        self.after(100, self.consultar)

    def trabalho(self, fontes, destino, audio):
        try:
            arquivo = unir(fontes, destino, audio, self.evento, lambda p: self.fila.put(('p', p)))
            self.fila.put(('ok', arquivo))
        except Exception as e:
            self.fila.put(('erro', e))

    def consultar(self):
        while True:
            try:
                tipo, valor = self.fila.get_nowait()
            except queue.Empty:
                self.after(100, self.consultar)
                return
            if tipo == 'p':
                self.barra['value'] = valor
                self.status.set('Cancelamento solicitado...' if self.evento.is_set() else f'Exportando... {valor}%')
                continue
            self.ocupado = False
            self.cancelar.config(state='disabled')
            self.atualizar()
            self.barra['value'] = 100 if tipo == 'ok' else 0
            if tipo == 'ok':
                self.status.set(f'100% — {Path(valor).name} exportado.')
                self.ao_exportar(valor)
            elif isinstance(valor, ExportacaoCancelada):
                self.status.set('Exportação cancelada. Originais preservados.')
            else:
                self.status.set(f'Falha: {valor}')
            return

    def fechar(self):
        if self.ocupado:
            self.status.set('Cancele ou conclua a exportação antes de fechar.')
            return
        pai = self.master
        self.destroy()
        pai.grab_set()
