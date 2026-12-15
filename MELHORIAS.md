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

## Rodada 2 — exportação segura e duração
- Exportações e PNGs usam temporário exclusivo; não sobrescrevem arquivos existentes. Exportações automáticas recebem sufixo numérico em colisões; destino explícito existente é recusado.
- Extração de frame rejeita instante inválido e saída vazia; falhas preservam a entrada.
- Mux preenche áudio curto com silêncio até o fim do vídeo, evitando truncamento pelo `-shortest`.
- Relógio monotônico para duração, pausas e cadência; captura de janela indisponível não muda silenciosamente para tela inteira.
- Compilação OK; 8 testes unitários aprovados (4 novos). Integração FFmpeg: vídeo sintético de 3 s com áudio de 0,5 s preservou 3 s; PNG válido e instante fora do vídeo recusado; duas exportações MKV sem colisão.
- Captura física Windows, sincronização de hardware, recuperação de travamentos e instalador continuam pendentes.

## Rodada 3 — espaço em disco e encerramento de captura local
- Verifica espaço livre nas pastas de temporários e saída antes de iniciar e a cada 2 segundos durante captura local, inclusive pausada. Reserva padrão: 512 MiB (`reserva_disco_mib` no config.json). Se faltar espaço ou a consulta falhar, interrompe a captura e tenta finalizar normalmente.
- Exceção no worker ou erro explícito de escrita encerra a captura; a interface detecta o worker encerrado e chama STOP, exibindo o motivo quando termina. Tamanho menor que 2 pixels é recusado no modo tela.
- Copia o frame antes de aplicar mouse/webcam para evitar acumular sobreposições em frames repetidos.
- Verificação: compilação e 14 testes unitários aprovados (6 novos, com disco e falhas simulados). Não houve captura física, teste visual de interface ou teste com disco realmente cheio.
- A reserva não garante espaço suficiente para recodificar vídeos longos nem recupera MP4 interrompido por queda de energia. Modos remoto e múltiplo não receberam este monitor nesta rodada.

## Rodada 4 — proteção por segmentos e recuperação manual
- Captura local de tela, região e janela usa segmentos MP4 independentes de 30 segundos de vídeo por padrão, quando FFmpeg está instalado. Configuração `segmento_segundos` (0 desativa); sem FFmpeg mantém o escritor anterior e avisa.
- Partes abertas usam extensão `.partial.mp4`; apenas após fechar o escritor são renomeadas para `.mp4` completo. Ao parar normalmente, junta as partes sem recodificar, seguindo depois o fluxo existente de áudio e codecs. Se falhar, preserva os segmentos. Encerramento anormal mantém as partes mesmo quando a junção funciona.
- Recuperação manual após fechar o programa: `python recuperar.py "_temp/video_DATA_segmentos" "gravacoes/recuperado.mp4"`. Recupera vídeo das partes fechadas, sem sobrescrever o destino ou apagar fontes; WAV separado, se existente. A parte aberta pode ser perdida; não há garantia contra falha física de disco ou queda de energia. Não recupere sessão em andamento.
- Corrige acúmulo de webcam sobre frames repetidos de janela e rejeita dimensões inválidas.
- Compilação e 20 testes unitários aprovados (6 novos). OpenCV/FFmpeg reais: 12 frames em três partes; recuperação simulada de interrupção, ignorando parte aberta, obteve 10 frames; finalização normal recuperou 12. Colisão de destino, falha de junção e ausência de FFmpeg também testadas.
- Sem teste físico de captura Windows, queda de energia real, sincronização de áudio de gravação interrompida ou modos remoto e múltiplo segmentados.

## Rodada 5 — central visual de recuperação
- Botão Recuperar na barra superior; inventário de sessões locais com contagem de partes fechadas/parciais, tamanho e WAV associado.
- Recuperação em thread de trabalho com retorno à interface por fila, sem bloquear a janela; destino novo, fontes preservadas e resultado disponível como último arquivo.
- Bloqueia nova gravação e saída durante recuperação na própria instância. Pede confirmação de que outras instâncias estão paradas; não detecta automaticamente processos externos.
- Abertura de arquivos no Linux/macOS por argumentos diretos, sem shell.
- Compilação OK; 23 testes unitários aprovados (3 novos). Integração da interface Tk em display virtual, OpenCV e FFmpeg reais: sessão de 12 frames, última parte simulada como parcial, 10 frames recuperados e fonte preservada; atualização do último arquivo e bloqueio de REC confirmados. Diálogos de confirmação/destino simulados.
- Sem recuperação automática de áudio, teste físico Windows ou mudança nos modos remoto/múltiplo.

