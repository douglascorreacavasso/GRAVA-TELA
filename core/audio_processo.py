# -*- coding: utf-8 -*-
"""
audio_processo.py - Captura o audio de UM processo especifico (e sua arvore
de processos-filhos) usando a *Application Loopback API* do Windows 10/11.

Isso e o que o Windows chama de WASAPI process loopback:
    ActivateAudioInterfaceAsync("VAD\\Process_Loopback", ...) com
    AUDIOCLIENT_ACTIVATION_PARAMS apontando pra um PID, no modo
    INCLUDE_TARGET_PROCESS_TREE.

Tudo aqui e ctypes puro -> NAO precisa instalar nada (nem ffmpeg, nem
drivers). Requer Windows 10 build 20348/2004+ (a API existe desde o 20H1).

Realidade honesta:
    - O Windows isola audio por PROCESSO, nao por aba. Varias abas de UMA
      janela do Chrome caem no mesmo processo de audio -> nao da pra separar.
      Pra isolar cada aba, abra cada uma numa INSTANCIA/PERFIL diferente do
      navegador (perfil = arvore de processos separada). Ai o INCLUDE_TREE
      pega so o som daquela instancia.
    - Se qualquer passo COM falhar (build antiga, politica, etc.), a classe
      sinaliza `ok=False` e quem chama cai pro fallback com elegancia.

Uso:
    cap = CapturaProcesso(pid=1234, arquivo="saida.wav", on_status=print)
    if cap.iniciar():          # False = nao deu, use fallback
        ...
        arquivo = cap.parar()  # caminho do .wav ou None
"""
import os
import sys
import time
import threading

try:
    import numpy as np
except ImportError:
    np = None

try:
    import soundfile as sf
except Exception:
    sf = None

EH_WINDOWS = sys.platform.startswith("win")

TAXA = 48000
CANAIS = 2

