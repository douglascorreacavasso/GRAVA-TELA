# -*- coding: utf-8 -*-
"""
captura_tela.py - Captura de tela com backend selecionavel.

Dois motores:
    DXGI  (dxcam)  -> Desktop Duplication API. Le o framebuffer DEPOIS da
                      composicao da GPU. Rapido, e resolve o "preto" em telas
                      aceleradas por GPU (jogos, video de navegador, apps
                      modernos). ESTE e o "capturar da GPU".
    MSS   (mss)    -> API antiga (GDI). Compativel com tudo, mas sai preto em
                      conteudo acelerado. Fica como plano B.

A classe CapturaTela tenta DXGI primeiro; se a lib nao existir, se a placa
nao suportar, ou se vier frame vazio, cai sozinha pro mss e avisa. Assim o
programa nunca fica sem captura.

Limite honesto: nem DXGI nem MSS capturam conteudo com DRM (Netflix e cia).
A Desktop Duplication respeita o flag de protecao de proposito. Isso e por
design da Microsoft; nao ha caminho legal que contorne.
"""
import sys
import time

try:
    import numpy as np
except ImportError:
    np = None

EH_WINDOWS = sys.platform.startswith("win")

# ---- backend DXGI (opcional, so Windows) ----
_TEM_DXCAM = False
dxcam = None
if EH_WINDOWS:
    try:
        import dxcam
        _TEM_DXCAM = True
    except Exception:
        pass

# ---- backend MSS (multiplataforma) ----
try:
    import mss
    _TEM_MSS = True
except (ImportError, Exception):
    mss = None
    _TEM_MSS = False

# ---- backend PIL (fallback final) ----
_TEM_PIL = False
try:
    from PIL import ImageGrab
    _TEM_PIL = True
except (ImportError, Exception):
    ImageGrab = None


def backends_disponiveis():
    return {"dxgi": _TEM_DXCAM, "mss": _TEM_MSS, "pil": _TEM_PIL}