## Rodada 6 — recuperação opcional de vídeo e áudio
- Central visual e CLI permitem incluir um WAV existente; opção desmarcada por padrão. FFmpeg integra AAC sem recodificar vídeo, preenchendo áudio curto com silêncio e limitando áudio longo à duração recuperada.
- WAV inválido/ausente não gera saída e não modifica originais; o usuário pode repetir sem áudio. Mantém proteção contra sobrescrita.
- Compilação OK; 27 testes aprovados, incluindo 4 novos com OpenCV, FFmpeg e ffprobe reais: 20 frames em 2 segundos preservados com WAV de 0,3 s e 5 s; WAV inválido e ausente recusados.
- Não foi validada a interface visual nesta rodada nem a captura física Windows. Áudio armazenado em RAM no motor existente ainda pode ser perdido em travamento; não há ajuste de deriva nem compensação de latência de hardware. A opção recupera somente um WAV já existente.

## Rodada 7 — áudio contínuo e memória limitada
- Microfone, sistema e ambos escrevem PCM float32 estéreo em disco por bloco, sincronizando cada fonte aproximadamente a cada 2 segundos. O mix em duas passagens usa blocos de até 16384 frames, mantém normalização global e preenche a fonte mais curta com silêncio. WAV PCM16 (RF64 quando necessário), com publicação sem sobrescrita; PCM removido após sucesso normal, preservado em falhas. Recuperação manual de PCM ignora bytes finais incompletos e preserva as fontes.
- Compilação e 33 testes unitários aprovados (6 novos); teste adicional em subprocesso encerrado por os._exit recuperou 48000 frames PCM com soundfile real. Não houve teste de microfone físico, WASAPI, consumo de RAM medido, queda de energia real ou RF64 de 4 GiB.
- O modo por processo WASAPI permanece inalterado. Modo múltiplo que utiliza CapturaAudio nos modos comuns herda a escrita em disco, mas não recebeu monitor de disco próprio. A recuperação visual ainda não importa PCM diretamente; a conversão para WAV é manual. A mixagem assume início comum e não corrige latência/deriva. O PCM consome cerca de 1,38 GB por hora por fonte, mais o WAV final; fsync não garante sobrevivência a falha física.

## Rodada 8 — recuperação visual integrada de PCM
- Inventário identifica PCM com pelo menos um frame completo e WAV não vazio. A opção Incluir áudio aceita ambos, prioriza WAV e desmarca ao trocar de sessão ou atualizar a lista.
- O worker converte PCM em WAV temporário no volume de destino e integra AAC ao vídeo, sem alterar fontes; limpa o temporário em sucesso ou falha. Mantém recuperação sem áudio e recusa destino existente.
- Compilação OK; 38 testes unitários aprovados (5 novos). OpenCV/FFmpeg/ffprobe reais: recuperação de 20 frames em 2 s com PCM de 0,1 s, faixa AAC de 2 s e fontes intactas. Teste Tk em display virtual: seleção, desmarcação ao trocar sessão, recuperação e callback confirmados; diálogos simulados.
- Sem captura física Windows, ajuste de deriva/latência, recuperação de sessão ativa ou PCM de áudio por processo WASAPI. A conversão requer espaço adicional no volume de destino. Não há detecção automática de outras instâncias.

## Rodada 9 — telemetria de desempenho local
- Contador de frames entregues ao VideoWriter nos modos tela, região e janela, reiniciado em cada sessão; painel mostra FPS medido versus alvo, CPU do processo, RAM residente e espaço livre no volume temporário.
- Amostragem a cada segundo; métricas indisponíveis são representadas por `--`. FPS fica indisponível durante pausa e na primeira amostra de uma sessão. psutil é usado para RAM, com funcionamento degradado quando ausente.
- Compilação OK; 42 testes unitários aprovados (4 novos). Interface Tk em display virtual testada com contador simulado de 20 frames em 1 s, alvo 30, CPU/RAM/disco coletados no ambiente real.
- Não mede GPU, subprocessos FFmpeg nem FPS remoto/múltiplo; não verifica persistência física dos frames ou corrige deriva de áudio. Sem teste físico Windows ou benchmark de gravação longa. Ambientes virtuais antigos podem exigir instalação manual de psutil.

