# GRAVA-TELA — GravadorPro

Aplicativo desktop de captura de tela, região, janela, webcam e áudio. O projeto mantém a interface original e os módulos de gravação, validação, exportação, legendas e captura múltipla.

## Executar
- Windows: `iniciar.bat`.
- Linux: `bash iniciar.sh` (recursos específicos do Windows não estão disponíveis).
- Manual completo: [LEIA-ME.md](LEIA-ME.md).

Grave somente conteúdo e dispositivos que você está autorizado a capturar. O agente remoto original não tem criptografia; utilize somente rede privada confiável/VPN, com consentimento e senha exclusiva de pelo menos 12 caracteres.

```mermaid
flowchart TD
  A[Interface desktop] --> B[Seleção de modo]
  B --> C[Tela / região / janela]
  B --> D[Múltiplas janelas]
  B --> E[Remoto autorizado]
  C --> F[Captura de vídeo e áudio]
  D --> F
  E --> G[Recepção de frames]
  F --> H[Validação e arquivo temporário]
  G --> I[MP4]
  H --> J[Finalização e codecs]
  J --> I
  I --> K[Relatório / exportação / legendas]
```

Perfis de navegador, configurações pessoais, gravações, temporários e dependências instaladas são locais e não devem ser publicados.

## Recuperar uma gravação interrompida (V4)
Com FFmpeg instalado, a captura local guarda partes independentes em `_temp/video_..._segmentos` (30 segundos de vídeo por parte). Após fechar o programa, execute:

```sh
python recuperar.py "_temp/video_DATA_segmentos" "gravacoes/recuperado.mp4"
```

Use o Python do ambiente instalado pelo inicializador. O utilitário recupera somente partes fechadas; não apaga as originais nem sobrescreve o destino. O áudio WAV, se existir, permanece separado. A última parte aberta pode ser perdida. Sem FFmpeg, a gravação funciona sem esta proteção. Para desativar, defina `segmento_segundos` como 0 no `config.json` com o programa fechado.

## Central de recuperação (V5)
Na barra superior, clique em **Recuperar** com a gravação parada. A central lista sessões locais, partes fechadas e parciais, tamanho e WAV associado. Escolha uma sessão e um novo MP4. Feche outras instâncias antes de recuperar. O vídeo recuperado aparece como último arquivo; o áudio permanece separado. Os arquivos de origem não são apagados.

## Recuperação com áudio (V6)
Na central **Recuperar**, marque **Incluir WAV** se houver um arquivo associado. O MP4 usa AAC, completa áudio curto com silêncio e corta áudio longo ao fim do vídeo. Se o WAV falhar, desmarque e recupere só o vídeo. Também disponível via `python recuperar.py PASTA SAIDA.mp4 --audio ARQUIVO.wav`. A opção inicia desmarcada para evitar inclusão involuntária. A sincronização assume início comum; confira o resultado. O áudio original só é gravado em WAV no encerramento normal pelo motor atual: uma queda abrupta pode deixar apenas vídeo recuperável.

## Áudio contínuo em disco (V7)
Microfone, sistema e modo ambos escrevem PCM estéreo float32 a 48 kHz em arquivos `.f32` na pasta temporária, sem acumular toda a sessão em RAM. A finalização produz WAV com mixagem em blocos e normalização de pico; uma fonte mais curta é completada com silêncio. Após interrupção e com todas as instâncias fechadas, use o Python do ambiente instalado:

```sh
python -m core.audio_disco "_temp/audio_DATA.wav" "gravacoes/audio_recuperado.wav"
```

A base é o nome do WAV que seria gerado, mesmo se não existir; a ferramenta encontra `.mic.f32` e `.sis.f32` correspondentes. Depois use o WAV recuperado com `recuperar.py --audio`. A recuperação não altera fontes. Consumo PCM: cerca de 1,38 GB/h por fonte, além do WAV final. O modo de áudio por processo WASAPI ainda usa o motor anterior. Não há compensação de latência ou deriva de hardware.

## Recuperação visual de PCM (V8)
Na central **Recuperar**, a coluna Áudio indica WAV, PCM ou Não. Marque **Incluir áudio** para combinar o vídeo recuperável com a faixa existente. Se não houver WAV, o PCM é convertido automaticamente em WAV temporário, integrado ao MP4 e o temporário é removido. O WAV existente tem prioridade. A seleção de outra sessão desmarca a opção. As fontes originais são preservadas. Feche outras instâncias antes de recuperar; a conversão precisa de espaço adicional no destino. A sincronização continua assumindo início comum.

## Monitor de desempenho (V9)
A tela principal mostra CPU do processo Python (100% equivale a um núcleo lógico), RAM residente via psutil, espaço livre do volume temporário e FPS de frames entregues ao escritor local, comparado ao FPS configurado. O contador inclui frames repetidos e não confirma a escrita física de cada frame. Não mede FFmpeg externo, GPU, FPS remoto ou multi. A amostragem é de aproximadamente um segundo; na pausa não apresenta FPS. Se RAM aparecer como `--`, instale `psutil` no ambiente virtual (`python -m pip install psutil`). O monitor é diagnóstico, não corrige sincronização.

