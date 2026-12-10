"""Testa os fluxos entre os agentes SEM o LLM (intenções fixas no lugar do Ollama).

Rodar a partir da raiz:  python -m tests.teste_fluxos
O banco é restaurado no início e no fim.
"""
import asyncio

from src.agentes.llm import Intencao, Item
from src.agentes.mcp_cliente import ClienteMCP
from src.banco import repositorio as repo
from src.grafo import atender

INTENCOES = {
    "compra": Intencao(acao="comprar", itens=[Item(titulo="Dom Casmurro", quantidade=2), Item(titulo="macunaima", quantidade=1)]),
    "compra sem estoque": Intencao(acao="comprar", itens=[Item(titulo="o tempo e o vento", quantidade=5)]),
    "livro inexistente": Intencao(acao="consultar_livro", itens=[Item(titulo="dom casmuro")]),
    "catalogo": Intencao(acao="consultar_livro"),
    "pedido 1": Intencao(acao="consultar_pedido", pedido_id=1),
    "transito 1": Intencao(acao="atualizar_pedido", pedido_id=1, situacao="em trânsito"),
    "entregue 1": Intencao(acao="atualizar_pedido", pedido_id=1, situacao="entregue"),
    "cancelar 1": Intencao(acao="cancelar_pedido", pedido_id=1),
    "cancelar 2": Intencao(acao="cancelar_pedido", pedido_id=2),
    "repor": Intencao(acao="repor_estoque", itens=[Item(titulo="sagarana", quantidade=10)]),
    "total": Intencao(acao="total_vendas"),
    "sem numero": Intencao(acao="cancelar_pedido"),
}


async def fixo(texto: str) -> Intencao:
    return INTENCOES[texto]


def caminho(estado) -> str:
    return " → ".join([estado["mensagens"][0]["de"]] + [m["para"] for m in estado["mensagens"]])


async def rodar(mcp, texto, falhar=None):
    estado = await atender(texto, mcp, cliente="Ana", falhar=falhar, interpretar=fixo)
    print(f"\n### {texto}{' (falha: ' + ','.join(falhar) + ')' if falhar else ''}")
    print("   ", caminho(estado))
    print("   ", estado["resposta"].replace("\n", " "))
    return estado


async def main():
    repo.restaurar()
    mcp = await ClienteMCP().conectar()
    try:
        e = await rodar(mcp, "compra")
        assert "Venda concluída" in e["resposta"] and "Pedido nº 1" in e["resposta"]
        assert repo.obter_livro("dom casmurro")["estoque"] == 8
        assert repo.obter_livro("macunaíma")["estoque"] == 2
        assert repo.total_vendas()["vendido"] == round(2 * 39.90 + 34.90, 2)

        e = await rodar(mcp, "compra sem estoque")
        assert caminho(e) == "cliente → atendimento → estoque → atendimento → cliente"
        assert repo.obter_livro("o tempo e o vento")["estoque"] == 1

        e = await rodar(mcp, "livro inexistente")
        assert "dom casmurro" in e["resposta"]  # sugestão

        e = await rodar(mcp, "catalogo")
        assert "Sagarana" in e["resposta"]

        await rodar(mcp, "pedido 1")
        e = await rodar(mcp, "entregue 1")  # pendente -> entregue não pode
        assert "não pode" in e["resposta"]
        await rodar(mcp, "transito 1")

        # Falha no Financeiro: a saga devolve os livros e cancela o pedido 2.
        e = await rodar(mcp, "compra", falhar={"financeiro"})
        assert caminho(e) == (
            "cliente → atendimento → estoque → logistica → financeiro → atendimento"
            " → logistica → atendimento → estoque → atendimento → cliente"
        )
        assert repo.obter_livro("dom casmurro")["estoque"] == 8
        assert repo.obter_pedido(2)["situacao"] == "cancelado"
        assert repo.total_vendas()["vendido"] == round(2 * 39.90 + 34.90, 2)

        # Falha na Logística: só o estoque precisa ser devolvido.
        e = await rodar(mcp, "compra", falhar={"logistica"})
        assert repo.obter_livro("dom casmurro")["estoque"] == 8

        e = await rodar(mcp, "cancelar 2")  # já cancelado pela compensação
        assert "Não foi possível" in e["resposta"]

        e = await rodar(mcp, "cancelar 1")  # em trânsito -> cancelado: devolve e estorna
        assert caminho(e) == "cliente → atendimento → logistica → estoque → financeiro → atendimento → cliente"
        assert repo.obter_livro("dom casmurro")["estoque"] == 10
        assert repo.total_vendas()["liquido"] == 0

        e = await rodar(mcp, "repor")
        assert repo.obter_livro("sagarana")["estoque"] == 14
        await rodar(mcp, "total")
        e = await rodar(mcp, "sem numero")
        assert e["resposta"] == "Qual é o número do pedido?"

        # Permissões: o Financeiro não pode mexer no estoque.
        try:
            await mcp.chamar("financeiro", "baixar_estoque", {"itens": {"iracema": 1}})
            raise AssertionError("deveria negar")
        except PermissionError as erro:
            print("\n### permissão negada ->", erro)
        print("\nTODOS OS TESTES PASSARAM")
    finally:
        await mcp.fechar()
        repo.restaurar()


if __name__ == "__main__":
    asyncio.run(main())
