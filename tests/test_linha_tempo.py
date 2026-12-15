import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.linha_tempo import instante_previa, extrair_frame


class LinhaTempoTests(unittest.TestCase):
    def test_limites(self):
        self.assertEqual(instante_previa(2, 2), 1.75)
        self.assertEqual(instante_previa(.1, .1), 0)
        for t, d in [(-1, 2), (3, 2), (0, 0), (float('nan'), 2)]:
            with self.assertRaises(ValueError):
                instante_previa(t, d)

    def test_sem_ffmpeg(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'a.mp4'
            p.write_bytes(b'original')
            with patch('core.linha_tempo.shutil.which', return_value=None):
                with self.assertRaises(RuntimeError):
                    extrair_frame(p, 0, 2)
            self.assertEqual(p.read_bytes(), b'original')

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg ausente')
    def test_previa_real(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'a.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                'testsrc2=size=160x90:rate=20:duration=2', '-c:v', 'libx264', str(p)], check=True)
            original = p.read_bytes()
            a, ta = extrair_frame(p, 0, 2)
            b, tb = extrair_frame(p, 2, 2)
            self.assertTrue(a.startswith(b'\x89PNG'))
            self.assertNotEqual(a, b)
            self.assertEqual((ta, tb), (0, 1.75))
            self.assertEqual(p.read_bytes(), original)
