# -*- coding: utf-8 -*-
"""
seletor_regiao.py - Selecao de area na tela.

MODO 2 CLIQUES (o que voce pediu):
    1o clique  -> marca o ponto A (canto inicial)
    move mouse -> o retangulo CRESCE ao vivo acompanhando o cursor
    2o clique  -> marca o ponto B e confirma a area

Tambem funciona arrastando (press-arrasta-solta), pra quem preferir.

Extras:
    - linhas guia (crosshair) atravessando a tela
    - caixinha mostrando LARGURA x ALTURA ao vivo
    - regra dos tercos dentro da selecao
    - ESC cancela / BACKSPACE refaz do zero / ENTER confirma
"""
import tkinter as tk

COR_BORDA = "#00e5ff"
COR_GUIA = "#ff4b4b"
COR_TXT = "#ffffff"


def selecionar_regiao(root=None):
    """Retorna {'left','top','width','height'} ou None se cancelado."""
    resultado = {"valor": None}

    janela = tk.Toplevel(root) if root else tk.Tk()
    janela.attributes("-fullscreen", True)
    janela.attributes("-topmost", True)
    try:
        janela.attributes("-alpha", 0.35)
    except tk.TclError:
        pass
    janela.config(cursor="crosshair", bg="black")

    LARG = janela.winfo_screenwidth()
    ALT = janela.winfo_screenheight()

    canvas = tk.Canvas(janela, bg="black", highlightthickness=0,
                       width=LARG, height=ALT)
    canvas.pack(fill="both", expand=True)

    st = {
        "ponto_a": None,
        "rect": None,
        "guia_h": None,
        "guia_v": None,
        "txt_dim": None,
        "fundo_txt": None,
        "tercos": [],
        "arrastando": False,
    }

    canvas.create_rectangle(0, 0, LARG, 70, fill="#000000", outline="")
    titulo = canvas.create_text(
        LARG // 2, 26,
        text="1o CLIQUE = ponto A     .     2o CLIQUE = ponto B",
        fill=COR_BORDA, font=("Segoe UI", 17, "bold"))
    canvas.create_text(
        LARG // 2, 52,
        text="ESC cancela   .   BACKSPACE recomeca   .   tambem da pra arrastar",
        fill="#bbbbbb", font=("Segoe UI", 11))

    def limpar_desenho():
        for chave in ("rect", "txt_dim", "fundo_txt"):
            if st[chave]:
                canvas.delete(st[chave])
                st[chave] = None
        for t in st["tercos"]:
            canvas.delete(t)
        st["tercos"] = []

    def desenhar_guias(x, y):
        if st["guia_h"]:
            canvas.delete(st["guia_h"])
        if st["guia_v"]:
            canvas.delete(st["guia_v"])
        st["guia_h"] = canvas.create_line(0, y, LARG, y, fill=COR_GUIA,
                                          width=1, dash=(4, 4))
        st["guia_v"] = canvas.create_line(x, 0, x, ALT, fill=COR_GUIA,
                                          width=1, dash=(4, 4))

    def desenhar_selecao(x0, y0, x1, y1):
        limpar_desenho()
        left, top = min(x0, x1), min(y0, y1)
        right, bottom = max(x0, x1), max(y0, y1)
        w, h = right - left, bottom - top

        st["rect"] = canvas.create_rectangle(
            left, top, right, bottom, outline=COR_BORDA, width=3)

        if w > 60 and h > 60:
            for i in (1, 2):
                st["tercos"].append(canvas.create_line(
                    left + w * i / 3, top, left + w * i / 3, bottom,
                    fill=COR_BORDA, width=1, dash=(2, 6)))
                st["tercos"].append(canvas.create_line(
                    left, top + h * i / 3, right, top + h * i / 3,
                    fill=COR_BORDA, width=1, dash=(2, 6)))

        rotulo = f"{w} x {h} px"
        tx = left + w // 2
        ty = top - 18 if top > 30 else bottom + 18
        st["fundo_txt"] = canvas.create_rectangle(
            tx - 62, ty - 12, tx + 62, ty + 12,
            fill="#000000", outline=COR_BORDA)
        st["txt_dim"] = canvas.create_text(
            tx, ty, text=rotulo, fill=COR_TXT,
            font=("Consolas", 12, "bold"))

    def confirmar(x0, y0, x1, y1):
        left, top = min(x0, x1), min(y0, y1)
        w, h = abs(x1 - x0), abs(y1 - y0)
        w -= w % 2   # dimensao par ajuda os codecs
        h -= h % 2
        if w >= 20 and h >= 20:
            resultado["valor"] = {"left": left, "top": top,
                                  "width": w, "height": h}
            janela.destroy()
        else:
            reiniciar()

    def reiniciar(evento=None):
        st["ponto_a"] = None
        st["arrastando"] = False
        limpar_desenho()
        canvas.itemconfig(
            titulo, text="1o CLIQUE = ponto A     .     2o CLIQUE = ponto B")

    def ao_clicar(e):
        if st["ponto_a"] is None:
            st["ponto_a"] = (e.x, e.y)
            st["arrastando"] = False
            canvas.itemconfig(
                titulo,
                text="Agora mova o mouse e de o 2o CLIQUE para fechar a area")
        else:
            ax, ay = st["ponto_a"]
            confirmar(ax, ay, e.x, e.y)

    def ao_mover(e):
        """Mouse solto: apos o 1o clique o retangulo cresce sozinho."""
        desenhar_guias(e.x, e.y)
        if st["ponto_a"] is not None and not st["arrastando"]:
            ax, ay = st["ponto_a"]
            desenhar_selecao(ax, ay, e.x, e.y)

    def ao_arrastar(e):
        """Mouse com botao apertado: modo arrastar classico."""
        if st["ponto_a"] is None:
            return
        st["arrastando"] = True
        ax, ay = st["ponto_a"]
        desenhar_guias(e.x, e.y)
        desenhar_selecao(ax, ay, e.x, e.y)

    def ao_soltar(e):
        # so fecha no soltar se a pessoa arrastou de verdade;
        # um clique simples NAO fecha mais (era esse o bug)
        if st["ponto_a"] is None or not st["arrastando"]:
            return
        ax, ay = st["ponto_a"]
        if abs(e.x - ax) > 15 and abs(e.y - ay) > 15:
            confirmar(ax, ay, e.x, e.y)
        else:
            st["arrastando"] = False

    def ao_enter(e):
        if st["ponto_a"] is not None and st["rect"]:
            x0, y0, x1, y1 = canvas.coords(st["rect"])
            confirmar(int(x0), int(y0), int(x1), int(y1))

    def cancelar(e=None):
        resultado["valor"] = None
        janela.destroy()

    canvas.bind("<ButtonPress-1>", ao_clicar)
    canvas.bind("<Motion>", ao_mover)
    canvas.bind("<B1-Motion>", ao_arrastar)
    canvas.bind("<ButtonRelease-1>", ao_soltar)
    janela.bind("<Escape>", cancelar)
    janela.bind("<BackSpace>", reiniciar)
    janela.bind("<Return>", ao_enter)
    janela.focus_force()

    if root:
        janela.grab_set()
        janela.wait_window()
    else:
        janela.mainloop()

    return resultado["valor"]


if __name__ == "__main__":
    print(selecionar_regiao())
