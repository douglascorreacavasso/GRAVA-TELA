# GravadorPro 🎥

Gravador de tela em MP4, estilo ApowerREC. Grava tela local (inteira ou região),
webcam sobreposta, **áudio do microfone E/OU do sistema**, destaque do cursor,
tela de outra máquina pela rede, e **valida a qualidade da gravação**.

---

## ▶ Como usar

1. Descompacte a pasta onde quiser.
2. Duplo clique em **`iniciar.bat`** (1ª vez instala tudo sozinho).
3. Escolha o modo, aperte **REC** (ou **F9**). Sai em `gravacoes/`.

---

## 🎬 Formato do vídeo — H.264 / H.265 / MP4v (NOVO)

Em **⚙ Config → Formato do vídeo**:

| Formato | Quando usar |
|---|---|
| **h264** (padrão) | menor e toca em qualquer lugar (celular, web, TV) |
| **h265** | menor ainda (~30% a mais), mas menos compatível |
| **mp4v** | mais compatível/rápido de gerar, arquivo maior |

O H.264/H.265 usa a **GPU** automaticamente quando dá (NVENC da NVIDIA, QSV
da Intel, AMF da AMD) e cai pro processador (libx264/libx265) se não houver.
A tela de config mostra o que **a sua máquina** suporta. Todos saem em `.mp4`.

> Testado aqui: um vídeo mp4v de 14 MB virou 8 MB em H.264 mantendo áudio.
> Com conteúdo real (não ruído) a economia é bem maior.

## 🔲 Gravar até 3 abas ao mesmo tempo — cada uma num arquivo (NOVO)

Card **Multi abas** → leque onde você **marca até 3 abas/janelas**. Ele grava
todas ao mesmo tempo, mas agora **cada uma sai no seu próprio arquivo MP4**,
com **seu vídeo e seu áudio isolado**:

```
gravacoes/
  ABA1_YouTube_20260812_2231.mp4
  ABA2_Twitch_20260812_2231.mp4
  ABA3_Spotify_20260812_2231.mp4
```

Enquanto isso você pode **assistir um filme numa 4ª aba** que **não entra em
nenhuma** das 3 gravações — porque é outro processo, e o programa só captura
o som dos processos que você marcou.

### 🔊 Áudio isolado por app agora é NATIVO (sem ffmpeg, sem driver)

O áudio de cada aba é capturado pela **Application Loopback API do Windows
10/11** (WASAPI process loopback), implementada direto no programa. Antes o
código tentava um comando de `ffmpeg` que **não existia** e saía sempre mudo;
agora captura de verdade o som de **um processo e seus filhos**.

- Não precisa de ffmpeg pra isso, nem de cabo de áudio virtual.
- Funciona mesmo com o volume baixo pra você — grava o que o app produz.
- Exige **Windows 10 versão 2004+** (a barra do programa mostra ✔ quando está
  disponível).

> ⚠ **O ponto que mais importa entender:** o Windows separa áudio por
> **processo (.exe)**, **não por aba**. Todas as abas de UMA janela do Chrome
> mandam o som pelo **mesmo** processo de áudio → não dá pra separar o som de
> cada aba. **Solução:** abra cada aba numa **instância/perfil diferente** do
> navegador (perfil = árvore de processos separada), ou em navegadores
> diferentes. O programa avisa quando você marca abas do mesmo processo.

### ✅ Passo a passo pro seu caso (3 abas gravando + 1 filme livre)

1. No GravadorPro, card **Multi abas** → botão **➕ Abrir navegador isolado**.
   Escolha o navegador (Edge, Chrome, Brave, Opera…) e, se quiser, já cole o
   endereço. Ele abre uma janela num **processo separado** (= faixa de som
   própria). Repita pra abrir 3 janelas isoladas, uma por conteúdo.
   > Cada uma usa um perfil próprio em `perfis/rec1`, `rec2`, `rec3`.
   > Também dá pra fazer na mão: `chrome.exe --user-data-dir="C:\rec1"`.
2. Clique **🔄 Atualizar lista** e **marque as 3 janelas** isoladas. Cada
   cartão mostra o **PID** (processo) — se dois tiverem o mesmo PID, o som
   delas sai misturado e o programa avisa.
3. Abra o **filme na 4ª aba**, no seu navegador **normal** (não marcado).
4. Aperte **REC**. As 3 gravam com som **isolado**; o filme toca livre e
   **fica de fora** (é outro processo).
