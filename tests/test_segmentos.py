import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from core.segmentos import EscritorSegmentado, juntar, partes_concluidas


def fabrica(caminho, codec, fps, tamanho):
    return cv2.VideoWriter(caminho, cv2.VideoWriter_fourcc(*codec), fps, tamanho)


class SegmentosTests(unittest.TestCase):
    def test_rotacao_e_parcial(self):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d) / 'sessao'
            w = EscritorSegmentado(pasta, fabrica, 5, (64, 48), 1)
            self.assertTrue(w.isOpened())
            try:
                for i in range(12):
                    w.write(np.full((48, 64, 3), i * 10, np.uint8))
                self.assertEqual(len(partes_concluidas(pasta)), 2)
                self.assertTrue(w.parcial.exists())
            finally:
                w.release()
            self.assertEqual(len(partes_concluidas(pasta)), 3)
            self.assertFalse(w.parcial.exists())

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg ausente')
    def test_recuperacao_real_sem_parcial(self):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d) / 'sessao'
            w = EscritorSegmentado(pasta, fabrica, 5, (64, 48), 1)
            for i in range(12):
                w.write(np.full((48, 64, 3), i * 10, np.uint8))
            w.release()
            # Simula encerramento abrupto: ultimo arquivo ficou parcial.
            w.completa.rename(w.parcial)
            destino = Path(d) / 'recuperado.mp4'
            juntar(pasta, destino)
            cap = cv2.VideoCapture(str(destino))
            frames = 0
            try:
                while cap.read()[0]:
                    frames += 1
            finally:
                cap.release()
            self.assertEqual(frames, 10)
            self.assertTrue(w.parcial.exists())
            self.assertEqual(len(partes_concluidas(pasta)), 2)
            with self.assertRaises(FileExistsError):
                juntar(pasta, destino)

    def test_falha_preserva_partes(self):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d) / 'sessao'
            pasta.mkdir()
            parte = pasta / 'parte_00000000.mp4'
            parte.write_bytes(b'original')
            destino = Path(d) / 'saida.mp4'
            with patch('core.segmentos.shutil.which', return_value='ffmpeg'), \
                    patch('core.segmentos.subprocess.run', side_effect=OSError('simulado')):
                with self.assertRaises(OSError):
                    juntar(pasta, destino)
            self.assertEqual(parte.read_bytes(), b'original')
            self.assertFalse(destino.exists())
            self.assertEqual(list(pasta.iterdir()), [parte])

    def test_sem_partes_fechadas(self):
        with tempfile.TemporaryDirectory() as d:
            pasta = Path(d)
            (pasta / 'parte_00000000.partial.mp4').write_bytes(b'parcial')
            with self.assertRaises(ValueError):
                juntar(pasta, pasta / 'saida.mp4')

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg ausente')
    def test_finalizacao_motor_local(self):
        from core.gravador import Gravador
        with tempfile.TemporaryDirectory() as d:
            g = Gravador({'segmento_segundos': 1, 'formato_video': 'mp4v'}, d, d)
            g._arq_video = str(Path(d) / 'video_teste.mp4')
            g.arquivo_final = str(Path(d) / 'final.mp4')
            w = g._abrir_writer(5, 64, 48)
            for i in range(12):
                w.write(np.full((48, 64, 3), i * 10, np.uint8))
            w.release()
            self.assertEqual(g._finalizar(), g.arquivo_final)
            self.assertFalse(Path(g._pasta_segmentos).exists())
            cap = cv2.VideoCapture(g.arquivo_final)
            try:
                self.assertEqual(int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), 12)
            finally:
                cap.release()

    def test_fallback_sem_ffmpeg(self):
        from core.gravador import Gravador
        with tempfile.TemporaryDirectory() as d:
            g = Gravador({'segmento_segundos': 30}, d, d)
            g._arq_video = str(Path(d) / 'video_teste.mp4')
            with patch('core.gravador.tem_ffmpeg', return_value=False):
                w = g._abrir_writer(5, 64, 48)
            try:
                self.assertTrue(w.isOpened())
                self.assertIsNone(g._pasta_segmentos)
            finally:
                w.release()
