# -*- coding: utf-8 -*-
"""
GravadorPro - main.py
Interface principal redesenhada. Funciona em Windows e Linux.
"""
# Janela do Windows • infraestrutura Codex, 27/12/2026
"""Moldura Windows para a janela principal. Mantém cliente, eventos e menu do sistema."""
def janela_desktop(app):
    import sys
    if sys.platform != "win32":
        return app
    if hasattr(app, "winfo_id"):
        def attach():
            import ctypes as c
            root = c.windll.user32.GetAncestor(app.winfo_id(), 2)
            if root:
                _moldura_windows(root, app)
        app.bind("<Map>", lambda e: attach() if e.widget is app else None, add="+")
        app.after(60, attach)
    elif hasattr(app.events, "before_show"):
        def attach():
            if hasattr(app.native, "Handle"):
                _moldura_windows(int(app.native.Handle.ToInt64()), app)
        app.events.before_show += attach
    return app


def _moldura_windows(hwnd, owner):
    import ctypes as c
    from ctypes import wintypes as w
    import logging
    if getattr(owner, "_desktop_frame_hwnd", None) == hwnd:
        return
    u, g, cc = (c.WinDLL(x) for x in ("user32", "gdi32", "comctl32"))
    ptr, num, uint, rect = c.c_void_p, c.c_ssize_t, c.c_size_t, w.RECT
    callback = c.WINFUNCTYPE(num, ptr, w.UINT, uint, num, uint, uint)
    def api(lib, name, out, *types):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = out, types
        return fn
    forward = api(cc, "DefSubclassProc", num, ptr, w.UINT, uint, num)
    install = api(cc, "SetWindowSubclass", w.BOOL, ptr, callback, uint, uint)
    remove = api(cc, "RemoveWindowSubclass", w.BOOL, ptr, callback, uint)
    region = api(u, "SetWindowRgn", c.c_int, ptr, ptr, w.BOOL)
    rounded = api(g, "CreateRoundRectRgn", ptr, *([c.c_int] * 6))
    box = api(g, "CreateRectRgn", ptr, *([c.c_int] * 4))
    union = api(g, "CombineRgn", c.c_int, ptr, ptr, ptr, c.c_int)
    delete = api(g, "DeleteObject", w.BOOL, ptr)
    zoom = api(u, "IsZoomed", w.BOOL, ptr)
    iconic = api(u, "IsIconic", w.BOOL, ptr)
    bounds = api(u, "GetWindowRect", w.BOOL, ptr, c.POINTER(rect))
    dc_for = api(u, "GetWindowDC", ptr, ptr)
    release = api(u, "ReleaseDC", c.c_int, ptr, ptr)
    paint = api(u, "FillRect", c.c_int, ptr, c.POINTER(rect), ptr)
    brush = api(g, "CreateSolidBrush", ptr, w.DWORD)
    font = api(g, "GetStockObject", ptr, c.c_int)
    select = api(g, "SelectObject", ptr, ptr, ptr)
    text = api(u, "DrawTextW", c.c_int, ptr, w.LPCWSTR, c.c_int, c.POINTER(rect), w.UINT)
    color = api(g, "SetTextColor", w.DWORD, ptr, w.DWORD)
    mode = api(g, "SetBkMode", c.c_int, ptr, c.c_int)
    title = api(u, "GetWindowTextW", c.c_int, ptr, w.LPWSTR, c.c_int)
    post = api(u, "PostMessageW", w.BOOL, ptr, w.UINT, uint, num)
    style = api(u, "GetWindowLongW", w.LONG, ptr, c.c_int)
    position = api(u, "SetWindowPos", w.BOOL, ptr, ptr, *([c.c_int] * 5))
    dpi = api(u, "GetDpiForWindow", w.UINT, ptr) if hasattr(u, "GetDpiForWindow") else lambda h: 96
    adjust = api(u, "AdjustWindowRectExForDpi", w.BOOL, c.POINTER(rect), w.DWORD, w.BOOL, w.DWORD, w.UINT) if hasattr(u, "AdjustWindowRectExForDpi") else None
    classic = api(u, "AdjustWindowRectEx", w.BOOL, c.POINTER(rect), w.DWORD, w.BOOL, w.DWORD)
    last = None

    def frame(h, msg, wp, lp, ident, data):
        nonlocal last
        try:
            if msg == 0x82:  # WM_NCDESTROY
                remove(h, proc, ident)
            elif msg in (0x83, 5, 0x85, 0x86, 0x84, 0xa1, 0xae, 0xaf):
                flags = style(h, -16)
                if flags & 0xc00000 != 0xc00000 or iconic(h) or u.GetMenu(w.HWND(h)):
                    return forward(h, msg, wp, lp)
                scale = (dpi(h) or 96) / 96
                full = bool(zoom(h))
                edge = round((8 if full else 3) * scale)
                bar, button, radius = round(27*scale), round(42*scale), round(14*scale)
                # Preserve native client margins. WinForms uses these to recover RestoreBounds.
                if not full:
                    margins = rect()
                    args = (c.byref(margins), flags, False, style(h, -20))
                    valid = adjust(*args, dpi(h) or 96) if adjust else classic(*args)
                    if valid and margins.right > 0 and -margins.top > margins.right:
                        edge = margins.right
                        bar = -margins.top - edge
                if msg == 0x83 and lp:  # WM_NCCALCSIZE
                    r = c.cast(lp, c.POINTER(rect)).contents
                    r.left += edge
                    r.right -= edge
                    r.top += edge + bar
                    r.bottom -= edge
                    return 0
                r = rect()
                bounds(h, c.byref(r))
                width, height = r.right-r.left, r.bottom-r.top
                if msg == 5 and width > 60 and height > 60:
                    key = (width, height, full, radius)
                    if last != key:
                        last = key
                        if full:
                            region(h, None, True)
                        else:
                            top = rounded(0, 0, width+1, height+1, radius*2, radius*2)
                            bottom = box(0, radius, width, height)
                            if top and bottom and union(top, top, bottom, 2) and region(h, top, True):
                                top = None  # Windows owns the region after success.
                            if top:
                                delete(top)
                            if bottom:
                                delete(bottom)
                elif msg in (0x85, 0x86, 0xae, 0xaf):
                    dc = dc_for(h)
                    if dc:
                        bg = brush(0x261a10)
                        old = select(dc, font(17))
                        try:
                            for band in ((0,0,width,edge+bar),(0,edge+bar,edge,height),
                                         (width-edge,edge+bar,width,height),(edge,height-edge,width-edge,height)):
                                paint(dc, c.byref(rect(*band)), bg)
                            mode(dc, 1)
                            color(dc, 0xefe5da)
                            caption = c.create_unicode_buffer(300)
                            title(h, caption, len(caption))
                            right = width-edge
                            text(dc, caption.value, -1, c.byref(rect(radius,edge,right-3*button,edge+bar)), 0x8824)
                            for i, label in enumerate(("×", "❐" if full else "□", "–")):
                                x = right-(i+1)*button
                                text(dc, label, -1, c.byref(rect(x,edge,x+button,edge+bar)), 0x25)
                        finally:
                            select(dc, old)
                            delete(bg)
                            release(h, dc)
                    return 1 if msg == 0x86 else 0
                elif msg == 0x84:  # WM_NCHITTEST
                    x, y = c.c_short(lp).value-r.left, c.c_short(lp >> 16).value-r.top
                    if not full and flags & 0x40000:
                        side = -1 if x < edge else 1 if x >= width-edge else 0
                        if y < edge:
                            return 13 if side < 0 else 14 if side > 0 else 12
                        if y >= height-edge:
                            return 16 if side < 0 else 17 if side > 0 else 15
                        if side:
                            return 10 if side < 0 else 11
                    if y < edge + bar:
                        slot = (width-edge-1-x) // button
                        if slot == 0:
                            return 20
                        if slot == 1 and flags & 0x10000:
                            return 9
                        if slot == 2 and flags & 0x20000:
                            return 8
                        return 2
                    return 1
                elif msg == 0xa1 and wp in (8,9,20):
                    post(h, 0x112, {8:0xf020, 9:0xf120 if full else 0xf030, 20:0xf060}[wp], 0)
                    return 0
        except Exception:
            logging.exception("Falha na moldura da janela")
        return forward(h, msg, wp, lp)

    proc = callback(frame)
    if install(hwnd, proc, 311, 0):
        owner._desktop_frame_ref = proc
        owner._desktop_frame_hwnd = hwnd
        position(hwnd, None, 0, 0, 0, 0, 0x37)



import os
import sys
import threading
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, scrolledtext, filedialog

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

