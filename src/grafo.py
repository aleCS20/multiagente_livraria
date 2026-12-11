"""Grafo LangGraph: 4 agentes (nós) que trocam mensagens por um estado compartilhado.

O campo "para" da última mensagem decide o próximo nó (roteamento por mensagens):

          cliente
             │
       ┌─ atendimento ─┐  (supervisor, LLM)
       │      │        │
    estoque logistica financeiro   (regras + tools MCP)

Venda:        atendimento → estoque → logistica → financeiro → atendimento
Cancelamento: atendimento → logistica → estoque → financeiro → atendimento
Falha:        ... → atendimento → (compensações em ordem inversa) → atendimento
"""
from langgraph.graph import END, START, StateGraph

from src.agentes.atendimento import agente_atendimento
from src.agentes.estado import AGENTES, Estado, mensagem
from src.agentes.estoque import agente_estoque
from src.agentes.financeiro import agente_financeiro
from src.agentes.logistica import agente_logistica


# Roteador (aresta condicional): lê o destinatário da última mensagem.
# Se for o cliente, o turno termina (END); senão, o grafo vai para o nó do agente destinatário.
def _rotear(estado: Estado) -> str:
    destino = estado["mensagens"][-1]["para"]
    return END if destino == "cliente" else destino


# Monta o grafo: cada agente é um nó; a entrada (START) é sempre o Atendimento (supervisor).
def criar_grafo():
    g = StateGraph(Estado)
    # Nós: a função de cada agente recebe o estado e devolve as mensagens novas.
    g.add_node("atendimento", agente_atendimento)
    g.add_node("estoque", agente_estoque)
    g.add_node("logistica", agente_logistica)
    g.add_node("financeiro", agente_financeiro)
    g.add_edge(START, "atendimento")
    # Arestas condicionais: de qualquer agente pode-se ir a qualquer outro (ou ao fim),
    # conforme o destinatário da mensagem que ele acabou de enviar.
    rotas = {nome: nome for nome in AGENTES} | {END: END}
    for nome in AGENTES:
        g.add_conditional_edges(nome, _rotear, rotas)
    return g.compile()


# Grafo compilado uma única vez e reaproveitado em todos os turnos.
GRAFO = criar_grafo()


async def atender(texto: str, mcp, cliente: str = "Cliente", falhar: set[str] | None = None, interpretar=None) -> Estado:
    """Roda um turno do cliente pelo grafo e devolve o estado final (resposta + mensagens)."""
    # Estado inicial do turno: só a mensagem do cliente para o Atendimento.
    entrada: Estado = {
        "cliente": cliente,
        "mensagens": [mensagem("cliente", "atendimento", "pedido", {"texto": texto})],
        "compensacoes": [],
    }
    # Dados repassados a todos os agentes (não fazem parte do estado):
    # o cliente MCP, os agentes que devem falhar (demonstração da saga) e,
    # nos testes, uma função que substitui o LLM.
    config = {"configurable": {"mcp": mcp, "falhar": falhar or set(), "interpretar": interpretar}}
    return await GRAFO.ainvoke(entrada, config)