# ------------------------------------------------------------------
# Fora do Windows este modulo vira um stub inofensivo.
# ------------------------------------------------------------------
if EH_WINDOWS:
    import ctypes
    from ctypes import (Structure, Union, POINTER, byref, cast, sizeof,
                        c_void_p, c_int, c_uint, c_ulong, c_ushort, c_ubyte,
                        c_wchar_p, c_char, HRESULT, WINFUNCTYPE)
    from ctypes import wintypes

    ole32 = ctypes.windll.ole32
    kernel32 = ctypes.windll.kernel32
    try:
        mmdevapi = ctypes.WinDLL("Mmdevapi.dll")
    except Exception:
        mmdevapi = None

    # ---- GUID ----
    class GUID(Structure):
        _fields_ = [("Data1", c_ulong), ("Data2", c_ushort),
                    ("Data3", c_ushort), ("Data4", c_ubyte * 8)]

    def _guid(txt):
        g = GUID()
        # IIDFromString espera com chaves: {....}
        if not txt.startswith("{"):
            txt = "{" + txt + "}"
        hr = ole32.IIDFromString(c_wchar_p(txt), byref(g))
        if hr != 0:
            raise OSError(f"IIDFromString falhou pra {txt} (hr={hr:#010x})")
        return g

    IID_IAudioClient = _guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2")
    IID_IAudioCaptureClient = _guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317")
    IID_IActivateAudioInterfaceCompletionHandler = _guid(
        "41D949AB-9862-444A-80F6-C261334DA5EB")
    IID_IAgileObject = _guid("94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90")
    IID_IUnknown = _guid("00000000-0000-0000-C000-000000000046")

    VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK = "VAD\\Process_Loopback"

    # ---- constantes WASAPI ----
    AUDCLNT_SHAREMODE_SHARED = 0
    AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
    AUDCLNT_BUFFERFLAGS_SILENT = 0x2

    AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK = 1
    PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE = 0
    PROCESS_LOOPBACK_MODE_EXCLUDE_TARGET_PROCESS_TREE = 1

    WAVE_FORMAT_IEEE_FLOAT = 0x0003
    VT_BLOB = 0x0041

    COINIT_MULTITHREADED = 0x0

    # ---- structs ----
    class WAVEFORMATEX(Structure):
        _fields_ = [
            ("wFormatTag", c_ushort),
            ("nChannels", c_ushort),
            ("nSamplesPerSec", c_ulong),
            ("nAvgBytesPerSec", c_ulong),
            ("nBlockAlign", c_ushort),
            ("wBitsPerSample", c_ushort),
            ("cbSize", c_ushort),
        ]

    class AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS(Structure):
        _fields_ = [("TargetProcessId", wintypes.DWORD),
                    ("ProcessLoopbackMode", c_int)]

    class _ACT_UNION(Union):
        _fields_ = [("ProcessLoopbackParams",
                     AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS)]

    class AUDIOCLIENT_ACTIVATION_PARAMS(Structure):
        _fields_ = [("ActivationType", c_int), ("u", _ACT_UNION)]

    class BLOB(Structure):
        _fields_ = [("cbSize", c_ulong), ("pBlobData", c_void_p)]

    class PROPVARIANT(Structure):
        # cabecalho (8 bytes) + maior membro. BLOB cabe folgado.
        _fields_ = [
            ("vt", c_ushort), ("wReserved1", c_ushort),
            ("wReserved2", c_ushort), ("wReserved3", c_ushort),
            ("blob", BLOB), ("_pad", c_char * 8),
        ]

    # ---- helper pra chamar metodos COM pela vtable (indice) ----
    def _com_call(ptr, index, restype, argtypes, *args):
        """Chama o metodo #index da interface COM apontada por `ptr`."""
        vtbl = cast(ptr, POINTER(POINTER(c_void_p)))
        func_addr = vtbl[0][index]
        proto = WINFUNCTYPE(restype, c_void_p, *argtypes)
        return proto(func_addr)(ptr, *args)

    def _release(ptr):
        if ptr:
            try:
                _com_call(ptr, 2, c_ulong, [])   # IUnknown::Release
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Completion handler (COM) exigido pelo ActivateAudioInterfaceAsync.
    # Implementamos IUnknown + IAgileObject + o handler, com um evento
    # que sinaliza quando a ativacao termina.
    # ------------------------------------------------------------------
    _QI = WINFUNCTYPE(HRESULT, c_void_p, c_void_p, POINTER(c_void_p))
    _ADDREF = WINFUNCTYPE(c_ulong, c_void_p)
    _RELEASE = WINFUNCTYPE(c_ulong, c_void_p)
    _ACT_DONE = WINFUNCTYPE(HRESULT, c_void_p, c_void_p)

    class _HandlerVtbl(Structure):
        _fields_ = [
            ("QueryInterface", _QI),
            ("AddRef", _ADDREF),
            ("Release", _RELEASE),
            ("ActivateCompleted", _ACT_DONE),
        ]

    class _HandlerObj(Structure):
        _fields_ = [("lpVtbl", POINTER(_HandlerVtbl))]

    E_NOINTERFACE = 0x80004002
    S_OK = 0

    def _mesmo_guid(a_ptr, guid_ref):
        want = bytes(guid_ref)
        got = ctypes.string_at(a_ptr, sizeof(GUID))
        return want == got

    class CompletionHandler:
        """Objeto COM minimalista mantido vivo pelo Python."""

        def __init__(self):
            self.evento = kernel32.CreateEventW(None, True, False, None)

            def qi(this, riid, ppv):
                if (_mesmo_guid(riid, IID_IUnknown) or
                        _mesmo_guid(riid, IID_IAgileObject) or
                        _mesmo_guid(riid,
                                    IID_IActivateAudioInterfaceCompletionHandler)):
                    ppv[0] = this
                    return S_OK
                ppv[0] = None
                return E_NOINTERFACE

            def addref(this):
                return 1

            def release(this):
                return 1

            def done(this, op):
                kernel32.SetEvent(self.evento)
                return S_OK

            # guarda referencias pra nao serem coletadas
            self._qi = _QI(qi)
            self._addref = _ADDREF(addref)
            self._release = _RELEASE(release)
            self._done = _ACT_DONE(done)
            self._vtbl = _HandlerVtbl(self._qi, self._addref,
                                      self._release, self._done)
            self._obj = _HandlerObj(ctypes.pointer(self._vtbl))

        @property
        def ponteiro(self):
            return ctypes.addressof(self._obj)

        def esperar(self, timeout_ms=2000):
            return kernel32.WaitForSingleObject(self.evento, timeout_ms) == 0

        def fechar(self):
            if self.evento:
                kernel32.CloseHandle(self.evento)
                self.evento = None


