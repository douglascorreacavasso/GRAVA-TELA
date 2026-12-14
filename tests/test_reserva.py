import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core.espaco import MIB, ReservaDisco
from core.gravador import Gravador


class ReservaTests(unittest.TestCase):
    def test_limite_e_dois_destinos(self):
        r = ReservaDisco(('temp', 'saida'), 512)
        with patch('core.espaco.shutil.disk_usage', side_effect=[
                SimpleNamespace(free=512*MIB), SimpleNamespace(free=511*MIB)]):
            self.assertIn('511 MiB', r.verificar(forcar=True))

    def test_intervalo(self):
        r = ReservaDisco(('temp',), 512)
        with patch('core.espaco.time.monotonic', side_effect=[1, 2, 3]), \
                patch('core.espaco.shutil.disk_usage', return_value=SimpleNamespace(free=600*MIB)) as uso:
            self.assertIsNone(r.verificar())
            self.assertIsNone(r.verificar())
            self.assertIsNone(r.verificar())
            self.assertEqual(uso.call_count, 2)

    def test_consulta_falha(self):
        with patch('core.espaco.shutil.disk_usage', side_effect=OSError('teste')):
            self.assertIn('consultar', ReservaDisco(('temp',)).verificar())

    def test_bloqueia_inicio_sem_espaco(self):
        with tempfile.TemporaryDirectory() as d:
            g = Gravador({'audio_modo': 'nenhum'}, d, d)
            with patch('core.espaco.shutil.disk_usage', return_value=SimpleNamespace(free=0)):
                g.iniciar()
            self.assertFalse(g.gravando)
            self.assertIsNone(g._thread_video)
            self.assertIn('insuficiente', g.motivo_encerramento)

    def test_interrompe_durante_gravacao(self):
        g = Gravador({}, '.', '.')
        g.gravando = True
        g._reserva = ReservaDisco(('.',))
        with patch('core.espaco.shutil.disk_usage', return_value=SimpleNamespace(free=1)):
            self.assertFalse(g._verificar_disco())
        self.assertFalse(g.gravando)
        self.assertIn('insuficiente', g.motivo_encerramento)

    def test_erro_do_worker(self):
        g = Gravador({}, '.', '.')
        g.gravando = True
        def falha():
            raise OSError('simulado')
        g._executar_captura(falha)
        self.assertFalse(g.gravando)
        self.assertIn('simulado', g.motivo_encerramento)
