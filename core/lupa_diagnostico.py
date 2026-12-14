# -*- coding: utf-8 -*-
"""
lupa_diagnostico.py - Lupa que mostra AO VIVO o que o gravador captura.

Voce move o mouse pela tela e uma lupa segue o cursor mostrando, ampliado,
exatamente os pixels que o motor de captura (mss) esta lendo naquele ponto.
Serve pra conferir ANTES de gravar:
    - a area nao esta preta/travada?
    - a cor e a nitidez estao certas?
    - o que aparece pra voce e o mesmo que o gravador enxerga?

Mostra tambem o valor da cor (BGR/HEX) sob o cursor, tipo conta-gotas do
Paint, e um aviso quando o ponto sob a lupa esta preto (possivel conteudo
protegido) ou congelado.

Isso NAO fura protecao de video. E uma ferramenta de conferencia: te diz
na hora se o gravador esta lendo imagem util naquele ponto, em vez de voce
descobrir depois de gravar.
"""
import tkinter as tk

try:
    import numpy as np
    import cv2
    import mss
    from PIL import Image, ImageTk
    _OK = True
except (ImportError, Exception):
    np = cv2 = mss = Image = ImageTk = None
    _OK = False

BG = "#11141a"
TXT = "#e8e8e8"
ACENTO = "#00e5ff"
ALERTA = "#ff4b4b"


class LupaDiagnostico(tk.Toplevel):
    def __init__(self, root, zoom=6, raio=70):
        super().__init__(root)
        self.title("Lupa de diagnostico")
        self.configure(bg=BG)
        self.geometry("360x300")
        self.attributes("-topmost", True)
        self.zoom = zoom          # ampliacao
        self.raio = raio          # metade do lado da area lida (px de tela)
        self._rodando = _OK
        self._sct = None
        self._img_ref = None
        self._ultimo_centro = None
        self._congelado_cont = 0

        if not _OK:
            tk.Label(self, text="Lupa indisponivel\n(faltam libs mss/opencv/pillow)",
                     fg=ALERTA, bg=BG, font=("Segoe UI", 11)).pack(expand=True)
            return

        self.canvas = tk.Label(self, bg=BG)
        self.canvas.pack(pady=(10, 4))

        self.lbl_cor = tk.Label(self, text="", fg=TXT, bg=BG,
                                font=("Consolas", 11))
        self.lbl_cor.pack()
        self.lbl_aviso = tk.Label(self, text="mova o mouse pela tela",
                                  fg=ACENTO, bg=BG, font=("Segoe UI", 10, "bold"))
        self.lbl_aviso.pack(pady=(2, 6))

        ctl = tk.Frame(self, bg=BG); ctl.pack()
        tk.Label(ctl, text="Zoom:", fg=TXT, bg=BG).pack(side="left")
        tk.Scale(ctl, from_=3, to=14, orient="horizontal", bg=BG, fg=TXT,
                 troughcolor="#2a2f3a", highlightthickness=0, length=140,
                 command=self._set_zoom).pack(side="left")

        try:
            self._sct = mss.mss()
        except Exception as e:
            self._rodando = False
            self.lbl_aviso.config(text=f"erro ao abrir captura: {e}", fg=ALERTA)
            return

        self.protocol("WM_DELETE_WINDOW", self._fechar)
        self._loop()

    def _set_zoom(self, v):
        try:
            self.zoom = int(float(v))
        except Exception:
            pass

    def _posicao_mouse(self):
        try:
            return self.winfo_pointerx(), self.winfo_pointery()
        except Exception:
            return None

    def _loop(self):
        if not self._rodando:
            return
        try:
            self._atualizar()
        except Exception as e:
            # nunca deixa o loop morrer por um frame ruim
            print("[lupa] frame com erro:", e)
        self.after(60, self._loop)

    def _atualizar(self):
        pos = self._posicao_mouse()
        if pos is None:
            return
        mx, my = pos
        r = self.raio
        regiao = {"left": mx - r, "top": my - r,
                  "width": r * 2, "height": r * 2}

        try:
            bruto = np.array(self._sct.grab(regiao))
            frame = cv2.cvtColor(bruto, cv2.COLOR_BGRA2BGR)
        except Exception:
            return

        # cor no centro (conta-gotas)
        cy, cx = frame.shape[0] // 2, frame.shape[1] // 2
        b, g, rr = (int(x) for x in frame[cy, cx])
        hexcor = f"#{rr:02X}{g:02X}{b:02X}"
        self.lbl_cor.config(text=f"centro  RGB({rr},{g},{b})  {hexcor}")

        # diagnostico: preto? congelado?
        media = float(frame.mean())
        centro_atual = (int(frame[::4, ::4].mean()))
        if self._ultimo_centro is not None and \
                abs(centro_atual - self._ultimo_centro) < 1:
            self._congelado_cont += 1
        else:
            self._congelado_cont = 0
        self._ultimo_centro = centro_atual

        if media < 6:
            self.lbl_aviso.config(
                text="⚠ AREA PRETA - o gravador nao le imagem aqui", fg=ALERTA)
        elif self._congelado_cont > 12:
            self.lbl_aviso.config(
                text="⚠ possivel imagem congelada aqui", fg=ALERTA)
        else:
            self.lbl_aviso.config(text="✔ capturando imagem normal", fg=ACENTO)

        # amplia e desenha mira
        amp = cv2.resize(frame, (r * 2 * self.zoom // 3, r * 2 * self.zoom // 3),
                         interpolation=cv2.INTER_NEAREST)
        h, w = amp.shape[:2]
        cv2.line(amp, (w // 2, 0), (w // 2, h), (0, 229, 255), 1)
        cv2.line(amp, (0, h // 2), (w, h // 2), (0, 229, 255), 1)
        cv2.rectangle(amp, (0, 0), (w - 1, h - 1), (0, 229, 255), 2)

        try:
            rgb = cv2.cvtColor(amp, cv2.COLOR_BGR2RGB)
            self._img_ref = ImageTk.PhotoImage(Image.fromarray(rgb))
            self.canvas.config(image=self._img_ref)
        except Exception:
            pass

    def _fechar(self):
        self._rodando = False
        try:
            if self._sct:
                self._sct.close()
        except Exception:
            pass
        self.destroy()
