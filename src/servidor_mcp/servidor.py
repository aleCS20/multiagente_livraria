"""Servidor MCP da livraria (FastMCP, transporte stdio). Único componente que acessa o banco.

Cada tool tem a tag do agente dono; src/agentes/mcp_cliente.py só deixa cada agente
chamar as tools da sua tag.

    estoque    -> consultar_livros, cadastrar_livro, atualizar_livro, remover_livro, baixar_estoque,
                  devolver_estoque, repor_estoque
    logistica  -> criar_pedido, consultar_pedido, listar_pedidos, atualizar_situacao
    financeiro -> registrar_venda, estornar_venda, total_vendas

Rodar sozinho (a partir da raiz):  python -m src.servidor_mcp.servidor
"""
import difflib
import re
import unicodedata

from fastmcp import FastMCP

from src.banco import repositorio as repo

mcp = FastMCP("livraria")

SITUACOES = ("pendente", "em trânsito", "entregue", "cancelado")
# Regras da Logística: para onde cada situação pode ir.
TRANSICOES = {
    "pendente": {"em trânsito", "cancelado"},
    "em trânsito": {"entregue", "cancelado"},
    "entregue": set(),
    "cancelado": set(),
}


# ---------- funções auxiliares (não são tools) ----------
# Minúsculas e sem acentos: "Macunaíma" -> "macunaima".
def _sem_acento(texto: str) -> str:
    texto = unicodedata.normalize("NFD", texto.lower().strip())
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


# Remove o artigo inicial: "o alienista" -> "alienista".
def _sem_artigo(texto: str) -> str:
    return re.sub(r"^(o|a|os|as)\s+", "", texto)


def _buscar_titulo(titulo: str) -> str:
    """Acha o título no catálogo, ignorando maiúsculas, acentos e artigo inicial
    ("alienista" = "O Alienista"). Erro com sugestões se não achar."""
    catalogo = list(repo.listar_livros())
    # 1ª tentativa: comparação exata depois de normalizar os dois lados.
    alvo = _sem_artigo(_sem_acento(titulo))
    for t in catalogo:
        if _sem_artigo(_sem_acento(t)) == alvo:
            return t
    # Não achou: procura títulos parecidos (erro de digitação) para sugerir ao cliente.
    alvo = _sem_acento(titulo)
    parecidos = difflib.get_close_matches(alvo, [_sem_acento(t) for t in catalogo], n=3, cutoff=0.6)
    sugestoes = [t for t in catalogo if _sem_acento(t) in parecidos]
    dica = f" Você quis dizer: {'; '.join(sugestoes)}?" if sugestoes else ""
    raise ValueError(f"Livro '{titulo}' não encontrado no catálogo.{dica}")


# Confere os itens de uma venda/devolução e troca os títulos digitados pelos do catálogo
# (somando as quantidades se o mesmo livro aparecer duas vezes).
def _validar_itens(itens: dict[str, int]) -> dict[str, int]:
    if not itens:
        raise ValueError("Informe ao menos um livro.")
    normalizados: dict[str, int] = {}
    for titulo, quantidade in itens.items():
        if quantidade <= 0:
            raise ValueError(f"A quantidade de '{titulo}' deve ser maior que zero.")
        chave = _buscar_titulo(titulo)
        normalizados[chave] = normalizados.get(chave, 0) + quantidade
    return normalizados


# Busca um pedido ou gera erro se o número não existir.
def _pedido(pedido_id: int) -> dict:
    pedido = repo.obter_pedido(pedido_id)
    if pedido is None:
        raise ValueError(f"Pedido nº {pedido_id} não encontrado.")
    return pedido


# Nas tools abaixo, um "raise ValueError" chega ao agente como recusa (ToolError) com a mensagem.

# ======================= Estoque =======================
@mcp.tool(tags={"estoque"})
def consultar_livros(titulo: str | None = None) -> dict[str, dict]:
    """Preço unitário e estoque de um livro, ou de todos se o título for omitido."""
    if titulo:
        chave = _buscar_titulo(titulo)
        return {chave: repo.obter_livro(chave)}
    return repo.listar_livros()


