"""Áudio PCM em disco: memória limitada e recuperação após interrupção."""
import argparse
import os
from pathlib import Path
import tempfile
import time
from contextlib import ExitStack

try:
    import numpy as np
except ImportError:
    np = None
try:
    import soundfile as sf
except (ImportError, OSError):
    sf = None

TAXA = 48000
CANAIS = 2
FONTES = ('mic', 'sis', 'proc')
BLOCO = 16384


def caminho_fonte(wav, fonte):
    if fonte not in FONTES:
        raise ValueError('Fonte desconhecida')
    return Path(str(wav) + '.' + fonte + '.f32')


class AudioDisco:
    def __init__(self, wav):
        self.wav = wav
        self.arquivos = {}
        self.proximo_sync = {}
        self.falhou = set()

    def escrever(self, fonte, dados):
        # Chamador serializa escrita e fechamento com seu lock.
        if not self.wav or fonte in self.falhou:
            raise OSError('Fonte de audio indisponivel')
        try:
            if np is None:
                raise RuntimeError("numpy ausente")
            dados = np.asarray(dados, dtype='<f4')
            if dados.ndim != 2 or dados.shape[1] != CANAIS:
                raise ValueError('Audio deve ser estereo')
            if fonte not in self.arquivos:
                self.arquivos[fonte] = caminho_fonte(self.wav, fonte).open('xb', buffering=0)
                self.proximo_sync[fonte] = 0
            f = self.arquivos[fonte]
            raw = dados.tobytes()
            if f.write(raw) != len(raw):
                raise OSError('Escrita incompleta de audio')
            agora = time.monotonic()
            if agora >= self.proximo_sync[fonte]:
                os.fsync(f.fileno())
                self.proximo_sync[fonte] = agora + 2
        except Exception:
            self.falhou.add(fonte)
            raise

    def fechar(self):
        arquivos, self.arquivos = self.arquivos, {}
        erro = None
        for f in arquivos.values():
            try:
                os.fsync(f.fileno())
            except OSError as e:
                erro = e
            finally:
                f.close()
        if erro:
            raise erro

    def salvar(self):
        self.fechar()
        if not self.wav:
            return None
        if not any(caminho_fonte(self.wav, f).is_file() for f in FONTES):
            return None
        resultado = recuperar_audio(self.wav, self.wav)
        # Se houve falha de escrita, conserva todas as fontes para inspeção.
        if not self.falhou:
            for fonte in FONTES:
                try:
                    caminho_fonte(self.wav, fonte).unlink(missing_ok=True)
                except OSError:
                    pass
        return resultado


def recuperar_audio(base, destino):
    """Mixagem em duas passagens, sem carregar a gravação inteira em RAM."""
    if np is None or sf is None:
        raise RuntimeError("numpy ou soundfile ausente")
    destino = Path(destino)
    fontes = [caminho_fonte(base, f) for f in FONTES]
    fontes = [p for p in fontes if p.is_file() and not p.is_symlink()]
    if not fontes:
        raise ValueError('Nenhuma fonte PCM encontrada')
    if destino.exists() or destino.is_symlink():
        raise FileExistsError(destino)
    frames = [p.stat().st_size // (CANAIS * 4) for p in fontes]
    total = max(frames)
    if not total:
        raise ValueError('Nenhum frame de audio completo')
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, nome = tempfile.mkstemp(suffix='.wav', dir=destino.parent)
    os.close(fd)
    reservado = False
    try:
        with ExitStack() as stack:
            leitores = [stack.enter_context(p.open('rb')) for p in fontes]

            def blocos():
                for f in leitores:
                    f.seek(0)
                for inicio in range(0, total, BLOCO):
                    n = min(BLOCO, total - inicio)
                    mix = np.zeros((n, CANAIS), dtype=np.float32)
                    for f, limite in zip(leitores, frames):
                        qtd = min(n, max(0, limite - inicio))
                        if qtd:
                            dados = np.fromfile(f, dtype='<f4', count=qtd*CANAIS)
                            if dados.size != qtd*CANAIS:
                                raise OSError('Fonte mudou durante recuperacao')
                            mix[:qtd] += dados.reshape(-1, CANAIS)
                    yield np.nan_to_num(mix, nan=0.0, posinf=0.0, neginf=0.0)

            pico = max(float(np.abs(b).max()) for b in blocos())
            ganho = .97 / pico if pico > 1 else 1.0
            formato = 'RF64' if total * CANAIS * 2 >= 0xffffff00 else 'WAV'
            with sf.SoundFile(nome, 'w', TAXA, CANAIS, subtype='PCM_16', format=formato) as out:
                for b in blocos():
                    out.write(b * ganho)
        with destino.open('xb'):
            reservado = True
        os.replace(nome, destino)
        reservado = False
        return str(destino)
    finally:
        if reservado:
            destino.unlink(missing_ok=True)
        Path(nome).unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('base', help='Caminho WAV original, mesmo se inexistente')
    p.add_argument('destino', help='Novo WAV; fontes preservadas')
    args = p.parse_args()
    try:
        print(recuperar_audio(args.base, args.destino))
    except Exception as e:
        p.exit(1, f'Falha: {e}\n')


if __name__ == '__main__':
    main()
