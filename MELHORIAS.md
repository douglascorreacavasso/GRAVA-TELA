# Rodada 1 — importação e estabilidade (14/12/2026)

- Fonte: GravadorPro.rar, com 4.311 entradas. Importação do código-fonte, manual, lançadores e testes originais. Não publicar perfis de navegador, configurações pessoais, gravações, temporários, venv ou bytecode.
- FFmpeg: tenta todos os encoders disponíveis na ordem original de preferência; mantém o MP4 original até que uma saída não vazia possa substituí-lo atomicamente. Adiciona faststart nas recodificações.
- Webcam: limita o overlay ao tamanho real do frame, preservando proporção inclusive em regiões muito pequenas.
- Arquivos: nomes com microssegundos; WAV original preservado como faixa de recuperação em gravações locais e múltiplas. Pode aumentar o uso de disco; os WAVs podem ser removidos manualmente após conferir o MP4.
- Interface: bloqueia novo REC/STOP enquanto finaliza; permite repetir STOP se a captura ainda não encerrou; atualiza o último arquivo remoto.
- Agente remoto: rejeita senha padrão/fraca, exige senha de 12 caracteres e avisa sobre consentimento e rede confiável; mantém protocolo original, sem criptografia. Não exponha à internet.

## Verificação executada
- `python -m compileall -q main.py core tests`: OK.
- `python -m unittest discover -s tests -p 'test_*.py' -v`: 4 testes aprovados, incluindo 48 combinações de webcam e falhas de encoder simuladas.
- Teste de integração com FFmpeg: 30 frames sintéticos recodificados de MP4V para H.264. NVENC e QSV falharam no ambiente; libx264 completou. ffprobe confirmou H.264 e 30 frames.

Não foi executada a bateria completa de estresse original. Captura de tela real, WASAPI/DXGI, webcam física, atalhos globais, janela remota e instalação no Windows ainda exigem validação em máquina Windows. Sem alegação de teste visual ou instalador executável novo. As funcionalidades originais foram preservadas no código, não certificadas por teste de ponta a ponta.
