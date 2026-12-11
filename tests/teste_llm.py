"""Mede se o Atendimento identifica a intenção certa (LLM + regra de conferência) e o tempo.

Rodar a partir da raiz (Ollama ligado):  python -m tests.teste_llm
Para o modelo alternativo, defina MODELO=qwen3.5:2b no .env.
"""
import asyncio
import time

from src.agentes.atendimento import _conferir
from src.agentes.llm import interpretar
from src.config import MODELO

# (frase, ação esperada, valor esperado ou None)
# valor: a situação (pedido), o preço (cadastro) ou um dict com os campos (atualização de livro)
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
    ("como está o pedido 1", "consultar_pedido", None),  # pergunta sem "?"
    # pedido a caminho
    ("O pedido 1 saiu para entrega", "atualizar_pedido", "em trânsito"),
    ("o pedido 1 está a caminho", "atualizar_pedido", "em trânsito"),
    ("despachei o pedido 1", "atualizar_pedido", "em trânsito"),
    ("pedido 1 enviado pela transportadora", "atualizar_pedido", "em trânsito"),
    # pedido entregue
    ("pedido 2 foi entregue ao cliente", "atualizar_pedido", "entregue"),
    ("o pedido 1 chegou ao cliente", "atualizar_pedido", "entregue"),
    ("o cliente recebeu o pedido 1", "atualizar_pedido", "entregue"),
    ("O cliente recebeu o pedido 1", "atualizar_pedido", "entregue"),
    ("Cliente recebeu o pedido 3", "atualizar_pedido", "entregue"),
    ("marque o pedido 1 como entregue", "atualizar_pedido", "entregue"),
    # cancelamento
    ("Quero cancelar o pedido 3", "cancelar_pedido", None),
    ("desisti do pedido 1", "cancelar_pedido", None),
    ("não quero mais o pedido 2", "cancelar_pedido", None),
    # estoque: entrada de livro já cadastrado x cadastro de livro novo (valor = preço esperado)
    ("Chegaram 5 unidades de Sagarana", "repor_estoque", None),
    ("Cadastre o livro O Primo Basílio, preço R$ 45,90, 6 unidades", "cadastrar_livro", 45.90),
    ("novo livro: Dom Quixote, R$ 59,90, 3 exemplares", "cadastrar_livro", 59.90),
    ("adicione ao catálogo Os Sertões por 52,00 com 4 unidades", "cadastrar_livro", 52.00),
    # atualização de livro já cadastrado: preço e/ou estoque exato (não soma)
    ('atualize o preço do livro, "O alienista", 25.00.', "atualizar_livro", {"preco": 25.00, "estoque": None}),
    ("o preço de Dom Casmurro agora é R$ 42,00", "atualizar_livro", {"preco": 42.00, "estoque": None}),
    ("Dom Casmurro passa a custar 42,00", "atualizar_livro", {"preco": 42.00, "estoque": None}),
    ("corrija o estoque de Iracema para 7 unidades", "atualizar_livro", {"preco": None, "estoque": 7}),
    ("o estoque de Senhora é 3", "atualizar_livro", {"preco": None, "estoque": 3}),
    ("altere o livro Iracema: preço R$ 23,00 e estoque 5", "atualizar_livro", {"preco": 23.00, "estoque": 5}),
    # remoção de livro do catálogo
    ("Remova o livro Senhora do catálogo", "remover_livro", None),
    ("tire Macunaíma do catálogo", "remover_livro", None),
    ("exclua o livro O Quinze", "remover_livro", None),
    # outros
    ("Qual o total de vendas?", "total_vendas", None),
    ("Bom dia, tudo bem?", "outro", None),
]


async def main():
    print(f"Modelo: {MODELO}\n")
    acertos, tempos = 0, []
    # Para cada frase: LLM real + regras de conferência (o mesmo que o Atendimento faz),
    # sem acionar os outros agentes nem mexer no banco.
    for texto, acao, situacao in CASOS:
        inicio = time.perf_counter()
        try:
            r = _conferir(texto, await interpretar(texto))
            obtido = r.model_dump(exclude_defaults=True)
            # Acerto = ação certa + valor esperado (situação, preço ou campos da atualização).
            if isinstance(situacao, dict):
                confere = all(getattr(r, campo) == valor for campo, valor in situacao.items())
            else:
                confere = situacao is None or (r.preco if acao == "cadastrar_livro" else r.situacao) == situacao
            ok = r.acao == acao and confere
        except Exception as e:  # erro do LLM conta como falha, sem interromper o teste
            obtido, ok = f"ERRO {type(e).__name__}: {e}", False
        # Tempo de cada frase e resultado na tela (OK ou XX).
        tempos.append(time.perf_counter() - inicio)
        acertos += ok
        print(f"{'OK ' if ok else 'XX '} {tempos[-1]:5.1f}s  {texto!r}\n      -> {obtido}")
    # Resumo: total de acertos e tempo médio por frase.
    print(f"\n{acertos}/{len(CASOS)} acertos · média {sum(tempos) / len(tempos):.1f}s (1ª chamada inclui carregar o modelo)")


if __name__ == "__main__":
    asyncio.run(main())
