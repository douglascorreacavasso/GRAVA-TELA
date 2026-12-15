import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from core.biblioteca import listar_videos, verificar, previa


class BibliotecaTests(unittest.TestCase):
    def test_filtro_e_ordem(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            for nome in ('a.mp4', 'b.MKV', '.gravapro-x.mp4', 'video_tmp.mp4',
                         'video_av.mp4', 'parte.partial.mp4', 'audio.wav'):
                (p / nome).write_bytes(b'x')
            (p / 'vazio.mp4').touch()
            (p / 'pasta.mp4').mkdir()
            os.utime(p / 'a.mp4', (10, 10))
            os.utime(p / 'b.MKV', (20, 20))
            self.assertEqual([v.caminho.name for v in listar_videos(p)], ['b.MKV', 'a.mp4'])

    def test_ausente(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(listar_videos(Path(d) / 'ausente'), [])

    def test_alteracao_recusada(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'video.mp4'
            p.write_bytes(b'a')
            v, = listar_videos(d)
            self.assertEqual(verificar(v), str(p))
            p.write_bytes(b'abc')
            with self.assertRaises(OSError):
                verificar(v)
            p.unlink()
            with self.assertRaises(OSError):
                verificar(v)

    def test_sem_ffmpeg(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'video.mp4').write_bytes(b'a')
            v, = listar_videos(d)
            with patch('core.biblioteca.shutil.which', return_value=None):
                png, duracao, resolucao, aviso = previa(v)
            self.assertIsNone(png)
            self.assertIsNone(duracao)
            self.assertIsNone(resolucao)
            self.assertIn('FFmpeg não encontrado', aviso)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg/ffprobe ausentes')
    def test_previa_real(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'video.mp4'
            w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*'mp4v'), 10, (160,90))
            self.assertTrue(w.isOpened())
            for _ in range(20):
                w.write(np.full((90,160,3), 100, np.uint8))
            w.release()
            original = p.read_bytes()
            v, = listar_videos(d)
            png, duracao, resolucao, aviso = previa(v)
            self.assertAlmostEqual(duracao, 2.0)
            self.assertEqual(resolucao, '160 × 90')
            self.assertEqual(aviso, '')
            img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
            self.assertEqual(img.shape[:2], (180,320))
            self.assertEqual(p.read_bytes(), original)
            self.assertEqual(list(Path(d).iterdir()), [p])

    def test_timeout_previa(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'video.mp4').write_bytes(b'a')
            v, = listar_videos(d)
            with patch('core.biblioteca.shutil.which', return_value='fake'), \
                    patch('core.biblioteca.subprocess.run', side_effect=subprocess.TimeoutExpired('fake',8)) as run:
                png, duracao, resolucao, aviso = previa(v)
            self.assertEqual(run.call_count, 2)
            self.assertIsNone(png)
            self.assertIn('Miniatura indisponível', aviso)
