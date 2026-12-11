"""Persistência da livraria em SQLite. Só o servidor MCP usa este módulo.

Tabelas:
    livros  (titulo, preco_unitario, estoque)
    pedidos (id, cliente, situacao, data)
    vendas  (id, pedido_id, titulo, quantidade, valor, data)
          -> um estorno é uma linha com quantidade e valor negativos (histórico preservado).
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from src.config import ARQUIVO_BANCO

# Catálogo original: título -> (preço unitário, estoque). É para cá que o banco volta ao restaurar.
LIVROS_INICIAIS = {
    "dom casmurro": (39.90, 10),
    "o alienista": (24.50, 8),
    "memórias póstumas de brás cubas": (42.00, 5),
    "vidas secas": (35.00, 6),
    "a hora da estrela": (29.90, 4),
    "o cortiço": (32.90, 12),
    "iracema": (22.00, 9),
    "senhora": (27.50, 7),
    "macunaíma": (34.90, 3),
    "capitães da areia": (44.90, 15),
    "grande sertão: veredas": (69.90, 2),
    "o quinze": (31.00, 11),
    "quincas borba": (38.00, 5),
    "a moreninha": (19.90, 14),
    "o guarani": (36.50, 6),
    "triste fim de policarpo quaresma": (33.00, 8),
    "o tempo e o vento": (89.90, 1),
    "gabriela, cravo e canela": (49.90, 9),
    "o auto da compadecida": (28.00, 20),
    "sagarana": (46.00, 4),
}

# Criação das tabelas. Os CHECK são a última barreira: o banco recusa preço <= 0 e estoque negativo.
ESQUEMA = """
CREATE TABLE IF NOT EXISTS livros (
    titulo         TEXT PRIMARY KEY,
    preco_unitario REAL    NOT NULL CHECK (preco_unitario > 0),
    estoque        INTEGER NOT NULL CHECK (estoque >= 0)
);
CREATE TABLE IF NOT EXISTS pedidos (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente  TEXT NOT NULL,
    situacao TEXT NOT NULL,
    data     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vendas (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    pedido_id  INTEGER NOT NULL REFERENCES pedidos (id),
    titulo     TEXT    NOT NULL,
    quantidade INTEGER NOT NULL,
    valor      REAL    NOT NULL,
    data       TEXT    NOT NULL
);
"""


# Data e hora atuais, no formato gravado nas tabelas.
def _agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def _conexao():
    """Abre o banco numa transação: commit se tudo deu certo, rollback se houve erro."""
    # Cria a pasta e, se o arquivo ainda não existir, as tabelas e o catálogo inicial.
    ARQUIVO_BANCO.parent.mkdir(parents=True, exist_ok=True)
    novo = not ARQUIVO_BANCO.exists()
    conn = sqlite3.connect(ARQUIVO_BANCO)
    try:
        with conn:  # o "with" da conexão faz o commit/rollback automático
            conn.executescript(ESQUEMA)
            if novo:
                _carga_inicial(conn)
            yield conn
    finally:
        conn.close()


# Apaga tudo e grava o catálogo original.
def _carga_inicial(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM vendas")
    conn.execute("DELETE FROM pedidos")
    conn.execute("DELETE FROM livros")
    conn.execute("DELETE FROM sqlite_sequence")  # pedidos voltam a começar do nº 1
    conn.executemany(
        "INSERT INTO livros (titulo, preco_unitario, estoque) VALUES (?, ?, ?)",
        [(t, preco, qtd) for t, (preco, qtd) in LIVROS_INICIAIS.items()],
    )


def restaurar() -> None:
    """Volta o banco ao estado original: catálogo inicial, sem pedidos nem vendas."""
    with _conexao() as conn:
        _carga_inicial(conn)


# ---------- livros (Estoque) ----------
# Catálogo completo, na ordem de cadastro: {titulo: {preco_unitario, estoque}}.
def listar_livros() -> dict[str, dict]:
    with _conexao() as conn:
        linhas = conn.execute("SELECT titulo, preco_unitario, estoque FROM livros ORDER BY rowid")
        return {t: {"preco_unitario": p, "estoque": e} for t, p, e in linhas}


# Preço e estoque de um livro (título exato), ou None se não existir.
def obter_livro(titulo: str) -> dict | None:
    with _conexao() as conn:
        linha = conn.execute(
            "SELECT preco_unitario, estoque FROM livros WHERE titulo = ?", (titulo,)
        ).fetchone()
    return {"preco_unitario": linha[0], "estoque": linha[1]} if linha else None


def cadastrar_livro(titulo: str, preco_unitario: float, estoque: int) -> None:
    """Insere um livro novo. A chave primária (titulo) impede cadastro duplicado."""
    with _conexao() as conn:
        conn.execute(
            "INSERT INTO livros (titulo, preco_unitario, estoque) VALUES (?, ?, ?)",
            (titulo, preco_unitario, estoque),
        )


def atualizar_livro(titulo: str, preco_unitario: float | None = None, estoque: int | None = None) -> None:
    """Altera o preço e/ou o estoque (valor exato) de um livro já cadastrado."""
    # Só altera o campo que foi informado (None = manter como está).
    with _conexao() as conn:
        if preco_unitario is not None:
            conn.execute("UPDATE livros SET preco_unitario = ? WHERE titulo = ?", (preco_unitario, titulo))
        if estoque is not None:
            conn.execute("UPDATE livros SET estoque = ? WHERE titulo = ?", (estoque, titulo))


# Apaga o livro do catálogo (o histórico de vendas fica, pois cada venda guarda o título).
def remover_livro(titulo: str) -> None:
    with _conexao() as conn:
        conn.execute("DELETE FROM livros WHERE titulo = ?", (titulo,))


# Nº dos pedidos ainda não entregues nem cancelados que contêm o livro.
def pedidos_abertos_com_livro(titulo: str) -> list[int]:
    with _conexao() as conn:
        linhas = conn.execute(
            """SELECT p.id FROM pedidos p JOIN vendas v ON v.pedido_id = p.id
               WHERE v.titulo = ? AND p.situacao IN ('pendente', 'em trânsito')
               GROUP BY p.id HAVING SUM(v.quantidade) > 0 ORDER BY p.id""",
            (titulo,),
        ).fetchall()
    return [i for (i,) in linhas]


def baixar_estoque(itens: dict[str, int]) -> None:
    """Subtrai as quantidades numa única transação. O CHECK (estoque >= 0) impede estoque negativo."""
    with _conexao() as conn:
        conn.executemany(
            "UPDATE livros SET estoque = estoque - ? WHERE titulo = ?",
            [(q, t) for t, q in itens.items()],
        )


# Soma as quantidades ao estoque (cancelamento, compensação ou entrada de livros).
def devolver_estoque(itens: dict[str, int]) -> None:
    with _conexao() as conn:
        conn.executemany(
            "UPDATE livros SET estoque = estoque + ? WHERE titulo = ?",
            [(q, t) for t, q in itens.items()],
        )


# ---------- pedidos (Logística) ----------
# Cria um pedido e devolve o número gerado pelo banco (AUTOINCREMENT).
def criar_pedido(cliente: str, situacao: str) -> int:
    with _conexao() as conn:
        cursor = conn.execute(
            "INSERT INTO pedidos (cliente, situacao, data) VALUES (?, ?, ?)",
            (cliente, situacao, _agora()),
        )
        return cursor.lastrowid


# Dados de um pedido com os livros vendidos nele, ou None se não existir.
def obter_pedido(pedido_id: int) -> dict | None:
    with _conexao() as conn:
        linha = conn.execute(
            "SELECT id, cliente, situacao, data FROM pedidos WHERE id = ?", (pedido_id,)
        ).fetchone()
        if not linha:
            return None
        # Itens vendidos (soma por título; estornos não entram aqui).
        itens = conn.execute(
            """SELECT titulo, SUM(quantidade) FROM vendas
               WHERE pedido_id = ? AND quantidade > 0 GROUP BY titulo ORDER BY MIN(id)""",
            (pedido_id,),
        ).fetchall()
    return {
        "id": linha[0],
        "cliente": linha[1],
        "situacao": linha[2],
        "data": linha[3],
        "itens": {t: q for t, q in itens},
    }


# Todos os pedidos com o valor líquido (vendas - estornos), para o painel da interface.
def listar_pedidos() -> list[dict]:
    with _conexao() as conn:
        linhas = conn.execute(
            """SELECT p.id, p.cliente, p.situacao, p.data, COALESCE(SUM(v.valor), 0)
               FROM pedidos p LEFT JOIN vendas v ON v.pedido_id = p.id
               GROUP BY p.id ORDER BY p.id"""
        ).fetchall()
    return [
        {"id": i, "cliente": c, "situacao": s, "data": d, "valor": round(v, 2)}
        for i, c, s, d, v in linhas
    ]


# Grava a nova situação (a validação da transição é feita antes, no servidor MCP).
def mudar_situacao(pedido_id: int, situacao: str) -> None:
    with _conexao() as conn:
        conn.execute("UPDATE pedidos SET situacao = ? WHERE id = ?", (situacao, pedido_id))


# ---------- vendas (Financeiro) ----------
def registrar_vendas(pedido_id: int, linhas: list[tuple[str, int, float]]) -> None:
    """linhas: (titulo, quantidade, valor). Negativas = estorno."""
    data = _agora()
    with _conexao() as conn:
        conn.executemany(
            "INSERT INTO vendas (pedido_id, titulo, quantidade, valor, data) VALUES (?, ?, ?, ?, ?)",
            [(pedido_id, t, q, v, data) for t, q, v in linhas],
        )


# Todas as linhas de venda (e estorno) de um pedido, usadas para calcular o estorno.
def vendas_do_pedido(pedido_id: int) -> list[tuple[str, int, float]]:
    with _conexao() as conn:
        return conn.execute(
            "SELECT titulo, quantidade, valor FROM vendas WHERE pedido_id = ? ORDER BY id",
            (pedido_id,),
        ).fetchall()


# Totais da livraria: valores positivos = vendido, negativos = estornado.
def total_vendas() -> dict:
    with _conexao() as conn:
        bruto, estornos = conn.execute(
            """SELECT COALESCE(SUM(CASE WHEN valor > 0 THEN valor END), 0),
                      COALESCE(SUM(CASE WHEN valor < 0 THEN valor END), 0) FROM vendas"""
        ).fetchone()
    return {
        "vendido": round(bruto, 2),
        "estornado": round(-estornos, 2),
        "liquido": round(bruto + estornos, 2),
    }
