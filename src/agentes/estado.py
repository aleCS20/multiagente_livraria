"""Estado compartilhado do grafo e o formato das mensagens trocadas entre os agentes."""
import operator
from typing import Annotated, TypedDict

# Nomes dos agentes: são também os nomes dos nós do grafo e as tags das tools no servidor MCP.
AGENTES = ("atendimento", "estoque", "logistica", "financeiro")


# Formato de uma mensagem entre agentes (ou entre o cliente e o Atendimento).
class Mensagem(TypedDict, total=False):
    de: str  # quem envia: cliente ou um dos AGENTES
    para: str  # quem recebe: cliente ou um dos AGENTES (define o próximo nó do grafo)
    tipo: str  # o que se pede ou se informa, ex.: "venda", "recusado"
    conteudo: dict  # dados da tarefa ou do resultado (itens, nº do pedido, motivo da recusa...)
    tool: str  # tool MCP usada pelo remetente para produzir esta mensagem (se houver)


# Estado que circula pelo grafo durante um turno (um pedido do cliente).
class Estado(TypedDict, total=False):
    cliente: str
    mensagens: Annotated[list[Mensagem], operator.add]  # cada nó só acrescenta
    compensacoes: list[Mensagem]  # passos a desfazer se a venda falhar (saga)
    erro: str  # motivo da falha, guardado enquanto as compensações rodam
    resposta: str  # texto final ao cliente


# Cria uma mensagem; o campo "tool" só entra quando alguma tool foi usada.
def mensagem(de: str, para: str, tipo: str, conteudo: dict | None = None, tool: str | None = None) -> Mensagem:
    m: Mensagem = {"de": de, "para": para, "tipo": tipo, "conteudo": conteudo or {}}
    if tool:
        m["tool"] = tool
    return m


# Última mensagem do turno: é a que o agente atual deve processar.
def ultima(estado: Estado) -> Mensagem:
    return estado["mensagens"][-1]
