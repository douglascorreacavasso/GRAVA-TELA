#!/usr/bin/env bash
# ============================================
#        GravadorPro - iniciando (Linux)
# ============================================
set -e

cd "$(dirname "$0")"

echo "============================================"
echo "          GravadorPro - iniciando"
echo "============================================"
echo ""

# =====================================================================
# 1) Achar Python 3 (minimo 3.9)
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
    echo "    Ubuntu/Debian: sudo apt install python3 python3-venv python3-tk"
    echo "    Fedora: sudo dnf install python3 python3-tkinter"
    echo "    Arch: sudo pacman -S python python-tk"
    echo ""
    read -p "Pressione ENTER pra sair..."
    exit 1
fi
echo "[*] Python encontrado: $PY ($($PY --version 2>&1))"
echo ""

# =====================================================================
# 2) Verificar tkinter
# =====================================================================
if ! $PY -c "import tkinter" 2>/dev/null; then
    echo "[ERRO] tkinter nao disponivel."
    echo ""
    echo "  Instale:"
    echo "    Ubuntu/Debian: sudo apt install python3-tk"
    echo "    Fedora: sudo dnf install python3-tkinter"
    echo "    Arch: pacote 'tk' ja vem com o python"
    echo ""
    read -p "Pressione ENTER pra sair..."
    exit 1
fi

# =====================================================================
# 3) Verificar se venv existente esta saudavel
# =====================================================================
if [ -f "venv/bin/python3" ]; then
    if ! ./venv/bin/python3 -c "import sys; print(sys.version)" &>/dev/null; then
        echo "[*] venv corrompido ou de outra maquina. Recriando..."
        rm -rf venv
    fi
fi

# =====================================================================
# 4) Ambiente virtual (venv). Cria so na 1a vez ou apos recriar.
# =====================================================================
if [ ! -f "venv/bin/python3" ]; then
    echo "[*] Criando ambiente virtual (1a vez)..."
    $PY -m venv venv
    if [ ! -f "venv/bin/python3" ]; then
        echo "[ERRO] O venv nao foi criado."
        echo "       Tente: sudo apt install python3-venv"
        read -p "Pressione ENTER pra sair..."
        exit 1
    fi

    echo "[*] Instalando dependencias (pode demorar alguns minutos)..."
    ./venv/bin/python3 -m pip install --upgrade pip --quiet
    ./venv/bin/python3 -m pip install -r requirements.txt --quiet
    if [ $? -ne 0 ]; then
        echo ""
        echo "[ERRO] Falha ao instalar dependencias."
        read -p "Pressione ENTER pra sair..."
        exit 1
    fi
    echo "[OK] Ambiente pronto."
    echo ""
fi

# =====================================================================
# 4) ffmpeg? (opcional, so avisa)
# =====================================================================
if ! command -v ffmpeg &>/dev/null; then
    echo "[AVISO] ffmpeg nao encontrado. O video grava normal, mas juntar o"
    echo "        audio ao MP4 fica indisponivel."
    echo "        Instale: sudo apt install ffmpeg"
    echo ""
fi

# =====================================================================
# 5) Roda o programa
# =====================================================================
echo "[*] Abrindo GravadorPro..."
echo ""
./venv/bin/python3 main.py
SAIDA=$?

echo ""
if [ "$SAIDA" -ne 0 ]; then
    echo "[ERRO] O programa terminou com codigo $SAIDA."
    echo "       Copie as mensagens acima se precisar de ajuda."
else
    echo "Programa encerrado normalmente."
fi
echo ""
read -p "Pressione ENTER pra sair..."
