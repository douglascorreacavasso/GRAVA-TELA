# -*- coding: utf-8 -*-
"""
janelas.py - Descobrir e capturar JANELAS especificas no Windows.

Permite:
    - listar todas as janelas visiveis (titulo + processo + posicao)
    - pegar a janela que esta em foco agora (pro atalho de disparo)
    - capturar UMA janela especifica mesmo sem ela estar na frente

Como funciona a captura "sem estar na tela":
    Usa PrintWindow (API do Windows) com a flag PW_RENDERFULLCONTENT.
    Isso pede pro proprio Windows renderizar o conteudo da janela num
    bitmap, funcione ela visivel, atras de outras, ou minimizada.
    NAO precisa trazer a janela pra frente -> voce pode assistir outra
    coisa enquanto ela e gravada.

Limite honesto:
    - Janelas que usam caminho de midia protegido (Netflix e cia) saem
      pretas do mesmo jeito, aqui tambem.
    - Algumas janelas aceleradas por GPU (certos jogos em tela cheia
      exclusiva) podem nao responder ao PrintWindow; nesse caso o codigo
      cai pra recortar a regiao da tela onde a janela esta.

Fora do Windows este modulo vira um stub que lista nada (o resto do
programa continua funcionando com tela toda / regiao).
"""
import sys

try:
    import numpy as np
except ImportError:
    np = None

EH_WINDOWS = sys.platform.startswith("win")

if EH_WINDOWS:
    import ctypes
    from ctypes import wintypes

    try:
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        psapi = ctypes.windll.psapi
        kernel32 = ctypes.windll.kernel32
        dwmapi = ctypes.windll.dwmapi

        user32.SetProcessDPIAware()

        PW_RENDERFULLCONTENT = 0x00000002
        DWMWA_CLOAKED = 14

        WNDENUMPROC = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    except Exception:
        EH_WINDOWS = False


def _janela_real(hwnd):
    """Filtra janelas fantasma (invisiveis, sem titulo, cloaked pelo DWM)."""
    if not user32.IsWindowVisible(hwnd):
        return False
    tam = user32.GetWindowTextLengthW(hwnd)
    if tam == 0:
        return False
    # janelas "cloaked" (abas de fundo do UWP, etc)
    cloaked = ctypes.c_int(0)
    dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    if cloaked.value != 0:
        return False
    return True


def _titulo(hwnd):
    tam = user32.GetWindowTextLengthW(hwnd) + 1
    buf = ctypes.create_unicode_buffer(tam)
    user32.GetWindowTextW(hwnd, buf, tam)
    return buf.value


def _nome_processo(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x0410, False, pid.value)  # QUERY|VM_READ
    nome = ""
    if h:
        buf = ctypes.create_unicode_buffer(260)
        if psapi.GetModuleBaseNameW(h, None, buf, 260):
            nome = buf.value
        kernel32.CloseHandle(h)
    return nome, pid.value


def _retangulo(hwnd):
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def listar_janelas():
    """
    Retorna lista de dicts:
        {hwnd, titulo, processo, pid, left, top, width, height}
    ordenada por processo. Vazia fora do Windows.
    """
    if not EH_WINDOWS:
        return []

    resultado = []

    def callback(hwnd, _):
        try:
            if not _janela_real(hwnd):
                return True
            left, top, w, h = _retangulo(hwnd)
            if w < 60 or h < 60:
                return True
            proc, pid = _nome_processo(hwnd)
            resultado.append({
                "hwnd": int(hwnd),
                "titulo": _titulo(hwnd),
                "processo": proc,
                "pid": pid,
                "left": left, "top": top, "width": w, "height": h,
            })
        except Exception:
            pass
        return True

    user32.EnumWindows(WNDENUMPROC(callback), 0)
    resultado.sort(key=lambda j: (j["processo"].lower(), j["titulo"].lower()))
    return resultado


def janela_em_foco():
    """A janela ativa agora. Usada pelo atalho de disparo rapido."""
    if not EH_WINDOWS:
        return None
    hwnd = user32.GetForegroundWindow()
    if not hwnd or not _janela_real(hwnd):
        return None
    left, top, w, h = _retangulo(hwnd)
    proc, pid = _nome_processo(hwnd)
    return {
        "hwnd": int(hwnd), "titulo": _titulo(hwnd),
        "processo": proc, "pid": pid,
        "left": left, "top": top, "width": w, "height": h,
    }


class CapturaJanela:
    """
    Captura frames de UMA janela pelo hwnd, sem precisar traze-la a frente.

    Uso:
        cap = CapturaJanela(hwnd)
        frame = cap.frame()   # ndarray BGR ou None
    """

    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.ok = EH_WINDOWS
        self._aviso_dado = False

    def tamanho(self):
        if not EH_WINDOWS:
            return (0, 0)
        _, _, w, h = _retangulo(self.hwnd)
        return (w, h)

    def frame(self):
        """
        Devolve o conteudo atual da janela como imagem BGR (numpy).
        Retorna None se falhar.
        """
        if not EH_WINDOWS or np is None:
            return None
        hwnd_dc = mem_dc = bmp = None
        try:
            left, top, w, h = _retangulo(self.hwnd)
            if w <= 0 or h <= 0:
                return None

            hwnd_dc = user32.GetWindowDC(self.hwnd)
            mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
            bmp = gdi32.CreateCompatibleBitmap(hwnd_dc, w, h)
            gdi32.SelectObject(mem_dc, bmp)

            # o coracao: pede pro Windows renderizar a janela no nosso DC
            resultado = user32.PrintWindow(
                self.hwnd, mem_dc, PW_RENDERFULLCONTENT)

            # monta o BITMAPINFO pra extrair os pixels
            class BMPINFOHEADER(ctypes.Structure):
                _fields_ = [
                    ("biSize", wintypes.DWORD),
                    ("biWidth", wintypes.LONG),
                    ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD),
                    ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD),
                ]

            bmi = BMPINFOHEADER()
            bmi.biSize = ctypes.sizeof(BMPINFOHEADER)
            bmi.biWidth = w
            bmi.biHeight = -h          # negativo = top-down (nao invertido)
            bmi.biPlanes = 1
            bmi.biBitCount = 32
            bmi.biCompression = 0      # BI_RGB

            buffer = ctypes.create_string_buffer(w * h * 4)
            gdi32.GetDIBits(mem_dc, bmp, 0, h, buffer,
                            ctypes.byref(bmi), 0)

            img = np.frombuffer(buffer, np.uint8).reshape((h, w, 4))
            frame = img[:, :, :3].copy()   # BGRA -> BGR

            if resultado == 0 and not self._aviso_dado:
                self._aviso_dado = True
                # PrintWindow falhou -> quem chama pode cair pro recorte de tela
                return None
            return frame
        except Exception:
            return None
        finally:
            # O DC sai antes do bitmap: o Windows recusa apagar bitmap selecionado.
            if mem_dc:
                gdi32.DeleteDC(mem_dc)
            if bmp:
                gdi32.DeleteObject(bmp)
            if hwnd_dc:
                user32.ReleaseDC(self.hwnd, hwnd_dc)