EH_WINDOWS = sys.platform.startswith("win")

from core import config
from core.recuperacao import CentralRecuperacao
from core.biblioteca import Biblioteca
from core.desempenho import MonitorDesempenho, texto as texto_desempenho
from core.gravador import Gravador, tem_ffmpeg
from core.seletor_regiao import selecionar_regiao
from core.atalhos import GerenciadorAtalhos
from core.remoto_cliente import ClienteRemoto
from core.destaque_mouse import FORMATOS, CORES
from core.lupa_diagnostico import LupaDiagnostico
from core import codec as mod_codec
from core import audio as mod_audio
from core import legendas as mod_legendas

# Modulos que so funcionam no Windows
if EH_WINDOWS:
    from core.seletor_janela import escolher_janela, escolher_varias_janelas
    from core.janelas import janela_em_foco, listar_janelas
    from core.multi_janela import GravacaoMultiJanela
    from core import audio_processo as mod_audio_proc
else:
    escolher_janela = None
    escolher_varias_janelas = None
    janela_em_foco = None
    listar_janelas = lambda: []
    GravacaoMultiJanela = None
    mod_audio_proc = None

# ---- Paleta de cores ----
BG = "#121418"
BG2 = "#1a1e26"
BG3 = "#222832"
CARD = "#262c38"
CARD_HOVER = "#2e3546"
CARD_SEL = "#0d3040"
ACENTO = "#00d4f5"
ACENTO2 = "#0099b3"
REC = "#ff3b3b"
REC_HOVER = "#ff5555"
VERDE = "#4ade80"
AMARELO = "#fbbf24"
TXT = "#eaeef4"
TXT2 = "#8892a4"
TXT3 = "#5a6478"
BORDA = "#2e3546"

MODOS_AUDIO = [
    ("nenhum", "Sem audio"),
    ("mic", "So microfone"),
    ("sistema", "So som do sistema"),
    ("ambos", "Microfone + sistema"),
    ("processo", "So o som de um app"),
]


def _fonte(tam=10, bold=False):
    peso = "bold" if bold else "normal"
    if EH_WINDOWS:
        return ("Segoe UI", tam, peso)
    return ("DejaVu Sans", tam, peso)


