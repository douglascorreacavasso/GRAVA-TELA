"""Execução cancelável de FFmpeg e leitura incremental de progresso real."""
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time


class ExportacaoCancelada(RuntimeError):
    pass


def verificar_cancelamento(evento):
    if evento is not None and evento.is_set():
        raise ExportacaoCancelada('Exportação cancelada.')


class ProgressoFFmpeg:
    """Interpreta out_time_us do FFmpeg, inclusive linhas fragmentadas."""
    def __init__(self):
        self.pendente = b''
        self.ultimo = 0.0

    def ler(self, dados):
        linhas = (self.pendente + dados).split(b'\n')
        self.pendente = linhas.pop()[-4096:]
        for linha in linhas:
            if linha.startswith(b'out_time_us='):
                try:
                    segundos = int(linha.split(b'=', 1)[1]) / 1000000
                except (ValueError, OverflowError):
                    continue
                self.ultimo = max(self.ultimo, segundos)
        return self.ultimo


def percentual(segundos, duracao):
    if not math.isfinite(segundos) or not math.isfinite(duracao) or duracao <= 0:
        return 0
    # 100% só depois da validação e publicação do arquivo final.
    return max(0, min(99, int(min(1.0, segundos / duracao) * 100)))


def executar_cancelavel(cmd, timeout, evento, progresso=None):
    verificar_cancelamento(evento)
    limite = time.monotonic() + timeout
    kw = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform.startswith('win') else {}
    parser = ProgressoFFmpeg()
    with tempfile.TemporaryDirectory() as pasta, tempfile.TemporaryFile() as erros:
        log = Path(pasta) / 'progresso.txt'
        # Descritores independentes: ler não altera a posição de escrita do filho.
        with log.open('wb') as saida, log.open('rb') as leitura:
            def atualizar():
                if progresso is not None:
                    dados = leitura.read(65536)
                    if dados:
                        progresso(parser.ler(dados))

            with subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                  stdout=saida if progresso is not None else subprocess.DEVNULL,
                                  stderr=erros, **kw) as processo:
                try:
                    while True:
                        verificar_cancelamento(evento)
                        restante = limite - time.monotonic()
                        if restante <= 0:
                            raise subprocess.TimeoutExpired(cmd, timeout)
                        atualizar()
                        try:
                            codigo = processo.wait(timeout=min(.2, restante))
                            break
                        except subprocess.TimeoutExpired:
                            continue
                    verificar_cancelamento(evento)
                    atualizar()
                    if codigo:
                        erros.seek(0, 2)
                        erros.seek(max(0, erros.tell() - 4096))
                        detalhe = erros.read().decode('utf-8', errors='replace').strip()
                        raise RuntimeError(f'FFmpeg falhou ({codigo}): {detalhe}')
                finally:
                    if processo.poll() is None:
                        processo.kill()
                        processo.wait()
