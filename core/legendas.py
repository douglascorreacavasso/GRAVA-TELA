# -*- coding: utf-8 -*-
"""
legendas.py - Gera legendas (SRT) a partir de audio, traduz e embutir no video.

Fluxo:
    1. Extrai audio do video (ffmpeg)
    2. Transcreve com whisper (faster-whisper se disponivel, senao openai-whisper)
    3. Salva como .srt
    4. Opcionalmente traduz pra outro idioma (googletrans / argos-translate)
    5. Pode embutir (burn) as legendas no video via ffmpeg

Fallback: se whisper nao estiver instalado, tenta usar a API de reconhecimento
do proprio speech_recognition (Google gratis, offline Vosk). Se nada funcionar,
avisa o usuario sem travar.
"""
import os
import sys
import re
import subprocess
import shutil
import tempfile
import threading

EH_WINDOWS = sys.platform.startswith("win")

# ---- imports opcionais ----
try:
    from faster_whisper import WhisperModel
    _BACKEND = "faster_whisper"
except ImportError:
    WhisperModel = None
    _BACKEND = None

if _BACKEND is None:
    try:
        import whisper as openai_whisper
        _BACKEND = "openai_whisper"
    except ImportError:
        openai_whisper = None

if _BACKEND is None:
    try:
        import speech_recognition as sr
        _BACKEND = "speech_recognition"
    except ImportError:
        sr = None

# traducao
try:
    from deep_translator import GoogleTranslator
    _TEM_TRADUTOR = True
except ImportError:
    GoogleTranslator = None
    _TEM_TRADUTOR = False


def backend_disponivel():
    return _BACKEND is not None


def tradutor_disponivel():
    return _TEM_TRADUTOR


def _tem_ffmpeg():
    return shutil.which("ffmpeg") is not None


