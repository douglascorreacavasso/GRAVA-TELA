# -*- coding: utf-8 -*-
"""
seletor_janela.py - Leque com as janelas abertas pra escolher qual gravar.

Mostra cada janela como um cartao (miniatura + titulo + processo).
Voce clica na que quer, e o hwnd escolhido volta pro programa.
"""
import os
import tkinter as tk
from tkinter import ttk, messagebox

try:
    import cv2
    import numpy as np
    from PIL import Image, ImageTk
    _TEM_PREVIA = True
except Exception:
    _TEM_PREVIA = False

from .janelas import listar_janelas, CapturaJanela
from . import navegador
from . import config as _config

BG = "#1b1e24"
CARD = "#2a2f3a"
CARD_HOVER = "#0e3a44"
ACENTO = "#00e5ff"
TXT = "#e8e8e8"
TXT2 = "#9aa0aa"


def escolher_janela(root):
    """Abre o leque e retorna o dict da janela escolhida, ou None."""
    dlg = _Leque(root, multi=False)
    root.wait_window(dlg)
    return dlg.escolhida


def escolher_varias_janelas(root, maximo=3):
    """Abre o leque em modo multi e retorna lista de janelas (ate 'maximo')."""
    dlg = _Leque(root, multi=True, maximo=maximo)
    root.wait_window(dlg)
    return dlg.escolhidas


