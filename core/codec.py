# -*- coding: utf-8 -*-
"""
codec.py - Detecta e aplica codecs de video via ffmpeg.

O gravador escreve um MP4 cru com mp4v (compativel, mas grande). Depois,
opcionalmente, este modulo re-codifica pro formato escolhido, usando a GPU
quando der (NVENC/QSV/AMF) pra ficar leve e rapido.

Formatos oferecidos ao usuario:
    "mp4v"  -> nao mexe (o que o gravador ja produziu). Mais compativel.
    "h264"  -> H.264. Menor e universal. Usa GPU se disponivel.
    "h265"  -> H.265/HEVC. Menor ainda, mas menos compativel.

A escolha do encoder e automatica dentro do formato:
    H.264: h264_nvenc (NVIDIA) > h264_qsv (Intel) > h264_amf (AMD) > libx264 (CPU)
    H.265: hevc_nvenc > hevc_qsv > hevc_amf > libx265

Se nada disso existir (ou ffmpeg ausente), mantem o arquivo original e avisa.
"""
import os
import sys
import shutil
import subprocess
import tempfile
import math

EH_WINDOWS = sys.platform.startswith("win")


def tem_ffmpeg():
    return shutil.which("ffmpeg") is not None


def _encoders_ffmpeg():
    """Lista os encoders que a build do ffmpeg tem."""
    if not tem_ffmpeg():
        return set()
    try:
        kwargs = {"capture_output": True, "text": True, "timeout": 15}
        if EH_WINDOWS:
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        saida = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], **kwargs)
        txt = saida.stdout + saida.stderr
        nomes = set()
        for linha in txt.splitlines():
            partes = linha.split()
            if len(partes) >= 2 and partes[0].startswith("V"):
                nomes.add(partes[1])
        return nomes
    except Exception:
        return set()


# cache (a lista nao muda durante a execucao)
_CACHE_ENC = None


def _encoders():
    global _CACHE_ENC
    if _CACHE_ENC is None:
        _CACHE_ENC = _encoders_ffmpeg()
    return _CACHE_ENC


PREFERENCIA = {
    "h264": ["h264_nvenc", "h264_qsv", "h264_amf", "libx264"],
    "h265": ["hevc_nvenc", "hevc_qsv", "hevc_amf", "libx265"],
}


def melhor_encoder(formato):
    """Devolve (encoder, usa_gpu) pro formato, ou (None, False)."""
    disp = _encoders()
    for enc in PREFERENCIA.get(formato, []):
        if enc in disp:
            usa_gpu = enc.endswith(("nvenc", "qsv", "amf"))
            return enc, usa_gpu
    return None, False


def descrever_disponibilidade():
    """Texto curto pra mostrar na interface o que a maquina suporta."""
    linhas = []
    for fmt in ("h264", "h265"):
        enc, gpu = melhor_encoder(fmt)
        if enc:
            via = "GPU" if gpu else "CPU"
            linhas.append(f"{fmt.upper()}: {enc} ({via})")
        else:
            linhas.append(f"{fmt.upper()}: indisponivel")
    return " | ".join(linhas)


