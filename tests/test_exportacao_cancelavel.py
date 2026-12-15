import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from core.editor import recortar
from core.exportacao import executar_cancelavel, ExportacaoCancelada


class CancelamentoTests(unittest.TestCase):
    def test_pre_cancelado(self):
        e = threading.Event()
        e.set()
        with patch('core.exportacao.subprocess.Popen') as abrir:
            with self.assertRaises(ExportacaoCancelada):
                executar_cancelavel(['irrelevante'], 2, e)
            abrir.assert_not_called()

    def test_processo_real_encerrado(self):
        e = threading.Event()
        timer = threading.Timer(.3, e.set)
        timer.start()
        try:
            with self.assertRaises(ExportacaoCancelada):
                executar_cancelavel([sys.executable, '-c', 'import time; time.sleep(30)'], 5, e)
        finally:
            timer.cancel()
            timer.join()

    def test_timeout_real(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            executar_cancelavel([sys.executable, '-c', 'import time; time.sleep(30)'], .2, threading.Event())

    def test_falha_exibe_diagnostico(self):
        with self.assertRaisesRegex(RuntimeError, 'falha simulada'):
            executar_cancelavel([sys.executable, '-c', 'import sys; sys.stderr.write("falha simulada"); sys.exit(2)'], 5, threading.Event())

    def test_cancelamento_antes_publicacao(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'v.mp4'
            q = Path(d) / 'c.mp4'
            p.write_bytes(b'orig')
            e = threading.Event()
            def exportar(cmd, timeout, evento):
                Path(cmd[-1]).write_bytes(b'parcial')
                evento.set()
            with patch('core.editor.shutil.which', return_value='ffmpeg'), \
                 patch('core.editor.duracao_video', return_value=2), \
                 patch('core.editor.executar_cancelavel', side_effect=exportar):
                with self.assertRaises(ExportacaoCancelada):
                    recortar(p, q, 0, 1, cancelamento=e)
            self.assertEqual(list(Path(d).iterdir()), [p])
            self.assertEqual(p.read_bytes(), b'orig')
