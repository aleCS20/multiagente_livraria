"""Interpretação do pedido do cliente pelo LLM local (Ollama), com saída validada pelo Pydantic."""
from functools import lru_cache
from typing import Literal

from langchain_ollama import ChatOllama
from pydantic import BaseModel, Field

from src.config import MODELO, NUM_CTX, OLLAMA_URL, TIMEOUT_LLM


class Item(BaseModel):
    titulo: str = Field(description="título do livro, como o cliente escreveu")
    quantidade: int = Field(default=1, ge=1)


class Intencao(BaseModel):
    acao: Literal[
        "comprar",
        "consultar_livro",
        "consultar_pedido",
        "atualizar_pedido",
        "cancelar_pedido",
        "repor_estoque",
        "total_vendas",
        "outro",
    ]
    itens: list[Item] = Field(default_factory=list)
    pedido_id: int | None = None
    situacao: Literal["em trânsito", "entregue"] | None = None


INSTRUCOES = """Você classifica o pedido de um cliente de uma livraria. Responda só com o JSON.
Ações:
- comprar: o cliente quer comprar livros (itens com título e quantidade; quantidade padrão 1).
- consultar_livro: perguntar preço/estoque de um livro (itens com o título) ou ver o catálogo (itens vazio).
- consultar_pedido: situação de um pedido (pedido_id).
- atualizar_pedido: mudar a situação de um pedido para "em trânsito" ou "entregue" (pedido_id, situacao).
- cancelar_pedido: cancelar um pedido (pedido_id).
- repor_estoque: chegaram livros para o estoque (itens com título e quantidade).
- total_vendas: total vendido pela livraria.
- outro: qualquer outra coisa.
Exemplos:
"quero 2 dom casmurro e 1 iracema" -> {"acao":"comprar","itens":[{"titulo":"dom casmurro","quantidade":2},{"titulo":"iracema","quantidade":1}]}
"quanto custa vidas secas?" -> {"acao":"consultar_livro","itens":[{"titulo":"vidas secas","quantidade":1}]}
"quais livros vocês têm?" -> {"acao":"consultar_livro","itens":[]}
"como está o pedido 3?" -> {"acao":"consultar_pedido","pedido_id":3}
"o pedido 2 saiu para entrega" -> {"acao":"atualizar_pedido","pedido_id":2,"situacao":"em trânsito"}
"despachei o pedido 7" -> {"acao":"atualizar_pedido","pedido_id":7,"situacao":"em trânsito"}
"o pedido 2 foi entregue" -> {"acao":"atualizar_pedido","pedido_id":2,"situacao":"entregue"}
"o pedido 5 chegou ao cliente" -> {"acao":"atualizar_pedido","pedido_id":5,"situacao":"entregue"}
"o pedido 3 já foi entregue?" -> {"acao":"consultar_pedido","pedido_id":3}
"cancele o pedido 4" -> {"acao":"cancelar_pedido","pedido_id":4}
"desisti da compra, pedido 6" -> {"acao":"cancelar_pedido","pedido_id":6}
"chegaram 10 unidades de sagarana" -> {"acao":"repor_estoque","itens":[{"titulo":"sagarana","quantidade":10}]}
"quanto já vendemos?" -> {"acao":"total_vendas"}"""


@lru_cache(maxsize=1)
def _modelo():
    llm = ChatOllama(
        model=MODELO,
        base_url=OLLAMA_URL,
        temperature=0,
        num_ctx=NUM_CTX,
        num_predict=200,  # o JSON é curto; limita o tempo de geração em CPU
        reasoning=False,  # qwen: sem "pensar" antes de responder
        keep_alive="30m",  # mantém o modelo carregado entre os pedidos
        client_kwargs={"timeout": TIMEOUT_LLM},
    )
    return llm.with_structured_output(Intencao, method="json_schema")


async def interpretar(texto: str) -> Intencao:
    return await _modelo().ainvoke([("system", INSTRUCOES), ("human", texto)])
