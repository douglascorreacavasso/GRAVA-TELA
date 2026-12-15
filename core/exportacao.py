"""Execução cancelável de FFmpeg sem bloquear a interface ou deixar filhos ativos."""
import subprocess
import sys
import tempfile
import time


class ExportacaoCancelada(RuntimeError):
    pass


def verificar_cancelamento(evento):
    if evento is not None and evento.is_set():
        raise ExportacaoCancelada('Exportação cancelada.')


def executar_cancelavel(cmd, timeout, evento):
    verificar_cancelamento(evento)
    limite = time.monotonic() + timeout
    kw = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform.startswith('win') else {}
    with tempfile.TemporaryFile() as erros:
        with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=erros, **kw) as processo:
            try:
                while True:
                    verificar_cancelamento(evento)
                    restante = limite - time.monotonic()
                    if restante <= 0:
                        raise subprocess.TimeoutExpired(cmd, timeout)
                    try:
                        codigo = processo.wait(timeout=min(.2, restante))
                        break
                    except subprocess.TimeoutExpired:
                        continue
                verificar_cancelamento(evento)
                if codigo:
                    erros.seek(max(0, erros.tell() - 4096))
                    detalhe = erros.read().decode('utf-8', errors='replace').strip()
                    raise RuntimeError(f'FFmpeg falhou ({codigo}): {detalhe}')
            finally:
                if processo.poll() is None:
                    processo.kill()
                    processo.wait()
