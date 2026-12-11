"""Agente Logística (regras, sem LLM): pedidos de entrega e suas situações.

Fluxo válido: pendente -> em trânsito -> entregue; cancelado só antes de entregue
(a regra é conferida pela tool atualizar_situacao do servidor MCP).
"""
from langchain_core.runnables import RunnableConfig

from src.agentes.base import usar_tool
from src.agentes.estado import Estado, mensagem, ultima

EU = "logistica"


# Nó do grafo: lê a última mensagem recebida e decide o que fazer pelo "tipo" da tarefa.
async def agente_logistica(estado: Estado, config: RunnableConfig) -> dict:
    msg = ultima(estado)
    tipo, dados = msg["tipo"], msg["conteudo"]

    if tipo == "criar_pedido":  # venda: Estoque -> Logística -> Financeiro
        ok, r = await usar_tool(config, EU, "criar_pedido", {"cliente": estado.get("cliente", "Cliente")})
        if not ok:
            return {"mensagens": [mensagem(EU, "atendimento", "falha", {"motivo": r}, "criar_pedido")]}
        # Pedido criado: se o Financeiro falhar, este pedido precisa ser cancelado (compensação).
        desfazer = mensagem("atendimento", EU, "compensar_pedido", {"pedido_id": r["id"]})
        # Passa ao Financeiro o nº do pedido e os itens para registrar a venda.
        conteudo = {"pedido_id": r["id"], "itens": dados["itens"]}
        return {
            "mensagens": [mensagem(EU, "financeiro", "registrar_venda", conteudo, "criar_pedido")],
            "compensacoes": [*estado.get("compensacoes", []), desfazer],
        }

    # Consulta da situação de um pedido (não altera nada).
    if tipo == "consultar_pedido":
        ok, r = await usar_tool(config, EU, "consultar_pedido", {"pedido_id": dados["pedido_id"]})
        resposta = ("pedido", {"pedido": r}) if ok else ("recusado", {"motivo": r})
        return {"mensagens": [mensagem(EU, "atendimento", *resposta, "consultar_pedido")]}

    # Mudança de situação (em trânsito / entregue); o servidor veta transições inválidas.
    if tipo == "atualizar_situacao":
        ok, r = await usar_tool(config, EU, "atualizar_situacao", dados)
        resposta = ("situacao_atualizada", {"pedido": r}) if ok else ("recusado", {"motivo": r})
        return {"mensagens": [mensagem(EU, "atendimento", *resposta, "atualizar_situacao")]}

    if tipo == "cancelar_pedido":  # Logística -> Estoque (devolve) -> Financeiro (estorna)
        args = {"pedido_id": dados["pedido_id"], "situacao": "cancelado"}
        ok, r = await usar_tool(config, EU, "atualizar_situacao", args)
        if not ok:  # ex.: pedido já entregue ou já cancelado
            return {"mensagens": [mensagem(EU, "atendimento", "recusado", {"motivo": r}, "atualizar_situacao")]}
        conteudo = {"pedido_id": r["id"], "itens": r["itens"]}
        if not r["itens"]:  # pedido sem venda registrada: nada a devolver nem estornar
            return {"mensagens": [mensagem(EU, "atendimento", "cancelamento_concluido", conteudo, "atualizar_situacao")]}
        # Pedido cancelado: o Estoque devolve os livros (e depois passa ao Financeiro).
        return {"mensagens": [mensagem(EU, "estoque", "devolver_livros", conteudo, "atualizar_situacao")]}

    if tipo == "compensar_pedido":  # saga: cancela o pedido de uma venda que falhou
        args = {"pedido_id": dados["pedido_id"], "situacao": "cancelado"}
        ok, r = await usar_tool(config, EU, "atualizar_situacao", args)
        conteudo = {"acao": f"pedido nº {dados['pedido_id']} cancelado", "ok": ok, "detalhe": r}
        return {"mensagens": [mensagem(EU, "atendimento", "compensado", conteudo, "atualizar_situacao")]}

    # Tarefa que não é deste agente: recusa em vez de travar o grafo.
    return {"mensagens": [mensagem(EU, "atendimento", "recusado", {"motivo": f"tipo '{tipo}' desconhecido"})]}
