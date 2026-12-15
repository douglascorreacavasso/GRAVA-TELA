import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import soundfile as sf
from core import codec
from core.gravador import Gravador


class AjusteAudioTests(unittest.TestCase):
    def test_limites(self):
        for v in (-5001, 5001, True, 1.2, '100'):
            with self.assertRaises(ValueError):
                codec.filtro_audio(v)
        self.assertEqual(codec.filtro_audio(0), 'apad')
        self.assertEqual(codec.filtro_audio(5000), 'adelay=5000:all=1,apad')
        self.assertEqual(codec.filtro_audio(-5000), 'apad,atrim=start=5.000,asetpts=PTS-STARTPTS')

    def test_offset_fixado_por_sessao(self):
        cfg = {'audio_offset_ms': -150}
        g = Gravador(cfg, '.', '.')
        cfg['audio_offset_ms'] = 300
        self.assertEqual(g._audio_offset_ms, -150)

    def test_audio_pausado_em_falha(self):
        from types import SimpleNamespace
        g = Gravador({}, '.', '.')
        g.audio = SimpleNamespace(pausado=False)
        g.gravando = True
        g._interromper('teste')
        self.assertFalse(g.gravando)
        self.assertTrue(g.audio.pausado)

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg ausente')
    def test_mux_real_offset_e_duracao(self):
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            a = raiz / 'audio.wav'
            taxa = 48000
            dados = np.zeros(taxa, np.float32)
            t = np.arange(taxa // 5) / taxa
            dados[taxa//2:taxa//2+len(t)] = .6*np.sin(2*np.pi*440*t)
            sf.write(a, dados, taxa)
            original = a.read_bytes()
            for formato, offset, inicio in [('mp4v', 200, .7), ('mp4v', -200, .3),
                                             ('h264', 200, .7), ('mp4v', -1500, None)]:
                with self.subTest(formato=formato, offset=offset):
                    v = raiz / f'{formato}_{offset}.mp4'
                    w = cv2.VideoWriter(str(v), cv2.VideoWriter_fourcc(*'mp4v'), 10, (64,48))
                    self.assertTrue(w.isOpened())
                    for _ in range(20):
                        w.write(np.zeros((48,64,3), np.uint8))
                    w.release()
                    with patch.object(codec, '_encoders', return_value={'libx264'}):
                        codec.recodificar(str(v), formato, arquivo_audio=str(a), audio_offset_ms=offset)
                    raw = subprocess.check_output(['ffmpeg','-v','error','-i',str(v),'-map','0:a:0',
                                                   '-f','f32le','-ac','1','-ar',str(taxa),'-'])
                    pcm = np.frombuffer(raw,dtype='<f4')
                    self.assertAlmostEqual(len(pcm)/taxa,2,delta=.1)
                    ativos = np.flatnonzero(np.abs(pcm)>.1)
                    if inicio is None:
                        self.assertEqual(len(ativos),0)
                    else:
                        self.assertAlmostEqual(ativos[0]/taxa,inicio,delta=.025)
                    cap = cv2.VideoCapture(str(v))
                    try:
                        self.assertEqual(int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),20)
                    finally:
                        cap.release()
                    self.assertEqual(a.read_bytes(),original)

    def test_fallback_conserva_offset(self):
        with tempfile.TemporaryDirectory() as d:
            v, a = Path(d)/'v.mp4', Path(d)/'a.wav'
            v.write_bytes(b'v'); a.write_bytes(b'a')
            def fake(cmd, **kwargs):
                self.assertIn('adelay=125:all=1,apad',cmd)
                if 'libx264' in cmd:
                    raise OSError('simulado')
                Path(cmd[-1]).write_bytes(b'mux')
            with patch.object(codec, 'tem_ffmpeg',return_value=True), patch.object(codec,'_encoders',return_value={'libx264'}),patch.object(codec.subprocess,'run',side_effect=fake) as run:
                codec.recodificar(str(v),'h264',arquivo_audio=str(a),audio_offset_ms=125)
            self.assertEqual(run.call_count,2)
            self.assertEqual(v.read_bytes(),b'mux')