def _ts_srt(segundos):
    h = int(segundos // 3600)
    m = int((segundos % 3600) // 60)
    s = int(segundos % 60)
    ms = int((segundos - int(segundos)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _extrair_audio(video, destino=None, on_status=None):
    log = on_status or (lambda m: None)
    if not _tem_ffmpeg():
        log("ffmpeg ausente: nao consigo extrair audio do video.")
        return None
    if destino is None:
        destino = os.path.splitext(video)[0] + "_audio_temp.wav"
    cmd = ["ffmpeg", "-y", "-i", video, "-vn", "-acodec", "pcm_s16le",
           "-ar", "16000", "-ac", "1", destino]
    kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if EH_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        subprocess.run(cmd, check=True, **kwargs)
        return destino
    except Exception as e:
        log(f"Erro extraindo audio: {e}")
        return None


def transcrever(video_ou_audio, idioma="pt", modelo="base",
                on_status=None, on_progresso=None):
    """
    Transcreve audio/video e devolve lista de segmentos:
        [{"inicio": float, "fim": float, "texto": str}, ...]

    idioma: codigo ISO (pt, en, es, fr, ...) ou None pra auto-detectar.
    modelo: tamanho do whisper (tiny, base, small, medium, large).
    """
    log = on_status or (lambda m: None)

    if not backend_disponivel():
        log("Nenhum backend de transcricao instalado. "
            "Instale: pip install faster-whisper  (ou)  pip install openai-whisper")
        return []

    ext = os.path.splitext(video_ou_audio)[1].lower()
    if ext in (".mp4", ".mkv", ".avi", ".webm", ".mov"):
        log("Extraindo audio do video...")
        audio = _extrair_audio(video_ou_audio, on_status=log)
        if not audio:
            return []
        remover_temp = True
    else:
        audio = video_ou_audio
        remover_temp = False

    try:
        if _BACKEND == "faster_whisper":
            return _transcrever_faster(audio, idioma, modelo, log)
        elif _BACKEND == "openai_whisper":
            return _transcrever_openai(audio, idioma, modelo, log)
        elif _BACKEND == "speech_recognition":
            return _transcrever_sr(audio, idioma, log)
        else:
            log("Backend de transcricao desconhecido.")
            return []
    finally:
        if remover_temp and audio and os.path.exists(audio):
            try:
                os.remove(audio)
            except Exception:
                pass


def _transcrever_faster(audio, idioma, modelo, log):
    log(f"Transcrevendo com faster-whisper (modelo {modelo})...")
    try:
        model = WhisperModel(modelo, compute_type="int8")
        segs, info = model.transcribe(audio, language=idioma or None,
                                       beam_size=5)
        resultado = []
        for seg in segs:
            resultado.append({
                "inicio": seg.start,
                "fim": seg.end,
                "texto": seg.text.strip()
            })
        log(f"Transcricao concluida: {len(resultado)} segmentos.")
        return resultado
    except Exception as e:
        log(f"Erro no faster-whisper: {e}")
        return []


def _transcrever_openai(audio, idioma, modelo, log):
    log(f"Transcrevendo com openai-whisper (modelo {modelo})...")
    try:
        model = openai_whisper.load_model(modelo)
        result = model.transcribe(audio, language=idioma or None)
        resultado = []
        for seg in result.get("segments", []):
            resultado.append({
                "inicio": seg["start"],
                "fim": seg["end"],
                "texto": seg["text"].strip()
            })
        log(f"Transcricao concluida: {len(resultado)} segmentos.")
        return resultado
    except Exception as e:
        log(f"Erro no openai-whisper: {e}")
        return []


def _transcrever_sr(audio, idioma, log):
    log("Transcrevendo com speech_recognition (Google gratuito)...")
    try:
        recognizer = sr.Recognizer()
        with sr.AudioFile(audio) as source:
            duracao = source.DURATION
            segmentos = []
            pedaco = 30
            t = 0.0
            while t < duracao:
                fim = min(t + pedaco, duracao)
                audio_data = recognizer.record(source, duration=pedaco)
                try:
                    lang_code = idioma if idioma else "pt-BR"
                    if len(lang_code) == 2:
                        lang_code = {"pt": "pt-BR", "en": "en-US",
                                     "es": "es-ES", "fr": "fr-FR",
                                     "de": "de-DE", "it": "it-IT",
                                     "ja": "ja-JP", "zh": "zh-CN"
                                     }.get(lang_code, lang_code)
                    texto = recognizer.recognize_google(
                        audio_data, language=lang_code)
                    if texto.strip():
                        segmentos.append({
                            "inicio": t,
                            "fim": fim,
                            "texto": texto.strip()
                        })
                except sr.UnknownValueError:
                    pass
                except Exception as e:
                    log(f"Erro no trecho {t:.0f}s: {e}")
                t = fim
            log(f"Transcricao concluida: {len(segmentos)} segmentos.")
            return segmentos
    except Exception as e:
        log(f"Erro no speech_recognition: {e}")
        return []


# ---- SRT ----
def segmentos_para_srt(segmentos):
    linhas = []
    for i, seg in enumerate(segmentos, 1):
        linhas.append(str(i))
        linhas.append(f"{_ts_srt(seg['inicio'])} --> {_ts_srt(seg['fim'])}")
        linhas.append(seg["texto"])
        linhas.append("")
    return "\n".join(linhas)


def salvar_srt(segmentos, caminho):
    texto = segmentos_para_srt(segmentos)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(texto)
    return caminho


def carregar_srt(caminho):
    segmentos = []
    with open(caminho, "r", encoding="utf-8-sig") as f:
        conteudo = f.read()
    blocos = re.split(r"\n\n+", conteudo.strip())
    for bloco in blocos:
        linhas = bloco.strip().split("\n")
        if len(linhas) < 3:
            continue
        tempo = linhas[1]
        match = re.match(
            r"(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})",
            tempo)
        if not match:
            continue
        texto = " ".join(linhas[2:]).strip()
        segmentos.append({
            "inicio": _parse_ts(match.group(1)),
            "fim": _parse_ts(match.group(2)),
            "texto": texto
        })
    return segmentos


def _parse_ts(ts):
    h, m, resto = ts.split(":")
    s, ms = resto.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


# ---- Traducao ----
IDIOMAS = {
    "pt": "Portugues (Brasil)",
    "en": "Ingles",
    "es": "Espanhol",
    "fr": "Frances",
    "de": "Alemao",
    "it": "Italiano",
    "ja": "Japones",
    "zh-CN": "Chines",
    "ko": "Coreano",
    "ru": "Russo",
    "ar": "Arabe",
    "hi": "Hindi",
}


def traduzir_segmentos(segmentos, idioma_origem="auto",
                       idioma_destino="pt", on_status=None):
    log = on_status or (lambda m: None)
    if not _TEM_TRADUTOR:
        log("Tradutor nao instalado. Instale: pip install deep-translator")
        return segmentos

    log(f"Traduzindo {len(segmentos)} segmentos para {idioma_destino}...")
    try:
        tradutor = GoogleTranslator(source=idioma_origem, target=idioma_destino)
        resultado = []
        for i, seg in enumerate(segmentos):
            try:
                traduzido = tradutor.translate(seg["texto"])
                resultado.append({
                    "inicio": seg["inicio"],
                    "fim": seg["fim"],
                    "texto": traduzido or seg["texto"]
                })
            except Exception:
                resultado.append(seg)
            if (i + 1) % 20 == 0:
                log(f"  ... {i + 1}/{len(segmentos)} traduzidos")
        log(f"Traducao concluida: {len(resultado)} segmentos.")
        return resultado
    except Exception as e:
        log(f"Erro na traducao: {e}")
        return segmentos


# ---- Embutir legendas no video (burn-in) ----
def _escapar_filtro(caminho):
    """Escapa um caminho pra usar entre aspas simples num filtro do ffmpeg."""
    # O ffmpeg desfaz o escape duas vezes: no grafo de filtros e na opcao.
    return (caminho.replace("\\", "/")
                   .replace(":", "\\:")
                   .replace("'", "\\'\\''"))


def embutir_legendas(video, srt, saida=None, on_status=None):
    log = on_status or (lambda m: None)
    if not _tem_ffmpeg():
        log("ffmpeg ausente: nao consigo embutir legendas.")
        return video

    if saida is None:
        base, ext = os.path.splitext(video)
        saida = f"{base}_legendado{ext}"

    cmd = ["ffmpeg", "-y", "-i", video,
           "-vf", f"subtitles='{_escapar_filtro(srt)}'",
           "-c:a", "copy", saida]
    kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if EH_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    log("Embutindo legendas no video...")
    try:
        subprocess.run(cmd, check=True, **kwargs)
        log(f"Video legendado salvo: {os.path.basename(saida)}")
        return saida
    except Exception as e:
        log(f"Erro ao embutir legendas: {e}")
        # fallback: copia o SRT pra uma pasta temporaria e usa nome simples,
        # sem depender de escapar o caminho original
        try:
            video_abs = os.path.abspath(video)
            saida_abs = os.path.abspath(saida)
            with tempfile.TemporaryDirectory() as pasta:
                shutil.copyfile(srt, os.path.join(pasta, "legenda.srt"))
                cmd2 = ["ffmpeg", "-y", "-i", video_abs,
                        "-vf", "subtitles=legenda.srt",
                        "-c:a", "copy", saida_abs]
                subprocess.run(cmd2, check=True, cwd=pasta, **kwargs)
            log(f"Video legendado salvo (metodo 2): {os.path.basename(saida)}")
            return saida
        except Exception as e2:
            log(f"Fallback tambem falhou: {e2}")
            return video


# ---- Vincular legendas como stream separado (soft subs) ----
def vincular_legendas(video, srt, saida=None, on_status=None):
    log = on_status or (lambda m: None)
    if not _tem_ffmpeg():
        log("ffmpeg ausente.")
        return video

    if saida is None:
        base = os.path.splitext(video)[0]
        saida = f"{base}_com_legenda.mkv"

    cmd = ["ffmpeg", "-y", "-i", video, "-i", srt,
           "-c", "copy", "-c:s", "srt",
           "-metadata:s:s:0", "language=por", saida]
    kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if EH_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    log("Vinculando legendas ao video...")
    try:
        subprocess.run(cmd, check=True, **kwargs)
        log(f"Legendas vinculadas: {os.path.basename(saida)}")
        return saida
    except Exception as e:
        log(f"Erro ao vincular legendas: {e}")
        return video