@mcp.tool(tags={"estoque"})
def cadastrar_livro(titulo: str, preco_unitario: float, quantidade: int = 0) -> dict[str, dict]:
    """Cadastra um livro novo no catálogo, com preço unitário e estoque inicial.

    Recusa título vazio, preço <= 0, quantidade negativa e livro já cadastrado
    (para somar unidades a um livro existente, use repor_estoque).
    """
    # Padroniza o título: espaços simples e minúsculas, como os do catálogo.
    titulo = " ".join(titulo.split()).lower()
    # Validações (regras do Estoque).
    if not titulo:
        raise ValueError("Informe o título do livro.")
    if preco_unitario <= 0:
        raise ValueError("O preço unitário deve ser maior que zero.")
    if quantidade < 0:
        raise ValueError("A quantidade inicial não pode ser negativa.")
    # Livro repetido (ignorando maiúsculas, acentos e artigo): recusa e orienta a dar entrada.
    alvo = _sem_artigo(_sem_acento(titulo))
    for existente in repo.listar_livros():
        if _sem_artigo(_sem_acento(existente)) == alvo:
            raise ValueError(
                f"'{existente}' já está no catálogo. Para somar unidades, registre uma entrada "
                f"(ex.: \"Chegaram 5 unidades de {existente}\")."
            )
    repo.cadastrar_livro(titulo, round(preco_unitario, 2), quantidade)
    return {titulo: repo.obter_livro(titulo)}


@mcp.tool(tags={"estoque"})
def atualizar_livro(titulo: str, preco_unitario: float | None = None, estoque: int | None = None) -> dict:
    """Altera dados de um livro já cadastrado: o preço unitário e/ou o estoque (valor exato,
    ex.: correção após contagem; para somar uma entrada de livros, use repor_estoque).

    Vendas já registradas não mudam: cada venda guarda o próprio valor.
    """
    # Validações: precisa de ao menos um dado novo, e os valores têm de ser válidos.
    if preco_unitario is None and estoque is None:
        raise ValueError("Informe o novo preço e/ou a nova quantidade em estoque.")
    if preco_unitario is not None and preco_unitario <= 0:
        raise ValueError("O preço unitário deve ser maior que zero.")
    if estoque is not None and estoque < 0:
        raise ValueError("O estoque não pode ser negativo.")
    chave = _buscar_titulo(titulo)
    # Guarda os valores de antes para a resposta mostrar "antes → depois".
    antes = repo.obter_livro(chave)
    repo.atualizar_livro(
        chave, round(preco_unitario, 2) if preco_unitario is not None else None, estoque
    )
    return {"titulo": chave, "antes": antes, "depois": repo.obter_livro(chave)}


@mcp.tool(tags={"estoque"})
def remover_livro(titulo: str) -> dict:
    """Remove um livro do catálogo.

    Recusa livro inexistente e livro que está num pedido em aberto (pendente ou em trânsito),
    porque um cancelamento futuro precisaria devolvê-lo ao estoque.
    """
    chave = _buscar_titulo(titulo)
    # Veto do Estoque: o livro ainda pode voltar ao estoque por um cancelamento.
    abertos = repo.pedidos_abertos_com_livro(chave)
    if abertos:
        numeros = ", ".join(f"nº {i}" for i in abertos)
        raise ValueError(
            f"'{chave}' está em pedido em aberto ({numeros}). Remova depois da entrega ou do cancelamento."
        )
    # Guarda os dados para a resposta e apaga o livro.
    livro = repo.obter_livro(chave)
    repo.remover_livro(chave)
    return {"titulo": chave, **livro}


@mcp.tool(tags={"estoque"})
def baixar_estoque(itens: dict[str, int]) -> dict[str, int]:
    """Dá baixa nos livros de uma venda. Ou baixa tudo, ou nada (recusa se faltar estoque).

    Args:
        itens: título -> quantidade, ex.: {"dom casmurro": 2}.
    Returns:
        Os itens com os títulos como estão no catálogo.
    """
    venda = _validar_itens(itens)
    # Confere TODOS os livros antes de baixar qualquer um (veto do Estoque).
    for titulo, quantidade in venda.items():
        disponivel = repo.obter_livro(titulo)["estoque"]
        if disponivel < quantidade:
            raise ValueError(
                f"Estoque insuficiente de '{titulo}': pedido {quantidade}, disponível {disponivel}."
            )
    repo.baixar_estoque(venda)
    return venda


@mcp.tool(tags={"estoque"})
def devolver_estoque(itens: dict[str, int]) -> dict[str, int]:
    """Devolve livros ao estoque (pedido cancelado ou compensação de venda que falhou)."""
    devolucao = _validar_itens(itens)
    repo.devolver_estoque(devolucao)
    # Devolve o estoque atualizado de cada livro.
    return {t: repo.obter_livro(t)["estoque"] for t in devolucao}