class App(tk.Tk):
    def __init__(self):
        super().__init__(); janela_desktop(self)
        self.cfg = config.carregar()
        self.title("GravadorPro")
        self.configure(bg=BG)
        self.geometry("1080x720")
        self.minsize(960, 640)

        self.modo = tk.StringVar(value="tela")
        self.gravador = None
        self.cliente_remoto = None
        self.multi = None
        self.gravando = False
        self._finalizando = False
        self._ultimo_arquivo = None
        self._ultimo_relatorio = None
        self._central_recuperacao = None
        self._biblioteca = None
        self._monitor = MonitorDesempenho()

        self._montar_estilo()
        self._montar_ui()
        self.atalhos = GerenciadorAtalhos()
        self._registrar_atalhos()
        self._tick_timer()
        self._tick_desempenho()
        self.protocol("WM_DELETE_WINDOW", self._sair)

    def _montar_estilo(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TCombobox",
                        fieldbackground=CARD, background=CARD,
                        foreground=TXT, arrowcolor=TXT2)
        style.map("TCombobox",
                  fieldbackground=[("readonly", CARD)],
                  foreground=[("readonly", TXT)])

    # ================================================================
    #                          LAYOUT
    # ================================================================
    def _montar_ui(self):
        # ---- BARRA SUPERIOR ----
        topo = tk.Frame(self, bg=BG2, height=50)
        topo.pack(fill="x")
        topo.pack_propagate(False)

        tk.Label(topo, text="  GravadorPro", fg=ACENTO, bg=BG2,
                 font=_fonte(16, True)).pack(side="left", padx=(12, 0))
        tk.Label(topo, text="Gravador de tela profissional",
                 fg=TXT3, bg=BG2, font=_fonte(9)).pack(side="left", padx=10)

        # botoes do topo (direita)
        for txt, cmd in [("Legendas", self._abrir_legendas),
                         ("Converter", self._abrir_converter),
                         ("Recuperar", self._abrir_recuperacao),
                         ("Biblioteca", self._abrir_biblioteca),
                         ("Config", self._abrir_config),
                         ("Lupa", self._abrir_lupa)]:
            b = tk.Button(topo, text=txt, command=cmd,
                          bg=BG3, fg=TXT2, bd=0, padx=10, pady=4,
                          activebackground=CARD, activeforeground=TXT,
                          font=_fonte(9), cursor="hand2",
                          highlightthickness=1, highlightbackground=BORDA)
            b.pack(side="right", padx=4, pady=8)

        # ---- CORPO PRINCIPAL ----
        corpo = tk.Frame(self, bg=BG)
        corpo.pack(fill="both", expand=True, padx=16, pady=(10, 6))

        # ---- CARTOES DE MODO ----
        frame_modos = tk.Frame(corpo, bg=BG)
        frame_modos.pack(fill="x", pady=(0, 10))

        modos = [
            ("tela", "Tela toda", "Monitor inteiro"),
            ("regiao", "Regiao", "Selecione uma area"),
            ("janela", "Janela", "Um app especifico"),
            ("multi", "Multi janelas", "Ate 3 simultaneous"),
            ("remoto", "Remoto", "Outra maquina"),
        ]
        self._cards = {}
        for valor, titulo, sub in modos:
            card = self._criar_cartao(frame_modos, titulo, sub, valor)
            card.pack(side="left", expand=True, fill="both", padx=3)
            self._cards[valor] = card

        # ---- AREA CENTRAL: REC + opcoes ----
        centro = tk.Frame(corpo, bg=BG)
        centro.pack(fill="both", expand=True)

        # Coluna esquerda: controles de audio e video
        esquerda = tk.Frame(centro, bg=BG)
        esquerda.pack(side="left", fill="y", padx=(0, 12))

        self._painel_audio(esquerda)
        self._painel_opcoes(esquerda)
        self._painel_avisos(esquerda)

        # Coluna central: botao REC + timer
        meio = tk.Frame(centro, bg=BG)
        meio.pack(side="left", fill="both", expand=True)

        # Espacador
        tk.Frame(meio, bg=BG, height=20).pack()

        self.btn_rec = tk.Button(
            meio, text="  REC  ", command=self._alternar_gravacao,
            bg=REC, fg="white", font=_fonte(28, True),
            width=10, height=2, bd=0, cursor="hand2",
            activebackground=REC_HOVER, activeforeground="white",
            highlightthickness=0)
        self.btn_rec.pack(pady=(10, 8))

        self.lbl_timer = tk.Label(meio, text="00:00:00", fg=TXT, bg=BG,
                                  font=("Consolas", 28, "bold"))
        self.lbl_timer.pack()

        self.lbl_saude = tk.Label(meio, text="", fg=ACENTO, bg=BG,
                                  font=_fonte(10, True))
        self.lbl_saude.pack(pady=(4, 0))
        self.lbl_desempenho = tk.Label(meio, text="", fg=TXT2, bg=BG,
                                        font=_fonte(9), justify="center")
        self.lbl_desempenho.pack(pady=(6, 0))

        # Botoes de acao
        acoes = tk.Frame(meio, bg=BG)
        acoes.pack(pady=10)
        self.btn_pausa = self._btn_acao(acoes, "Pausar (F10)", self._pausar)
        self.btn_pausa.config(state="disabled")
        self.btn_pausa.pack(side="left", padx=4)

        self._btn_acao(acoes, "Abrir pasta", self._abrir_pasta).pack(
            side="left", padx=4)
        self._btn_acao(acoes, "Abrir ultimo", self._abrir_ultimo).pack(
            side="left", padx=4)

        self.btn_rel = self._btn_acao(acoes, "Relatorio", self._ver_relatorio)
        self.btn_rel.config(state="disabled")
        self.btn_rel.pack(side="left", padx=4)

        # Coluna direita: info do ultimo arquivo
        direita = tk.Frame(centro, bg=BG, width=220)
        direita.pack(side="right", fill="y", padx=(12, 0))
        direita.pack_propagate(False)
        self._painel_ultimo_arquivo(direita)

        # ---- BARRA INFERIOR ----
        rod = tk.Frame(self, bg=BG2, height=36)
        rod.pack(fill="x", side="bottom")
        rod.pack_propagate(False)

        a = self.cfg["atalhos"]
        atalhos_txt = (f"{a['iniciar_parar'].upper()} Rec/Stop  "
                       f"{a['pausar'].upper()} Pausar  "
                       f"{a['regiao'].upper()} Regiao  "
                       f"{a.get('disparo_rapido','f6').upper()} Disparo")
        tk.Label(rod, text=atalhos_txt, fg=TXT3, bg=BG2,
                 font=_fonte(8)).pack(side="left", padx=12, pady=8)

        self.lbl_status = tk.Label(rod, text="Pronto.", fg=ACENTO, bg=BG2,
                                   font=_fonte(9))
        self.lbl_status.pack(side="right", padx=12)

        self._atualizar_cartoes()

    # ---- Componentes de UI ----
    def _criar_cartao(self, pai, titulo, sub, valor):
        f = tk.Frame(pai, bg=CARD, cursor="hand2", height=80,
                     highlightthickness=1, highlightbackground=BORDA)
        f.pack_propagate(False)
        lbl = tk.Label(f, text=titulo, fg=TXT, bg=CARD, font=_fonte(12, True))
        lbl.pack(pady=(14, 2))
        sublbl = tk.Label(f, text=sub, fg=TXT2, bg=CARD, font=_fonte(8))
        sublbl.pack()
        for w in (f, lbl, sublbl):
            w.bind("<Button-1>", lambda e, v=valor: self._selecionar_modo(v))
            w.bind("<Enter>", lambda e, fr=f, l=lbl, s=sublbl:
                   self._card_hover(fr, l, s, True))
            w.bind("<Leave>", lambda e, fr=f, l=lbl, s=sublbl:
                   self._card_hover(fr, l, s, False))
        f._widgets = (lbl, sublbl)
        return f

    def _card_hover(self, frame, lbl, sublbl, enter):
        if self.gravando:
            return
        sel = any(self.modo.get() == v for v, c in self._cards.items()
                  if c is frame)
        if sel:
            return
        cor = CARD_HOVER if enter else CARD
        frame.config(bg=cor)
        lbl.config(bg=cor)
        sublbl.config(bg=cor)

    def _btn_acao(self, pai, texto, comando):
        return tk.Button(pai, text=texto, command=comando,
                         bg=BG3, fg=TXT, bd=0, padx=14, pady=6,
                         activebackground=CARD, activeforeground=ACENTO,
                         font=_fonte(9), cursor="hand2",
                         highlightthickness=1, highlightbackground=BORDA)

    def _painel_audio(self, pai):
        frame = tk.LabelFrame(pai, text="  Audio  ", fg=ACENTO, bg=BG,
                               font=_fonte(10, True), bd=1,
                               highlightbackground=BORDA, labelanchor="n")
        frame.pack(fill="x", pady=(0, 8))

        self.v_audio = tk.StringVar(value=self.cfg.get("audio_modo", "mic"))
        self.combo_audio = ttk.Combobox(
            frame, textvariable=self.v_audio, width=22, state="readonly",
            values=[rot for _, rot in MODOS_AUDIO])
        atual = dict(MODOS_AUDIO).get(
            self.cfg.get("audio_modo", "mic"), "So microfone")
        self.combo_audio.set(atual)
        self.combo_audio.pack(padx=8, pady=(4, 6))
        self.combo_audio.bind("<<ComboboxSelected>>", self._on_audio)

    def _painel_opcoes(self, pai):
        frame = tk.LabelFrame(pai, text="  Opcoes  ", fg=ACENTO, bg=BG,
                               font=_fonte(10, True), bd=1,
                               highlightbackground=BORDA, labelanchor="n")
        frame.pack(fill="x", pady=(0, 8))

        self.v_webcam = tk.BooleanVar(value=self.cfg.get("webcam_ativa"))
        self.v_mouse = tk.BooleanVar(
            value=self.cfg["mouse"].get("ativo", True))
        self.v_valid = tk.BooleanVar(
            value=self.cfg.get("validacao_ativa", True))

        for txt, var, cmd in [
            ("Webcam overlay", self.v_webcam, self._on_webcam),
            ("Destacar mouse", self.v_mouse, self._on_mouse),
            ("Validar qualidade", self.v_valid, self._on_valid),
        ]:
            tk.Checkbutton(frame, text=txt, variable=var, command=cmd,
                           bg=BG, fg=TXT, selectcolor=BG3,
                           activebackground=BG, activeforeground=ACENTO,
                           font=_fonte(9), bd=0,
                           highlightthickness=0).pack(anchor="w", padx=8)

        # FPS
        fps_f = tk.Frame(frame, bg=BG)
        fps_f.pack(fill="x", padx=8, pady=(4, 6))
        tk.Label(fps_f, text="FPS:", fg=TXT2, bg=BG,
                 font=_fonte(9)).pack(side="left")
        self.spin_fps = tk.Spinbox(fps_f, from_=5, to=60, width=4,
                                   bg=CARD, fg=TXT, buttonbackground=CARD,
                                   font=_fonte(9), command=self._on_fps)
        self.spin_fps.delete(0, "end")
        self.spin_fps.insert(0, str(self.cfg.get("fps", 20)))
        self.spin_fps.pack(side="left", padx=(4, 0))

    def _painel_avisos(self, pai):
        frame = tk.Frame(pai, bg=BG)
        frame.pack(fill="x")
        avisos = []
        if not tem_ffmpeg():
            avisos.append(("ffmpeg ausente: audio nao sera juntado", AMARELO))
        try:
            _loopback_ok = mod_audio.loopback_disponivel()
        except Exception:
            _loopback_ok = False
        if not _loopback_ok:
            avisos.append(("Loopback indisponivel", AMARELO))
        if mod_audio_proc is not None and mod_audio_proc.disponivel():
            avisos.append(("Audio por app: OK", VERDE))
        if not EH_WINDOWS:
            avisos.append(("Linux: janela/multi limitados", TXT3))
        if mod_legendas.backend_disponivel():
            avisos.append(("Legendas: OK", VERDE))
        else:
            avisos.append(("Legendas: instale whisper", TXT3))

        for msg, cor in avisos:
            tk.Label(frame, text=f"  {msg}", fg=cor, bg=BG,
                     font=_fonte(8), anchor="w").pack(anchor="w")

    def _painel_ultimo_arquivo(self, pai):
        tk.Label(pai, text="Ultimo arquivo", fg=TXT2, bg=BG,
                 font=_fonte(10, True)).pack(pady=(10, 4))
        self.lbl_ultimo = tk.Label(
            pai, text="Nenhum ainda", fg=TXT3, bg=BG,
            font=_fonte(8), wraplength=200, justify="center")
        self.lbl_ultimo.pack(pady=4)

        self.lbl_ultimo_tam = tk.Label(
            pai, text="", fg=TXT3, bg=BG, font=_fonte(8))
        self.lbl_ultimo_tam.pack()

        sep = tk.Frame(pai, bg=BORDA, height=1)
        sep.pack(fill="x", padx=10, pady=8)

        self._btn_acao(pai, "Abrir arquivo", self._abrir_ultimo).pack(
            fill="x", padx=8, pady=2)
        self._btn_acao(pai, "Abrir na pasta", self._abrir_pasta_arquivo).pack(
            fill="x", padx=8, pady=2)
        self._btn_acao(pai, "Gerar legendas", self._legendar_ultimo).pack(
            fill="x", padx=8, pady=2)
        self._btn_acao(pai, "Converter", self._converter_ultimo).pack(
            fill="x", padx=8, pady=2)

    def _atualizar_cartoes(self):
        for valor, card in self._cards.items():
            sel = self.modo.get() == valor
            cor = CARD_SEL if sel else CARD
            borda = ACENTO if sel else BORDA
            card.config(bg=cor, highlightbackground=borda,
                        highlightthickness=2 if sel else 1)
            for w in card._widgets:
                w.config(bg=cor)

    # ================================================================
    #                     ACOES DE MODO
    # ================================================================
    def _selecionar_modo(self, valor):
        if self.gravando:
            return
        self.modo.set(valor)
        if valor in ("tela", "regiao", "janela"):
            self.cfg["alvo"] = valor
        if valor == "regiao":
            self._escolher_regiao()
        elif valor == "janela":
            self._escolher_janela()
        elif valor == "multi":
            self._escolher_multi()
        self._atualizar_cartoes()

    def _escolher_multi(self):
        if escolher_varias_janelas is None:
            messagebox.showwarning(
                "Multi", "Gravacao de multiplas janelas so funciona no Windows.")
            return
        try:
            janelas = escolher_varias_janelas(self, maximo=3)
        except Exception as e:
            messagebox.showerror("Multi", f"Erro ao abrir seletor: {e}")
            return
        if janelas:
            self._janelas_multi = janelas
            nomes = ", ".join(j["titulo"][:15] for j in janelas)
            self._status(f"Multi: {len(janelas)} janelas -> {nomes}")
        else:
            self._janelas_multi = []
            self._status("Nenhuma janela marcada.")

    def _escolher_janela(self):
        if escolher_janela is None:
            messagebox.showwarning(
                "Janela", "Gravacao de janela so funciona no Windows.")
            return
        jw = escolher_janela(self)
        if jw:
            self.cfg["janela_hwnd"] = jw["hwnd"]
            self._janela_escolhida = jw
            proc = jw["processo"]
            self._status(f"Janela: {jw['titulo'][:40]} ({proc})")
            if self.cfg.get("audio_modo") == "processo":
                self.cfg["audio_processo_alvo"] = proc
                self.cfg["audio_processo_pid"] = jw.get("pid")
        else:
            self._status("Nenhuma janela escolhida.")

    def _escolher_regiao(self):
        self.withdraw()
        self.update()
        self.after(150)
        reg = selecionar_regiao(self)
        self.deiconify()
        if reg:
            self.cfg["regiao"] = reg
            self._status(f"Regiao: {reg['width']}x{reg['height']} px")
        else:
            self._status("Selecao cancelada.")

    # ================================================================
    #                     CONTROLES
    # ================================================================
    def _on_webcam(self):
        self.cfg["webcam_ativa"] = self.v_webcam.get()

    def _on_mouse(self):
        self.cfg["mouse"]["ativo"] = self.v_mouse.get()

    def _on_valid(self):
        self.cfg["validacao_ativa"] = self.v_valid.get()

    def _on_audio(self, e=None):
        rotulo = self.combo_audio.get()
        for chave, rot in MODOS_AUDIO:
            if rot == rotulo:
                self.cfg["audio_modo"] = chave
                break
        modo = self.cfg["audio_modo"]

        if modo in ("sistema", "ambos"):
            try:
                disp = mod_audio.loopback_disponivel()
            except Exception:
                disp = False
            if not disp:
                messagebox.showwarning(
                    "Som do sistema",
                    "Loopback indisponivel.\n\n"
                    "Instale: venv\\Scripts\\python.exe -m pip install soundcard\n\n"
                    "Se ja instalou, o driver pode nao expor WASAPI loopback.")

        if modo == "processo":
            jw = getattr(self, "_janela_escolhida", None)
            if jw and jw.get("processo"):
                self.cfg["audio_processo_alvo"] = jw["processo"]
                self.cfg["audio_processo_pid"] = jw.get("pid")
                self._status(f"Audio: som de {jw['processo']}")
            else:
                self._perguntar_processo_audio()

    def _perguntar_processo_audio(self):
        try:
            janelas = listar_janelas() if listar_janelas else []
        except Exception:
            janelas = []
        procs = sorted({j["processo"] for j in janelas if j.get("processo")})
        if not procs:
            nome = simpledialog.askstring(
                "Som de um app",
                "Nome do executavel (ex: chrome.exe, game.exe):",
                parent=self)
            if nome:
                self.cfg["audio_processo_alvo"] = nome.strip()
            return
        JanelaEscolherProcesso(self, procs, self.cfg)

    def _on_fps(self):
        try:
            self.cfg["fps"] = int(self.spin_fps.get())
        except ValueError:
            pass

    # ================================================================
    #                     GRAVACAO
    # ================================================================
    def _alternar_gravacao(self):
        if self.gravando:
            self._parar()
        else:
            self._iniciar()

    def _iniciar(self, disparo_rapido=False):
        if self._biblioteca and self._biblioteca.winfo_exists():
            self._biblioteca.lift()
            return
        if self._central_recuperacao and self._central_recuperacao.winfo_exists():
            self._central_recuperacao.lift()
            return
        if self._finalizando or self.gravando:
            return
        try:
            self._on_fps()
            modo = self.modo.get()
            self.lbl_saude.config(text="")
            self.btn_rel.config(state="disabled")

            if modo == "remoto":
                self._iniciar_remoto()
                return
            if modo == "multi":
                self._iniciar_multi()
                return

            if modo == "regiao":
                if not self.cfg.get("regiao"):
                    messagebox.showwarning(
                        "Regiao", "Selecione uma regiao primeiro.")
                    return
                self.cfg["alvo"] = "regiao"
            elif modo == "janela":
                if not self.cfg.get("janela_hwnd"):
                    messagebox.showwarning(
                        "Janela", "Escolha uma janela primeiro.")
                    return
                self.cfg["alvo"] = "janela"
            else:
                self.cfg["alvo"] = "tela"
                self.cfg["regiao"] = None

            self.gravador = Gravador(self.cfg, config.PASTA_TEMP,
                                     config.PASTA_SAIDA,
                                     on_status=self._status_thread)
            self.gravador.iniciar()
            if not self.gravador.gravando and self.gravador._thread_video is None:
                raise RuntimeError(self.gravador.motivo_encerramento or
                                   "Veja a mensagem de status: falta alguma dependencia.")
            self._modo_gravando(True)
        except Exception as e:
            self._erro_fatal("Nao consegui iniciar a gravacao", e)

    def _iniciar_remoto(self):
        try:
            host = simpledialog.askstring("Remoto", "IP da maquina remota:",
                                          parent=self)
            if not host:
                return
            self.cliente_remoto = ClienteRemoto(
                host, self.cfg["remoto_porta"], self.cfg["remoto_senha"],
                config.PASTA_SAIDA, fps=self.cfg.get("fps", 15),
                on_status=self._status_thread)
            self.cliente_remoto.iniciar()
            self._modo_gravando(True)
        except Exception as e:
            self._erro_fatal("Nao consegui iniciar a gravacao remota", e)

    def _iniciar_multi(self):
        if GravacaoMultiJanela is None:
            messagebox.showwarning(
                "Multi", "Gravacao multi so funciona no Windows.")
            return
        try:
            janelas = getattr(self, "_janelas_multi", [])
            if not janelas:
                messagebox.showwarning(
                    "Multi", "Marque as janelas primeiro.")
                return
            self.multi = GravacaoMultiJanela(
                janelas, self.cfg, config.PASTA_TEMP, config.PASTA_SAIDA,
                on_status=self._status_thread)
            self.multi.iniciar()
            if not self.multi.gravando:
                raise RuntimeError("Veja a mensagem de status: falta alguma dependencia.")
            self._modo_gravando(True)
        except Exception as e:
            self._erro_fatal("Nao consegui iniciar a gravacao multi", e)

    def _disparo_rapido(self):
        if self._biblioteca and self._biblioteca.winfo_exists():
            return
        if self._central_recuperacao and self._central_recuperacao.winfo_exists():
            return
        if self.gravando:
            self._status("Ja esta gravando. Volte e clique STOP.")
            return
        jw = None
        if janela_em_foco is not None:
            try:
                jw = janela_em_foco()
            except Exception:
                jw = None
        if jw:
            self.cfg["alvo"] = "janela"
            self.cfg["janela_hwnd"] = jw["hwnd"]
            self._janela_escolhida = jw
            self.modo.set("janela")
            if self.cfg.get("audio_modo") == "processo":
                self.cfg["audio_processo_alvo"] = jw.get("processo")
                self.cfg["audio_processo_pid"] = jw.get("pid")
            self._status(f"Disparo: gravando {jw['titulo'][:35]}")
        else:
            self.cfg["alvo"] = "tela"
            self.modo.set("tela")
            self._status("Disparo: gravando a tela toda")
        self._atualizar_cartoes()
        self._iniciar(disparo_rapido=True)

    def _parar(self):
        if self._finalizando:
            return
        self._finalizando = True
        self.btn_rec.config(state="disabled")
        self.btn_pausa.config(state="disabled")
        def trabalho():
            nota = None
            multi_qtd = None
            arquivo = None
            motivo = None
            try:
                if self.gravador:
                    arquivo = self.gravador.parar()
                    motivo = self.gravador.motivo_encerramento
                    if self.gravador._thread_video is not None:
                        self.after(0, self._parada_pendente)
                        return
                    if self.gravador.validador:
                        nota = self.gravador.validador.nota_saude()
                    self._ultimo_relatorio = getattr(
                        self.gravador, "arquivo_relatorio", None)
                    self.gravador = None
                if self.cliente_remoto:
                    arquivo = self.cliente_remoto.parar()
                    self.cliente_remoto = None
                if self.multi:
                    self.multi.parar()
                    multi_qtd = len(getattr(self.multi, "arquivos_finais", []))
                    if multi_qtd:
                        arquivo = self.multi.arquivos_finais[0]
                    self.multi = None
            except Exception as e:
                print("[parar] erro:", e)
            self.after(0, lambda: self._pos_gravacao(nota, multi_qtd, arquivo, motivo))
        threading.Thread(target=trabalho, daemon=True).start()
        self._status("Finalizando...")

    def _parada_pendente(self):
        self._finalizando = False
        self.btn_rec.config(state="normal")
        self._status("Captura encerrando: clique STOP novamente.")

    def _pos_gravacao(self, nota, multi_qtd=None, arquivo=None, motivo=None):
        self._finalizando = False
        self.btn_rec.config(state="normal")
        self._modo_gravando(False)
        if motivo:
            self._status(motivo + (" Arquivo salvo." if arquivo else ""))
        if arquivo and os.path.exists(arquivo):
            self._ultimo_arquivo = arquivo
            self._atualizar_ultimo_arquivo()
        if multi_qtd is not None:
            cor = VERDE if multi_qtd else REC
            self.lbl_saude.config(
                text=f"{multi_qtd} arquivo(s) salvo(s).", fg=cor)
        if nota is not None:
            cor = VERDE if nota >= 90 else (AMARELO if nota >= 65 else REC)
            self.lbl_saude.config(
                text=f"Saude da gravacao: {nota}/100", fg=cor)
            if getattr(self, "_ultimo_relatorio", None):
                self.btn_rel.config(state="normal")

    def _pausar(self):
        if self.gravador:
            self.gravador.pausar()
        elif self.multi:
            self.multi.pausar()

    def _modo_gravando(self, ligado):
        self.gravando = ligado
        if ligado:
            self.btn_rec.config(text="  STOP  ", bg="#555", fg="white",
                                activebackground="#666")
            self.btn_pausa.config(state="normal")
        else:
            self.btn_rec.config(text="  REC  ", bg=REC, fg="white",
                                activebackground=REC_HOVER)
            self.btn_pausa.config(state="disabled")
            self.lbl_timer.config(text="00:00:00")
        self._atualizar_cartoes()

    # ================================================================
    #                   PAINEL ULTIMO ARQUIVO
    # ================================================================
    def _atualizar_ultimo_arquivo(self):
        arq = self._ultimo_arquivo
        if not arq or not os.path.exists(arq):
            return
        nome = os.path.basename(arq)
        tam = os.path.getsize(arq)
        if tam > 1024 * 1024:
            tam_txt = f"{tam / (1024 * 1024):.1f} MB"
        else:
            tam_txt = f"{tam // 1024} KB"
        self.lbl_ultimo.config(text=nome, fg=TXT)
        self.lbl_ultimo_tam.config(text=tam_txt)

    def _abrir_ultimo(self):
        arq = self._ultimo_arquivo
        if not arq or not os.path.exists(arq):
            messagebox.showinfo("Arquivo", "Nenhum arquivo recente.")
            return
        self._abrir_arquivo_sistema(arq)

    def _abrir_pasta_arquivo(self):
        arq = self._ultimo_arquivo
        if arq and os.path.exists(arq):
            pasta = os.path.dirname(arq)
        else:
            pasta = config.PASTA_SAIDA
        self._abrir_arquivo_sistema(pasta)

    def _abrir_arquivo_sistema(self, caminho):
        try:
            if EH_WINDOWS:
                os.startfile(caminho)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", caminho])
            else:
                subprocess.Popen(["xdg-open", caminho])
        except Exception:
            messagebox.showinfo("Caminho", caminho)

    # ================================================================
    #              LEGENDAS (janela dedicada)
    # ================================================================
    def _abrir_legendas(self):
        JanelaLegendas(self)

    def _legendar_ultimo(self):
        arq = self._ultimo_arquivo
        if not arq or not os.path.exists(arq):
            messagebox.showinfo("Legendas", "Grave um video primeiro.")
            return
        jan = JanelaLegendas(self)
        jan.v_video.set(arq)

    # ================================================================
    #              CONVERTER (janela dedicada)
    # ================================================================
    def _abrir_converter(self):
        JanelaConverter(self)

    def _converter_ultimo(self):
        arq = self._ultimo_arquivo
        if not arq or not os.path.exists(arq):
            messagebox.showinfo("Converter", "Grave um video primeiro.")
            return
        jan = JanelaConverter(self)
        jan.v_entrada.set(arq)

    # ================================================================
    #              JANELAS AUXILIARES
    # ================================================================
    def _ver_relatorio(self):
        caminho = getattr(self, "_ultimo_relatorio", None)
        if not caminho or not os.path.exists(caminho):
            messagebox.showinfo("Relatorio", "Nenhum relatorio disponivel.")
            return
        jan = tk.Toplevel(self)
        jan.title("Relatorio de qualidade")
        jan.configure(bg=BG)
        jan.geometry("720x560")
        area = scrolledtext.ScrolledText(jan, bg="#0a0d12", fg=TXT,
                                         font=("Consolas", 10), bd=0)
        area.pack(fill="both", expand=True, padx=10, pady=10)
        with open(caminho, "r", encoding="utf-8") as f:
            area.insert("1.0", f.read())
        area.config(state="disabled")

    def _abrir_biblioteca(self):
        if self._central_recuperacao and self._central_recuperacao.winfo_exists():
            self._central_recuperacao.lift()
            return
        if self.gravando or self._finalizando or (self.gravador and self.gravador._thread_video is not None):
            messagebox.showwarning("Biblioteca", "Finalize a gravacao antes de abrir a biblioteca.")
            return
        if self._biblioteca and self._biblioteca.winfo_exists():
            self._biblioteca.lift()
            return
        self._biblioteca = Biblioteca(self, config.PASTA_SAIDA,
                                      self._abrir_arquivo_sistema, self._arquivo_biblioteca)

    def _arquivo_biblioteca(self, arquivo):
        self._ultimo_arquivo = arquivo
        self._ultimo_relatorio = None
        self.btn_rel.config(state="disabled")
        self._atualizar_ultimo_arquivo()
        self._status("Arquivo selecionado na biblioteca.")

    def _abrir_recuperacao(self):
        if self._biblioteca and self._biblioteca.winfo_exists():
            self._biblioteca.lift()
            return
        if self.gravando or self._finalizando or (self.gravador and self.gravador._thread_video is not None):
            messagebox.showwarning("Recuperação", "Finalize a gravação antes de recuperar.")
            return
        if self._central_recuperacao and self._central_recuperacao.winfo_exists():
            self._central_recuperacao.lift()
            return
        self._central_recuperacao = CentralRecuperacao(
            self, config.PASTA_TEMP, config.PASTA_SAIDA, self._arquivo_recuperado)

    def _arquivo_recuperado(self, arquivo):
        self._ultimo_arquivo = arquivo
        self._ultimo_relatorio = None
        self.btn_rel.config(state="disabled")
        self._atualizar_ultimo_arquivo()
        self._status("Vídeo recuperado.")

    def _abrir_config(self):
        JanelaConfig(self, self.cfg)

    def _abrir_mouse(self):
        JanelaMouse(self, self.cfg)

    def _abrir_lupa(self):
        try:
            LupaDiagnostico(self)
        except Exception as e:
            messagebox.showerror("Lupa", f"Nao consegui abrir a lupa: {e}")

    def _abrir_pasta(self):
        self._abrir_arquivo_sistema(config.PASTA_SAIDA)

    # ================================================================
    #              ATALHOS GLOBAIS
    # ================================================================
    def _registrar_atalhos(self):
        a = self.cfg["atalhos"]
        try:
            self.atalhos.registrar({
                a["iniciar_parar"]: lambda: self.after(
                    0, self._alternar_gravacao),
                a["pausar"]: lambda: self.after(0, self._pausar),
                a["regiao"]: lambda: self.after(
                    0, lambda: self._selecionar_modo("regiao")),
                a["webcam"]: lambda: self.after(
                    0, self._toggle_webcam_atalho),
                a.get("mouse", "f7"): lambda: self.after(
                    0, self._toggle_mouse_atalho),
                a.get("disparo_rapido", "f6"): lambda: self.after(
                    0, self._disparo_rapido),
            })
        except Exception as e:
            self._status(f"Falha ao registrar atalhos: {e}")
        if not self.atalhos.ativo:
            self._status(
                "Atalhos globais off (instale 'keyboard' e rode como admin).")

    def _toggle_webcam_atalho(self):
        self.v_webcam.set(not self.v_webcam.get())
        self._on_webcam()

    def _toggle_mouse_atalho(self):
        self.v_mouse.set(not self.v_mouse.get())
        self._on_mouse()

    # ================================================================
    #              UTILITARIOS
    # ================================================================
    def _status(self, msg):
        try:
            self.lbl_status.config(text=msg)
        except Exception:
            pass

    def _status_thread(self, msg):
        try:
            self.after(0, lambda: self._status(msg))
        except Exception:
            pass

    def _erro_fatal(self, contexto, excecao):
        print(f"[ERRO] {contexto}: {excecao}")
        try:
            self._modo_gravando(False)
        except Exception:
            pass
        self.gravador = None
        self.cliente_remoto = None
        self.multi = None
        try:
            messagebox.showerror(
                "Erro", f"{contexto}.\n\nDetalhe: {excecao}\n\n"
                "O programa continua aberto.")
        except Exception:
            pass

    def _tick_desempenho(self):
        try:
            g = self.gravador if self.gravando and not self._finalizando else None
            m = self._monitor.amostrar(config.PASTA_TEMP, g)
            self.lbl_desempenho.config(text=texto_desempenho(m))
        finally:
            self.after(1000, self._tick_desempenho)

    def _tick_timer(self):
        try:
            fonte = self.gravador or self.multi
            if (self.gravando and self.gravador and not self._finalizando
                    and not self.gravador.gravando
                    and self.gravador._thread_video is not None
                    and not self.gravador._thread_video.is_alive()):
                self._parar()
            if self.gravando and fonte:
                seg = int(fonte.tempo_decorrido())
                h, r = divmod(seg, 3600)
                m, s = divmod(r, 60)
                self.lbl_timer.config(text=f"{h:02d}:{m:02d}:{s:02d}")
        except Exception:
            pass
        self.after(500, self._tick_timer)

    def _sair(self):
        if self._biblioteca and self._biblioteca.winfo_exists():
            self._biblioteca.fechar()
            return
        if self._central_recuperacao and self._central_recuperacao.winfo_exists():
            self._central_recuperacao.fechar()
            return
        if self._finalizando:
            self._status("Finalizacao em andamento; nao feche o programa.")
            return
        if self.gravando:
            if not messagebox.askyesno(
                    "Sair", "Gravacao em andamento. Sair mesmo?"):
                return
            try:
                if self.gravador:
                    self.gravador.parar()
                if self.cliente_remoto:
                    self.cliente_remoto.parar()
                if self.multi:
                    self.multi.parar()
            except Exception:
                pass
        try:
            self.atalhos.limpar()
        except Exception:
            pass
        try:
            config.salvar(self.cfg)
        except Exception:
            pass
        self.destroy()


