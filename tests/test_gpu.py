import unittest
from types import SimpleNamespace
from unittest.mock import patch
import subprocess
from core.gpu import MonitorGPU, interpretar, texto_gpu
from core.desempenho import MonitorDesempenho


class GPUTests(unittest.TestCase):
    def test_interpretar_multiplas(self):
        self.assertEqual(interpretar('1, 22, 1200, 8192\n0, 50, 5000, 12288'),
                         ((0, 50, 5000, 12288), (1, 22, 1200, 8192)))

    def test_invalidos(self):
        self.assertEqual(interpretar('0, N/A, 1, 2\n1, nan, 0, 1\n2, 10, 20, 10\n3, 200, 0, 1'), ())

    def test_consulta(self):
        m = MonitorGPU()
        with patch('core.gpu.shutil.which', return_value='nvidia-smi'), \
                patch('core.gpu.subprocess.run', return_value=SimpleNamespace(stdout='0, 40, 1024, 12288')) as run:
            m._consultar()
        self.assertIn('1024/12288', texto_gpu(m.amostrar()))
        self.assertEqual(run.call_args.kwargs['timeout'], 3)

    def test_timeout_limpa_metrica(self):
        m = MonitorGPU()
        m._placas = ((0, 20, 100, 200),)
        with patch('core.gpu.shutil.which', return_value='nvidia-smi'), \
                patch('core.gpu.subprocess.run', side_effect=subprocess.TimeoutExpired('nvidia-smi', 3)):
            m._consultar()
        self.assertEqual(m.amostrar(), ())
        self.assertFalse(m._ocupado)

    def test_nao_dispara_duplicado(self):
        m = MonitorGPU()
        with patch('core.gpu.threading.Thread') as worker:
            m.amostrar()
            m.amostrar()
        self.assertEqual(worker.call_count, 1)

    def test_desvio_estimado(self):
        m = MonitorDesempenho()
        m.gpu = SimpleNamespace(amostrar=lambda: ())
        g = SimpleNamespace(gravando=True, pausado=False, frames_entregues=60,
                            fps_captura=30, tempo_decorrido=lambda: 3.5)
        self.assertAlmostEqual(m.amostrar('.', g)['desvio'], 1.5)
        g.pausado = True
        self.assertIsNone(m.amostrar('.', g)['desvio'])