## Rodada 10 — GPU e diagnóstico de duração
- Telemetria NVIDIA por `nvidia-smi`, com VRAM, uso global, suporte a múltiplas placas, consulta assíncrona, timeout e intervalo de repetição; falhas não travam a interface e limpam a métrica.
- Desvio estimado entre tempo ativo e duração nominal dos frames entregues; não é medição de sincronia A/V. Sem FPS válido ou durante pausa, mostra indisponível.
- Compilação OK; 48 testes unitários executados e aprovados (6 novos). Consultas NVIDIA simuladas; sem GPU NVIDIA acessível no ambiente. Não houve validação visual, captura física Windows, medição AMD/Intel nem correção automática de deriva.

## Rodada 11 — compensação de cadência local
- Motor CFR usa tempo ativo monotônico, desconsiderando pausas; repete a imagem anterior para preencher slots atrasados e ignora entregas adiantadas. Limite de compensação: 2 segundos ou 120 frames por entrega, o menor valor. Atraso maior interrompe a captura para finalização; não cria um lote ilimitado. Contadores incluem apenas chamadas de escrita concluídas sem exceção, não confirmação física do arquivo.
- Painel apresenta frames repetidos especificamente para compensação. Atualiza dados de pausa antes da notificação e revalida o estado após a captura, antes de escrever.
- Compilação OK; 54 testes unitários aprovados (6 novos). OpenCV real: 10 imagens em uma linha do tempo sintética de 2 s a 10 FPS produziram 20 frames e duração de 2 s; 10 frames compensados. Testados atraso excessivo, entregas antecipadas, atraso inicial e falha de escrita.
- Não houve teste físico Windows, teste visual desta rodada, medição de latência/deriva A/V ou captura remota/múltipla com esta cadência. Imagens repetidas não recuperam movimento perdido e uma sessão muito lenta pode ser interrompida. A duração final pode diferir nos limites de início/fim e na finalização.

## Rodada 12 — ajuste manual de latência A/V
- Configuração local de offset de áudio em milissegundos (-5000 a +5000, padrão zero), com validação e valor fixado por sessão. FFmpeg insere silêncio no início para atraso positivo ou corta o início para avanço negativo, mantendo duração do vídeo; fallback de mux aplica o mesmo filtro. O WAV original é preservado.
- Suspende a coleta de áudio ao solicitar STOP ou interromper a captura local por falha, antes da espera pelo worker de vídeo.
- Compilação OK; 59 testes unitários aprovados (5 novos). Teste real de mux com OpenCV e FFmpeg: 4 combinações, incluindo H.264, avanço maior que a duração do áudio e fallback simulado; deslocamento medido em PCM decodificado, 20 frames e duração de 2 s preservados. Teste de mux verifica fontes WAV inalteradas.
- Sem teste visual desta rodada, captura física Windows, calibração automática de latência ou deriva; ajuste limitado à finalização local normal e dependente de FFmpeg. A opção não altera recuperação ou gravações remotas/múltiplas.

## Rodada 13 — biblioteca local de gravações
- Nova janela Biblioteca com busca por nome, ordenação por data de modificação, tamanho, miniatura, duração e resolução. Consulta apenas a pasta de saída; ignora arquivos vazios, links simbólicos e padrões temporários conhecidos. Metadados e miniatura da seleção são processados em thread de trabalho, com timeout de 8 s por ferramenta e somente uma consulta ativa. A lista permanece disponível sem FFmpeg/ffprobe.
- Abertura no player padrão do sistema e seleção de arquivos antigos para as ações do painel principal. Verifica tamanho/data antes da ação; não altera ou exclui os originais. Bloqueia REC na instância enquanto a biblioteca está aberta.
- Compilação OK; 65 testes unitários executados e aprovados (6 novos). Teste de prévia real com OpenCV, FFmpeg e ffprobe: vídeo de 20 frames, 2 s, 160 × 90, miniatura 320 × 180, arquivo original inalterado. Teste Tk em display virtual com duas gravações sintéticas: busca, miniatura, metadados, bloqueio de REC e seleção no painel aprovados. Print real em docs/biblioteca-v13.png. Durante o teste visual foi corrigido o corte dos botões inferiores.
- Sem player embutido, indexação de subpastas, exclusão de arquivos, teste físico Windows ou calibração automática da sincronização. A biblioteca não garante detectar gravações em curso em outras instâncias. A leitura de diretório é síncrona; pastas com quantidade muito grande de arquivos podem demorar.

