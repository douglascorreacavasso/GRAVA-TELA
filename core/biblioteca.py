"""Biblioteca local somente leitura, com prévia assíncrona de vídeo."""
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime
import base64
import json
import math
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from .editor import Editor
from .uniao import Uniao

EXTENSOES = {'.mp4', '.mkv', '.webm', '.avi', '.mov', '.gif'}


@dataclass(frozen=True)
class Video:
    caminho: Path
    tamanho: int
    modificado: int


def listar_videos(pasta):
    raiz = Path(pasta).absolute()
    if not raiz.exists():
        return []
    videos = []
    for p in raiz.iterdir():
        nome = p.name.lower()
        if (p.suffix.lower() not in EXTENSOES or nome.startswith('.')
                or nome.endswith(('.partial.mp4', '_tmp.mp4', '_av.mp4'))):
            continue
        try:
            if p.is_symlink() or not p.is_file():
                continue
            st = p.stat()
            if st.st_size > 0:
                videos.append(Video(p, st.st_size, st.st_mtime_ns))
        except OSError:
            continue
    return sorted(videos, key=lambda v: (-v.modificado, v.caminho.name.casefold()))


def verificar(video):
    p = video.caminho
    if p.is_symlink() or not p.is_file():
        raise OSError('Arquivo indisponível. Atualize a biblioteca.')
    st = p.stat()
    if (st.st_size, st.st_mtime_ns) != (video.tamanho, video.modificado):
        raise OSError('Arquivo alterado. Atualize a biblioteca.')
    return str(p)


def _executar(cmd):
    kwargs = dict(capture_output=True, check=True, timeout=8)
    if sys.platform.startswith('win'):
        kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
    return subprocess.run(cmd, **kwargs).stdout


