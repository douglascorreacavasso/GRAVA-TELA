import tempfile
import unittest
from pathlib import Path
from core.recuperacao import listar_sessoes


class RecuperacaoTests(unittest.TestCase):
    def test_inventario(self):
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            pasta = raiz / 'video_20261214_120000_123456_segmentos'
            pasta.mkdir()
            (pasta / 'parte_00000000.mp4').write_bytes(b'abc')
            (pasta / 'parte_00000001.partial.mp4').write_bytes(b'x')
            (pasta / 'outro.mp4').write_bytes(b'x')
            audio = raiz / 'audio_20261214_120000_123456.wav'
            audio.write_bytes(b'wav')
            (raiz / 'outro_segmentos').mkdir()
            s, = listar_sessoes(raiz)
            self.assertEqual((s.completas, s.parciais, s.bytes, s.audio), (1, 1, 3, audio))

    def test_sem_pasta(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(listar_sessoes(Path(d) / 'inexistente'), [])

    def test_parcial_sem_video(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'video_20261214_120001_000000_segmentos'
            p.mkdir()
            (p / 'parte_00000000.partial.mp4').write_bytes(b'x')
            s, = listar_sessoes(d)
            self.assertEqual((s.completas, s.parciais, s.audio), (0, 1, None))
