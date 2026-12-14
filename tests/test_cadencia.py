import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from core.cadencia import CadenciaCFR, AtrasoExcessivo


class CadenciaTests(unittest.TestCase):
    def test_atraso_preserva_ordem(self):
        c = CadenciaCFR(10)
        saida = []
        c.entregar(np.array([1]), 0, saida.append)
        c.entregar(np.array([2]), .3, saida.append)
        self.assertEqual([int(f[0]) for f in saida], [1, 1, 1, 2])
        self.assertEqual((c.total, c.repetidos), (4, 2))

    def test_adiantado_nao_acelera_video(self):
        c = CadenciaCFR(10)
        saida = []
        for t in (0, .01, .02, .1, .11):
            c.entregar(np.array([1]), t, saida.append)
        self.assertEqual((len(saida), c.repetidos), (2, 0))

    def test_atraso_excessivo_nao_cria_lote(self):
        c = CadenciaCFR(30)
        saida = []
        c.entregar(np.array([1]), 0, saida.append)
        with self.assertRaises(AtrasoExcessivo):
            c.entregar(np.array([2]), 10, saida.append)
        self.assertEqual(len(saida), 1)

    def test_primeiro_frame_tardio(self):
        c = CadenciaCFR(10)
        saida = []
        c.entregar(np.array([3]), .2, saida.append)
        self.assertEqual(len(saida), 3)
        self.assertEqual(c.repetidos, 2)

    def test_contador_apos_falha(self):
        c = CadenciaCFR(10)
        saida = []
        def escrever(f):
            if len(saida) == 2:
                raise OSError('simulado')
            saida.append(f)
        c.entregar(np.array([1]), 0, escrever)
        with self.assertRaises(OSError):
            c.entregar(np.array([2]), .3, escrever)
        self.assertEqual((c.total, c.repetidos), (2, 1))

    def test_video_real_com_captura_lenta(self):
        with tempfile.TemporaryDirectory() as d:
            p = str(Path(d) / 'video.mp4')
            w = cv2.VideoWriter(p, cv2.VideoWriter_fourcc(*'mp4v'), 10, (64, 48))
            self.assertTrue(w.isOpened())
            c = CadenciaCFR(10)
            try:
                for i in range(10):
                    t = i * .2 if i < 9 else 1.9
                    c.entregar(np.full((48, 64, 3), i*20, np.uint8), t, w.write)
            finally:
                w.release()
            cap = cv2.VideoCapture(p)
            try:
                n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                fps = cap.get(cv2.CAP_PROP_FPS)
                self.assertEqual(n, 20)
                self.assertAlmostEqual(n / fps, 2.0)
                self.assertEqual(c.repetidos, 10)
            finally:
                cap.release()
