import tempfile
import shutil
import subprocess
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import cv2
from core.audio_disco import caminho_fonte
from core.recuperacao import listar_sessoes, recuperar_sessao
from core.segmentos import EscritorSegmentado


class RecuperacaoPCMTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raiz = Path(temp.name)
        self.pasta = self.raiz / 'video_20261214_120000_123456_segmentos'
        self.base = self.raiz / 'audio_20261214_120000_123456.wav'
        self.pcm = caminho_fonte(self.base, 'mic')
        self.pcm.write_bytes(np.full((4800, 2), .25, dtype='<f4').tobytes())
        self.destino = self.raiz / 'recuperado.mp4'

    def test_inventario_pcm_e_preferencia_wav(self):
        self.pasta.mkdir()
        caminho_fonte(self.base, 'sis').write_bytes(b'x')
        s, = listar_sessoes(self.raiz)
        self.assertEqual((s.tipo_audio, s.base_pcm, s.fontes_pcm), ('PCM', self.base, (self.pcm,)))
        self.base.write_bytes(b'wav')
        s, = listar_sessoes(self.raiz)
        self.assertEqual(s.tipo_audio, 'WAV')

    def test_audio_desmarcado(self):
        self.pasta.mkdir()
        s, = listar_sessoes(self.raiz)
        with patch('core.recuperacao.juntar', return_value='ok') as j, patch('core.recuperacao.recuperar_audio') as a:
            self.assertEqual(recuperar_sessao(s, self.destino), 'ok')
            j.assert_called_once_with(self.pasta, self.destino)
            a.assert_not_called()

    def test_falha_preserva_pcm_e_limpa_temporario(self):
        self.pasta.mkdir()
        s, = listar_sessoes(self.raiz)
        original = self.pcm.read_bytes()
        with patch('core.recuperacao.juntar', side_effect=OSError('simulado')):
            with self.assertRaises(OSError):
                recuperar_sessao(s, self.destino, True)
        self.assertEqual(self.pcm.read_bytes(), original)
        self.assertFalse(self.destino.exists())
        self.assertFalse(list(self.raiz.glob('grava_audio_*')))

    def test_colisao_preserva_destino(self):
        self.pasta.mkdir()
        s, = listar_sessoes(self.raiz)
        self.destino.write_bytes(b'anterior')
        with self.assertRaises(FileExistsError):
            recuperar_sessao(s, self.destino, True)
        self.assertEqual(self.destino.read_bytes(), b'anterior')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg/ffprobe ausentes')
    def test_recuperacao_pcm_real(self):
        def fabrica(path, codec, fps, tamanho):
            return cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*codec), fps, tamanho)
        w = EscritorSegmentado(self.pasta, fabrica, 10, (64, 48), 1)
        self.assertTrue(w.isOpened())
        try:
            for i in range(20):
                w.write(np.full((48, 64, 3), i*10, np.uint8))
        finally:
            w.release()
        original = self.pcm.read_bytes()
        partes = {p.name: p.read_bytes() for p in self.pasta.iterdir()}
        s, = listar_sessoes(self.raiz)
        recuperar_sessao(s, self.destino, True)
        meta = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(self.destino)]))
        v, = [x for x in meta['streams'] if x['codec_type'] == 'video']
        a, = [x for x in meta['streams'] if x['codec_type'] == 'audio']
        self.assertEqual(int(v['nb_frames']), 20)
        self.assertAlmostEqual(float(a['duration']), 2, delta=.15)
        self.assertEqual(self.pcm.read_bytes(), original)
        self.assertEqual({p.name: p.read_bytes() for p in self.pasta.iterdir()}, partes)
        self.assertFalse(list(self.raiz.glob('grava_audio_*')))