@mcp.tool(tags={"estoque"})
def repor_estoque(titulo: str, quantidade: int) -> dict[str, dict]:
    """Entrada de livros: soma unidades ao estoque de um livro já cadastrado."""
    if quantidade <= 0:
        raise ValueError("A quantidade de entrada deve ser maior que zero.")
    chave = _buscar_titulo(titulo)
    repo.devolver_estoque({chave: quantidade})  # mesma operação de soma usada na devolução
    return {chave: repo.obter_livro(chave)}


# ======================= Logística =======================
@mcp.tool(tags={"logistica"})
def criar_pedido(cliente: str) -> dict:
    """Cria um pedido de entrega com situação 'pendente'."""
    pedido_id = repo.criar_pedido(cliente.strip() or "Cliente", "pendente")
    return _pedido(pedido_id)


@mcp.tool(tags={"logistica"})
def consultar_pedido(pedido_id: int) -> dict:
    """Situação, cliente, data e itens de um pedido."""
    return _pedido(pedido_id)


@mcp.tool(tags={"logistica"})
def listar_pedidos() -> list[dict]:
    """Todos os pedidos com situação e valor líquido."""
    return repo.listar_pedidos()


@mcp.tool(tags={"logistica"})
def atualizar_situacao(pedido_id: int, situacao: str) -> dict:
    """Muda a situação de um pedido, respeitando o fluxo:
    pendente -> em trânsito -> entregue; cancelado só antes de entregue.
    """
    # Padroniza o texto ("Em transito" -> "em trânsito") e confere se a situação existe.
    situacao = situacao.lower().strip().replace("transito", "trânsito")
    if situacao not in SITUACOES:
        raise ValueError(f"Situação '{situacao}' inválida. Use: {', '.join(SITUACOES)}.")
    pedido = _pedido(pedido_id)
    atual = pedido["situacao"]
    # Veto da Logística: só aceita as transições previstas em TRANSICOES.
    if situacao not in TRANSICOES[atual]:
        permitidas = ", ".join(sorted(TRANSICOES[atual])) or "nenhuma"
        raise ValueError(
            f"Pedido nº {pedido_id} está '{atual}' e não pode ir para '{situacao}' "
            f"(permitido: {permitidas})."
        )
    repo.mudar_situacao(pedido_id, situacao)
    return {**_pedido(pedido_id), "situacao_anterior": atual}


# ======================= Financeiro =======================
@mcp.tool(tags={"financeiro"})
def registrar_venda(pedido_id: int, itens: dict[str, int]) -> dict:
    """Calcula o valor (preço unitário x quantidade) e registra a venda de um pedido."""
    _pedido(pedido_id)  # o pedido precisa existir (a Logística o cria antes)
    venda = _validar_itens(itens)
    # Uma linha por livro, com o valor calculado pelo preço atual do catálogo.
    linhas = []
    for titulo, quantidade in venda.items():
        preco = repo.obter_livro(titulo)["preco_unitario"]
        linhas.append((titulo, quantidade, round(preco * quantidade, 2)))
    repo.registrar_vendas(pedido_id, linhas)
    return {
        "pedido_id": pedido_id,
        "itens": [{"titulo": t, "quantidade": q, "valor": v} for t, q, v in linhas],
        "total": round(sum(v for _, _, v in linhas), 2),
    }


@mcp.tool(tags={"financeiro"})
def estornar_venda(pedido_id: int) -> dict:
    """Estorna (lança valores negativos) tudo o que foi vendido num pedido."""
    linhas = repo.vendas_do_pedido(pedido_id)
    # Saldo por livro (vendas - estornos anteriores), para não estornar duas vezes.
    saldo: dict[str, tuple[int, float]] = {}
    for titulo, quantidade, valor in linhas:
        q, v = saldo.get(titulo, (0, 0.0))
        saldo[titulo] = (q + quantidade, v + valor)
    # O estorno usa o valor gravado na venda, não o preço atual do livro.
    estorno = [(t, -q, -round(v, 2)) for t, (q, v) in saldo.items() if q > 0]
    if not estorno:
        raise ValueError(f"Pedido nº {pedido_id} não tem valores a estornar.")
    repo.registrar_vendas(pedido_id, estorno)
    return {"pedido_id": pedido_id, "estornado": round(-sum(v for _, _, v in estorno), 2)}


@mcp.tool(tags={"financeiro"})
def total_vendas() -> dict:
    """Total vendido, total estornado e valor líquido da livraria."""
    return repo.total_vendas()


# Inicia o servidor; o ClienteMCP o abre como processo filho e conversa por stdin/stdout.
if __name__ == "__main__":
    mcp.run(show_banner=False)  # transporte stdio
