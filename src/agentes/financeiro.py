"""Agente Financeiro (regras, sem LLM): registra vendas, estornos e totais."""
from langchain_core.runnables import RunnableConfig

from src.agentes.base import usar_tool
from src.agentes.estado import Estado, mensagem, ultima

EU = "financeiro"


# Nó do grafo: lê a última mensagem recebida e decide o que fazer pelo "tipo" da tarefa.
async def agente_financeiro(estado: Estado, config: RunnableConfig) -> dict:
    msg = ultima(estado)
    tipo, dados = msg["tipo"], msg["conteudo"]

    if tipo == "registrar_venda":  # último passo da venda
        ok, r = await usar_tool(config, EU, "registrar_venda", dados)
        if not ok:  # o Atendimento vai desfazer os passos anteriores (compensação)
            return {"mensagens": [mensagem(EU, "atendimento", "falha", {"motivo": r}, "registrar_venda")]}
        # Venda completa: nada mais a compensar.
        return {
            "mensagens": [mensagem(EU, "atendimento", "venda_concluida", r, "registrar_venda")],
            "compensacoes": [],
        }

    if tipo == "estornar":  # último passo do cancelamento
        ok, r = await usar_tool(config, EU, "estornar_venda", {"pedido_id": dados["pedido_id"]})
        if not ok:
            return {"mensagens": [mensagem(EU, "atendimento", "falha", {"motivo": r}, "estornar_venda")]}
        # Junta o valor estornado com os itens devolvidos para o Atendimento montar a resposta.
        conteudo = {**r, "itens": dados["itens"]}
        return {"mensagens": [mensagem(EU, "atendimento", "cancelamento_concluido", conteudo, "estornar_venda")]}

    # Total vendido, estornado e líquido da livraria.
    if tipo == "total_vendas":
        ok, r = await usar_tool(config, EU, "total_vendas")
        resposta = ("totais", r) if ok else ("recusado", {"motivo": r})
        return {"mensagens": [mensagem(EU, "atendimento", *resposta, "total_vendas")]}

    # Tarefa que não é deste agente: recusa em vez de travar o grafo.
    return {"mensagens": [mensagem(EU, "atendimento", "recusado", {"motivo": f"tipo '{tipo}' desconhecido"})]}
