# -*- coding: utf-8 -*-
"""
audio.py - Captura de audio: MICROFONE, SOM DO SISTEMA, SOM DE UM APP, ou combos.

Modos:
    "nenhum"    -> sem audio
    "mic"       -> so o microfone
    "sistema"   -> som que sai nas caixas (loopback WASAPI, todos os apps)
    "ambos"     -> mic + sistema, mixados numa faixa
    "processo"  -> so o som de UM aplicativo especifico (pelo nome do .exe)
                   ex: gravar o som do jogo sem pegar Discord/navegador

Sobre o modo "processo":
    Usa a *Application Loopback API* do Windows 10/11 (WASAPI process
    loopback), implementada em ctypes puro no modulo audio_processo.py.
    NAO precisa de ffmpeg nem de driver. Captura o som de UM processo e
    da sua arvore de filhos.

    OBS honesta: o Windows separa audio por PROCESSO (.exe), nao por janela
    ou aba. Um jogo e um .exe so -> funciona bem. Ja varias abas do mesmo
    navegador compartilham o processo de audio -> nao da pra isolar so uma
    aba; vai pegar o som do navegador inteiro. Pra isolar cada aba, abra
    cada uma numa INSTANCIA/PERFIL diferente do navegador.
"""
import os
import sys
import shutil
import threading

try:
    import numpy as np
except ImportError:
    np = None

EH_WINDOWS = sys.platform.startswith("win")

if EH_WINDOWS:
    from .audio_processo import CapturaProcesso
else:
    CapturaProcesso = None

try:
    import soundcard as sc
    _TEM_SOUNDCARD = True
except (ImportError, OSError):
    sc = None
    _TEM_SOUNDCARD = False

try:
    import soundfile as sf
except (ImportError, OSError):
    sf = None

TAXA = 48000
CANAIS = 2
BLOCO = 1024


def tem_ffmpeg():
    return shutil.which("ffmpeg") is not None


def loopback_disponivel():
    if not _TEM_SOUNDCARD:
        return False
    try:
        alto = sc.default_speaker()
        sc.get_microphone(alto.name, include_loopback=True)
        return True
    except Exception:
        return False


def listar_dispositivos():
    if not _TEM_SOUNDCARD:
        return [], []
    try:
        mics = [m.name for m in sc.all_microphones(include_loopback=False)]
        saidas = [s.name for s in sc.all_speakers()]
        return mics, saidas
    except Exception:
        return [], []


