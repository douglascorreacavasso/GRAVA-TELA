# -*- coding: utf-8 -*-
"""
validacao.py - Controle de qualidade da gravacao.

Responde exatamente a pergunta: "gravou tudo certo? se nao, O QUE deu errado
e EM QUE PONTO do video?"

Ele analisa amostras dos frames enquanto grava e monta:
    - linha do tempo dos problemas (com o segundo exato)
    - MAPA por regiao (grade 4x3): diz QUAL PEDACO da tela falhou
    - nota de saude da gravacao (0 a 100)
    - diagnostico em portugues do provavel motivo

Problemas detectados:
    PRETO_TOTAL   -> frame inteiro preto
    PRETO_PARCIAL -> um pedaco da tela preto (ex: area de um player)
    CONGELADO     -> a imagem parou de mudar
    SEM_DETALHE   -> imagem quase sem informacao (borrada/lisa demais)

Analisa por amostragem (nao todo frame) pra nao pesar na gravacao.
"""
import os
import json
from datetime import datetime

try:
    import numpy as np
except ImportError:
    np = None

try:
    import cv2
except ImportError:
    cv2 = None

# limiares
LIM_PRETO = 8.0          # media de brilho abaixo disso = frame todo preto
LIM_PRETO_PIXEL = 12     # pixel abaixo disso conta como "preto"
LIM_QUASE_PRETO = 18.0
LIM_VARIANCIA = 12.0     # variancia baixa = imagem "lisa"
LIM_CONGELADO = 0.6      # diferenca media abaixo disso = frame igual ao anterior
LIM_CONGELADO_SEG = 4.0  # so acusa se ficar travado esse tempo (segundos)
AREA_MIN_BLOCO = 0.02    # mancha preta precisa ter >2% da tela pra contar

GRADE_COLS = 4
GRADE_LINS = 3

NOMES_REGIAO = [
    ["sup-esq", "sup-centro-esq", "sup-centro-dir", "sup-dir"],
    ["meio-esq", "meio-centro-esq", "meio-centro-dir", "meio-dir"],
    ["inf-esq", "inf-centro-esq", "inf-centro-dir", "inf-dir"],
]


