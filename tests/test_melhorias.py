import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from core import codec, gravador, remoto_agente


class Melhorias(unittest.TestCase):
    def test_webcam_extremos(self):
        g = gravador.Gravador.__new__(gravador.Gravador)
        g._lock_webcam = threading.Lock()
        for h, w in [(1, 1), (10, 90), (90, 10), (128, 128)]:
            for ch, cw in [(1, 200), (200, 1), (90, 120)]:
                for escala in (0, .2, 1, 3):
                    g.cfg = {"webcam_escala": escala}
                    g._frame_webcam = np.zeros((ch, cw, 3), np.uint8)
                    frame = np.zeros((h, w, 3), np.uint8)
                    self.assertEqual(g._compor_webcam(frame).shape, frame.shape)

    def test_fallback_encoder(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'video.mp4'
            p.write_bytes(b'original')
            calls = []
            def fake(cmd, **kwargs):
                calls.append(cmd)
                if 'h264_nvenc' in cmd:
                    raise OSError('GPU indisponivel')
                Path(cmd[-1]).write_bytes(b'novo')
            with patch.object(codec, 'tem_ffmpeg', return_value=True), patch.object(codec, '_encoders', return_value={'h264_nvenc', 'libx264'}), patch.object(codec.subprocess, 'run', side_effect=fake):
                self.assertEqual(codec.recodificar(str(p)), str(p))
            self.assertEqual(p.read_bytes(), b'novo')
            self.assertEqual(len(calls), 2)

    def test_original_preservado(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'video.mp4'
            p.write_bytes(b'original')
            with patch.object(codec, 'tem_ffmpeg', return_value=True), patch.object(codec, '_encoders', return_value={'libx264'}), patch.object(codec.subprocess, 'run', side_effect=OSError('falha')):
                self.assertEqual(codec.recodificar(str(p)), str(p))
            self.assertEqual(p.read_bytes(), b'original')

    def test_senha_remota_fraca(self):
        for senha in ('', 'muda_essa_senha', 'curta'):
            with self.assertRaises(ValueError):
                remoto_agente.servir(50007, senha, 15, 80, 1)

if __name__ == '__main__':
    unittest.main()
