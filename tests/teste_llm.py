"""Mede se o Atendimento identifica a intenção certa (LLM + regra de conferência) e o tempo.

Rodar a partir da raiz (Ollama ligado):  python -m tests.teste_llm
Para o modelo alternativo, defina MODELO=qwen3.5:2b no .env.
"""
import asyncio
import time

from src.agentes.atendimento import _conferir_situacao
from src.agentes.llm import interpretar
from src.config import MODELO

# (frase, ação esperada, situação esperada ou None)
CASOS = [
    # compras e livros
    ("Quero comprar 2 Dom Casmurro e um Iracema", "comprar", None),
    ("me vê 3 exemplares de vidas secas", "comprar", None),
    ("vou levar o alienista", "comprar", None),
    ("Quanto custa O Cortiço?", "consultar_livro", None),
    ("tem macunaíma?", "consultar_livro", None),
    ("Quais livros vocês têm?", "consultar_livro", None),
    # consultas de pedido (perguntas não mudam nada)
    ("Como está o meu pedido 1?", "consultar_pedido", None),
    ("onde está meu pedido 1?", "consultar_pedido", None),
    ("meu pedido 1 já foi entregue?", "consultar_pedido", None),
    # pedido a caminho
    ("O pedido 1 saiu para entrega", "atualizar_pedido", "em trânsito"),
    ("o pedido 1 está a caminho", "atualizar_pedido", "em trânsito"),
    ("despachei o pedido 1", "atualizar_pedido", "em trânsito"),
    ("pedido 1 enviado pela transportadora", "atualizar_pedido", "em trânsito"),
    # pedido entregue
    ("pedido 2 foi entregue ao cliente", "atualizar_pedido", "entregue"),
    ("o pedido 1 chegou ao cliente", "atualizar_pedido", "entregue"),
    ("o cliente recebeu o pedido 1", "atualizar_pedido", "entregue"),
    ("marque o pedido 1 como entregue", "atualizar_pedido", "entregue"),
    # cancelamento
    ("Quero cancelar o pedido 3", "cancelar_pedido", None),
    ("desisti do pedido 1", "cancelar_pedido", None),
    ("não quero mais o pedido 2", "cancelar_pedido", None),
    # outros
    ("Chegaram 5 unidades de Sagarana", "repor_estoque", None),
    ("Qual o total de vendas?", "total_vendas", None),
    ("Bom dia, tudo bem?", "outro", None),
]


async def main():
    print(f"Modelo: {MODELO}\n")
    acertos, tempos = 0, []
    for texto, acao, situacao in CASOS:
        inicio = time.perf_counter()
        try:
            r = _conferir_situacao(texto, await interpretar(texto))
            obtido = r.model_dump(exclude_defaults=True)
            ok = r.acao == acao and (situacao is None or r.situacao == situacao)
        except Exception as e:
            obtido, ok = f"ERRO {type(e).__name__}: {e}", False
        tempos.append(time.perf_counter() - inicio)
        acertos += ok
        print(f"{'OK ' if ok else 'XX '} {tempos[-1]:5.1f}s  {texto!r}\n      -> {obtido}")
    print(f"\n{acertos}/{len(CASOS)} acertos · média {sum(tempos) / len(tempos):.1f}s (1ª chamada inclui carregar o modelo)")


if __name__ == "__main__":
    asyncio.run(main())
