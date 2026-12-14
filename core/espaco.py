"""Reserva de disco para gravação local (sem dependências externas)."""
import os
import shutil
import time

MIB = 1024 * 1024


class ReservaDisco:
    def __init__(self, pastas, minimo_mib=512, intervalo=2.0):
        self.pastas = tuple(dict.fromkeys(os.path.abspath(p) for p in pastas))
        self.minimo = max(0, int(minimo_mib)) * MIB
        self.intervalo = intervalo
        self.proxima = 0.0

    def verificar(self, forcar=False):
        """Retorna motivo de parada, ou None. Falha de consulta é explícita."""
        agora = time.monotonic()
        if not forcar and agora < self.proxima:
            return None
        self.proxima = agora + self.intervalo
        for pasta in self.pastas:
            try:
                livre = shutil.disk_usage(pasta).free
            except OSError as e:
                return f"Nao consegui consultar espaco em {pasta}: {e}"
            if livre < self.minimo:
                return (f"Espaco insuficiente em {pasta}: {livre // MIB} MiB livres "
                        f"(reserva {self.minimo // MIB} MiB).")
        return None
