import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from core.exportacao import ProgressoFFmpeg, percentual, executar_cancelavel
from core.editor import recortar


class ProgressoTests(unittest.TestCase):
    def test_fragmentos_e_monotonia(self):
        p = ProgressoFFmpeg()
        self.assertEqual(p.ler(b'frame=1\nout_time_'), 0)
        self.assertEqual(p.ler(b'us=250000\nprogress=continue\n'), .25)
        self.assertEqual(p.ler(b'out_time_us=N/A\nout_time_us=-1\n'), .25)
        self.assertEqual(p.ler(b'out_time_us=2000000\n'), 2)
        self.assertEqual(p.ler(b'out_time_us=1000000\n'), 2)

    def test_percentual_limites(self):
        for t, d, esperado in [(0, 5, 0), (2.5, 5, 50), (5, 5, 99),
                               (10, 5, 99), (-1, 5, 0), (1, 0, 0), (float('nan'), 5, 0)]:
            self.assertEqual(percentual(t, d), esperado)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg ausente')
    def test_exportacao_real(self):
        with tempfile.TemporaryDirectory() as d:
            p, q = Path(d)/'orig.mp4', Path(d)/'novo.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'testsrc2=size=160x90:rate=20:duration=3', '-c:v', 'libx264', str(p)], check=True)
            original = p.read_bytes()
            valores = []
            recortar(p, q, 0, 2, cancelamento=threading.Event(), progresso=valores.append)
            self.assertTrue(q.is_file())
            self.assertTrue(valores)
            self.assertEqual(valores, sorted(valores))
            self.assertTrue(all(0 <= v < 100 for v in valores))
            self.assertGreater(valores[-1], 80)
            self.assertEqual(p.read_bytes(), original)

    def test_diagnostico_limitado(self):
        import sys
        with self.assertRaises(RuntimeError) as erro:
            executar_cancelavel([sys.executable, '-c', 'import sys; sys.stderr.write("X"*10000+"FIM"); sys.exit(1)'], 5, threading.Event())
        self.assertLess(len(str(erro.exception)), 4200)
        self.assertTrue(str(erro.exception).endswith('FIM'))
