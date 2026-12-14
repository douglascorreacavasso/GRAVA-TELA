import unittest
from types import SimpleNamespace
from unittest.mock import patch
from core.desempenho import MonitorDesempenho, texto


class DesempenhoTests(unittest.TestCase):
    def setUp(self):
        self.m = MonitorDesempenho()
        self.m.processo = None
        self.m.gpu = SimpleNamespace(amostrar=lambda: ())
        self.g = SimpleNamespace(gravando=True, pausado=False, frames_entregues=0, fps_captura=30)

    def test_taxa_real_e_cpu(self):
        with patch('core.desempenho.time.monotonic', side_effect=[10, 12]), \
                patch('core.desempenho.time.process_time', side_effect=[1, 2]):
            self.assertIsNone(self.m.amostrar('.', self.g)['fps'])
            self.g.frames_entregues = 40
            r = self.m.amostrar('.', self.g)
        self.assertEqual((r['fps'], r['alvo'], r['cpu']), (20, 30, 50))
        self.assertIn('20.0 / 30', texto(r))

    def test_pausa_e_nova_sessao(self):
        with patch('core.desempenho.time.monotonic', side_effect=[1, 2, 3, 4]):
            self.m.amostrar('.', self.g)
            self.g.pausado = True
            self.assertIsNone(self.m.amostrar('.', self.g)['fps'])
            self.g.pausado = False
            self.assertIsNone(self.m.amostrar('.', self.g)['fps'])
            nova = SimpleNamespace(**vars(self.g))
            self.assertIsNone(self.m.amostrar('.', nova)['fps'])

    def test_metricas_indisponiveis(self):
        with patch('core.desempenho.shutil.disk_usage', side_effect=OSError):
            r = self.m.amostrar('.')
        self.assertIsNone(r['disco'])
        self.assertIsNone(r['ram'])
        self.assertIn('RAM: --', texto(r))

    def test_rss_e_disco(self):
        self.m.processo = SimpleNamespace(memory_info=lambda: SimpleNamespace(rss=128*1048576))
        with patch('core.desempenho.shutil.disk_usage', return_value=SimpleNamespace(free=5*1073741824)):
            r = self.m.amostrar('.')
        self.assertEqual((r['ram'], r['disco']), (128, 5))