# ================================================================
#               JANELA DE LEGENDAS
# ================================================================
class JanelaLegendas(tk.Toplevel):
    def __init__(self, pai):
        super().__init__(pai)
        self.title("Legendas - Transcrever e Traduzir")
        self.configure(bg=BG)
        self.geometry("620x580")
        self.resizable(True, True)

        tk.Label(self, text="Legendas", fg=ACENTO, bg=BG,
                 font=_fonte(16, True)).pack(pady=(12, 4))

        # Video de entrada
        f1 = tk.Frame(self, bg=BG)
        f1.pack(fill="x", padx=16, pady=4)
        tk.Label(f1, text="Video:", fg=TXT2, bg=BG,
                 font=_fonte(10)).pack(side="left")
        self.v_video = tk.StringVar()
        tk.Entry(f1, textvariable=self.v_video, bg=CARD, fg=TXT,
                 insertbackground=TXT, font=_fonte(9)).pack(
            side="left", fill="x", expand=True, padx=4)
        tk.Button(f1, text="...", command=self._escolher_video,
                  bg=BG3, fg=TXT, bd=0, padx=8,
                  font=_fonte(9)).pack(side="right")

        # Idioma da fala
        f2 = tk.Frame(self, bg=BG)
        f2.pack(fill="x", padx=16, pady=4)
        tk.Label(f2, text="Idioma da fala:", fg=TXT2, bg=BG,
                 font=_fonte(10)).pack(side="left")
        self.v_idioma = tk.StringVar(value="pt")
        ttk.Combobox(f2, textvariable=self.v_idioma, width=20,
                     state="readonly",
                     values=list(mod_legendas.IDIOMAS.keys())).pack(
            side="left", padx=4)

        # Modelo whisper
        f3 = tk.Frame(self, bg=BG)
        f3.pack(fill="x", padx=16, pady=4)
        tk.Label(f3, text="Modelo:", fg=TXT2, bg=BG,
                 font=_fonte(10)).pack(side="left")
        self.v_modelo = tk.StringVar(value="base")
        ttk.Combobox(f3, textvariable=self.v_modelo, width=12,
                     state="readonly",
                     values=["tiny", "base", "small", "medium",
                             "large"]).pack(side="left", padx=4)
        tk.Label(f3, text="(tiny=rapido, large=preciso)", fg=TXT3, bg=BG,
                 font=_fonte(8)).pack(side="left", padx=4)

        # Traduzir para
        f4 = tk.Frame(self, bg=BG)
        f4.pack(fill="x", padx=16, pady=4)
        self.v_traduzir = tk.BooleanVar(value=False)
        tk.Checkbutton(f4, text="Traduzir para:", variable=self.v_traduzir,
                       bg=BG, fg=TXT, selectcolor=BG3, font=_fonte(10),
                       bd=0, highlightthickness=0).pack(side="left")
        self.v_destino = tk.StringVar(value="pt")
        ttk.Combobox(f4, textvariable=self.v_destino, width=20,
                     state="readonly",
                     values=list(mod_legendas.IDIOMAS.keys())).pack(
            side="left", padx=4)

        # Acoes
        acoes = tk.Frame(self, bg=BG)
        acoes.pack(fill="x", padx=16, pady=10)

        tk.Button(acoes, text="Transcrever", command=self._transcrever,
                  bg=ACENTO, fg="#00242e", font=_fonte(11, True), bd=0,
                  padx=16, pady=6, cursor="hand2").pack(side="left", padx=4)
        tk.Button(acoes, text="Embutir no video", command=self._embutir,
                  bg=BG3, fg=TXT, font=_fonte(10), bd=0,
                  padx=12, pady=6, cursor="hand2").pack(side="left", padx=4)
        tk.Button(acoes, text="Vincular (soft subs)", command=self._vincular,
                  bg=BG3, fg=TXT, font=_fonte(10), bd=0,
                  padx=12, pady=6, cursor="hand2").pack(side="left", padx=4)
        tk.Button(acoes, text="Carregar SRT", command=self._carregar_srt,
                  bg=BG3, fg=TXT, font=_fonte(10), bd=0,
                  padx=12, pady=6, cursor="hand2").pack(side="left", padx=4)

        # Area de texto (mostra a legenda / log)
        self.area = scrolledtext.ScrolledText(
            self, bg="#0a0d12", fg=TXT, font=("Consolas", 9), bd=0)
        self.area.pack(fill="both", expand=True, padx=16, pady=(0, 16))

        self._segmentos = []
        self._srt_path = None

    def _log(self, msg):
        self.area.insert("end", msg + "\n")
        self.area.see("end")
        self.update_idletasks()

    def _escolher_video(self):
        f = filedialog.askopenfilename(
            title="Escolher video",
            filetypes=[("Videos", "*.mp4 *.mkv *.avi *.webm *.mov"),
                       ("Todos", "*.*")])
        if f:
            self.v_video.set(f)

    def _transcrever(self):
        video = self.v_video.get()
        if not video or not os.path.exists(video):
            messagebox.showwarning("Legendas", "Escolha um video valido.")
            return
        if not mod_legendas.backend_disponivel():
            messagebox.showwarning(
                "Legendas",
                "Nenhum backend de transcricao instalado.\n\n"
                "Instale um:\n"
                "  pip install faster-whisper\n"
                "  pip install openai-whisper\n"
                "  pip install SpeechRecognition")
            return

        self.area.delete("1.0", "end")
        self._log("Iniciando transcricao...")

        def trabalho():
            segs = mod_legendas.transcrever(
                video, idioma=self.v_idioma.get(),
                modelo=self.v_modelo.get(),
                on_status=lambda m: self.after(0, lambda: self._log(m)))
            self.after(0, lambda: self._pos_transcricao(segs))

        threading.Thread(target=trabalho, daemon=True).start()

    def _pos_transcricao(self, segs):
        self._segmentos = segs
        if not segs:
            self._log("Nenhum texto reconhecido.")
            return

        # Traduzir se marcado
        if self.v_traduzir.get():
            destino = self.v_destino.get()
            self._log(f"\nTraduzindo para {destino}...")

            def trad():
                traduzidos = mod_legendas.traduzir_segmentos(
                    segs, idioma_destino=destino,
                    on_status=lambda m: self.after(0, lambda: self._log(m)))
                self.after(0, lambda: self._mostrar_e_salvar(traduzidos))

            threading.Thread(target=trad, daemon=True).start()
        else:
            self._mostrar_e_salvar(segs)

    def _mostrar_e_salvar(self, segs):
        self._segmentos = segs
        srt = mod_legendas.segmentos_para_srt(segs)
        self.area.delete("1.0", "end")
        self.area.insert("1.0", srt)

        # Salvar automaticamente
        video = self.v_video.get()
        base = os.path.splitext(video)[0] if video else "legendas"
        self._srt_path = base + ".srt"
        mod_legendas.salvar_srt(segs, self._srt_path)
        self._log(f"\nSalvo: {self._srt_path}")

    def _embutir(self):
        video = self.v_video.get()
        srt = self._srt_path
        if not video or not os.path.exists(video):
            messagebox.showwarning("Embutir", "Video nao encontrado.")
            return
        if not srt or not os.path.exists(srt):
            messagebox.showwarning("Embutir", "Transcreva o video primeiro.")
            return

        def trabalho():
            resultado = mod_legendas.embutir_legendas(
                video, srt,
                on_status=lambda m: self.after(0, lambda: self._log(m)))
            self.after(0, lambda: self._log(f"Resultado: {resultado}"))

        threading.Thread(target=trabalho, daemon=True).start()

    def _vincular(self):
        video = self.v_video.get()
        srt = self._srt_path
        if not video or not srt or not os.path.exists(srt):
            messagebox.showwarning("Vincular", "Transcreva o video primeiro.")
            return

        def trabalho():
            resultado = mod_legendas.vincular_legendas(
                video, srt,
                on_status=lambda m: self.after(0, lambda: self._log(m)))
            self.after(0, lambda: self._log(f"Resultado: {resultado}"))

        threading.Thread(target=trabalho, daemon=True).start()

    def _carregar_srt(self):
        f = filedialog.askopenfilename(
            title="Carregar arquivo SRT",
            filetypes=[("SRT", "*.srt"), ("Todos", "*.*")])
        if not f:
            return
        try:
            self._segmentos = mod_legendas.carregar_srt(f)
            self._srt_path = f
            srt = mod_legendas.segmentos_para_srt(self._segmentos)
            self.area.delete("1.0", "end")
            self.area.insert("1.0", srt)
            self._log(f"\nCarregado: {f} ({len(self._segmentos)} segmentos)")
        except Exception as e:
            messagebox.showerror("Erro", f"Nao consegui carregar: {e}")