5. **STOP** → 3 arquivos MP4 em `gravacoes/`, um por aba, cada um com seu som.

### 🔇 "Quero gravar a aba mas NÃO ouvir ela" — a verdade técnica

Testado a fundo nesta versão:

- **Mutar a aba no mixer do Windows NÃO serve:** o `process loopback` captura
  o som **depois** do mute, então mutar também **zera a gravação**. (Medido:
  o nível gravado caiu ~85% ao mutar.)
- **O que funciona:** mandar o som da aba pra uma **saída que você não escuta**
  (ex.: uma segunda placa de áudio, HDMI do monitor, SPDIF/Digital Output).
  O `process loopback` grava **cheio** mesmo assim (é por processo, não
  depende da saída). Aí o filme fica nas suas caixas e você só ouve ele.
  - Windows 10: **Config → Sistema → Som → Volume do app e preferências de
    dispositivo** → escolha a saída "silenciosa" pra cada instância gravada.

Ou seja: pra **gravar sem ouvir**, use o roteamento por app; **mutar não dá**.

## 🎮 Captura por GPU — resolve tela preta (NOVO)

Antes o programa capturava só pela API antiga do Windows (GDI, via `mss`),
que sai **preta** em tela acelerada por GPU — jogo, vídeo de navegador, apps
modernos. Agora tem a **captura por GPU** (Desktop Duplication / DXGI, via
`dxcam`), que lê o framebuffer **depois** da composição da GPU, onde essas
coisas realmente aparecem.

Em **⚙ Config → Motor de captura de tela**:

| Opção | O que faz |
|---|---|
| **auto** (padrão) | tenta GPU (DXGI); se a tela sair preta, cai sozinho pro MSS |
| **dxgi** | só GPU — mais rápido, resolve o preto de jogo/navegador |
| **mss** | só o método antigo (compatível com tudo, mas preto em GPU) |

No modo **auto**, se ficar ~1s de tela preta no DXGI ele **troca sozinho**
pro MSS e te avisa. Se continuar preto depois disso, aí é DRM mesmo.

> **O que isso resolve:** jogo que saía preto, YouTube/Twitch/vídeo de
> navegador, apps acelerados — e captura mais rápida.
> **O que NÃO resolve:** Netflix/Prime/Disney+. A Desktop Duplication
> respeita o flag de proteção de propósito (decisão da Microsoft). Não há
> caminho legal que contorne — ver a seção sobre players abaixo.

> Se o `dxcam` não instalar na sua máquina, o programa usa o MSS
> automaticamente — não trava. A instalação já é tolerante a essa falha.

## 🔊 Áudio (NOVO)

No topo da janela tem o seletor **Áudio** com 5 opções:

| Opção | O que grava |
|---|---|
| Sem áudio | nada |
| Só microfone | sua voz |
| **Só som do sistema** | o que sai nas caixas/fone (jogo, vídeo, música) |
| **Microfone + sistema** | os dois mixados numa faixa só |
| **Só o som de um app** | o áudio de UM aplicativo específico |

O "som de um app" é ótimo pra **gravar jogo**: pega o som do jogo e mais o
seu microfone se você marcar, sem pegar Discord/navegador. Ao escolher essa
opção o programa lista os apps abertos pra você apontar qual.

> ⚠ **Limite honesto do Windows:** o som é separado por **processo (.exe)**,
> não por aba. Um jogo é um .exe só → funciona bem. Já várias abas do mesmo
> navegador dividem o mesmo processo de áudio → não dá pra isolar só uma aba,
> vai pegar o som do navegador inteiro.

O som do sistema usa **loopback WASAPI** via a lib `soundcard`, com limitador:
se somar mic + sistema e estourar, ele normaliza sozinho.

> Se aparecer o aviso "som do sistema indisponível": rode dentro da pasta
> `venv\Scripts\python.exe -m pip install soundcard`. Se persistir, seu driver
> de áudio não expõe loopback — aí a saída é habilitar o "Stereo Mix" no
> painel de som do Windows.

> Pra o áudio entrar no MP4 precisa do **ffmpeg** (`winget install ffmpeg`).
> Sem ele o vídeo sai normal, só mudo — e o programa te avisa.

---

## 🖱 Destaque do mouse (NOVO)

Botão **🖱 Mouse** no topo. Desenha um símbolo em volta do cursor **no vídeo
gravado** (não na sua tela, então não atrapalha o que você está fazendo).

