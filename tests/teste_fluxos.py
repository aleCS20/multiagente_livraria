"""Testa os fluxos entre os agentes SEM o LLM (intenções fixas no lugar do Ollama).

Rodar a partir da raiz:  python -m tests.teste_fluxos
O banco é restaurado no início e no fim.
"""
import asyncio

from fastmcp.exceptions import ToolError

from src.agentes.llm import Intencao, Item
from src.agentes.mcp_cliente import ClienteMCP
from src.banco import repositorio as repo
from src.grafo import atender

# Intenções prontas, no lugar do que o LLM devolveria (a chave é o "texto" do turno).
# Assim o teste é rápido, não depende do Ollama e testa só as regras dos agentes.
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
    "cadastrar": Intencao(acao="cadastrar_livro", itens=[Item(titulo="O Primo Basílio", quantidade=6)], preco=45.90),
    "cadastrar repetido": Intencao(acao="cadastrar_livro", itens=[Item(titulo="Dom Casmurro", quantidade=3)], preco=39.90),
    "cadastrar sem preço": Intencao(acao="cadastrar_livro", itens=[Item(titulo="Dom Quixote", quantidade=3)]),
    "comprar livro novo": Intencao(acao="comprar", itens=[Item(titulo="primo basilio", quantidade=2)]),
    "novo preço": Intencao(acao="atualizar_livro", itens=[Item(titulo="primo basílio")], preco=50.00),
    "corrigir estoque": Intencao(acao="atualizar_livro", itens=[Item(titulo="Iracema")], estoque=7),
    "preço e estoque": Intencao(acao="atualizar_livro", itens=[Item(titulo="o alienista")], preco=25.00, estoque=3),
    "atualizar sem dados": Intencao(acao="atualizar_livro", itens=[Item(titulo="Iracema")]),
    "atualizar inexistente": Intencao(acao="atualizar_livro", itens=[Item(titulo="dom quixote")], preco=59.90),
    "cancelar 3": Intencao(acao="cancelar_pedido", pedido_id=3),
    "cancelar 4": Intencao(acao="cancelar_pedido", pedido_id=4),
    "comprar iracema":Intencao(acao="comprar", itens=[Item(titulo="iracema", quantidade=1)]),
    "remover iracema": Intencao(acao="remover_livro", itens=[Item(titulo="Iracema")]),
    "remover senhora": Intencao(acao="remover_livro", itens=[Item(titulo="Senhora")]),
    "remover inexistente": Intencao(acao="remover_livro", itens=[Item(titulo="dom quixote")]),
    "remover sem título": Intencao(acao="remover_livro"),
    "total": Intencao(acao="total_vendas"),
    "sem numero": Intencao(acao="cancelar_pedido"),
}


# Substitui o LLM: devolve a intenção fixa correspondente ao texto.
async def fixo(texto: str) -> Intencao:
    return INTENCOES[texto]


# Caminho percorrido pelas mensagens no turno, ex.: "cliente → atendimento → estoque → ...".
def caminho(estado) -> str:
    return " → ".join([estado["mensagens"][0]["de"]] + [m["para"] for m in estado["mensagens"]])


# Roda um turno pelo grafo real (agentes + servidor MCP) e mostra o caminho e a resposta.
async def rodar(mcp, texto, falhar=None):
    estado = await atender(texto, mcp, cliente="Ana", falhar=falhar, interpretar=fixo)
    print(f"\n### {texto}{' (falha: ' + ','.join(falhar) + ')' if falhar else ''}")
    print("   ", caminho(estado))
    print("   ", estado["resposta"].replace("\n", " "))
    return estado