# ================================================================
#               JANELA DE CONVERSAO
# ================================================================
class JanelaConverter(tk.Toplevel):
    def __init__(self, pai):
        super().__init__(pai)
        self.title("Converter video")
        self.configure(bg=BG)
        self.geometry("520x420")
        self.resizable(False, False)

        tk.Label(self, text="Converter video", fg=ACENTO, bg=BG,
                 font=_fonte(16, True)).pack(pady=(12, 4))

        # Arquivo de entrada
        f1 = tk.Frame(self, bg=BG)
        f1.pack(fill="x", padx=16, pady=6)
        tk.Label(f1, text="Entrada:", fg=TXT2, bg=BG,
                 font=_fonte(10)).pack(side="left")
        self.v_entrada = tk.StringVar()
        tk.Entry(f1, textvariable=self.v_entrada, bg=CARD, fg=TXT,
                 insertbackground=TXT, font=_fonte(9)).pack(
            side="left", fill="x", expand=True, padx=4)
        tk.Button(f1, text="...", command=self._escolher_entrada,
                  bg=BG3, fg=TXT, bd=0, padx=8, font=_fonte(9)).pack(
            side="right")

        # Formato de saida
        f2 = tk.Frame(self, bg=BG)
        f2.pack(fill="x", padx=16, pady=6)
        tk.Label(f2, text="Formato:", fg=TXT2, bg=BG,
                 font=_fonte(10)).pack(side="left")
        self.v_formato = tk.StringVar(value="mp4")
        formatos_desc = [f"{k} - {v['desc']}"
                         for k, v in mod_codec.FORMATOS_EXPORTACAO.items()]
        ttk.Combobox(f2, textvariable=self.v_formato, width=28,
                     state="readonly",
                     values=list(mod_codec.FORMATOS_EXPORTACAO.keys())).pack(
            side="left", padx=4)

        # Info de codecs
        try:
            info_codec = mod_codec.descrever_disponibilidade()
        except Exception:
            info_codec = "?"
        tk.Label(self, text=f"Codecs: {info_codec}", fg=TXT3, bg=BG,
                 font=_fonte(8), wraplength=480).pack(padx=16, anchor="w")

        # Botao converter
        tk.Button(self, text="Converter", command=self._converter,
                  bg=ACENTO, fg="#00242e", font=_fonte(12, True), bd=0,
                  padx=20, pady=8, cursor="hand2").pack(pady=16)

        # Log
        self.area = scrolledtext.ScrolledText(
            self, bg="#0a0d12", fg=TXT, font=("Consolas", 9), bd=0,
            height=10)
        self.area.pack(fill="both", expand=True, padx=16, pady=(0, 16))

    def _log(self, msg):
        self.area.insert("end", msg + "\n")
        self.area.see("end")
        self.update_idletasks()

    def _escolher_entrada(self):
        f = filedialog.askopenfilename(
            title="Escolher video",
            filetypes=[("Videos", "*.mp4 *.mkv *.avi *.webm *.mov *.wav"),
                       ("Todos", "*.*")])
        if f:
            self.v_entrada.set(f)

    def _converter(self):
        entrada = self.v_entrada.get()
        if not entrada or not os.path.exists(entrada):
            messagebox.showwarning("Converter", "Escolha um arquivo valido.")
            return
        if not mod_codec.tem_ffmpeg():
            messagebox.showwarning(
                "Converter",
                "ffmpeg nao encontrado.\n\n"
                "Instale o ffmpeg pra habilitar conversao de formatos.")
            return
        fmt = self.v_formato.get()
        self.area.delete("1.0", "end")
        self._log(f"Convertendo para {fmt}...")

        def trabalho():
            resultado = mod_codec.converter_video(
                entrada, fmt,
                on_status=lambda m: self.after(0, lambda: self._log(m)))
            self.after(0, lambda: self._log(f"\nResultado: {resultado}"))

        threading.Thread(target=trabalho, daemon=True).start()