## GPU e diagnóstico de duração (V10)
O painel consulta `nvidia-smi` quando disponível, em uma thread de trabalho, e mostra uso global da GPU NVIDIA e VRAM (até duas placas, com contagem das demais). Sem ferramenta ou driver compatível, mostra `--`. A consulta tem timeout de 3 s e intervalo de 3 s após sucesso ou 30 s após falha. O desvio estimado compara o tempo ativo da sessão com frames entregues divididos pelo FPS configurado; positivo indica vídeo potencialmente mais curto. Não mede sincronização do áudio nem corrige automaticamente o vídeo.

## Compensação de cadência (V11)
Na captura local, o relógio ativo define os slots de vídeo CFR. Se a captura atrasar, o último frame é repetido para preencher os slots perdidos; se chegar cedo demais, o frame extra não é escrito. O primeiro frame pode preencher um atraso inicial curto. A compensação é limitada a 2 segundos ou 120 frames por entrega (o menor valor); atraso maior interrompe a sessão para finalização segura. O painel mostra o total de frames repetidos pela compensação. Não há interpolação nem correção de latência/deriva de áudio de hardware.

## Ajuste manual de sincronia (V12)
Em **Configurações**, use **Ajuste audio local (ms)**: `+200` atrasa o áudio em 200 ms; `-200` adianta em 200 ms. O intervalo é de -5000 a +5000 ms; zero mantém o comportamento anterior. O ajuste é fixado ao iniciar uma nova captura local e aplicado na finalização com FFmpeg, inclusive no fallback sem recodificação do vídeo. A duração do vídeo é preservada e o WAV original não sofre alteração. O ajuste não se aplica à recuperação, remoto ou multi; não é calibração automática de hardware nem correção de deriva ao longo da sessão.

## Biblioteca de gravações (V13)
Clique em **Biblioteca** na barra superior com a gravação parada. A lista consulta os vídeos da pasta de saída, do mais recente ao mais antigo, permite buscar pelo nome e apresenta tamanho e data de modificação. Selecione um item para obter uma miniatura, duração e resolução por FFmpeg/ffprobe. Use **Reproduzir no player do sistema** ou **Usar no painel principal** para converter, legendar ou abrir um vídeo antigo. Não move nem apaga arquivos. A busca é limitada à pasta de saída (sem subpastas); arquivos externos não aparecem automaticamente. A reprodução usa o player instalado no computador, não um player embutido.

![Captura real da biblioteca em ambiente Linux virtual, com vídeo sintético de teste](docs/biblioteca-v13.png)

## Editor de cortes (V14)
Na **Biblioteca**, selecione uma gravação, aguarde os metadados e clique em **Editar / recortar**. Informe início e fim em segundos (aceita vírgula decimal), escolha se deseja manter a primeira faixa de áudio e exporte para um novo MP4. O corte é recodificado em H.264/AAC pelo FFmpeg, sem alterar o arquivo original ou sobrescrever o destino. O novo vídeo fica disponível no painel principal. FFmpeg, ffprobe e libx264 são necessários. O recorte mínimo é de 0,1 s; a precisão efetiva depende dos frames da fonte.

## Linha do tempo visual (V15)
Na Biblioteca, abra **Editar / recortar**. Arraste o controle de posição para obter uma prévia do frame; use **Marcar início** e **Marcar fim** para preencher os campos do corte. Os campos continuam editáveis. A prévia é assíncrona e aproximada: perto do fim, busca até 0,25 s antes do término para evitar uma posição sem frame. A marcação usa a posição selecionada, não o instante aproximado da imagem. A exportação mantém a proteção não destrutiva da V14. Requer FFmpeg; não é reprodução contínua nem toca áudio.

## Cancelamento de exportação (V16)
Durante a exportação no editor, a barra animada indica atividade (não porcentagem). Use **Cancelar exportação** para solicitar a interrupção do FFmpeg. O programa encerra o processo, remove a saída temporária e conserva o vídeo original. Se a publicação final já tiver começado, o arquivo concluído pode ser mantido e o editor informa sucesso. É possível tentar exportar novamente após o retorno do worker. O fechamento permanece bloqueado durante o processamento. A sondagem de metadados tem timeout de 15 s e pode precisar terminar antes de confirmar o cancelamento.

## Progresso real de exportação (V17)
O editor exibe a porcentagem estimada a partir do tempo de saída informado pelo FFmpeg, em relação à duração do trecho. A barra permanece abaixo de 100% até a validação e publicação do novo arquivo. O cancelamento seguro continua disponível. A porcentagem não é previsão de tempo restante e pode avançar em saltos em vídeos curtos ou com codificação variável.

## União sequencial de vídeos (V18)
Na Biblioteca, clique em **Unir vídeos**. Adicione de 2 a 12 arquivos, ajuste a ordem com Subir/Descer e exporte um novo MP4. A saída é recodificada em H.264, 1280×720, 30 FPS, com barras quando necessário para acomodar vídeos de proporções diferentes. O áudio é opcional: usa a primeira faixa de cada vídeo, convertida em AAC estéreo a 48 kHz, com silêncio quando não houver faixa. O progresso e o cancelamento são os mesmos do editor. A ferramenta preserva as fontes e recusa destinos existentes. Não inclui transições, multifaixa, sincronização automática ou preservação de HDR/metadados; arquivos com duração não identificável ou incompatibilidades podem ser recusados.