async def main():
    repo.restaurar()
    mcp = await ClienteMCP().conectar()
    # Os passos dependem um do outro (o banco não é restaurado entre eles); cada assert confere o banco.
    try:
        # Venda normal: baixa o estoque e registra o valor.
        e = await rodar(mcp, "compra")
        assert "Venda concluída" in e["resposta"] and "Pedido nº 1" in e["resposta"]
        assert repo.obter_livro("dom casmurro")["estoque"] == 8
        assert repo.obter_livro("macunaíma")["estoque"] == 2
        assert repo.total_vendas()["vendido"] == round(2 * 39.90 + 34.90, 2)

        # Veto do Estoque: o fluxo para no Estoque e Logística/Financeiro não são acionados.
        e = await rodar(mcp, "compra sem estoque")
        assert caminho(e) == "cliente → atendimento → estoque → atendimento → cliente"
        assert repo.obter_livro("o tempo e o vento")["estoque"] == 1

        e = await rodar(mcp, "livro inexistente")
        assert "dom casmurro" in e["resposta"]  # sugestão

        e = await rodar(mcp, "catalogo")
        assert "Sagarana" in e["resposta"]

        # Situações do pedido: consulta, transição inválida (veto da Logística) e despacho.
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

        # Entrada de livros: soma ao estoque (4 + 10).
        e = await rodar(mcp, "repor")
        assert repo.obter_livro("sagarana")["estoque"] == 14

        # Cadastro de livro novo: entra no catálogo e já pode ser vendido.
        e = await rodar(mcp, "cadastrar")
        assert caminho(e) == "cliente → atendimento → estoque → atendimento → cliente"
        assert repo.obter_livro("o primo basílio") == {"preco_unitario": 45.90, "estoque": 6}
        e = await rodar(mcp, "cadastrar repetido")  # já existe: recusa e indica a entrada de estoque
        assert "já está no catálogo" in e["resposta"]
        assert repo.obter_livro("dom casmurro") == {"preco_unitario": 39.90, "estoque": 10}
        e = await rodar(mcp, "cadastrar sem preço")  # o Atendimento pergunta antes de acionar o Estoque
        assert caminho(e) == "cliente → atendimento → cliente" and repo.obter_livro("dom quixote") is None
        e = await rodar(mcp, "comprar livro novo")
        assert "Venda concluída" in e["resposta"] and repo.obter_livro("o primo basílio")["estoque"] == 4
        try:  # regras do servidor: preço e quantidade válidos
            await mcp.chamar("estoque", "cadastrar_livro", {"titulo": "Dom Quixote", "preco_unitario": 0})
            raise AssertionError("deveria recusar preço zero")
        except ToolError as erro:
            print("\n### preço zero recusado ->", erro)

        # Atualização de livro: preço e/ou estoque exato.
        e = await rodar(mcp, "novo preço")
        assert caminho(e) == "cliente → atendimento → estoque → atendimento → cliente"
        assert repo.obter_livro("o primo basílio") == {"preco_unitario": 50.00, "estoque": 4}
        e = await rodar(mcp, "cancelar 3")  # vendido a 45,90: o estorno usa o valor da venda, não o preço novo
        assert "R$ 91,80 estornados" in e["resposta"] and repo.total_vendas()["liquido"] == 0
        e = await rodar(mcp, "corrigir estoque")  # valor exato (9 -> 7), não soma
        assert repo.obter_livro("iracema") == {"preco_unitario": 22.00, "estoque": 7}
        e = await rodar(mcp, "preço e estoque")
        assert repo.obter_livro("o alienista") == {"preco_unitario": 25.00, "estoque": 3}
        assert "R$ 24,50 → **R$ 25,00**" in e["resposta"] and "8 → **3**" in e["resposta"]
        e = await rodar(mcp, "atualizar sem dados")  # o Atendimento pergunta antes de acionar o Estoque
        assert caminho(e) == "cliente → atendimento → cliente"
        e = await rodar(mcp, "atualizar inexistente")
        assert "não encontrado" in e["resposta"] and repo.obter_livro("dom quixote") is None
        try:  # regra do servidor: estoque não pode ser negativo
            await mcp.chamar("estoque", "atualizar_livro", {"titulo": "iracema", "estoque": -1})
            raise AssertionError("deveria recusar estoque negativo")
        except ToolError as erro:
            print("\n### estoque negativo recusado ->", erro)

        # Remoção de livro: recusada se o livro está em pedido em aberto; senão, sai do catálogo.
        e = await rodar(mcp, "comprar iracema")  # pedido nº 4, pendente
        e = await rodar(mcp, "remover iracema")
        assert "pedido em aberto (nº 4)" in e["resposta"] and repo.obter_livro("iracema") is not None
        e = await rodar(mcp, "remover senhora")
        assert caminho(e) == "cliente → atendimento → estoque → atendimento → cliente"
        assert "Livro removido" in e["resposta"] and repo.obter_livro("senhora") is None
        e = await rodar(mcp, "remover inexistente")
        assert "não encontrado" in e["resposta"]
        e = await rodar(mcp, "remover sem título")  # o Atendimento pergunta antes de acionar o Estoque
        assert caminho(e) == "cliente → atendimento → cliente"
        e = await rodar(mcp, "cancelar 4")  # pedido cancelado: o Iracema volta ao estoque...
        e = await rodar(mcp, "remover iracema")  # ...e agora pode ser removido
        assert "Livro removido" in e["resposta"] and repo.obter_livro("iracema") is None
        # Total de vendas e pedido sem número (o Atendimento pergunta, sem acionar agentes).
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
    finally:  # mesmo se um assert falhar: fecha o MCP e restaura o banco
        await mcp.fechar()
        repo.restaurar()


if __name__ == "__main__":
    asyncio.run(main())
