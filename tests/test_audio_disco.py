import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf
from core.audio_disco import AudioDisco, caminho_fonte, recuperar_audio


class AudioDiscoTests(unittest.TestCase):
    def test_stream_e_mix(self):
        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / 'audio.wav'
            a = AudioDisco(wav)
            for _ in range(100):
                a.escrever('mic', np.full((1024, 2), .25, np.float32))
            a.escrever('sis', np.full((1024, 2), .25, np.float32))
            self.assertEqual(caminho_fonte(wav, 'mic').stat().st_size, 100*1024*8)
            self.assertEqual(a.salvar(), str(wav))
            dados, taxa = sf.read(wav)
            self.assertEqual((len(dados), taxa), (102400, 48000))
            np.testing.assert_allclose(dados[:1024], .5, atol=.0001)
            np.testing.assert_allclose(dados[1024:], .25, atol=.0001)
            self.assertFalse(caminho_fonte(wav, 'mic').exists())

    def test_recupera_parcial(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / 'audio.wav'
            p = caminho_fonte(base, 'mic')
            p.write_bytes(np.full((100, 2), .5, dtype='<f4').tobytes() + b'xxx')
            destino = Path(d) / 'rec.wav'
            original = p.read_bytes()
            recuperar_audio(base, destino)
            self.assertEqual(sf.info(destino).frames, 100)
            self.assertEqual(p.read_bytes(), original)
            with self.assertRaises(FileExistsError):
                recuperar_audio(base, destino)

    def test_normalizacao(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / 'audio.wav'
            a = AudioDisco(base)
            a.escrever('mic', np.ones((10, 2)))
            a.escrever('sis', np.ones((10, 2)))
            a.salvar()
            dados, _ = sf.read(base)
            np.testing.assert_allclose(dados, .97, atol=.0001)

    def test_falha_preserva(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / 'audio.wav'
            a = AudioDisco(base)
            a.escrever('mic', np.ones((10, 2)))
            with patch('core.audio_disco.sf.SoundFile', side_effect=OSError('simulado')):
                with self.assertRaises(OSError):
                    a.salvar()
            self.assertTrue(caminho_fonte(base, 'mic').exists())
            self.assertFalse(base.exists())

    def test_sem_fontes(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(AudioDisco(Path(d) / 'audio.wav').salvar())

    def test_captura_audio_salva_disco(self):
        from core.audio import CapturaAudio
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / 'audio.wav'
            cap = CapturaAudio(arquivo=base)
            cap._disco.escrever('mic', np.zeros((100, 2)))
            self.assertEqual(cap.parar(), str(base))
            self.assertEqual(sf.info(base).frames, 100)
