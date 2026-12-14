import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

import cv2
import numpy as np
from core.segmentos import EscritorSegmentado, juntar


def fabrica(caminho, codec, fps, tamanho):
    return cv2.VideoWriter(caminho, cv2.VideoWriter_fourcc(*codec), fps, tamanho)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg/ffprobe ausentes')
class AudioRecuperacaoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.raiz = Path(self.temp.name)
        self.pasta = self.raiz / 'partes'
        w = EscritorSegmentado(self.pasta, fabrica, 10, (64, 48), 1)
        self.assertTrue(w.isOpened())
        for i in range(20):
            w.write(np.full((48, 64, 3), i * 10, np.uint8))
        w.release()
        self.original = {p.name: p.read_bytes() for p in self.pasta.iterdir()}

    def wav(self, segundos):
        p = self.raiz / 'audio.wav'
        with wave.open(str(p), 'wb') as w:
            w.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
            t = np.arange(int(16000 * segundos)) / 16000
            w.writeframes((np.sin(t * 440 * 2 * np.pi) * 10000).astype('<i2').tobytes())
        return p

    def conferir(self, duracao):
        a = self.wav(duracao)
        original = a.read_bytes()
        destino = self.raiz / 'final.mp4'
        juntar(self.pasta, destino, audio=a)
        meta = json.loads(subprocess.check_output(['ffprobe', '-v', 'error',
                         '-show_streams', '-of', 'json', str(destino)]))
        v, = [x for x in meta['streams'] if x['codec_type'] == 'video']
        audio, = [x for x in meta['streams'] if x['codec_type'] == 'audio']
        self.assertEqual(int(v['nb_frames']), 20)
        self.assertAlmostEqual(float(v['duration']), 2.0, delta=.1)
        self.assertAlmostEqual(float(audio['duration']), 2.0, delta=.15)
        self.assertEqual(a.read_bytes(), original)
        self.assertEqual({p.name: p.read_bytes() for p in self.pasta.iterdir()}, self.original)

    def test_audio_curto(self):
        self.conferir(.3)

    def test_audio_longo(self):
        self.conferir(5)

    def test_audio_corrompido(self):
        a = self.raiz / 'audio.wav'
        a.write_bytes(b'invalido')
        destino = self.raiz / 'final.mp4'
        with self.assertRaises(subprocess.CalledProcessError):
            juntar(self.pasta, destino, audio=a)
        self.assertFalse(destino.exists())
        self.assertEqual(a.read_bytes(), b'invalido')
        self.assertEqual({p.name: p.read_bytes() for p in self.pasta.iterdir()}, self.original)
        self.assertEqual(juntar(self.pasta, destino), str(destino))

    def test_audio_ausente(self):
        destino = self.raiz / 'final.mp4'
        with self.assertRaises(ValueError):
            juntar(self.pasta, destino, audio=self.raiz / 'ausente.wav')
        self.assertFalse(destino.exists())