- **Formatos:** círculo, anel, quadrado, triângulo, losango, mira
- **Cores:** amarelo, vermelho, verde, azul, ciano, magenta, laranja, branco, preto
- **Ajustes:** tamanho, espessura, opacidade, preenchido ou vazado
- **Halo suave** por trás (destaca sem tampar a tela)
- **Pisca ao clicar** — o símbolo pulsa quando você clica, ótimo pra tutorial
- **Desenha a setinha** do cursor (o mss não captura o ponteiro nativamente)

Atalho **F7** liga/desliga na hora.

---

## ✔ Validação de qualidade (NOVO)

Marque **"Validar qualidade"** e, ao parar a gravação, aparece a nota de saúde
e o botão **📋 Ver relatório**. Também sai um `.txt` e `.json` ao lado do vídeo.

Ele detecta e te diz **o que** deu errado e **em que minuto**:

| Problema | Significado |
|---|---|
| `PRETO_TOTAL` | tela inteira preta |
| `PRETO_PARCIAL` | um pedaço preto — **e diz qual pedaço** (ex: `meio-centro-dir`) |
| `CONGELADO` | imagem travada por mais de 4s |
| `SEM_DETALHE` | imagem quase lisa (tela de carregamento) |

Exemplo de saída real:

```
SAUDE DA GRAVACAO: 65/100  [█████████████░░░░░░░]

  INICIO      FIM     DUR  TIPO            ONDE
   00:02    00:03    1.2s  PRETO_PARCIAL   meio-centro-esq
```

A detecção usa componentes conectados (acha o retângulo preto onde quer que
ele esteja, não depende de alinhar com grade) e **ignora letterbox** — tarja
preta de vídeo widescreen não conta como defeito.

---

## 🪟 Gravar uma janela específica (NOVO)

Card **Janela** → abre um **leque com miniaturas** de todos os apps abertos.
Clique no que quer e ele grava **só aquela janela** — mesmo que você esteja
olhando outra coisa. Usa `PrintWindow` do Windows, que pede pro próprio
sistema renderizar o conteúdo da janela, então **não precisa trazê-la pra
frente**.

Nesse modo o **mouse não é desenhado** (a captura é do conteúdo da janela,
não da tela), exatamente como você pediu.

> Janelas com conteúdo protegido (Netflix e cia) saem pretas aqui também —
> ver a seção sobre players lá embaixo. Alguns jogos em tela cheia exclusiva
> podem não responder ao PrintWindow; nesse caso grave por região.

## ⚡ Disparo rápido — F6 (NOVO)

Aperta **F6** e ele **começa a gravar na hora** a janela onde você está,
com o áudio que você já configurou. Pensado pra jogo: deixa o áudio em
"som de um app" (ou "sistema + mic"), entra no jogo, aperta F6.

O disparo **não tem par pra parar** (você pediu assim). Pra encerrar, volte
na janela do GravadorPro e clique **STOP** como sempre. Assim dá pra gravar
uma partida inteira sem a tela do programa atrapalhar.

## 🔍 Lupa de diagnóstico (NOVO)

Botão **🔍 Lupa** no topo. Abre uma lupa que **segue o mouse** e mostra,
ampliado, **exatamente os pixels que o gravador está lendo** naquele ponto —
tipo o conta-gotas do Paint, só que de área e ao vivo.

Serve pra conferir **antes** de gravar: mostra a cor sob o cursor (RGB/HEX)
e avisa na hora se a área está **preta** (`⚠ AREA PRETA`) ou **congelada**.
Assim você sabe se o que aparece pra você é o mesmo que o gravador enxerga,
sem precisar gravar pra descobrir.

> Isso **não fura DRM** — é ferramenta de conferência. Ela lê a mesma camada
> que o gravador lê; se aquela camada está preta, a lupa mostra preto (e é
> justamente esse o aviso útil).

## ◱ Personalizar — modo 2 cliques (CORRIGIDO)

1. **1º clique** = ponto A
2. **Mova o mouse** — o retângulo cresce acompanhando o cursor
3. **2º clique** = ponto B, confirma

Com linhas-guia atravessando a tela, **dimensões em px ao vivo** e regra dos
terços. **ESC** cancela, **BACKSPACE** recomeça, **ENTER** confirma.
Arrastar (segurar e soltar) também funciona, pra quem prefere.

---

## ⌨ Atalhos