class ValidadorGravacao:
    def __init__(self, intervalo_amostra=8, on_alerta=None):
        """
        intervalo_amostra: analisa 1 a cada N frames (8 = leve)
        on_alerta: callback(str) chamado quando um problema NOVO aparece
        """
        self.intervalo = max(1, int(intervalo_amostra))
        self.on_alerta = on_alerta or (lambda m: None)

        self.total_frames = 0
        self.analisados = 0
        self.eventos = []              # lista de problemas com tempo
        self._abertos = {}             # (tipo, onde) -> evento em andamento
        self.contagem = {}             # tipo -> quantidade
        self.regioes_problema = {}     # nome_regiao -> quantidade
        self._frame_ant = None
        self._ultimo_tipo = None       # evita spammar o mesmo alerta
        self._congelado_desde = None

    # ---------- coleta ----------
    def registrar_frame(self, frame, tempo_seg):
        """Chame isso a cada frame gravado. Ele decide se analisa ou nao."""
        if np is None or cv2 is None:
            return
        self.total_frames += 1
        if self.total_frames % self.intervalo != 0:
            return
        self.analisados += 1

        # trabalha numa versao pequena e em cinza: rapido
        pequeno = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
        cinza = cv2.cvtColor(pequeno, cv2.COLOR_BGR2GRAY)

        problemas = []

        media = float(cinza.mean())
        variancia = float(cinza.var())

        # 1) frame inteiro preto
        if media < LIM_PRETO:
            problemas.append(("PRETO_TOTAL", "tela inteira", media))
        else:
            # 2) pedacos pretos (grade)
            regioes = self._regioes_pretas(cinza)
            for nome, m in regioes:
                problemas.append(("PRETO_PARCIAL", nome, m))

            # 3) imagem sem detalhe
            if variancia < LIM_VARIANCIA and media > LIM_QUASE_PRETO:
                problemas.append(("SEM_DETALHE", "tela inteira", variancia))

        # 4) congelado
        # Tela parada por 1-2s e normal (voce lendo, pensando, video pausado).
        # So vira problema se ficar travada por varios segundos seguidos.
        if self._frame_ant is not None:
            dif = float(np.abs(cinza.astype(np.int16) -
                               self._frame_ant.astype(np.int16)).mean())
            if dif < LIM_CONGELADO:
                if self._congelado_desde is None:
                    self._congelado_desde = tempo_seg
                parado_ha = tempo_seg - self._congelado_desde
                if parado_ha >= LIM_CONGELADO_SEG:
                    problemas.append(("CONGELADO", "tela inteira", parado_ha))
            else:
                self._congelado_desde = None
        self._frame_ant = cinza

        for tipo, onde, valor in problemas:
            self._anotar(tipo, onde, valor, tempo_seg)

        if not problemas:
            self._ultimo_tipo = None

    @staticmethod
    def _nome_regiao(cx, cy, w, h):
        """Converte um ponto (cx,cy) no nome da regiao da grade."""
        j = min(GRADE_COLS - 1, int(cx / (w / GRADE_COLS)))
        i = min(GRADE_LINS - 1, int(cy / (h / GRADE_LINS)))
        return NOMES_REGIAO[i][j]

    def _regioes_pretas(self, cinza):
        """
        Acha BLOCOS pretos de verdade (nao depende de alinhar com a grade).

        Usa componentes conectados: marca todo pixel quase-preto, agrupa em
        manchas e reporta as manchas grandes. Assim um player preto no meio
        da tela e detectado esteja ele onde estiver.

        Ignora barras de letterbox (tarja preta encostada na borda que
        atravessa a tela toda), que sao normais em video widescreen.
        """
        h, w = cinza.shape
        area_total = float(h * w)

        mascara = (cinza < LIM_PRETO_PIXEL).astype(np.uint8)
        fracao = mascara.sum() / area_total
        if fracao < 0.02:
            return []

        # fecha buraquinhos (legenda/logo dentro da area preta)
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE,
                                   np.ones((5, 5), np.uint8))

        n, _, stats, centroides = cv2.connectedComponentsWithStats(mascara, 8)
        achados = []
        for i in range(1, n):
            x, y, cw, ch, area = stats[i]
            proporcao = area / area_total
            if proporcao < AREA_MIN_BLOCO:
                continue   # mancha pequena demais, ignora

            # letterbox / pillarbox: tarja encostada na borda atravessando tudo
            barra_h = cw > w * 0.95 and (y <= 2 or y + ch >= h - 2)
            barra_v = ch > h * 0.95 and (x <= 2 or x + cw >= w - 2)
            if barra_h or barra_v:
                continue

            cx, cy = centroides[i]
            achados.append((self._nome_regiao(cx, cy, w, h), proporcao * 100.0))

        # se cobriu quase tudo, quem reporta e o PRETO_TOTAL
        if sum(p for _, p in achados) > 92.0:
            return []
        return achados

    def _anotar(self, tipo, onde, valor, tempo_seg):
        self.contagem[tipo] = self.contagem.get(tipo, 0) + 1
        if onde != "tela inteira":
            self.regioes_problema[onde] = self.regioes_problema.get(onde, 0) + 1

        # agrupa eventos contiguos do mesmo tipo+lugar pra nao gerar
        # milhares de linhas. Precisa procurar o evento ABERTO daquela
        # combinacao, nao so o ultimo da lista: varias regioes podem
        # estar com problema ao mesmo tempo e se alternam na lista.
        chave = (tipo, onde)
        aberto = self._abertos.get(chave)
        if aberto is not None and (tempo_seg - aberto["fim"]) < 2.0:
            aberto["fim"] = tempo_seg
            aberto["amostras"] += 1
            return

        novo = {
            "tipo": tipo, "onde": onde, "inicio": tempo_seg,
            "fim": tempo_seg, "amostras": 1, "valor": round(valor, 2),
        }
        self._abertos[chave] = novo
        self.eventos.append(novo)

        if self._ultimo_tipo != tipo:
            self._ultimo_tipo = tipo
            self.on_alerta(f"⚠ {tipo} detectado em {self._mmss(tempo_seg)} ({onde})")

    # ---------- resultado ----------
    @staticmethod
    def _mmss(seg):
        seg = int(seg)
        return f"{seg//60:02d}:{seg%60:02d}"

    def nota_saude(self):
        if self.analisados == 0:
            return 100
        ruins = sum(self.contagem.values())
        # PRETO_TOTAL pesa muito mais que os outros
        peso = (self.contagem.get("PRETO_TOTAL", 0) * 3 +
                self.contagem.get("CONGELADO", 0) * 1.0 +
                self.contagem.get("PRETO_PARCIAL", 0) * 1.5 +
                self.contagem.get("SEM_DETALHE", 0) * 0.5)
        nota = max(0, 100 - (peso / self.analisados) * 100)
        return int(round(nota))

    def diagnostico(self):
        """Explica em portugues o que provavelmente aconteceu."""
        linhas = []
        c = self.contagem

        if c.get("PRETO_TOTAL"):
            linhas.append(
                "• Tela inteira preta em alguns trechos. Causas comuns: "
                "protetor de tela, monitor desligado, troca de resolucao, "
                "ou uma janela em tela cheia com conteudo protegido.")

        if c.get("PRETO_PARCIAL"):
            piores = sorted(self.regioes_problema.items(),
                            key=lambda x: -x[1])[:4]
            onde = ", ".join(f"{n} ({q}x)" for n, q in piores)
            linhas.append(
                f"• Pedacos da tela sairam pretos: {onde}. "
                "Se isso aconteceu bem em cima de um player de video, "
                "o mais provavel e conteudo com protecao de copia (DRM) — "
                "veja a nota no fim do relatorio.")

        if c.get("CONGELADO"):
            linhas.append(
                "• Imagem congelada em trechos. Pode ser FPS alto demais pra "
                "maquina aguentar, CPU sobrecarregada, ou a tela realmente "
                "parada. Tente baixar o FPS ou gravar so uma regiao.")

        if c.get("SEM_DETALHE"):
            linhas.append(
                "• Trechos com imagem muito 'lisa' (quase sem informacao). "
                "Costuma ser tela de carregamento ou fundo solido — "
                "nem sempre e problema.")

        if not linhas:
            linhas.append("• Nenhum problema detectado. Gravacao limpa. 👍")

        return linhas

    def gerar_relatorio(self, caminho_video=None):
        nota = self.nota_saude()
        agora = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

        txt = []
        txt.append("=" * 62)
        txt.append("   RELATORIO DE QUALIDADE DA GRAVACAO - GravadorPro")
        txt.append("=" * 62)
        txt.append(f"Data........: {agora}")
        if caminho_video:
            txt.append(f"Video.......: {os.path.basename(caminho_video)}")
        txt.append(f"Frames......: {self.total_frames} gravados / "
                   f"{self.analisados} analisados")
        txt.append("")
        barra = "█" * (nota // 5) + "░" * (20 - nota // 5)
        txt.append(f"SAUDE DA GRAVACAO: {nota}/100  [{barra}]")
        if nota >= 90:
            txt.append("STATUS: OK — pode usar tranquilo.")
        elif nota >= 65:
            txt.append("STATUS: ACEITAVEL — tem trechos com problema.")
        else:
            txt.append("STATUS: RUIM — vale regravar.")
        txt.append("")

        txt.append("-" * 62)
        txt.append("DIAGNOSTICO")
        txt.append("-" * 62)
        for l in self.diagnostico():
            txt.append(l)
        txt.append("")

        if self.eventos:
            txt.append("-" * 62)
            txt.append("LINHA DO TEMPO DOS PROBLEMAS")
            txt.append("-" * 62)
            txt.append(f"{'INICIO':>8} {'FIM':>8} {'DUR':>7}  {'TIPO':<15} ONDE")
            ordenados = sorted(self.eventos, key=lambda e: e["inicio"])
            for ev in ordenados[:200]:
                dur = ev["fim"] - ev["inicio"]
                txt.append(f"{self._mmss(ev['inicio']):>8} "
                           f"{self._mmss(ev['fim']):>8} "
                           f"{dur:>6.1f}s  "
                           f"{ev['tipo']:<15} {ev['onde']}")
            if len(ordenados) > 200:
                txt.append(f"... e mais {len(ordenados)-200} ocorrencias.")
            txt.append("")

        if self.contagem.get("PRETO_PARCIAL") or self.contagem.get("PRETO_TOTAL"):
            txt.append("-" * 62)
            txt.append("NOTA SOBRE AREAS PRETAS EM PLAYERS DE VIDEO")
            txt.append("-" * 62)
            txt.append(
                "Se a area preta ficou exatamente em cima de um player\n"
                "(Netflix, Prime, Disney+, Spotify, etc), isso NAO e falha\n"
                "do gravador nem coisa que outro metodo de captura resolva.\n"
                "Esses servicos usam caminho de midia protegido: o video e\n"
                "decodificado dentro da GPU, num buffer que o Windows nunca\n"
                "entrega pra NENHUMA API de captura de tela. Voce enxerga\n"
                "porque a imagem so e montada na saida final do monitor.\n"
                "Por isso a area sai preta e vai continuar saindo.\n"
                "Para assistir offline, use o proprio botao de download do\n"
                "aplicativo do servico.")
            txt.append("")

        txt.append("=" * 62)
        return "\n".join(txt)

    def salvar(self, caminho_video):
        """Salva relatorio .txt e .json ao lado do video."""
        base = os.path.splitext(caminho_video)[0]
        arq_txt = base + "_RELATORIO.txt"
        arq_json = base + "_RELATORIO.json"
        try:
            with open(arq_txt, "w", encoding="utf-8") as f:
                f.write(self.gerar_relatorio(caminho_video))
            with open(arq_json, "w", encoding="utf-8") as f:
                json.dump({
                    "nota_saude": self.nota_saude(),
                    "total_frames": self.total_frames,
                    "analisados": self.analisados,
                    "contagem": self.contagem,
                    "regioes_problema": self.regioes_problema,
                    "eventos": self.eventos,
                }, f, indent=2, ensure_ascii=False)
            return arq_txt
        except Exception as e:
            print("[validacao] erro salvando relatorio:", e)
            return None
