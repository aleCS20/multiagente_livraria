"""Configurações do sistema, lidas do arquivo .env na raiz do projeto (veja .env.example)."""
import os
from pathlib import Path

from dotenv import load_dotenv

# Raiz do projeto (src/config.py -> sobe 2 níveis) e leitura do .env, se existir.
RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")

# LLM local (Ollama, CPU): modelos pequenos, contexto curto e respostas determinísticas.
# Cada valor vem do .env; se não estiver lá, usa o padrão (segundo argumento do getenv).
MODELO = os.getenv("MODELO", "llama3.2:3b")  # alternativo: qwen3.5:2b
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
NUM_CTX = int(os.getenv("NUM_CTX", "2048"))  # tamanho do contexto (tokens) enviado ao modelo
TIMEOUT_LLM = float(os.getenv("TIMEOUT_LLM", "120"))  # segundos

# Banco SQLite em arquivo, restaurado aos dados originais a cada sessão.
ARQUIVO_BANCO = RAIZ / os.getenv("ARQUIVO_BANCO", "dados/livraria.db")