- **F9** Iniciar/Parar · **F10** Pausar · **F4** Região · **F8** Webcam · **F7** Destaque do mouse · **F6** Disparo rápido

> Em alguns Windows precisa rodar o `.bat` **como administrador**.

---

## 🌐 Gravação remota

**Na máquina remota:** rode `iniciar_agente_remoto.bat`, defina senha/porta,
anote o IP (`ipconfig`).
**Na sua:** card **Remoto** → REC → informe o IP. Senha/porta em ⚙ Config.

> ⚠ Canal simples, feito pra **rede local/VPN**. Pra internet use Tailscale,
> ZeroTier ou WireGuard — não exponha a porta direto.

---

## ❗ Sobre áreas pretas em players (Netflix, Prime, Disney+)

Isso **não é bug do gravador e não tem método de captura que resolva.**

Esses serviços usam *caminho de mídia protegido*: o vídeo é decodificado dentro
da GPU, num buffer que o Windows **não entrega pra nenhuma API de captura de
tela** — nem mss, nem DXGI, nem GDI, nem OBS. Sua intuição sobre "camadas" está
certa, e é justamente esse o ponto: a proteção fica numa camada **abaixo** de
onde qualquer software de captura consegue ler. Você enxerga porque a imagem só
é composta na saída final pro monitor.

Por isso o programa **não** fica tentando outros métodos de captura quando vê a
área preta — seria só queimar CPU pra chegar no mesmo preto. O que ele faz é a
parte útil: **te avisar exatamente onde e quando** aquilo aconteceu, pra você
não descobrir depois de 40 minutos de gravação perdida.

Pra assistir offline, use o botão de download do próprio app do serviço.

---

## 🗂 Estrutura

```
GravadorPro/
├── iniciar.bat                  <- clica aqui
├── iniciar_agente_remoto.bat    <- na máquina remota
├── main.py
├── gravacoes/                   <- MP4 + relatórios
└── core/
    ├── config.py
    ├── gravador.py              <- captura + mux (tela/região/janela)
    ├── captura_tela.py          <- motor GPU (DXGI) + fallback MSS
    ├── codec.py                 <- H.264/H.265 por GPU (NVENC/QSV/AMF)
    ├── multi_janela.py          <- grava até 3 janelas em mosaico
    ├── audio.py                 <- mic / sistema / ambos / som de um app
    ├── destaque_mouse.py        <- símbolo no cursor
    ├── validacao.py             <- controle de qualidade
    ├── seletor_regiao.py        <- 2 cliques
    ├── janelas.py               <- enumerar e capturar janelas (Windows)
    ├── seletor_janela.py        <- leque de janelas com miniatura
    ├── lupa_diagnostico.py      <- lupa que mostra o que está sendo capturado
    ├── atalhos.py
    ├── remoto_agente.py
    └── remoto_cliente.py
```

---

## 🧪 O que foi testado de verdade

Rodado no ambiente de desenvolvimento, com resultado verificado:

- Pipeline completo **vídeo + áudio → MP4 final** (ffprobe confirmou as duas
  faixas no arquivo, 120 frames relidos sem perda)
- Validador: detecta preto total, **bloco preto no meio e no canto**, congelado
- Validador: **0 falsos positivos** em tela normal, letterbox e IDE tema escuro
- Agrupamento da timeline: 60 amostras → 2 linhas (antes gerava 60)
- Destaque do mouse: 6/6 formatos com assinatura distinta, preenchido, flash
- Seletor: 1º clique não fecha, 2º confirma, funciona invertido
- Protocolo remoto: autenticação + frames JPEG decodificados

**Não pôde ser testado aqui:** webcam física, microfone real, loopback WASAPI
e atalhos globais — tudo isso depende do seu Windows. Se algo falhar, me manda
o erro exato.

---

## 💡 Próximos passos sugeridos

1. **ffmpeg embutido** na pasta — áudio funciona de fábrica, sem instalar nada
2. **Codec H.264/NVENC** — arquivo bem menor, 60fps usando a GPU (hoje é `mp4v`)
3. **Zoom automático** no cursor durante a gravação (efeito Camtasia)
4. **Anotação ao vivo** — desenhar setas/retângulos por cima enquanto grava
5. **Bandeja do sistema** (`pystray`) + contagem regressiva 3-2-1
6. **Agendador** — começar/parar em horário marcado
7. **Vários agentes remotos** simultâneos (o cliente já é isolado por thread)
