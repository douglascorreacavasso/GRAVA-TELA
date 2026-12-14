#!/usr/bin/env bash
# ============================================
#   AGENTE REMOTO - rode NA MAQUINA A SER GRAVADA
# ============================================
set -e

cd "$(dirname "$0")"

echo "============================================"
echo "   AGENTE REMOTO - rode NA MAQUINA A SER GRAVADA"
echo "============================================"
echo ""

# =====================================================================
# 1) Achar Python 3.9+
# =====================================================================
PY=""
for cmd in python3 python; do
    if command -v "$cmd" &>/dev/null; then
        ver=$("$cmd" -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>/dev/null || echo "0.0")
        major=$(echo "$ver" | cut -d. -f1)
        minor=$(echo "$ver" | cut -d. -f2)
        if [ "$major" -ge 3 ] && [ "$minor" -ge 9 ]; then
            PY="$cmd"
            break
        fi
    fi
done

if [ -z "$PY" ]; then
    echo "[ERRO] Python 3.9+ nao encontrado."
    echo ""
    echo "  Instale:"
    echo "    Ubuntu/Debian: sudo apt install python3 python3-venv"
    echo "    Fedora: sudo dnf install python3"
    echo "    Arch: sudo pacman -S python"
    echo ""
    read -p "Pressione ENTER pra sair..."
    exit 1
fi
echo "[*] Python encontrado: $PY ($($PY --version 2>&1))"
echo ""

# =====================================================================
# 2) Ambiente virtual
# =====================================================================
if [ ! -f "venv/bin/python3" ]; then
    echo "[*] Criando ambiente virtual..."
    $PY -m venv venv
    if [ ! -f "venv/bin/python3" ]; then
        echo "[ERRO] O venv nao foi criado."
        echo "       Tente: sudo apt install python3-venv"
        read -p "Pressione ENTER pra sair..."
        exit 1
    fi
    echo "[*] Instalando dependencias do agente remoto..."
    ./venv/bin/python3 -m pip install --upgrade pip --quiet
    ./venv/bin/python3 -m pip install mss opencv-python numpy --quiet
    echo "[OK] Pronto."
    echo ""
else
    ./venv/bin/python3 -c "import cv2, mss, numpy" 2>/dev/null || {
        echo "[*] Dependencias faltando. Reinstalando..."
        ./venv/bin/python3 -m pip install mss opencv-python numpy --quiet
    }
fi

# =====================================================================
# 3) Configuracao
# =====================================================================
read -p "Defina uma senha para esta sessao: " SENHA
read -p "Porta (Enter = 50007): " PORTA
PORTA=${PORTA:-50007}

echo ""
echo "[*] Anote o IP desta maquina (rode 'ip addr' ou 'hostname -I')."
echo "[*] Iniciando agente na porta $PORTA..."
echo ""

./venv/bin/python3 core/remoto_agente.py --porta "$PORTA" --senha "$SENHA" --fps 15

echo ""
read -p "Pressione ENTER pra sair..."
