import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.editor import recortar, validar_intervalo, duracao_video


class EditorTests(unittest.TestCase):
    def test_intervalos(self):
        self.assertEqual(validar_intervalo('0.5', '1.5', 2), (.5, 1.5))
        for a, b in [(-1, 1), (1, 1), (1, 3), (0, .01), ('nan', 1), (0, 'inf')]:
            with self.subTest(a=a,b=b), self.assertRaises(ValueError):
                validar_intervalo(a, b, 2)

    def test_destino_existente(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'v.mp4'; p.write_bytes(b'orig')
            q = Path(d)/'c.mp4'; q.write_bytes(b'existente')
            with self.assertRaises(FileExistsError):
                recortar(p, q, 0, 1)
            self.assertEqual(q.read_bytes(), b'existente')
            with self.assertRaises(FileExistsError):
                recortar(p, p, 0, 1)
            self.assertEqual(p.read_bytes(), b'orig')

    def test_falha_limpa_temporario(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'v.mp4'; p.write_bytes(b'orig')
            q = Path(d)/'c.mp4'
            with patch('core.editor.shutil.which', return_value='ffmpeg'), \
                 patch('core.editor.duracao_video', return_value=2), \
                 patch('core.editor._run', side_effect=OSError('simulado')):
                with self.assertRaises(OSError):
                    recortar(p, q, 0, 1)
            self.assertEqual(list(Path(d).iterdir()), [p])
            self.assertEqual(p.read_bytes(), b'orig')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg/ffprobe ausentes')
    def test_corte_real_com_e_sem_audio(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'v.mp4'
            subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',
                'testsrc2=size=160x90:rate=20:duration=3','-f','lavfi','-i',
                'sine=frequency=440:duration=3','-c:v','libx264','-c:a','aac',str(p)], check=True)
            original = p.read_bytes()
            for audio in (True, False):
                q = Path(d)/f'c_{audio}.mp4'
                self.assertEqual(recortar(p,q,.5,2,audio),str(q))
                self.assertAlmostEqual(duracao_video(q),1.5,delta=.06)
                meta = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(q)]))
                self.assertEqual(sum(s['codec_type']=='audio' for s in meta['streams']),int(audio))
                v, = [s for s in meta['streams'] if s['codec_type']=='video']
                self.assertEqual(int(v['nb_frames']),30)
                self.assertEqual(p.read_bytes(), original)