def _args_qualidade(encoder, crf=23):
    """Parametros de qualidade conforme o encoder."""
    if encoder in ("libx264", "libx265"):
        return ["-crf", str(crf), "-preset", "medium"]
    if encoder.endswith("nvenc"):
        # nvenc usa -cq no lugar de -crf
        return ["-rc", "vbr", "-cq", str(crf), "-preset", "p5"]
    if encoder.endswith("qsv"):
        return ["-global_quality", str(crf)]
    if encoder.endswith("amf"):
        return ["-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf)]
    return []


def validar_offset_audio(valor):
    """Milissegundos inteiros: positivo atrasa, negativo adianta o audio."""
    if isinstance(valor, bool) or not isinstance(valor, int) or not -5000 <= valor <= 5000:
        raise ValueError("Ajuste de audio deve ser inteiro entre -5000 e 5000 ms.")
    return valor


def filtro_audio(offset_ms=0):
    ms = validar_offset_audio(offset_ms)
    if ms > 0:
        return f"adelay={ms}:all=1,apad"
    if ms < 0:
        return f"apad,atrim=start={-ms / 1000:.3f},asetpts=PTS-STARTPTS"
    return "apad"


def recodificar(entrada, formato="h264", crf=23,
                arquivo_audio=None, on_status=None, audio_offset_ms=0):
    """
    Recodifica 'entrada' pro formato escolhido, juntando audio se dado.

    formato:
        "mp4v" -> nao recodifica; so junta audio se houver. Devolve a entrada
                  (ou um novo arquivo com audio).
        "h264"/"h265" -> recodifica o video.

    Devolve o caminho do arquivo final.
    """
    log = on_status or (lambda m: None)

    filtro = filtro_audio(audio_offset_ms)
    if not tem_ffmpeg():
        log("ffmpeg ausente -> mantendo arquivo original.")
        return _apenas_audio_se_possivel(entrada, arquivo_audio, log, audio_offset_ms)

    tem_audio = arquivo_audio and os.path.exists(arquivo_audio)

    # formato mp4v = so garantir o audio junto, sem re-encodar video
    if formato == "mp4v":
        return _apenas_audio_se_possivel(entrada, arquivo_audio, log, audio_offset_ms)

    encoders = [enc for enc in PREFERENCIA.get(formato, []) if enc in _encoders()]
    for encoder in encoders:
        saida = os.path.splitext(entrada)[0] + f"_{formato}_tmp.mp4"
        cmd = ["ffmpeg", "-y", "-i", entrada]
        if tem_audio:
            cmd += ["-i", arquivo_audio, "-map", "0:v:0", "-map", "1:a:0"]
        cmd += ["-c:v", encoder] + _args_qualidade(encoder, crf)
        cmd += ["-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        if tem_audio:
            cmd += ["-c:a", "aac", "-af", filtro, "-shortest"]
        cmd += [saida]
        log(f"Recodificando em {formato.upper()} com {encoder}...")
        try:
            kwargs = {"check": True, "stdout": subprocess.DEVNULL,
                      "stderr": subprocess.DEVNULL}
            if EH_WINDOWS:
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            subprocess.run(cmd, **kwargs)
            if os.path.getsize(saida) == 0:
                raise OSError("Saida vazia")
            os.replace(saida, entrada)
            log(f"Recodificado ({os.path.getsize(entrada)//1024} KB).")
            return entrada
        except Exception as e:
            log(f"Encoder {encoder} falhou ({e}); tentando alternativa.")
            try:
                os.remove(saida)
            except OSError:
                pass
    log("Recodificacao indisponivel; preservando original.")
    return _apenas_audio_se_possivel(entrada, arquivo_audio, log, audio_offset_ms)


def _apenas_audio_se_possivel(video, audio, log, audio_offset_ms=0):
    """Junta audio ao video sem recodificar (copy). Se nao houver audio ou
    ffmpeg, devolve o video como esta."""
    tem_audio = audio and os.path.exists(audio)
    if not tem_audio or not tem_ffmpeg():
        return video
    saida = os.path.splitext(video)[0] + "_av.mp4"
    cmd = ["ffmpeg", "-y", "-i", video, "-i", audio,
           "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "copy", "-c:a", "aac", "-af", filtro_audio(audio_offset_ms),
           "-shortest", "-movflags", "+faststart", saida]
    try:
        kwargs = {"check": True, "stdout": subprocess.DEVNULL,
                  "stderr": subprocess.DEVNULL}
        if EH_WINDOWS:
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        subprocess.run(cmd, **kwargs)
        if os.path.getsize(saida) == 0:
            raise OSError("Saida vazia")
        os.replace(saida, video)
        return video
    except Exception as e:
        try:
            os.remove(saida)
        except OSError:
            pass
        log(f"Falha ao juntar audio ({e}) -> so video.")
        return video


# =====================================================================
# Conversao avancada: formatos extras, extrair audio, exportar GIF
# =====================================================================

FORMATOS_EXPORTACAO = {
    "mp4": {"ext": ".mp4", "desc": "MP4 (H.264)"},
    "mkv": {"ext": ".mkv", "desc": "MKV (H.264)"},
    "webm": {"ext": ".webm", "desc": "WebM (VP9)"},
    "avi": {"ext": ".avi", "desc": "AVI (MPEG-4)"},
    "gif": {"ext": ".gif", "desc": "GIF animado"},
    "mp3": {"ext": ".mp3", "desc": "Audio MP3"},
    "wav": {"ext": ".wav", "desc": "Audio WAV"},
}


def _temporario_exportacao(destino):
    """Saida isolada, no mesmo volume e com extensao reconhecida pelo FFmpeg."""
    pasta = os.path.dirname(os.path.abspath(destino))
    fd, nome = tempfile.mkstemp(prefix=".gravapro-", suffix=os.path.splitext(destino)[1], dir=pasta)
    os.close(fd)
    return nome


def _publicar_exportacao(temporario, destino, numerar):
    """Publica sem sobrescrever: reserva exclusiva e substituicao atomica."""
    if os.path.getsize(temporario) <= 0:
        raise OSError("Saida vazia")
    base, ext = os.path.splitext(destino)
    for i in range(10000):
        candidato = destino if i == 0 else f"{base}_{i}{ext}"
        try:
            with open(candidato, "xb"):
                pass
        except FileExistsError:
            if numerar:
                continue
            raise
        try:
            os.replace(temporario, candidato)
            return candidato
        except OSError:
            os.remove(candidato)
            raise
    raise OSError("Limite de nomes de exportacao atingido")


def _remover_exportacao(nome):
    try:
        os.remove(nome)
    except OSError:
        pass


def converter_video(entrada, formato_saida, saida=None, on_status=None):
    """Exporta para novo arquivo, preservando entrada e exportacoes existentes."""
    log = on_status or (lambda m: None)
    info = FORMATOS_EXPORTACAO.get(formato_saida)
    if not tem_ffmpeg() or not info or not os.path.isfile(entrada):
        log("Conversao indisponivel: confira FFmpeg, formato e entrada.")
        return entrada
    numerar = saida is None
    if numerar:
        saida = os.path.splitext(entrada)[0] + "_conv" + info["ext"]
    if os.path.lexists(saida) and not numerar:
        log("Destino ja existe; nenhum arquivo foi alterado.")
        return entrada
    kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
    if EH_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    temporario = None
    try:
        temporario = _temporario_exportacao(saida)
        for desc, cmd in _metodos_conversao(entrada, formato_saida, temporario):
            log(f"Tentando conversao: {desc}...")
            try:
                _remover_exportacao(temporario)
                subprocess.run(cmd, check=True, **kwargs)
                resultado = _publicar_exportacao(temporario, saida, numerar)
                log(f"Convertido com sucesso: {os.path.basename(resultado)}")
                return resultado
            except Exception as e:
                log(f"Metodo falhou: {e}")
    except OSError as e:
        log(f"Exportacao indisponivel: {e}")
    finally:
        if temporario:
            _remover_exportacao(temporario)
    log("Todos os metodos de conversao falharam; original preservado.")
    return entrada


def _metodos_conversao(entrada, fmt, saida):
    metodos = []

    if fmt == "mp4":
        enc, gpu = melhor_encoder("h264")
        if enc:
            metodos.append((
                f"H.264 via {enc}",
                ["ffmpeg", "-y", "-i", entrada, "-c:v", enc]
                + _args_qualidade(enc) + ["-c:a", "aac", saida]
            ))
        metodos.append((
            "H.264 via libx264 (CPU)",
            ["ffmpeg", "-y", "-i", entrada, "-c:v", "libx264",
             "-crf", "23", "-preset", "medium", "-c:a", "aac", saida]
        ))
        metodos.append((
            "Copy direto",
            ["ffmpeg", "-y", "-i", entrada, "-c", "copy", saida]
        ))

    elif fmt == "mkv":
        metodos.append((
            "Remux para MKV",
            ["ffmpeg", "-y", "-i", entrada, "-c", "copy", saida]
        ))
        metodos.append((
            "Re-encode para MKV",
            ["ffmpeg", "-y", "-i", entrada, "-c:v", "libx264",
             "-crf", "23", "-c:a", "aac", saida]
        ))

    elif fmt == "webm":
        metodos.append((
            "VP9 + Opus",
            ["ffmpeg", "-y", "-i", entrada, "-c:v", "libvpx-vp9",
             "-crf", "30", "-b:v", "0", "-c:a", "libopus", saida]
        ))
        metodos.append((
            "VP8 + Vorbis",
            ["ffmpeg", "-y", "-i", entrada, "-c:v", "libvpx",
             "-crf", "30", "-b:v", "1M", "-c:a", "libvorbis", saida]
        ))

    elif fmt == "avi":
        metodos.append((
            "MPEG-4 + MP3",
            ["ffmpeg", "-y", "-i", entrada, "-c:v", "mpeg4",
             "-q:v", "5", "-c:a", "libmp3lame", saida]
        ))

    elif fmt == "gif":
        metodos.append((
            "GIF com paleta otimizada",
            ["ffmpeg", "-y", "-i", entrada,
             "-vf", "fps=10,scale=480:-1:flags=lanczos,"
                    "split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse",
             "-loop", "0", saida]
        ))
        metodos.append((
            "GIF simples",
            ["ffmpeg", "-y", "-i", entrada,
             "-vf", "fps=8,scale=320:-1", "-loop", "0", saida]
        ))

    elif fmt == "mp3":
        metodos.append((
            "Extrair audio MP3 320k",
            ["ffmpeg", "-y", "-i", entrada, "-vn",
             "-c:a", "libmp3lame", "-b:a", "320k", saida]
        ))
        metodos.append((
            "Extrair audio MP3 192k",
            ["ffmpeg", "-y", "-i", entrada, "-vn",
             "-c:a", "libmp3lame", "-b:a", "192k", saida]
        ))

    elif fmt == "wav":
        metodos.append((
            "Extrair audio WAV",
            ["ffmpeg", "-y", "-i", entrada, "-vn",
             "-c:a", "pcm_s16le", saida]
        ))

    return metodos


def extrair_frame(video, segundo=0.0, saida=None, on_status=None):
    """Extrai PNG sem retornar sucesso para uma imagem vazia ou inexistente."""
    log = on_status or (lambda m: None)
    try:
        segundo = float(segundo)
        if not math.isfinite(segundo) or segundo < 0:
            raise ValueError("Instante invalido")
    except (ValueError, TypeError, OverflowError) as e:
        log(str(e))
        return None
    if not tem_ffmpeg() or not os.path.isfile(video):
        log("FFmpeg ou video indisponivel.")
        return None
    numerar = saida is None
    if numerar:
        saida = os.path.splitext(video)[0] + f"_frame_{segundo:g}s.png"
    if not numerar and os.path.lexists(saida):
        log("Destino ja existe; nenhum arquivo foi alterado.")
        return None
    temporario = None
    kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "stdin": subprocess.DEVNULL}
    if EH_WINDOWS:
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        temporario = _temporario_exportacao(saida)
        cmd = ["ffmpeg", "-y", "-ss", str(segundo), "-i", video,
               "-frames:v", "1", "-q:v", "2", temporario]
        subprocess.run(cmd, check=True, **kwargs)
        return _publicar_exportacao(temporario, saida, numerar)
    except Exception as e:
        log(f"Erro extraindo frame: {e}")
        return None
    finally:
        if temporario:
            _remover_exportacao(temporario)