## Rodada 14 — editor de cortes não destrutivo
- Editor integrado à biblioteca: início/fim em segundos, vírgula decimal, áudio opcional, exportação em novo MP4 H.264/AAC em thread de trabalho. Valida duração, intervalo, formato e destino, preserva o original e não sobrescreve arquivos. Limpa temporários em falhas. Fechamento protegido durante exportação; biblioteca atualizada e resultado enviado ao painel principal.
- Metadados da biblioteca preferem duração da faixa de vídeo, com fallback para duração do contêiner. Editor mantém o tema escuro/ciano.
- Compilação OK; 69 testes unitários aprovados (4 novos). FFmpeg real: vídeo de 3 s a 20 FPS, recorte de 0,5 a 2 s produziu 30 frames em 1,5 s, com e sem áudio; originais preservados. Validação de intervalos, colisões e limpeza após falha simulada aprovadas. Interface Tk em display virtual: abertura, entrada decimal com vírgula, exportação, bloqueio do fechamento durante trabalho e retorno à biblioteca aprovados. Diálogo de destino simulado.
- Sem teste físico Windows; não há player embutido, edição multifaixa, arraste de linha do tempo ou cancelamento de exportação. Requer FFmpeg/ffprobe/libx264; recodificação pode demorar, com timeout de uma hora. Mantém somente a primeira faixa de áudio se selecionada.

## Rodada 15 — linha do tempo visual no editor
- Controle de posição com prévia PNG real e botões Marcar início/fim; mantém edição numérica e exportação não destrutiva. Uma consulta FFmpeg ativa por editor, timeout de 8 s, descarte de resultados antigos e fila limitada à última posição desejada. Prévia aproximada, com busca até 0,25 s antes do fim; marcação mantém a posição selecionada.
- Compilação OK; 72 testes unitários aprovados (3 novos). Teste visual em display virtual Linux com vídeo sintético: busca rápida, marcação de 1,25 a 3 s, exportação real de 1,75 s e proteção de fechamento durante a exportação. Corrigida a precisão do controle durante o teste. Diálogo de destino simulado. Sem player contínuo, áudio na prévia, linha do tempo multifaixa ou validação física Windows.

## Rodada 16 — cancelamento seguro de exportações
- Botão Cancelar exportação e indicador animado de atividade no editor. FFmpeg executado em worker cancelável, com sondagem de estado a cada 200 ms, timeout de uma hora, encerramento e espera pelo processo antes da limpeza de temporários. Diagnóstico de erro limitado aos últimos 4096 bytes. Verifica cancelamento antes de publicar; se a publicação já tiver começado, pode concluir normalmente. A sondagem de metadados pode levar até 15 s para retornar.
- Compilação OK; 77 testes unitários aprovados (5 novos). Teste Tk em display virtual com FFmpeg real em velocidade reduzida para simular exportação longa: cancelamento, ausência de destino e temporários, bloqueio de fechamento, nova exportação de 3 s e original inalterado confirmados. Diálogo de destino simulado. Sem validação física Windows, percentual real de progresso ou alteração no motor de gravação.

## Rodada 17 — progresso mensurável de exportação
- Barra determinada e porcentagem baseada em out_time_us do FFmpeg, com parser incremental, monotônico e tolerante a linhas incompletas. Limite de 99% até validar e publicar. Diagnóstico de falhas lê somente os últimos 4096 bytes do log; cancelamento e limpeza preservados.
- Compilação OK; 81 testes unitários aprovados (4 novos). Teste visual em display virtual Linux: exportação real de trecho de 6 s, com FFmpeg deliberadamente limitado à velocidade de leitura, captura da interface em 26%, confirmação de 100% após publicação e original byte a byte intacto. Diálogo de destino simulado. Sem validação física Windows, ETA ou player integrado.

## Rodada 18 — união sequencial de vídeos
- Nova janela na Biblioteca: seleção, reordenação, remoção e união de 2 a 12 vídeos. Normalização para 720p/30 FPS, H.264, AAC estéreo opcional e silêncio para trechos sem áudio. Progresso, cancelamento, validação de duração e publicação não destrutiva. Sem transições ou múltiplas faixas.
- 85 testes unitários aprovados (4 novos), compilação OK. FFmpeg/FFprobe/OpenCV reais: clipes sintéticos de 15 e 24 FPS, paisagem e retrato, com e sem áudio; 2 s de saída, ordem de imagens e silêncio verificados, originais intactos. Interface Tk em display virtual Linux: seleção e ordenação, bloqueio de fechamento, exportação e atualização da biblioteca aprovados; diálogos de arquivo simulados. Sem teste físico Windows, cancelamento durante união real ou validação de vídeos HDR/VFR complexos.
