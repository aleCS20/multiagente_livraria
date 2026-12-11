"""Agente Atendimento: supervisor do sistema e único agente que usa o LLM.

1. Recebe a mensagem do cliente, usa o LLM para identificar a intenção e envia a tarefa
   ao agente responsável.
2. Recebe o resultado dos agentes e responde ao cliente.
3. Coordena a compensação (saga): se um passo da venda falha, manda desfazer os anteriores.
"""
import re

import httpx
from langchain_core.runnables import RunnableConfig
from pydantic import ValidationError

from src.agentes.base import opcoes
from src.agentes.estado import Estado, mensagem, ultima
from src.agentes.llm import Intencao, interpretar

EU = "atendimento"
TENTATIVAS_LLM = 2  # se o LLM devolver um JSON inválido, tenta mais uma vez

# Texto de ajuda, usado quando o pedido não é entendido ou não é da livraria.
AJUDA = (
    "Posso ajudar com: compras de livros, preço e estoque, situação de pedidos, "
    "cancelamentos, cadastro, atualização e remoção de livros, entrada de livros no estoque e o total de vendas. "
    "Ex.: \"Quero 2 Dom Casmurro\" ou \"Como está o pedido 1?\""
)


# Formata um valor em reais no padrão brasileiro: 1234.5 -> "R$ 1.234,50".
def _reais(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# Primeira letra maiúscula, para exibir os títulos ("dom casmurro" -> "Dom casmurro").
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
            # Ollama fora do ar ou lento: responde com erro amigável, sem alterar nada.
            return None, f"O atendimento automático está indisponível (Ollama fora do ar ou lento: {type(e).__name__}). Nenhum dado foi alterado; tente novamente."
        except Exception as e:  # ex.: modelo não instalado no Ollama
            return None, f"Erro ao consultar o modelo de linguagem: {e}. Nenhum dado foi alterado."
    # As tentativas acabaram e o LLM não deu uma resposta válida.
    return None, "Não entendi seu pedido. Pode reformular? " + AJUDA


# ---------- regras que conferem o LLM (o modelo pequeno às vezes erra) ----------

# Palavras (ou começos de palavras) que indicam cada situação de entrega.
PALAVRAS_SITUACAO = {
    "entregue": ("entreg", "receb", "chegou", "chegaram"),
    "em trânsito": ("caminho", "despach", "envi", "saiu", "trânsito", "transito", "transportadora"),
}


# Ações que a regra pode trocar por "atualizar_pedido" quando o texto fala de um pedido.
ACOES_CORRIGIVEIS = {"comprar", "consultar_livro", "repor_estoque", "cadastrar_livro", "atualizar_livro", "remover_livro", "consultar_pedido"}
# "pedido 1", "pedido nº 1", "pedido n. 1" -> captura o número.
NUMERO_PEDIDO = re.compile(r"\bpedido\s*(?:n[º°o.]?\s*)?(\d+)")
# Sinais de pergunta: "?" ou palavras interrogativas (perguntas só consultam, não alteram).
PERGUNTA = re.compile(r"\?|\b(como|onde|qual|quando|já|ja|será|sera|foi mesmo)\b")


def _conferir_situacao(texto: str, intencao: Intencao) -> Intencao:
    """Regras que conferem o LLM pequeno nas mudanças de situação do pedido.

    1. Se o texto tiver palavras de uma única situação, ela vale.
    2. Uma AFIRMAÇÃO sobre o "pedido N" com palavras de uma única situação é uma atualização,
       mesmo que o LLM tenha escolhido outra ação (ex.: "Cliente recebeu o pedido 3" como
       consulta, ou "pedido 1 enviado pela transportadora" como entrada de estoque).
       Perguntas ("?", "como", "onde", "já"...) não mudam nada e ficam como estão.
    """
    texto = texto.lower()
    # Situações cujas palavras aparecem no texto (só conta se for exatamente uma).
    achadas = [s for s, palavras in PALAVRAS_SITUACAO.items() if any(p in texto for p in palavras)]
    numero = NUMERO_PEDIDO.search(texto)
    afirmacao = not PERGUNTA.search(texto)
    # Regra 2: afirmação sobre "pedido N" + uma situação -> atualização do pedido.
    if intencao.acao in ACOES_CORRIGIVEIS and numero and len(achadas) == 1 and afirmacao:
        return Intencao(acao="atualizar_pedido", pedido_id=int(numero.group(1)), situacao=achadas[0])
    # Regra 1: o LLM acertou a ação, mas a situação escrita no texto é que vale.
    if intencao.acao == "atualizar_pedido" and len(achadas) == 1:
        intencao.situacao = achadas[0]
    return intencao


# Preço no texto: "R$ 45,90", "R$45", "59.90" ou "52,00" (com duas casas decimais).
PRECO = re.compile(r"r\$\s*(\d+(?:[.,]\d{1,2})?)|(\d+[.,]\d{2})\b", re.IGNORECASE)


def _conferir_preco(texto: str, intencao: Intencao) -> Intencao:
    """Regra que confere o LLM no cadastro e na atualização: o preço escrito no texto ("R$ 45,90", "59.90") vale."""
    if intencao.acao not in {"cadastrar_livro", "atualizar_livro"}:
        return intencao
    achado = PRECO.search(texto)
    if achado:
        # Troca a vírgula decimal brasileira por ponto antes de converter para número.
        intencao.preco = float((achado.group(1) or achado.group(2)).replace(",", "."))
    return intencao


# "estoque de Iracema para 7", "quantidade de sagarana para 10", "estoque 5" (não pega o 23 de "23,00")
ESTOQUE_EXATO = re.compile(r"\b(?:estoque|quantidade)\b\D{0,30}?(\d+)(?![.,]\d)", re.IGNORECASE)


def _conferir_estoque(texto: str, intencao: Intencao) -> Intencao:
    """Regra que confere o LLM na correção de estoque (valor exato, não soma).

    1. Na atualização de livro, o número que segue "estoque"/"quantidade" é o novo estoque
       (o modelo pequeno costuma colocá-lo em "quantidade", o campo da compra/entrada).
    2. Uma AFIRMAÇÃO como "o estoque de Senhora é 3" é atualização, não consulta.
    """
    achado = ESTOQUE_EXATO.search(texto)
    if not achado or not intencao.itens:
        return intencao
    # Regra 2: afirmação sobre o estoque vira atualização.
    if intencao.acao == "consultar_livro" and not PERGUNTA.search(texto.lower()):
        intencao.acao = "atualizar_livro"
    # Regra 1: preenche o estoque exato se o LLM não preencheu.
    if intencao.acao == "atualizar_livro" and intencao.estoque is None:
        intencao.estoque = int(achado.group(1))
    return intencao


def _conferir(texto: str, intencao: Intencao) -> Intencao:
    """Todas as regras que conferem a interpretação do LLM."""
    # Ordem: situação do pedido -> preço -> estoque exato.
    return _conferir_estoque(texto, _conferir_preco(texto, _conferir_situacao(texto, intencao)))


def _despachar(intencao: Intencao) -> tuple[str, str, dict] | str:
    """Escolhe o agente e a tarefa. Devolve (destino, tipo, conteudo) ou um texto ao cliente."""
    itens = {i.titulo: i.quantidade for i in intencao.itens}
    acao = intencao.acao
    # Dados obrigatórios faltando: pergunta ao cliente antes de acionar qualquer agente.
    precisa_pedido = acao in {"consultar_pedido", "atualizar_pedido", "cancelar_pedido"}
    if precisa_pedido and intencao.pedido_id is None:
        return "Qual é o número do pedido?"
    if acao in {"comprar", "repor_estoque"} and not itens:
        return "Quais livros e quantas unidades?"
    if acao == "remover_livro" and not itens:
        return "Qual livro deve ser removido do catálogo?"
    if acao == "cadastrar_livro" and (not itens or intencao.preco is None):
        return "Para cadastrar um livro novo, informe título, preço e quantidade. Ex.: \"Cadastre o livro O Primo Basílio, preço R$ 45,90, 6 unidades\""

    # Tarefas do Estoque: venda (1º passo), consulta, cadastro, atualização, remoção e entrada de livros.
    if acao == "comprar":
        return "estoque", "venda", {"itens": itens}
    if acao == "consultar_livro":
        return "estoque", "consultar_livros", {"titulo": intencao.itens[0].titulo if intencao.itens else None}
    if acao == "cadastrar_livro":
        item = intencao.itens[0]
        return "estoque", "cadastrar", {"titulo": item.titulo, "preco_unitario": intencao.preco, "quantidade": item.quantidade}
    if acao == "atualizar_livro":
        if not itens or (intencao.preco is None and intencao.estoque is None):
            return "Para atualizar um livro, informe o título e o novo preço e/ou a quantidade em estoque. Ex.: \"Atualize o preço de O Alienista para R$ 25,00\""
        return "estoque", "atualizar_livro", {
            "titulo": intencao.itens[0].titulo, "preco_unitario": intencao.preco, "estoque": intencao.estoque,
        }
    if acao == "remover_livro":
        return "estoque", "remover", {"titulo": intencao.itens[0].titulo}
    if acao == "repor_estoque":
        item = intencao.itens[0]
        return "estoque", "repor", {"titulo": item.titulo, "quantidade": item.quantidade}
    # Tarefas da Logística: consulta, mudança de situação e cancelamento de pedidos.
    if acao == "consultar_pedido":
        return "logistica", "consultar_pedido", {"pedido_id": intencao.pedido_id}
    if acao == "atualizar_pedido":
        if intencao.situacao is None:
            return "Para qual situação? (em trânsito ou entregue)"
        return "logistica", "atualizar_situacao", {"pedido_id": intencao.pedido_id, "situacao": intencao.situacao}
    if acao == "cancelar_pedido":
        return "logistica", "cancelar_pedido", {"pedido_id": intencao.pedido_id}
    # Tarefa do Financeiro.
    if acao == "total_vendas":
        return "financeiro", "total_vendas", {}
    # "outro": não é um pedido da livraria; mostra o que o sistema sabe fazer.
    return AJUDA


# ---------- 2. resultado de um agente -> resposta ao cliente ----------
# Lista de itens em texto: {"dom casmurro": 2} -> "2x Dom casmurro".
def _itens_texto(itens: dict[str, int]) -> str:
    return ", ".join(f"{q}x {_titulo(t)}" for t, q in itens.items())


# Monta o texto da resposta conforme o tipo de resultado que o agente devolveu
# (respostas com texto fixo: o LLM só é usado para entender o pedido).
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
    if tipo == "cadastrado":
        (titulo, livro), = d["livros"].items()  # o resultado tem exatamente um livro
        return (
            f"Livro cadastrado: {_titulo(titulo)} — {_reais(livro['preco_unitario'])}, "
            f"{livro['estoque']} em estoque."
        )
    if tipo == "livro_atualizado":
        # Mostra só o que mudou, no formato "antes → depois".
        antes, depois = d["antes"], d["depois"]
        mudancas = []
        if antes["preco_unitario"] != depois["preco_unitario"]:
            mudancas.append(f"preço {_reais(antes['preco_unitario'])} → **{_reais(depois['preco_unitario'])}**")
        if antes["estoque"] != depois["estoque"]:
            mudancas.append(f"estoque {antes['estoque']} → **{depois['estoque']}**")
        detalhe = "; ".join(mudancas) or "nenhum dado mudou (os valores já eram esses)"
        return f"{_titulo(d['titulo'])} atualizado: {detalhe}."
    if tipo == "removido":
        return (
            f"Livro removido do catálogo: {_titulo(d['titulo'])} "
            f"({_reais(d['preco_unitario'])}, {d['estoque']} em estoque)."
        )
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
    # Veto de um agente (regra de negócio) ou falha técnica.
    if tipo == "recusado":
        return f"Não foi possível: {d['motivo']}"
    return f"Ocorreu um problema: {d.get('motivo', tipo)}"


# Encerra o turno: mensagem para o cliente (o roteador do grafo vai para o END).
def _responder(texto: str) -> dict:
    return {"mensagens": [mensagem(EU, "cliente", "resposta", {"texto": texto})], "resposta": texto}


# ---------- nó do grafo ----------
async def agente_atendimento(estado: Estado, config: RunnableConfig) -> dict:
    msg = ultima(estado)
    pendentes = estado.get("compensacoes", [])

    # Mensagem nova do cliente: LLM -> regras de conferência -> envia a tarefa ao agente certo.
    if msg["de"] == "cliente":
        intencao, erro = await _entender(msg["conteudo"]["texto"], config)
        if erro:
            return _responder(erro)
        texto = msg["conteudo"]["texto"]
        destino = _despachar(_conferir(texto, intencao))
        if isinstance(destino, str):  # faltou dado ou não é pedido da livraria: responde direto
            return _responder(destino)
        para, tipo, conteudo = destino
        return {"mensagens": [mensagem(EU, para, tipo, conteudo)]}

    # Saga: um passo falhou depois de outros já feitos -> desfaz do último para o primeiro.
    if msg["tipo"] in {"falha", "recusado", "compensado"} and pendentes:
        erro = estado.get("erro") or msg["conteudo"].get("motivo", "")
        proxima = pendentes[-1]  # a compensação mais recente é a primeira a ser executada
        return {"mensagens": [proxima], "compensacoes": pendentes[:-1], "erro": erro}
    if msg["tipo"] == "compensado":  # última compensação feita
        # Lista tudo o que foi desfeito para explicar ao cliente.
        desfeito = [m["conteudo"]["acao"] for m in estado["mensagens"] if m["tipo"] == "compensado"]
        return _responder(
            f"Não foi possível concluir a venda ({estado.get('erro')}). "
            f"Nenhuma cobrança foi feita e as etapas anteriores foram desfeitas: {'; '.join(desfeito)}."
        )

    # Resultado normal de um agente: transforma em texto para o cliente.
    return _responder(_redigir(msg["tipo"], msg["conteudo"]))
