"""Agente Atendimento: supervisor do sistema e único agente que usa o LLM.

1. Recebe a mensagem do cliente, usa o LLM para identificar a intenção e envia a tarefa
   ao agente responsável.
2. Recebe o resultado dos agentes e responde ao cliente.
3. Coordena a compensação (saga): se um passo da venda falha, manda desfazer os anteriores.
"""
import httpx
from langchain_core.runnables import RunnableConfig
from pydantic import ValidationError

from src.agentes.base import opcoes
from src.agentes.estado import Estado, mensagem, ultima
from src.agentes.llm import Intencao, interpretar

EU = "atendimento"
TENTATIVAS_LLM = 2

AJUDA = (
    "Posso ajudar com: compras de livros, preço e estoque, situação de pedidos, "
    "cancelamentos, entrada de livros no estoque e o total de vendas. "
    "Ex.: \"Quero 2 Dom Casmurro\" ou \"Como está o pedido 1?\""
)


def _reais(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _titulo(t: str) -> str:
    return t[:1].upper() + t[1:]


# ---------- 1. pedido do cliente -> tarefa para um agente ----------
async def _entender(texto: str, config: RunnableConfig) -> tuple[Intencao | None, str | None]:
    """Devolve (intenção, None) ou (None, mensagem de erro para o cliente)."""
    func = opcoes(config).get("interpretar") or interpretar  # os testes trocam o LLM por regras
    for _ in range(TENTATIVAS_LLM):
        try:
            return await func(texto), None
        except (ValidationError, ValueError):
            continue  # resposta inválida do LLM: tenta mais uma vez
        except (httpx.HTTPError, ConnectionError, TimeoutError) as e:
            return None, f"O atendimento automático está indisponível (Ollama fora do ar ou lento: {type(e).__name__}). Nenhum dado foi alterado; tente novamente."
        except Exception as e:  # ex.: modelo não instalado no Ollama
            return None, f"Erro ao consultar o modelo de linguagem: {e}. Nenhum dado foi alterado."
    return None, "Não entendi seu pedido. Pode reformular? " + AJUDA


PALAVRAS_SITUACAO = {
    "entregue": ("entreg", "receb", "chegou", "chegaram"),
    "em trânsito": ("caminho", "despach", "envi", "saiu", "trânsito", "transito", "transportadora"),
}


def _conferir_situacao(texto: str, intencao: Intencao) -> Intencao:
    """Regra que confere o LLM pequeno: se o texto tiver palavras de uma única situação, ela vale."""
    if intencao.acao != "atualizar_pedido":
        return intencao
    texto = texto.lower()
    achadas = [s for s, palavras in PALAVRAS_SITUACAO.items() if any(p in texto for p in palavras)]
    if len(achadas) == 1:
        intencao.situacao = achadas[0]
    return intencao


def _despachar(intencao: Intencao) -> tuple[str, str, dict] | str:
    """Escolhe o agente e a tarefa. Devolve (destino, tipo, conteudo) ou um texto ao cliente."""
    itens = {i.titulo: i.quantidade for i in intencao.itens}
    acao = intencao.acao
    precisa_pedido = acao in {"consultar_pedido", "atualizar_pedido", "cancelar_pedido"}
    if precisa_pedido and intencao.pedido_id is None:
        return "Qual é o número do pedido?"
    if acao in {"comprar", "repor_estoque"} and not itens:
        return "Quais livros e quantas unidades?"

    if acao == "comprar":
        return "estoque", "venda", {"itens": itens}
    if acao == "consultar_livro":
        return "estoque", "consultar_livros", {"titulo": intencao.itens[0].titulo if intencao.itens else None}
    if acao == "repor_estoque":
        item = intencao.itens[0]
        return "estoque", "repor", {"titulo": item.titulo, "quantidade": item.quantidade}
    if acao == "consultar_pedido":
        return "logistica", "consultar_pedido", {"pedido_id": intencao.pedido_id}
    if acao == "atualizar_pedido":
        if intencao.situacao is None:
            return "Para qual situação? (em trânsito ou entregue)"
        return "logistica", "atualizar_situacao", {"pedido_id": intencao.pedido_id, "situacao": intencao.situacao}
    if acao == "cancelar_pedido":
        return "logistica", "cancelar_pedido", {"pedido_id": intencao.pedido_id}
    if acao == "total_vendas":
        return "financeiro", "total_vendas", {}
    return AJUDA


# ---------- 2. resultado de um agente -> resposta ao cliente ----------
def _itens_texto(itens: dict[str, int]) -> str:
    return ", ".join(f"{q}x {_titulo(t)}" for t, q in itens.items())


def _redigir(tipo: str, d: dict) -> str:
    if tipo == "venda_concluida":
        linhas = [f"- {i['quantidade']}x {_titulo(i['titulo'])}: {_reais(i['valor'])}" for i in d["itens"]]
        return (
            f"Venda concluída! Pedido nº {d['pedido_id']} (situação: pendente).\n\n"
            + "\n".join(linhas)
            + f"\n\n**Total: {_reais(d['total'])}**"
        )
    if tipo == "livros":
        livros = d["livros"]
        linhas = [f"- {_titulo(t)}: {_reais(l['preco_unitario'])} ({l['estoque']} em estoque)" for t, l in livros.items()]
        cabecalho = "Nosso catálogo:\n\n" if len(livros) > 1 else ""
        return cabecalho + "\n".join(linhas)
    if tipo == "reposto":
        (titulo, livro), = d["livros"].items()
        return f"Entrada registrada: {_titulo(titulo)} agora tem {livro['estoque']} unidades."
    if tipo == "pedido":
        p = d["pedido"]
        itens = _itens_texto(p["itens"]) or "sem itens"
        return f"Pedido nº {p['id']} de {p['cliente']} ({p['data']}): **{p['situacao']}**. Itens: {itens}."
    if tipo == "situacao_atualizada":
        p = d["pedido"]
        return f"Pedido nº {p['id']} atualizado: {p['situacao_anterior']} → **{p['situacao']}**."
    if tipo == "cancelamento_concluido":
        texto = f"Pedido nº {d['pedido_id']} cancelado."
        if d.get("itens"):
            texto += f" Livros devolvidos ao estoque ({_itens_texto(d['itens'])})"
            texto += f" e {_reais(d['estornado'])} estornados." if "estornado" in d else "."
        return texto
    if tipo == "totais":
        return (
            f"Vendido: {_reais(d['vendido'])} · Estornado: {_reais(d['estornado'])} · "
            f"**Líquido: {_reais(d['liquido'])}**"
        )
    if tipo == "recusado":
        return f"Não foi possível: {d['motivo']}"
    return f"Ocorreu um problema: {d.get('motivo', tipo)}"


def _responder(texto: str) -> dict:
    return {"mensagens": [mensagem(EU, "cliente", "resposta", {"texto": texto})], "resposta": texto}


# ---------- nó do grafo ----------
async def agente_atendimento(estado: Estado, config: RunnableConfig) -> dict:
    msg = ultima(estado)
    pendentes = estado.get("compensacoes", [])

    if msg["de"] == "cliente":
        intencao, erro = await _entender(msg["conteudo"]["texto"], config)
        if erro:
            return _responder(erro)
        destino = _despachar(_conferir_situacao(msg["conteudo"]["texto"], intencao))
        if isinstance(destino, str):
            return _responder(destino)
        para, tipo, conteudo = destino
        return {"mensagens": [mensagem(EU, para, tipo, conteudo)]}

    # Saga: um passo falhou depois de outros já feitos -> desfaz do último para o primeiro.
    if msg["tipo"] in {"falha", "recusado", "compensado"} and pendentes:
        erro = estado.get("erro") or msg["conteudo"].get("motivo", "")
        proxima = pendentes[-1]
        return {"mensagens": [proxima], "compensacoes": pendentes[:-1], "erro": erro}
    if msg["tipo"] == "compensado":  # última compensação feita
        desfeito = [m["conteudo"]["acao"] for m in estado["mensagens"] if m["tipo"] == "compensado"]
        return _responder(
            f"Não foi possível concluir a venda ({estado.get('erro')}). "
            f"Nenhuma cobrança foi feita e as etapas anteriores foram desfeitas: {'; '.join(desfeito)}."
        )

    return _responder(_redigir(msg["tipo"], msg["conteudo"]))
