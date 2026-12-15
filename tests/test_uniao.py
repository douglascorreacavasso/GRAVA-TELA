import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

import cv2
from core.uniao import unir
from core.exportacao import ExportacaoCancelada


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg ausente')
class UniaoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.a, self.b, self.out = [self.raiz / f'{n}.mp4' for n in ('a', 'b', 'unido')]
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=red:s=160x90:r=15:d=1',
                        '-f', 'lavfi', '-i', 'sine=frequency=440:duration=1', '-c:v', 'libx264',
                        '-c:a', 'aac', '-shortest', str(self.a)], check=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=blue:s=90x160:r=24:d=1',
                        '-c:v', 'libx264', str(self.b)], check=True)
        self.original = [p.read_bytes() for p in (self.a, self.b)]

    def conferir(self, audio):
        dados = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(self.out)]))
        v = next(s for s in dados['streams'] if s['codec_type'] == 'video')
        self.assertEqual((v['width'], v['height'], v['r_frame_rate']), (1280, 720, '30/1'))
        self.assertAlmostEqual(float(v['duration']), 2, delta=.1)
        self.assertEqual(any(s['codec_type'] == 'audio' for s in dados['streams']), audio)
        cap = cv2.VideoCapture(str(self.out))
        try:
            for t, canal in [(500, 2), (1500, 0)]:
                cap.set(cv2.CAP_PROP_POS_MSEC, t)
                ok, frame = cap.read()
                self.assertTrue(ok)
                self.assertGreater(int(frame[360, 640, canal]), 180)
        finally:
            cap.release()
        self.assertEqual([p.read_bytes() for p in (self.a, self.b)], self.original)

    def test_com_audio_e_silencio(self):
        valores = []
        unir([self.a, self.b], self.out, progresso=valores.append)
        self.conferir(True)
        self.assertTrue(valores and valores[-1] > 80 and max(valores) < 100)
        import numpy as np
        pcm = np.frombuffer(subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(self.out),
                    '-map', '0:a:0', '-ac', '1', '-ar', '48000', '-f', 'f32le', '-']), dtype='<f4')
        self.assertGreater(float(np.abs(pcm[10000:30000]).max()), .03)
        self.assertLess(float(np.abs(pcm[60000:90000]).max()), .01)

    def test_sem_audio(self):
        unir([self.a, self.b], self.out, False)
        self.conferir(False)

    def test_protege_destino(self):
        with self.assertRaises(ValueError):
            unir([self.a, self.b], self.a)
        self.assertEqual(self.a.read_bytes(), self.original[0])

    def test_pre_cancelado(self):
        e = threading.Event(); e.set()
        with self.assertRaises(ExportacaoCancelada):
            unir([self.a, self.b], self.out, cancelamento=e)
        self.assertFalse(self.out.exists())
