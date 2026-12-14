"""Recupera video de partes fechadas, opcionalmente com WAV; preserva as fontes."""
import argparse
from core.segmentos import juntar, partes_concluidas


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pasta', help='Pasta video_..._segmentos dentro de _temp')
    parser.add_argument('saida', help='Novo arquivo MP4')
    parser.add_argument('--audio', help='WAV associado a sessao (opcional)')
    args = parser.parse_args()
    try:
        total = len(partes_concluidas(args.pasta))
        print(f'{total} partes completas encontradas.')
        print('Video recuperado:', juntar(args.pasta, args.saida, audio=args.audio))
        print('Partes e WAV originais preservados. Confira a sincronizacao antes de usar o MP4.')
    except Exception as e:
        parser.exit(1, f'Falha: {e}\n')


if __name__ == '__main__':
    main()