# ================================================================
#           JANELA DESTAQUE DO MOUSE
# ================================================================
class JanelaMouse(tk.Toplevel):
    def __init__(self, pai, cfg):
        super().__init__(pai)
        self.cfg = cfg
        self.m = cfg["mouse"]
        self.title("Destaque do mouse")
        self.configure(bg=BG)
        self.geometry("470x520")
        self.resizable(False, False)

        tk.Label(self, text="Destaque do cursor", fg=ACENTO, bg=BG,
                 font=_fonte(14, True)).pack(pady=(12, 2))
        tk.Label(self, text="aparece no video gravado, nao na sua tela",
                 fg=TXT3, bg=BG, font=_fonte(9)).pack()

        f = tk.Frame(self, bg=BG)
        f.pack(fill="x", padx=24, pady=10)

        tk.Label(f, text="Formato:", fg=TXT2, bg=BG).grid(
            row=0, column=0, sticky="w", pady=5)
        self.v_forma = tk.StringVar(value=self.m.get("formato", "circulo"))
        ttk.Combobox(f, textvariable=self.v_forma, values=FORMATOS,
                     state="readonly", width=18).grid(
            row=0, column=1, pady=5)

        tk.Label(f, text="Cor:", fg=TXT2, bg=BG).grid(
            row=1, column=0, sticky="w", pady=5)
        self.v_cor = tk.StringVar(value=self.m.get("cor", "amarelo"))
        ttk.Combobox(f, textvariable=self.v_cor, values=list(CORES.keys()),
                     state="readonly", width=18).grid(
            row=1, column=1, pady=5)

        tk.Label(f, text="Tamanho:", fg=TXT2, bg=BG).grid(
            row=2, column=0, sticky="w", pady=5)
        self.v_tam = tk.IntVar(value=self.m.get("tamanho", 28))
        tk.Scale(f, from_=10, to=90, orient="horizontal", variable=self.v_tam,
                 bg=BG, fg=TXT, troughcolor=CARD, highlightthickness=0,
                 length=170).grid(row=2, column=1, pady=2)

        tk.Label(f, text="Espessura:", fg=TXT2, bg=BG).grid(
            row=3, column=0, sticky="w", pady=5)
        self.v_esp = tk.IntVar(value=self.m.get("espessura", 3))
        tk.Scale(f, from_=1, to=12, orient="horizontal", variable=self.v_esp,
                 bg=BG, fg=TXT, troughcolor=CARD, highlightthickness=0,
                 length=170).grid(row=3, column=1, pady=2)

        tk.Label(f, text="Opacidade:", fg=TXT2, bg=BG).grid(
            row=4, column=0, sticky="w", pady=5)
        self.v_op = tk.DoubleVar(value=self.m.get("opacidade", 0.55))
        tk.Scale(f, from_=0.1, to=1.0, resolution=0.05, orient="horizontal",
                 variable=self.v_op, bg=BG, fg=TXT, troughcolor=CARD,
                 highlightthickness=0, length=170).grid(
            row=4, column=1, pady=2)

        opts = tk.Frame(self, bg=BG)
        opts.pack(fill="x", padx=24)
        self.v_pre = tk.BooleanVar(value=self.m.get("preenchido", False))
        self.v_halo = tk.BooleanVar(value=self.m.get("halo", True))
        self.v_flash = tk.BooleanVar(value=self.m.get("flash_clique", True))
        self.v_cur = tk.BooleanVar(value=self.m.get("desenhar_cursor", True))
        for txt, var in (("Preenchido (solido)", self.v_pre),
                         ("Halo suave por tras", self.v_halo),
                         ("Piscar ao clicar", self.v_flash),
                         ("Desenhar a setinha do cursor", self.v_cur)):
            tk.Checkbutton(opts, text=txt, variable=var, bg=BG, fg=TXT,
                           selectcolor=BG3, activebackground=BG,
                           font=_fonte(10), bd=0,
                           highlightthickness=0).pack(anchor="w")

        tk.Button(self, text="Salvar", command=self._salvar, bg=ACENTO,
                  fg="#00242e", font=_fonte(11, True), bd=0,
                  padx=24, pady=6).pack(pady=16)

    def _salvar(self):
        self.m.update({
            "formato": self.v_forma.get(),
            "cor": self.v_cor.get(),
            "tamanho": int(self.v_tam.get()),
            "espessura": int(self.v_esp.get()),
            "opacidade": float(self.v_op.get()),
            "preenchido": self.v_pre.get(),
            "halo": self.v_halo.get(),
            "flash_clique": self.v_flash.get(),
            "desenhar_cursor": self.v_cur.get(),
        })
        config.salvar(self.cfg)
        self.destroy()