def disponivel():
    """True se a API de process loopback deve existir nesta maquina."""
    if not EH_WINDOWS or mmdevapi is None:
        return False
    return hasattr(mmdevapi, "ActivateAudioInterfaceAsync")


def pids_por_nome(nome_exe):
    """Lista de PIDs cujo executavel bate com `nome_exe` (ex: chrome.exe)."""
    if not EH_WINDOWS or not nome_exe:
        return []
    TH32CS_SNAPPROCESS = 0x2

    class PROCESSENTRY32W(Structure):
        _fields_ = [
            ("dwSize", c_ulong), ("cntUsage", c_ulong),
            ("th32ProcessID", c_ulong), ("th32DefaultHeapID", c_void_p),
            ("th32ModuleID", c_ulong), ("cntThreads", c_ulong),
            ("th32ParentProcessID", c_ulong), ("pcPriClassBase", c_int),
            ("dwFlags", c_ulong), ("szExeFile", ctypes.c_wchar * 260),
        ]

    pids = []
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == -1 or snap is None:
        return pids
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = sizeof(PROCESSENTRY32W)
        alvo = nome_exe.lower()
        ok = kernel32.Process32FirstW(snap, byref(entry))
        while ok:
            if entry.szExeFile.lower() == alvo:
                pids.append(entry.th32ProcessID)
            ok = kernel32.Process32NextW(snap, byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return pids


class CapturaProcesso:
    """
    Captura o audio de um processo (e filhos) via WASAPI process loopback.

    Parametros:
        pid          -> PID alvo (preferido). Se None, tenta pelo nome.
        nome_exe     -> usado so se pid=None (pega o 1o PID do nome).
        arquivo      -> caminho .wav de saida.
        modo_arvore  -> "incluir" (so esse app) ou "excluir" (tudo menos ele).
    """

    def __init__(self, pid=None, nome_exe=None, arquivo=None,
                 modo_arvore="incluir", on_status=None):
        self.pid = pid
        self.nome_exe = nome_exe
        self.arquivo = arquivo
        self.modo_arvore = modo_arvore
        self.on_status = on_status or (lambda m: None)

        self.ok = False
        self.rodando = False
        self.pausado = False
        self.nivel = 0.0

        self._thread = None
        self._buf = []
        self._lock = threading.Lock()
        self._handler = None
        self._audio_client = None
        self._capture_client = None

    def _log(self, m):
        print("[audio-proc]", m)
        self.on_status(m)

    def _resolver_pid(self):
        if self.pid:
            return int(self.pid)
        pids = pids_por_nome(self.nome_exe)
        return pids[0] if pids else None

    def iniciar(self):
        """Tenta abrir a captura. Retorna True se conseguiu, False p/ fallback."""
        if np is None:
            self._log("numpy ausente -> sem captura de audio do app.")
            return False
        if not disponivel():
            self._log("Process loopback indisponivel (Windows antigo?).")
            return False

        pid = self._resolver_pid()
        if not pid:
            self._log("Sem PID alvo pra capturar audio do app.")
            return False

        try:
            ok = self._abrir(pid)
        except Exception as e:
            self._log(f"Falha no process loopback ({e}).")
            self._fechar_com()
            return False

        if not ok:
            self._fechar_com()
            return False

        self.ok = True
        self.rodando = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def _abrir(self, pid):
        ole32.CoInitializeEx(None, COINIT_MULTITHREADED)

        # 1) parametros de ativacao apontando pro processo
        params = AUDIOCLIENT_ACTIVATION_PARAMS()
        params.ActivationType = AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK
        modo = (PROCESS_LOOPBACK_MODE_EXCLUDE_TARGET_PROCESS_TREE
                if self.modo_arvore == "excluir"
                else PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE)
        params.u.ProcessLoopbackParams.TargetProcessId = pid
        params.u.ProcessLoopbackParams.ProcessLoopbackMode = modo

        prop = PROPVARIANT()
        prop.vt = VT_BLOB
        prop.blob.cbSize = sizeof(AUDIOCLIENT_ACTIVATION_PARAMS)
        prop.blob.pBlobData = cast(byref(params), c_void_p)

        # 2) ativa a interface de audio de forma assincrona
        self._handler = CompletionHandler()
        async_op = c_void_p()

        ActivateAudioInterfaceAsync = mmdevapi.ActivateAudioInterfaceAsync
        ActivateAudioInterfaceAsync.restype = HRESULT
        ActivateAudioInterfaceAsync.argtypes = [
            c_wchar_p, POINTER(GUID), POINTER(PROPVARIANT),
            c_void_p, POINTER(c_void_p)]

        hr = ActivateAudioInterfaceAsync(
            VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK,
            byref(IID_IAudioClient), byref(prop),
            c_void_p(self._handler.ponteiro), byref(async_op))
        if hr != 0:
            self._log(f"ActivateAudioInterfaceAsync hr={hr & 0xFFFFFFFF:#010x}")
            return False

        if not self._handler.esperar(3000):
            self._log("Ativacao de audio expirou (timeout).")
            _release(async_op)
            return False

        # 3) pega o resultado (IAudioClient*) do async op
        activate_hr = HRESULT()
        iface = c_void_p()
        # IActivateAudioInterfaceAsyncOperation::GetActivateResult e o metodo 3
        _com_call(async_op, 3, HRESULT,
                  [POINTER(HRESULT), POINTER(c_void_p)],
                  byref(activate_hr), byref(iface))
        _release(async_op)

        if activate_hr.value != 0 or not iface.value:
            self._log("GetActivateResult falhou "
                      f"(hr={activate_hr.value & 0xFFFFFFFF:#010x}).")
            return False

        self._audio_client = iface.value

        # 4) formato: float 32-bit estereo 48k
        fmt = WAVEFORMATEX()
        fmt.wFormatTag = WAVE_FORMAT_IEEE_FLOAT
        fmt.nChannels = CANAIS
        fmt.nSamplesPerSec = TAXA
        fmt.wBitsPerSample = 32
        fmt.nBlockAlign = CANAIS * 4
        fmt.nAvgBytesPerSec = TAXA * fmt.nBlockAlign
        fmt.cbSize = 0

        # IAudioClient::Initialize (metodo 3)
        # tenta duracoes de buffer diferentes p/ robustez entre builds
        inic_ok = False
        for dur in (2000000, 10000000, 0):   # 200ms, 1s, default
            hr = _com_call(
                self._audio_client, 3, HRESULT,
                [c_int, c_uint, ctypes.c_longlong, ctypes.c_longlong,
                 POINTER(WAVEFORMATEX), POINTER(GUID)],
                AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_LOOPBACK,
                dur, 0, byref(fmt), None)
            if hr == 0:
                inic_ok = True
                break
        if not inic_ok:
            self._log(f"IAudioClient::Initialize hr={hr & 0xFFFFFFFF:#010x}")
            return False

        # 5) pega o capture client (GetService, metodo 14)
        cap_ptr = c_void_p()
        hr = _com_call(self._audio_client, 14, HRESULT,
                       [POINTER(GUID), POINTER(c_void_p)],
                       byref(IID_IAudioCaptureClient), byref(cap_ptr))
        if hr != 0 or not cap_ptr.value:
            self._log(f"GetService(capture) hr={hr & 0xFFFFFFFF:#010x}")
            return False
        self._capture_client = cap_ptr.value

        # 6) Start (metodo 10)
        hr = _com_call(self._audio_client, 10, HRESULT, [])
        if hr != 0:
            self._log(f"IAudioClient::Start hr={hr & 0xFFFFFFFF:#010x}")
            return False

        self._log(f"Capturando audio do processo PID {pid}.")
        return True

    def _loop(self):
        """Le pacotes do capture client e acumula ate parar."""
        p_data = c_void_p()
        num_frames = c_uint()
        flags = c_uint()
        bloco = CANAIS * 4  # bytes por frame (float32 estereo)
        try:
            while self.rodando:
                # GetNextPacketSize (metodo 5)
                pacote = c_uint()
                hr = _com_call(self._capture_client, 5, HRESULT,
                               [POINTER(c_uint)], byref(pacote))
                if hr != 0:
                    time.sleep(0.005)
                    continue

                if pacote.value == 0:
                    time.sleep(0.004)
                    continue

                while pacote.value > 0 and self.rodando:
                    # GetBuffer (metodo 3)
                    hr = _com_call(
                        self._capture_client, 3, HRESULT,
                        [POINTER(c_void_p), POINTER(c_uint), POINTER(c_uint),
                         POINTER(ctypes.c_ulonglong), POINTER(ctypes.c_ulonglong)],
                        byref(p_data), byref(num_frames), byref(flags),
                        None, None)
                    if hr != 0:
                        break

                    n = num_frames.value
                    if n > 0 and not self.pausado:
                        if flags.value & AUDCLNT_BUFFERFLAGS_SILENT:
                            chunk = np.zeros((n, CANAIS), dtype=np.float32)
                        else:
                            raw = ctypes.string_at(p_data, n * bloco)
                            chunk = np.frombuffer(
                                raw, dtype=np.float32).reshape(-1, CANAIS).copy()
                        self.nivel = float(np.abs(chunk).max()) if n else 0.0
                        with self._lock:
                            self._buf.append(chunk)

                    # ReleaseBuffer (metodo 4)
                    _com_call(self._capture_client, 4, HRESULT, [c_uint], n)

                    # proximo pacote
                    hr = _com_call(self._capture_client, 5, HRESULT,
                                   [POINTER(c_uint)], byref(pacote))
                    if hr != 0:
                        break
        except Exception as e:
            self._log(f"Loop de captura parou ({e}).")

    def parar(self):
        """Encerra e salva o .wav. Retorna o caminho ou None."""
        if not self.ok:
            return None
        self.rodando = False
        if self._thread:
            self._thread.join(timeout=5)

        # Stop (metodo 11)
        if self._audio_client:
            try:
                _com_call(self._audio_client, 11, HRESULT, [])
            except Exception:
                pass

        caminho = self._salvar()
        self._fechar_com()
        return caminho

    def _salvar(self):
        if sf is None:
            self._log("soundfile ausente -> nao salvei o audio do processo.")
            return None
        with self._lock:
            dados = np.concatenate(self._buf, axis=0) if self._buf else None
        if dados is None or len(dados) == 0:
            self._log("Nenhum audio capturado (app ficou mudo o tempo todo?).")
            return None
        pico = float(np.abs(dados).max())
        if pico > 1.0:
            dados = dados / pico * 0.97
        try:
            sf.write(self.arquivo, dados, TAXA)
            return self.arquivo
        except Exception as e:
            self._log(f"Erro salvando audio do processo: {e}")
            return None

    def _fechar_com(self):
        _release(self._capture_client)
        _release(self._audio_client)
        self._capture_client = None
        self._audio_client = None
        if self._handler:
            try:
                self._handler.fechar()
            except Exception:
                pass
            self._handler = None
