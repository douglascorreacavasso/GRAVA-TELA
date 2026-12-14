"""Inventário e central de recuperação local. Nunca remove as fontes."""
from dataclasses import dataclass
from typing import Optional
from pathlib import Path
import queue
import re
import shutil
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .segmentos import juntar, partes_concluidas


@dataclass(frozen=True)
class Sessao:
    pasta: Path
    completas: int
    parciais: int
    bytes: int
    audio: Optional[Path]


def listar_sessoes(raiz):
    raiz = Path(raiz)
    if not raiz.exists():
        return []
    sessoes = []
    for pasta in sorted(raiz.iterdir(), reverse=True):
        if (not re.fullmatch(r'video_\d{8}_\d{6}_\d{6}_segmentos', pasta.name)
                or pasta.is_symlink() or not pasta.is_dir()):
            continue
        partes = partes_concluidas(pasta)
        parciais = sum(1 for p in pasta.iterdir() if p.is_file() and not p.is_symlink()
                       and re.fullmatch(r'parte_\d{8}\.partial\.mp4', p.name))
        audio = raiz / ('audio_' + pasta.name[6:-10] + '.wav')
        sessoes.append(Sessao(pasta, len(partes), parciais,
                              sum(p.stat().st_size for p in partes),
                              audio if audio.is_file() and not audio.is_symlink() else None))
    return sessoes


class CentralRecuperacao(tk.Toplevel):
    def __init__(self, pai, raiz, saida, ao_recuperar):
        super().__init__(pai)
        self.raiz, self.saida, self.ao_recuperar = raiz, saida, ao_recuperar
        self.ocupada = False
        self.resultados = queue.Queue()
        self.sessoes = []
        self.title('GRAVA-TELA | Central de recuperação')
        self.geometry('840x460')
        self.minsize(650, 360)
        self.configure(bg='#121418')
        self.transient(pai)
        self.protocol('WM_DELETE_WINDOW', self.fechar)
        tk.Label(self, text='CENTRAL DE RECUPERAÇÃO', bg='#121418', fg='#00d4f5',
                 font=('TkDefaultFont', 16, 'bold')).pack(anchor='w', padx=16, pady=12)
        tk.Label(self, text='Partes fechadas podem ser recuperadas. Feche outras instâncias do gravador.\n'
                 'Inclua o WAV se disponível. A última parte aberta pode estar incompleta.',
                 bg='#121418', fg='#eaeef4', justify='left', wraplength=610).pack(anchor='w', padx=16)
        quadro = ttk.Frame(self)
        quadro.pack(fill='both', expand=True, padx=16, pady=12)
        colunas = ('sessao', 'partes', 'parciais', 'tamanho', 'audio')
        self.lista = ttk.Treeview(quadro, columns=colunas, show='headings', selectmode='browse')
        for chave, titulo, largura in zip(colunas, ('Sessão', 'Fechadas', 'Parciais', 'MiB', 'WAV'),
                                           (300, 85, 85, 85, 80)):
            self.lista.heading(chave, text=titulo)
            self.lista.column(chave, width=largura, minwidth=60, stretch=chave == 'sessao')
        barra = ttk.Scrollbar(quadro, orient='vertical', command=self.lista.yview)
        self.lista.configure(yscrollcommand=barra.set)
        barra.pack(side='right', fill='y')
        self.lista.pack(side='left', fill='both', expand=True)
        acoes = ttk.Frame(self)
        acoes.pack(fill='x', padx=16)
        self.atualizar = ttk.Button(acoes, text='Atualizar', command=self.carregar)
        self.atualizar.pack(side='left')
        self.recuperar = ttk.Button(acoes, text='Recuperar MP4', command=self.iniciar)
        self.recuperar.pack(side='left', padx=8)
        self.incluir_audio = tk.BooleanVar(value=False)
        self.chk_audio = ttk.Checkbutton(acoes, text='Incluir WAV', variable=self.incluir_audio)
        self.chk_audio.pack(side='left', padx=8)
        ttk.Button(acoes, text='Fechar', command=self.fechar).pack(side='right')
        self.status = tk.StringVar()
        tk.Label(self, textvariable=self.status, bg='#121418', fg='#00d4f5',
                 wraplength=610, justify='left').pack(anchor='w', padx=16, pady=12)
        self.lista.bind('<<TreeviewSelect>>', lambda e: self.selecao())
        self.grab_set()
        self.carregar()

    def carregar(self):
        self.lista.delete(*self.lista.get_children())
        try:
            self.sessoes = listar_sessoes(self.raiz)
            self.status.set(f'{len(self.sessoes)} sessão(ões) encontrada(s).')
        except OSError as e:
            self.sessoes = []
            self.status.set(f'Falha lendo temporários: {e}')
        for i, s in enumerate(self.sessoes):
            self.lista.insert('', 'end', iid=str(i), values=(s.pasta.name, s.completas,
                              s.parciais, f'{s.bytes / 1048576:.2f}', 'Sim' if s.audio else 'Não'))
        self.selecao()

    def selecao(self):
        ids = self.lista.selection()
        s = self.sessoes[int(ids[0])] if ids else None
        self.recuperar.config(state='normal' if s and s.completas and not self.ocupada
                              and shutil.which('ffmpeg') else 'disabled')
        habilitar_audio = bool(s and s.audio and not self.ocupada)
        self.chk_audio.config(state='normal' if habilitar_audio else 'disabled')
        if not self.ocupada and not habilitar_audio:
            self.incluir_audio.set(False)
        if s and not self.ocupada:
            self.status.set(f'{s.completas} parte(s) fechada(s); WAV: {s.audio or "não encontrado"}.')
        if not shutil.which('ffmpeg'):
            self.status.set('FFmpeg não encontrado. Instale-o para recuperar MP4.')
        return s

    def iniciar(self):
        s = self.selecao()
        if self.ocupada or not s or not s.completas or not shutil.which('ffmpeg'):
            return
        if not messagebox.askyesno('Recuperação', 'Confirma que nenhuma outra instância está gravando?\n'
                                   'As partes originais serão preservadas.', parent=self):
            return
        destino = filedialog.asksaveasfilename(parent=self, initialdir=self.saida,
                    initialfile=s.pasta.name[:-10] + '_recuperado.mp4', defaultextension='.mp4',
                    filetypes=[('Vídeo MP4', '*.mp4')])
        if not destino:
            return
        audio = s.audio if self.incluir_audio.get() else None
        self.ocupada = True
        self.chk_audio.config(state='disabled')
        self.atualizar.config(state='disabled')
        self.recuperar.config(state='disabled')
        self.status.set('Recuperando partes fechadas...')
        threading.Thread(target=self.trabalho, args=(s.pasta, destino, audio)).start()
        self.after(100, self.consultar)

    def trabalho(self, pasta, destino, audio=None):
        try:
            self.resultados.put((juntar(pasta, destino, audio=audio), None))
        except Exception as e:
            self.resultados.put((None, str(e)))

    def consultar(self):
        try:
            arquivo, erro = self.resultados.get_nowait()
        except queue.Empty:
            self.after(100, self.consultar)
            return
        self.ocupada = False
        self.atualizar.config(state='normal')
        self.selecao()
        if erro is not None:
            self.status.set(f'Falha: {erro}. Fontes preservadas. Se incluiu WAV, tente sem áudio.')
        else:
            self.status.set(f'MP4 recuperado: {arquivo}. Fontes preservadas.')
            self.ao_recuperar(arquivo)

    def fechar(self):
        if self.ocupada:
            self.status.set('Recuperação em andamento; aguarde a finalização local.')
            return
        self.destroy()
