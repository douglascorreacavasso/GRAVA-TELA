import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core import codec, gravador


class Exportacao(unittest.TestCase):
    def test_conversao_preserva_existentes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'v.mp4'
            p.write_bytes(b'original')
            existente = p.with_name('v_conv.mp4')
            existente.write_bytes(b'anterior')
            def fake(cmd, **kwargs):
                Path(cmd[-1]).write_bytes(b'novo')
            with patch.object(codec, 'tem_ffmpeg', return_value=True), patch.object(codec.subprocess, 'run', side_effect=fake), patch.object(codec, '_encoders', return_value=set()):
                self.assertEqual(codec.converter_video(str(p), 'mp4', str(p)), str(p))
                novo = codec.converter_video(str(p), 'mp4')
                outro = codec.converter_video(str(p), 'mp4')
            self.assertEqual(p.read_bytes(), b'original')
            self.assertEqual(existente.read_bytes(), b'anterior')
            self.assertNotEqual(novo, outro)
            self.assertEqual(Path(novo).read_bytes(), b'novo')
            self.assertFalse(list(Path(d).glob('.gravapro-*')))

    def test_frame_vazio_e_instante_invalido(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'v.mp4'
            p.write_bytes(b'original')
            with patch.object(codec, 'tem_ffmpeg', return_value=True), patch.object(codec.subprocess, 'run') as run:
                for segundo in (-1, float('nan'), float('inf'), 'x', 999):
                    self.assertIsNone(codec.extrair_frame(str(p), segundo))
                self.assertEqual(run.call_count, 1)
            self.assertEqual(list(Path(d).iterdir()), [p])

    def test_janela_indisponivel_nao_muda_alvo(self):
        cfg = {'alvo': 'janela'}
        with patch.object(gravador, 'CapturaJanela', None), patch.object(gravador, 'cv2', object()), patch.object(gravador, 'np', object()):
            g = gravador.Gravador(cfg, '.', '.')
            g.iniciar()
            self.assertFalse(g.gravando)
            self.assertEqual(cfg['alvo'], 'janela')

    def test_mux_nao_encurta_video_por_audio_curto(self):
        with tempfile.TemporaryDirectory() as d:
            video, audio = Path(d)/'v.mp4', Path(d)/'a.wav'
            video.write_bytes(b'v'); audio.write_bytes(b'a')
            def fake(cmd, **kwargs):
                self.assertIn('apad', cmd)
                self.assertIn('-shortest', cmd)
                Path(cmd[-1]).write_bytes(b'mux')
            with patch.object(codec, 'tem_ffmpeg', return_value=True), patch.object(codec.subprocess, 'run', side_effect=fake):
                codec.recodificar(str(video), 'mp4v', arquivo_audio=str(audio))
            self.assertEqual(video.read_bytes(), b'mux')

if __name__ == '__main__':
    unittest.main()