# ================================================================
#           JANELA DE CONFIGURACOES
# ================================================================
class JanelaConfig(tk.Toplevel):
    def __init__(self, pai, cfg):
        super().__init__(pai)
        self.cfg = cfg
        self.title("Configuracoes")
        self.configure(bg=BG)
        self.geometry("480x710")
        self.resizable(False, False)

        tk.Label(self, text="Configuracoes", fg=ACENTO, bg=BG,
                 font=_fonte(14, True)).pack(pady=10)

        self._campo("Porta remota:", "remoto_porta")
        self._campo("Senha remota:", "remoto_senha")
        self._campo("Indice webcam (0,1,..):", "webcam_indice")
        self._campo("Qualidade remoto (1-100):", "qualidade")
        self._campo("Validar 1 a cada N frames:", "validacao_intervalo")
        self._campo("Ajuste audio local (ms): + atrasa / - adianta", "audio_offset_ms")

        tk.Label(self, text="Posicao da webcam:", fg=TXT2, bg=BG
                 ).pack(anchor="w", padx=20)
        self.pos = tk.StringVar(value=cfg.get("webcam_pos"))
        ttk.Combobox(self, textvariable=self.pos, state="readonly", values=[
            "inferior_direito", "inferior_esquerdo",
            "superior_direito", "superior_esquerdo"]).pack(
            padx=20, fill="x")

        tk.Label(self, text="Motor de captura:", fg=TXT2, bg=BG
                 ).pack(anchor="w", padx=20, pady=(8, 0))
        self.backend = tk.StringVar(value=cfg.get("backend_captura", "auto"))
        ttk.Combobox(self, textvariable=self.backend, state="readonly",
                     values=["auto", "dxgi", "mss"]).pack(
            padx=20, fill="x")
        tk.Label(self,
                 text="auto=GPU primeiro, cai pro MSS | dxgi=so GPU | mss=GDI",
                 fg=TXT3, bg=BG, font=_fonte(8), wraplength=400,
                 justify="left").pack(anchor="w", padx=20)

        tk.Label(self, text="Formato do video:", fg=TXT2, bg=BG
                 ).pack(anchor="w", padx=20, pady=(8, 0))
        self.formato = tk.StringVar(value=cfg.get("formato_video", "h264"))
        ttk.Combobox(self, textvariable=self.formato, state="readonly",
                     values=["h264", "h265", "mp4v"]).pack(
            padx=20, fill="x")
        try:
            disp = mod_codec.descrever_disponibilidade()
        except Exception:
            disp = "?"
        tk.Label(self, text=f"Disponivel: {disp}",
                 fg=TXT3, bg=BG, font=_fonte(8), wraplength=400,
                 justify="left").pack(anchor="w", padx=20)

        # Destaque do mouse
        tk.Button(self, text="Configurar destaque do mouse",
                  command=lambda: JanelaMouse(self, cfg),
                  bg=BG3, fg=TXT, bd=0, padx=12, pady=6,
                  font=_fonte(10)).pack(pady=(12, 4))

        tk.Button(self, text="Salvar", command=self._salvar, bg=ACENTO,
                  fg="#00242e", font=_fonte(11, True), bd=0,
                  padx=20, pady=6).pack(pady=12)

    def _campo(self, rotulo, chave):
        tk.Label(self, text=rotulo, fg=TXT2, bg=BG).pack(
            anchor="w", padx=20)
        e = tk.Entry(self, bg=CARD, fg=TXT, insertbackground=TXT)
        e.insert(0, str(self.cfg.get(chave, "")))
        e.pack(padx=20, fill="x", pady=(0, 5))
        setattr(self, f"_e_{chave}", e)

    def _salvar(self):
        try:
            offset = mod_codec.validar_offset_audio(int(self._e_audio_offset_ms.get()))
            self.cfg["remoto_porta"] = int(self._e_remoto_porta.get())
            self.cfg["remoto_senha"] = self._e_remoto_senha.get()
            self.cfg["webcam_indice"] = int(self._e_webcam_indice.get())
            self.cfg["qualidade"] = int(self._e_qualidade.get())
            self.cfg["validacao_intervalo"] = max(
                1, int(self._e_validacao_intervalo.get()))
            self.cfg["webcam_pos"] = self.pos.get()
            self.cfg["backend_captura"] = self.backend.get()
            self.cfg["formato_video"] = self.formato.get()
            self.cfg["audio_offset_ms"] = offset
            config.salvar(self.cfg)
            messagebox.showinfo("OK", "Configuracoes salvas.")
            self.destroy()
        except ValueError:
            messagebox.showerror("Erro", "Confira os valores numericos. Ajuste de audio: -5000 a 5000 ms.")