def previa(video):
    caminho = verificar(video)
    duracao = resolucao = None
    imagem = None
    avisos = []
    probe = shutil.which('ffprobe')
    if probe:
        try:
            dados = json.loads(_executar([probe, '-v', 'error', '-select_streams', 'v:0',
                '-show_entries', 'stream=width,height,duration:format=duration', '-of', 'json', caminho]))
            v = dados['streams'][0]
            for valor in (v.get('duration'), dados.get('format', {}).get('duration')):
                try:
                    d = float(valor)
                    if math.isfinite(d) and d > 0:
                        duracao = d
                        break
                except (ValueError, TypeError):
                    pass
            resolucao = f"{int(v['width'])} × {int(v['height'])}"
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError):
            avisos.append('Metadados indisponíveis')
    else:
        avisos.append('ffprobe não encontrado')
    ffmpeg = shutil.which('ffmpeg')
    if ffmpeg:
        try:
            imagem = _executar([ffmpeg, '-nostdin', '-v', 'error', '-i', caminho,
                '-map', '0:v:0', '-frames:v', '1', '-vf',
                'scale=320:180:force_original_aspect_ratio=decrease',
                '-threads', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'])
            if not imagem.startswith(b'\x89PNG\r\n\x1a\n'):
                imagem = None
                avisos.append('Miniatura indisponível')
        except (OSError, subprocess.SubprocessError):
            avisos.append('Miniatura indisponível')
    else:
        avisos.append('FFmpeg não encontrado')
    verificar(video)
    return imagem, duracao, resolucao, '; '.join(avisos)


class Biblioteca(tk.Toplevel):
    def __init__(self, pai, pasta, abrir, selecionar):
        super().__init__(pai)
        self.pasta, self.abrir, self.selecionar = pasta, abrir, selecionar
        self.videos = []
        self.resultados = queue.Queue()
        self.ocupado = False
        self.desejado = None
        self.foto = None
        self.editor = None
        self.uniao = None
        self.duracao_atual = None
        self.title('GRAVA-TELA | Biblioteca de gravações')
        self.geometry('1000x720')
        self.minsize(800, 680)
        self.configure(bg='#121418')
        estilo = ttk.Style(self)
        estilo.configure('Biblioteca.TFrame', background='#1a1e26')
        estilo.configure('Biblioteca.TLabel', background='#1a1e26', foreground='#eaeef4')
        estilo.configure('Biblioteca.TButton', background='#262c38', foreground='#eaeef4', padding=6)
        estilo.map('Biblioteca.TButton', background=[('active', '#0d3040')],
                   foreground=[('disabled', '#8892a4')])
        estilo.configure('Biblioteca.Treeview', background='#1a1e26', fieldbackground='#1a1e26',
                         foreground='#eaeef4', rowheight=26)
        estilo.configure('Biblioteca.Treeview.Heading', background='#262c38', foreground='#eaeef4')
        estilo.map('Biblioteca.Treeview', background=[('selected', '#0d5060')],
                   foreground=[('selected', '#ffffff')])
        self.transient(pai)
        self.protocol('WM_DELETE_WINDOW', self.fechar)
        tk.Label(self, text='BIBLIOTECA DE GRAVAÇÕES', bg='#121418', fg='#00d4f5',
                 font=('TkDefaultFont', 17, 'bold')).pack(anchor='w', padx=16, pady=(16, 6))
        topo = ttk.Frame(self, style="Biblioteca.TFrame")
        topo.pack(fill='x', padx=16, pady=6)
        ttk.Label(topo, style="Biblioteca.TLabel", text='Buscar:').pack(side='left')
        self.busca = tk.StringVar()
        ttk.Entry(topo, textvariable=self.busca).pack(side='left', fill='x', expand=True, padx=8)
        ttk.Button(topo, style="Biblioteca.TButton", text='Atualizar', command=self.carregar).pack(side='left')
        ttk.Button(topo, style='Biblioteca.TButton', text='Unir vídeos', command=self.unir).pack(side='left', padx=6)
        self.status = tk.StringVar()
        tk.Label(self, textvariable=self.status, bg='#121418', fg='#00d4f5', anchor='w').pack(side='bottom', fill='x', padx=16, pady=10)
        corpo = ttk.Frame(self, style="Biblioteca.TFrame")
        corpo.pack(fill='both', expand=True, padx=16, pady=8)
        painel = ttk.Frame(corpo, style="Biblioteca.TFrame")
        painel.pack(side='right', fill='y', padx=(12, 0))
        self.preview = tk.Label(painel, text='Selecione um vídeo', bg='#1a1e26', fg='#eaeef4',
                                width=32, height=10)
        self.preview.pack(fill='x', pady=4)
        self.detalhes = tk.StringVar()
        ttk.Label(painel, style="Biblioteca.TLabel", textvariable=self.detalhes, wraplength=300, justify='left').pack(fill='x', pady=8)
        self.btn_abrir = ttk.Button(painel, style="Biblioteca.TButton", text='Reproduzir no player do sistema', command=self.reproduzir)
        self.btn_abrir.pack(fill='x', pady=3)
        self.btn_usar = ttk.Button(painel, style="Biblioteca.TButton", text='Usar no painel principal', command=self.usar)
        self.btn_usar.pack(fill='x', pady=3)
        self.btn_editar = ttk.Button(painel, style="Biblioteca.TButton", text="Editar / recortar", command=self.editar)
        self.btn_editar.pack(fill='x', pady=3)
        ttk.Button(painel, style="Biblioteca.TButton", text='Abrir pasta', command=lambda: abrir(str(Path(pasta).absolute()))).pack(fill='x', pady=3)
        ttk.Button(painel, style="Biblioteca.TButton", text='Fechar', command=self.fechar).pack(fill='x', pady=3)
        quadro = ttk.Frame(corpo, style="Biblioteca.TFrame")
        quadro.pack(side='left', fill='both', expand=True)
        self.lista = ttk.Treeview(quadro, style='Biblioteca.Treeview', columns=('nome', 'data', 'tam'), show='headings', selectmode='browse')
        for c, titulo, largura in [('nome', 'Arquivo', 270), ('data', 'Modificado', 135), ('tam', 'MiB', 75)]:
            self.lista.heading(c, text=titulo)
            self.lista.column(c, width=largura, minwidth=65, stretch=c == 'nome')
        scroll = ttk.Scrollbar(quadro, orient='vertical', command=self.lista.yview)
        self.lista.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.lista.pack(fill='both', expand=True)
        self.lista.bind('<<TreeviewSelect>>', self.mudou)
        self.lista.bind('<Double-1>', lambda e: self.reproduzir() if self.lista.identify_row(e.y) else None)
        self.busca.trace_add('write', lambda *_: self.filtrar())
        self.grab_set()
        self.carregar()
        self._poll = self.after(100, self.consultar)

    def carregar(self):
        try:
            self.videos = listar_videos(self.pasta)
            self.filtrar()
        except OSError as e:
            self.videos = []
            self.filtrar()
            self.status.set(f'Falha lendo pasta: {e}')

    def filtrar(self):
        self.lista.delete(*self.lista.get_children())
        termo = self.busca.get().casefold().strip()
        n = 0
        for i, v in enumerate(self.videos):
            if termo not in v.caminho.name.casefold():
                continue
            data = datetime.fromtimestamp(v.modificado / 1e9).strftime('%d/%m/%Y %H:%M')
            self.lista.insert('', 'end', iid=str(i), values=(v.caminho.name, data, f'{v.tamanho/1048576:.2f}'))
            n += 1
        self.status.set(f'{n} de {len(self.videos)} vídeo(s). Somente leitura.')
        self.mudou()

    def atual(self):
        ids = self.lista.selection()
        return self.videos[int(ids[0])] if ids else None

    def mudou(self, _evento=None):
        v = self.atual()
        self.desejado = v
        self.duracao_atual = None
        self.btn_editar.config(state="disabled")
        self.foto = None
        self.preview.config(image='', text='Carregando prévia...' if v else 'Selecione um vídeo', width=32, height=10)
        self.detalhes.set(v.caminho.name if v else '')
        for b in (self.btn_abrir, self.btn_usar):
            b.config(state='normal' if v else 'disabled')
        self.iniciar_previa()

    def iniciar_previa(self):
        if self.ocupado or self.desejado is None:
            return
        v, self.desejado = self.desejado, None
        self.ocupado = True
        threading.Thread(target=self.trabalho, args=(v,), daemon=True).start()

    def trabalho(self, v):
        try:
            resultado = previa(v)
        except Exception as e:
            resultado = (None, None, None, str(e))
        self.resultados.put((v, resultado))

    def consultar(self):
        try:
            v, (png, duracao, resolucao, aviso) = self.resultados.get_nowait()
        except queue.Empty:
            pass
        else:
            self.ocupado = False
            if self.atual() == v:
                self.duracao_atual = duracao
                self.btn_editar.config(state="normal" if duracao and shutil.which("ffmpeg") else "disabled")
                if png:
                    try:
                        self.foto = tk.PhotoImage(data=base64.b64encode(png).decode('ascii'))
                        self.preview.config(image=self.foto, text='', width=320, height=180)
                    except tk.TclError:
                        png = None
                if not png:
                    self.preview.config(text='Sem miniatura')
                tempo = '--' if duracao is None else f'{duracao:.1f} s'
                self.detalhes.set(f'{v.caminho.name}\nDuração: {tempo}\nResolução: {resolucao or "--"}\n{aviso}')
            self.iniciar_previa()
        self._poll = self.after(100, self.consultar)

    def _acao(self, acao):
        v = self.atual()
        if v:
            try:
                acao(verificar(v))
                return True
            except OSError as e:
                messagebox.showwarning('Biblioteca', str(e), parent=self)

    def reproduzir(self):
        self._acao(self.abrir)

    def usar(self):
        if self._acao(self.selecionar):
            self.fechar()

    def editar(self):
        v = self.atual()
        if self.editor and self.editor.winfo_exists():
            self.editor.lift()
            return
        if v and self.duracao_atual:
            try:
                self.editor = Editor(self, verificar(v), self.duracao_atual, self.exportado)
            except OSError as e:
                messagebox.showwarning("Editor", str(e), parent=self)

    def unir(self):
        if self.uniao and self.uniao.winfo_exists():
            self.uniao.lift()
            return
        v = self.atual()
        self.uniao = Uniao(self, self.pasta, str(v.caminho) if v else None, self.exportado)

    def exportado(self, arquivo):
        self.selecionar(arquivo)
        self.carregar()

    def fechar(self):
        if self.uniao and self.uniao.winfo_exists():
            self.uniao.fechar()
            return
        if self.editor and self.editor.winfo_exists():
            self.editor.fechar()
            return
        self.after_cancel(self._poll)
        self.destroy()