class _Leque(tk.Toplevel):
    def __init__(self, root, multi=False, maximo=3):
        super().__init__(root)
        self.multi = multi
        self.maximo = maximo
        self.escolhida = None
        self.escolhidas = []
        self._selecao = {}   # hwnd -> jw (modo multi)
        self.title("Escolha a janela para gravar")
        self.configure(bg=BG)
        self.geometry("820x600")
        self._thumbs = []

        titulo = "Quais janelas gravar?" if multi else "Qual janela gravar?"
        tk.Label(self, text=titulo, fg=TXT, bg=BG,
                 font=("Segoe UI", 15, "bold")).pack(pady=(14, 2))
        sub = (f"marque ate {maximo} abas — cada uma vira um arquivo separado"
               if multi else
               "clique na janela desejada - ela sera gravada "
               "mesmo que voce esteja vendo outra coisa")
        tk.Label(self, text=sub, fg=TXT2, bg=BG,
                 font=("Segoe UI", 9)).pack()

        # area rolavel
        cont = tk.Frame(self, bg=BG)
        cont.pack(fill="both", expand=True, padx=12, pady=10)
        canvas = tk.Canvas(cont, bg=BG, highlightthickness=0)
        scroll = ttk.Scrollbar(cont, orient="vertical", command=canvas.yview)
        self.grade = tk.Frame(canvas, bg=BG)
        self.grade.bind("<Configure>",
                        lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.grade, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        # dica de audio isolado (so no modo multi)
        if self.multi:
            tk.Label(self, fg="#ffd479", bg=BG, font=("Segoe UI", 9),
                     text=("💡 Áudio isolado só funciona se cada aba estiver numa "
                           "INSTÂNCIA separada do navegador (cada uma = processo/faixa "
                           "de som própria). Use o botão abaixo pra abrir uma isolada.")
                     ).pack(fill="x", padx=14)

        rod = tk.Frame(self, bg=BG); rod.pack(fill="x", pady=8)
        tk.Button(rod, text="🔄 Atualizar lista", command=self._recarregar,
                  bg=CARD, fg=TXT, bd=0, padx=12, pady=6).pack(side="left", padx=12)
        if self.multi and navegador.navegadores_instalados():
            tk.Button(rod, text="➕ Abrir navegador isolado",
                      command=self._abrir_isolado, bg="#274b55", fg=TXT, bd=0,
                      padx=12, pady=6).pack(side="left", padx=4)
        tk.Button(rod, text="Cancelar", command=self.destroy,
                  bg=CARD, fg=TXT, bd=0, padx=12, pady=6).pack(side="right", padx=12)
        if self.multi:
            self.btn_ok = tk.Button(rod, text="Gravar selecionadas (0)",
                                    command=self._confirmar_multi,
                                    bg=ACENTO, fg="#00323a",
                                    font=("Segoe UI", 10, "bold"),
                                    bd=0, padx=14, pady=6)
            self.btn_ok.pack(side="right", padx=6)

        self._n_isolado = 0
        self._recarregar()

    def _abrir_isolado(self):
        """Abre uma janela de navegador num processo separado (faixa própria)."""
        navs = navegador.navegadores_instalados()
        if not navs:
            messagebox.showinfo("Navegador", "Nenhum navegador encontrado.")
            return
        JanelaAbrirIsolado(self, navs)

    def lancar_isolado(self, nome, exe, caminho, url):
        self._n_isolado += 1
        pasta = os.path.join(_config.PASTA_BASE, "perfis")
        try:
            navegador.abrir_isolado(caminho, exe, pasta, self._n_isolado,
                                    url=url or None)
            messagebox.showinfo(
                "Aberto",
                f"Abri {nome} numa instância isolada (faixa de som própria).\n\n"
                "Coloque seu conteúdo nela, volte aqui e clique "
                "'🔄 Atualizar lista' pra marcá-la.")
        except Exception as e:
            messagebox.showerror("Navegador", f"Não consegui abrir: {e}")

    def _confirmar_multi(self):
        escolhidas = list(self._selecao.values())
        # detecta abas do MESMO processo (áudio não separável)
        pids = [j.get("pid") for j in escolhidas]
        repetidos = {p for p in pids if p and pids.count(p) > 1}
        if repetidos:
            segue = messagebox.askyesno(
                "Áudio vai sair misturado",
                "Você marcou janelas do MESMO processo. O Windows não separa o "
                "som delas — vão sair com o áudio misturado (o de todas juntas).\n\n"
                "Pra ter o som isolado de cada uma, abra cada conteúdo numa "
                "instância separada (botão '➕ Abrir navegador isolado').\n\n"
                "Quer gravar assim mesmo (vídeo separado, mas som misturado)?")
            if not segue:
                return
        self.escolhidas = escolhidas
        self.destroy()

    def _atualiza_botao(self):
        if self.multi and hasattr(self, "btn_ok"):
            self.btn_ok.config(text=f"Gravar selecionadas ({len(self._selecao)})")

    def _recarregar(self):
        for w in self.grade.winfo_children():
            w.destroy()
        self._thumbs = []

        janelas = listar_janelas()
        if not janelas:
            tk.Label(self.grade,
                     text="(nenhuma janela encontrada — isso so funciona no Windows)",
                     fg=TXT2, bg=BG, font=("Segoe UI", 11)).pack(pady=40)
            return

        cols = 3
        for i, jw in enumerate(janelas):
            self._cartao(jw, i // cols, i % cols)

    def _cartao(self, jw, lin, col):
        f = tk.Frame(self.grade, bg=CARD, cursor="hand2",
                     width=250, height=180)
        f.grid(row=lin, column=col, padx=8, pady=8)
        f.grid_propagate(False)

        # miniatura
        thumb = self._miniatura(jw)
        if thumb is not None:
            lbl_img = tk.Label(f, image=thumb, bg=CARD)
            lbl_img.image = thumb
            self._thumbs.append(thumb)
            lbl_img.pack(pady=(8, 4))
        else:
            ph = tk.Label(f, text="🖼", bg="#11141a", fg=TXT2,
                          font=("Segoe UI", 30), width=12, height=3)
            ph.pack(pady=(8, 4))

        titulo = jw["titulo"][:34] + ("…" if len(jw["titulo"]) > 34 else "")
        tk.Label(f, text=titulo, fg=TXT, bg=CARD,
                 font=("Segoe UI", 10, "bold"), wraplength=230).pack()
        tk.Label(f, text=f"{jw['processo']}  ·  PID {jw.get('pid','?')}",
                 fg=TXT2, bg=CARD, font=("Segoe UI", 8)).pack()

        def escolher(e=None, j=jw, fr=f):
            if not self.multi:
                self.escolhida = j
                self.destroy()
                return
            # modo multi: alterna a selecao
            h = j["hwnd"]
            if h in self._selecao:
                del self._selecao[h]
                fr.config(highlightthickness=0)
            else:
                if len(self._selecao) >= self.maximo:
                    return
                self._selecao[h] = j
                fr.config(highlightbackground=ACENTO, highlightthickness=3)
            self._atualiza_botao()

        def entra(e, fr=f):
            if fr["highlightthickness"] and int(fr["highlightthickness"]) > 0:
                return
            fr.config(bg=CARD_HOVER)
            for w in fr.winfo_children():
                if isinstance(w, tk.Label) and w.cget("bg") == CARD:
                    w.config(bg=CARD_HOVER)

        def sai(e, fr=f):
            fr.config(bg=CARD)
            for w in fr.winfo_children():
                if isinstance(w, tk.Label) and w.cget("bg") == CARD_HOVER:
                    w.config(bg=CARD)

        for w in [f] + list(f.winfo_children()):
            w.bind("<Button-1>", escolher)
            w.bind("<Enter>", entra)
            w.bind("<Leave>", sai)

    def _miniatura(self, jw):
        if not _TEM_PREVIA:
            return None
        try:
            cap = CapturaJanela(jw["hwnd"])
            frame = cap.frame()
            if frame is None:
                return None
            h, w = frame.shape[:2]
            escala = min(230 / w, 110 / h)
            nw, nh = max(1, int(w * escala)), max(1, int(h * escala))
            frame = cv2.resize(frame, (nw, nh))
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            return ImageTk.PhotoImage(Image.fromarray(frame))
        except Exception:
            return None


class JanelaAbrirIsolado(tk.Toplevel):
    """Escolhe o navegador e (opcional) o endereço pra abrir uma janela isolada."""

    def __init__(self, pai, navs):
        super().__init__(pai)
        self.pai = pai
        self.navs = navs
        self.title("Abrir navegador isolado")
        self.configure(bg=BG)
        self.geometry("420x260")
        self.resizable(False, False)

        tk.Label(self, text="Nova janela isolada", fg=TXT, bg=BG,
                 font=("Segoe UI", 13, "bold")).pack(pady=(14, 2))
        tk.Label(self, text="cada instância = processo separado = faixa de som própria",
                 fg=TXT2, bg=BG, font=("Segoe UI", 9)).pack()

        f = tk.Frame(self, bg=BG); f.pack(fill="x", padx=24, pady=12)
        tk.Label(f, text="Navegador:", fg=TXT2, bg=BG).grid(row=0, column=0,
                                                            sticky="w", pady=6)
        self.v_nav = tk.StringVar(value=navs[0][0])
        ttk.Combobox(f, textvariable=self.v_nav, state="readonly", width=22,
                     values=[n for n, _, _ in navs]).grid(row=0, column=1, pady=6)

        tk.Label(f, text="Abrir em (opcional):", fg=TXT2, bg=BG).grid(
            row=1, column=0, sticky="w", pady=6)
        self.e_url = tk.Entry(f, bg=CARD, fg=TXT, insertbackground=TXT, width=24)
        self.e_url.grid(row=1, column=1, pady=6)
        self.e_url.insert(0, "")

        tk.Label(self, text="ex: youtube.com/watch?v=...   (deixe vazio pra abrir "
                 "em branco)", fg="#6b7280", bg=BG, font=("Segoe UI", 8),
                 wraplength=360).pack(padx=24, anchor="w")

        tk.Button(self, text="Abrir", command=self._abrir, bg=ACENTO,
                  fg="#00323a", font=("Segoe UI", 11, "bold"), bd=0,
                  padx=24, pady=6).pack(pady=16)

    def _abrir(self):
        nome = self.v_nav.get()
        alvo = next((t for t in self.navs if t[0] == nome), None)
        if not alvo:
            return
        _, exe, caminho = alvo
        url = self.e_url.get().strip()
        if url and not url.startswith(("http://", "https://", "about:")):
            url = "https://" + url
        self.destroy()
        self.pai.lancar_isolado(nome, exe, caminho, url)