# ================================================================
#           JANELA ESCOLHER PROCESSO (audio)
# ================================================================
class JanelaEscolherProcesso(tk.Toplevel):
    def __init__(self, pai, processos, cfg):
        super().__init__(pai)
        self.cfg = cfg
        self.title("Som de qual app?")
        self.configure(bg=BG)
        self.geometry("360x420")
        tk.Label(self, text="Pegar o som de qual app?", fg=ACENTO, bg=BG,
                 font=_fonte(13, True)).pack(pady=(12, 2))
        tk.Label(self, text="grava so o audio desse processo",
                 fg=TXT3, bg=BG, font=_fonte(9)).pack()

        lst = tk.Listbox(self, bg=CARD, fg=TXT, selectbackground=ACENTO,
                         selectforeground="#00242e", bd=0,
                         font=_fonte(10), activestyle="none")
        lst.pack(fill="both", expand=True, padx=16, pady=10)
        for p in processos:
            lst.insert("end", p)
        self.lst = lst

        tk.Button(self, text="Usar este", command=self._ok, bg=ACENTO,
                  fg="#00242e", font=_fonte(11, True), bd=0,
                  padx=20, pady=6).pack(pady=(0, 14))

    def _ok(self):
        try:
            sel = self.lst.get(self.lst.curselection())
            self.cfg["audio_processo_alvo"] = sel
            self.cfg["audio_processo_pid"] = None
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
