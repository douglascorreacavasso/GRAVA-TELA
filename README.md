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