# ============================================================
# Captura via soundcard (mic / sistema / ambos)
# ============================================================
class CapturaAudio:
    def __init__(self, modo="mic", arquivo=None, nome_mic=None,
                 ganho_mic=1.0, ganho_sistema=1.0, processo_alvo=None,
                 processo_pid=None, on_status=None):
        self.modo = modo
        self.arquivo = arquivo
        self.nome_mic = nome_mic
        self.ganho_mic = float(ganho_mic)
        self.ganho_sistema = float(ganho_sistema)
        self.processo_alvo = processo_alvo   # nome do .exe pro modo "processo"
        self.processo_pid = processo_pid     # PID (preferido) pro modo "processo"
        self.on_status = on_status or (lambda m: None)

        self.rodando = False
        self.pausado = False
        self._threads = []
        self._buf_mic = []
        self._buf_sis = []
        self._lock = threading.Lock()
        self.nivel_mic = 0.0
        self.nivel_sistema = 0.0

        self._cap_proc = None      # CapturaProcesso (modo processo)

    def _log(self, m):
        print("[audio]", m)
        self.on_status(m)

    @property
    def pausado(self):
        return self._pausado

    @pausado.setter
    def pausado(self, valor):
        self._pausado = bool(valor)
        cap = getattr(self, "_cap_proc", None)
        if cap is not None:
            cap.pausado = self._pausado

    def iniciar(self):
        if self.modo == "nenhum":
            return

        # modo "processo" usa WASAPI process loopback (audio_processo.py)
        if self.modo == "processo":
            self._iniciar_processo()
            return

        if not _TEM_SOUNDCARD:
            self._log("lib 'soundcard' ausente -> gravando SEM audio.")
            return

        self.rodando = True
        quer_mic = self.modo in ("mic", "ambos")
        quer_sis = self.modo in ("sistema", "ambos")

        if quer_sis:
            if loopback_disponivel():
                t = threading.Thread(target=self._loop_sistema, daemon=True)
                t.start(); self._threads.append(t)
            else:
                self._log("Loopback do sistema indisponivel aqui.")

        if quer_mic:
            t = threading.Thread(target=self._loop_mic, daemon=True)
            t.start(); self._threads.append(t)

    def parar(self):
        if self.modo == "processo":
            return self._parar_processo()

        self.rodando = False
        for t in self._threads:
            t.join(timeout=4)
        self._threads = []
        return self._salvar()

    # ---------- modo processo (WASAPI process loopback nativo) ----------
    def _iniciar_processo(self):
        if CapturaProcesso is None:
            self._log("Captura de audio por processo so funciona no Windows.")
            return

        if not self.processo_pid and not self.processo_alvo:
            self._log("Nenhum processo alvo definido -> sem audio de app.")
            return

        self._cap_proc = CapturaProcesso(
            pid=self.processo_pid, nome_exe=self.processo_alvo,
            arquivo=self.arquivo, on_status=self.on_status)
        ok = self._cap_proc.iniciar()
        if not ok:
            self._cap_proc = None
            self._log("Nao consegui isolar o audio do app. "
                      "Grave em modo 'sistema' ou veja o guia de perfis.")

    def _parar_processo(self):
        if self._cap_proc is None:
            return None
        try:
            return self._cap_proc.parar()
        finally:
            self._cap_proc = None

    # ---------- loops soundcard ----------
    def _loop_sistema(self):
        if np is None:
            self._log("numpy ausente -> sem captura de audio do sistema.")
            return
        try:
            alto = sc.default_speaker()
            fonte = sc.get_microphone(alto.name, include_loopback=True)
            with fonte.recorder(samplerate=TAXA, channels=CANAIS,
                                blocksize=BLOCO) as rec:
                self._log(f"Som do sistema: {alto.name}")
                while self.rodando:
                    dados = rec.record(numframes=BLOCO)
                    if self.pausado:
                        continue
                    dados = dados * self.ganho_sistema
                    self.nivel_sistema = float(np.abs(dados).max())
                    with self._lock:
                        self._buf_sis.append(dados.astype(np.float32))
        except Exception as e:
            self._log(f"Falha no som do sistema: {e}")

    def _loop_mic(self):
        if np is None:
            self._log("numpy ausente -> sem captura de microfone.")
            return
        try:
            fonte = sc.get_microphone(self.nome_mic) if self.nome_mic \
                else sc.default_microphone()
            with fonte.recorder(samplerate=TAXA, channels=CANAIS,
                                blocksize=BLOCO) as rec:
                self._log(f"Microfone: {fonte.name}")
                while self.rodando:
                    dados = rec.record(numframes=BLOCO)
                    if self.pausado:
                        continue
                    dados = dados * self.ganho_mic
                    self.nivel_mic = float(np.abs(dados).max())
                    with self._lock:
                        self._buf_mic.append(dados.astype(np.float32))
        except Exception as e:
            self._log(f"Falha no microfone: {e}")

    def _salvar(self):
        if sf is None or np is None:
            self._log("soundfile ou numpy ausente -> nao salvei audio.")
            return None
        with self._lock:
            mic = np.concatenate(self._buf_mic, axis=0) if self._buf_mic else None
            sis = np.concatenate(self._buf_sis, axis=0) if self._buf_sis else None
        if mic is None and sis is None:
            return None
        if mic is not None and sis is not None:
            n = min(len(mic), len(sis))
            mix = mic[:n] + sis[:n]
        else:
            mix = mic if mic is not None else sis
        pico = float(np.abs(mix).max()) if len(mix) else 0.0
        if pico > 1.0:
            mix = mix / pico * 0.97
            self._log(f"Audio normalizado (pico era {pico:.2f}).")
        try:
            sf.write(self.arquivo, mix, TAXA)
            return self.arquivo
        except Exception as e:
            self._log(f"Erro salvando audio: {e}")
            return None