class CapturaTela:
    """
    Uso:
        cap = CapturaTela(regiao=None, monitor=1, preferir="auto")
        frame = cap.grab()   # ndarray BGR, ou None
        cap.fechar()

    regiao: dict {left, top, width, height} ou None (monitor inteiro)
    preferir: "auto" (dxgi->mss), "dxgi", "mss"
    """

    def __init__(self, regiao=None, monitor=1, preferir="auto",
                 on_status=None, output_idx=0):
        self.regiao = regiao
        self.monitor = monitor
        self.on_status = on_status or (lambda m: None)
        self.output_idx = output_idx

        self.backend = None          # "dxgi" | "mss" | "pil"
        self._dx = None
        self._sct = None
        self._mon = None
        self._frames_pretos = 0
        self._largura = None
        self._altura = None
        self._pil_bbox = None

        self._iniciar(preferir)

    def _log(self, m):
        print("[captura]", m)
        self.on_status(m)

    def _iniciar(self, preferir):
        ordem = []
        if preferir == "dxgi":
            ordem = ["dxgi", "mss"]
        elif preferir == "mss":
            ordem = ["mss", "dxgi"]
        else:  # auto
            ordem = ["dxgi", "mss"]

        for b in ordem:
            if b == "dxgi" and _TEM_DXCAM:
                if self._iniciar_dxgi():
                    return
            if b == "mss" and _TEM_MSS:
                if self._iniciar_mss():
                    return

        # fallback final: PIL ImageGrab
        if _TEM_PIL and self._iniciar_pil():
            return

        self._log("ERRO: nenhum backend de captura disponivel "
                  "(instale dxcam e/ou mss e/ou pillow).")

    # ---------- DXGI ----------
    def _iniciar_dxgi(self):
        try:
            reg = None
            if self.regiao:
                r = self.regiao
                reg = (r["left"], r["top"],
                       r["left"] + r["width"], r["top"] + r["height"])
            self._dx = dxcam.create(output_idx=self.output_idx,
                                    region=reg, output_color="BGR")
            if self._dx is None:
                return False
            # testa um grab pra ter certeza que devolve imagem
            teste = self._dx.grab()
            if teste is None:
                # as vezes o primeiro grab e None mesmo funcionando;
                # tenta mais uma vez rapidinho
                time.sleep(0.05)
                teste = self._dx.grab()
            if teste is None:
                self._log("DXGI iniciou mas nao devolveu frame; tentando MSS.")
                try:
                    self._dx.release()
                except Exception:
                    pass
                self._dx = None
                return False
            self._altura, self._largura = teste.shape[:2]
            self.backend = "dxgi"
            self._log("Captura GPU (DXGI) ativa.")
            return True
        except Exception as e:
            self._log(f"DXGI indisponivel ({e}); tentando MSS.")
            self._dx = None
            return False

    # ---------- MSS ----------
    def _iniciar_mss(self):
        try:
            self._sct = mss.mss()
            if self.regiao:
                r = self.regiao
                self._mon = {"left": r["left"], "top": r["top"],
                             "width": r["width"], "height": r["height"]}
            else:
                try:
                    self._mon = self._sct.monitors[self.monitor]
                except IndexError:
                    self._mon = self._sct.monitors[1]
            self._largura = self._mon["width"]
            self._altura = self._mon["height"]
            self.backend = "mss"
            self._log("Captura MSS (GDI) ativa.")
            return True
        except Exception as e:
            self._log(f"MSS falhou ({e}).")
            self._sct = None
            return False

    # ---------- PIL (fallback final) ----------
    def _iniciar_pil(self):
        try:
            if self.regiao:
                r = self.regiao
                self._pil_bbox = (r["left"], r["top"],
                                  r["left"] + r["width"],
                                  r["top"] + r["height"])
                self._largura = r["width"]
                self._altura = r["height"]
            else:
                teste = ImageGrab.grab()
                self._largura, self._altura = teste.size
                self._pil_bbox = None
            self.backend = "pil"
            self._log("Captura PIL (ImageGrab) ativa - fallback.")
            return True
        except Exception as e:
            self._log(f"PIL falhou ({e}).")
            return False

    # ---------- API publica ----------
    def tamanho(self):
        return (self._largura or 0, self._altura or 0)

    def grab(self):
        """Devolve um frame BGR (numpy) ou None."""
        try:
            if self.backend == "dxgi":
                frame = self._dx.grab()
                if frame is None:
                    # dxcam devolve None quando NAO houve mudanca na tela.
                    # Isso e normal; quem chama repete o ultimo frame.
                    return None
                return np.ascontiguousarray(frame)

            if self.backend == "mss":
                img = np.array(self._sct.grab(self._mon))
                # BGRA -> BGR
                return np.ascontiguousarray(img[:, :, :3])

            if self.backend == "pil":
                img = ImageGrab.grab(bbox=self._pil_bbox)
                frame = np.array(img)
                # RGB -> BGR
                return np.ascontiguousarray(frame[:, :, ::-1])
        except Exception as e:
            self._log(f"Erro no grab ({e}).")
            return None
        return None

    def esta_preto(self, frame):
        """True se o frame estiver praticamente todo preto."""
        if frame is None:
            return False
        try:
            return float(frame.mean()) < 3.0
        except Exception:
            return False

    def trocar_para_mss(self):
        """
        Fallback em tempo de execucao: se o DXGI estiver dando preto (tipico
        de DRM ou de driver que nao entrega), o gravador pode pedir a troca
        pro MSS pra pelo menos capturar o resto da tela.
        """
        if self.backend == "mss":
            return False
        self._log("Trocando de DXGI para MSS por causa de tela preta.")
        try:
            if self._dx is not None:
                self._dx.release()
        except Exception:
            pass
        self._dx = None
        return self._iniciar_mss()

    def fechar(self):
        try:
            if self._dx is not None:
                self._dx.release()
        except Exception:
            pass
        try:
            if self._sct is not None:
                self._sct.close()
        except Exception:
            pass
        self._dx = None
        self._sct = None
