"""Agente Estoque (regras, sem LLM): consulta, cadastro de livro novo, atualização de preço/estoque, baixa, devolução e entrada de livros.

Veta a venda quando falta livro: o fluxo para aqui e Logística/Financeiro não são acionados.
"""
from langchain_core.runnables import RunnableConfig

from src.agentes.base import usar_tool
from src.agentes.estado import Estado, mensagem, ultima

EU = "estoque"


async def agente_estoque(estado: Estado, config: RunnableConfig) -> dict:
    msg = ultima(estado)
    tipo, dados = msg["tipo"], msg["conteudo"]

    if tipo == "venda":
        ok, r = await usar_tool(config, EU, "baixar_estoque", {"itens": dados["itens"]})
        if not ok:
            return {"mensagens": [mensagem(EU, "atendimento", "recusado", {"motivo": r}, "baixar_estoque")]}
        # Baixa feita: se algo falhar adiante, estes livros precisam voltar (compensação).
        desfazer = mensagem("atendimento", EU, "compensar_estoque", {"itens": r})
        return {
            "mensagens": [mensagem(EU, "logistica", "criar_pedido", {"itens": r}, "baixar_estoque")],
            "compensacoes": [*estado.get("compensacoes", []), desfazer],
        }

    if tipo == "consultar_livros":
        ok, r = await usar_tool(config, EU, "consultar_livros", {"titulo": dados.get("titulo")})
        resposta = ("livros", {"livros": r}) if ok else ("recusado", {"motivo": r})
        return {"mensagens": [mensagem(EU, "atendimento", *resposta, "consultar_livros")]}

    if tipo == "repor":
        ok, r = await usar_tool(config, EU, "repor_estoque", dados)
        resposta = ("reposto", {"livros": r}) if ok else ("recusado", {"motivo": r})
        return {"mensagens": [mensagem(EU, "atendimento", *resposta, "repor_estoque")]}

    if tipo == "cadastrar":
        ok, r = await usar_tool(config, EU, "cadastrar_livro", dados)
        resposta = ("cadastrado", {"livros": r}) if ok else ("recusado", {"motivo": r})
        return {"mensagens": [mensagem(EU, "atendimento", *resposta, "cadastrar_livro")]}

    if tipo == "atualizar_livro":
        ok, r = await usar_tool(config, EU, "atualizar_livro", dados)
        resposta = ("livro_atualizado", r) if ok else ("recusado", {"motivo": r})
        return {"mensagens": [mensagem(EU, "atendimento", *resposta, "atualizar_livro")]}

    if tipo == "devolver_livros":  # cancelamento: Logística -> Estoque -> Financeiro
        ok, r = await usar_tool(config, EU, "devolver_estoque", {"itens": dados["itens"]})
        if not ok:
            return {"mensagens": [mensagem(EU, "atendimento", "falha", {"motivo": r}, "devolver_estoque")]}
        return {"mensagens": [mensagem(EU, "financeiro", "estornar", dados, "devolver_estoque")]}

    if tipo == "compensar_estoque":  # saga: desfaz a baixa de uma venda que falhou
        ok, r = await usar_tool(config, EU, "devolver_estoque", {"itens": dados["itens"]})
        conteudo = {"acao": "livros devolvidos ao estoque", "ok": ok, "detalhe": r}
        return {"mensagens": [mensagem(EU, "atendimento", "compensado", conteudo, "devolver_estoque")]}

    return {"mensagens": [mensagem(EU, "atendimento", "recusado", {"motivo": f"tipo '{tipo}' desconhecido"})]}
