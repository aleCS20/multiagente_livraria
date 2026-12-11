"""Interface Streamlit: chat com o Atendimento e o trace das mensagens entre os agentes.

Rodar a partir da raiz, com o venv ativado:
    python -m streamlit run src/ui/app.py

O banco volta ao estado original ao iniciar o app e no botão "Nova sessão".
"""
import asyncio
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # raiz do projeto, para "import src..."

import streamlit as st  # noqa: E402

from src.agentes.atendimento import _reais as reais  # noqa: E402
from src.agentes.mcp_cliente import ClienteMCP  # noqa: E402
from src.banco import repositorio  # noqa: E402
from src.config import MODELO  # noqa: E402
from src.grafo import atender  # noqa: E402

st.set_page_config(page_title="Livraria multiagente", page_icon="📚", layout="wide")

# Ícone de cada participante, usado no chat e no trace das mensagens.
ICONES = {"cliente": "🧑", "atendimento": "💬", "estoque": "📦", "logistica": "🚚", "financeiro": "💰"}


# ---------- recursos criados uma única vez (st.cache_resource) ----------
# O Streamlit roda o script de novo a cada clique; o cache evita recriar o loop e a conexão MCP.

@st.cache_resource
def _loop():
    """Um event loop numa thread própria, reaproveitado entre os reruns do Streamlit."""
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    return loop


# Executa uma função assíncrona (grafo, tools MCP) no loop acima e espera o resultado.
def rodar(coro):
    return asyncio.run_coroutine_threadsafe(coro, _loop()).result()


@st.cache_resource
def _mcp() -> ClienteMCP:
    """Uma conexão com o servidor MCP por processo; é também quando o banco é restaurado."""
    repositorio.restaurar()
    return rodar(ClienteMCP().conectar())


@st.cache_resource
def _vigiar_encerramento() -> None:
    """Faz o Ctrl+C encerrar o terminal.

    No Windows, o Streamlit 1.66 às vezes recebe o Ctrl+C, mostra "Stopping..." e o processo
    não termina (acontece até com um app de uma linha, depois que o navegador corta a conexão).
    Esta thread percebe que o Streamlit está desligando, fecha a conexão MCP, restaura o banco
    e encerra o processo.
    """
    from streamlit.runtime import Runtime
    from streamlit.runtime.runtime import RuntimeState

    def vigiar():
        # Espera o Streamlit começar a desligar (verifica a cada 0,5 s).
        while Runtime.instance().state not in (RuntimeState.STOPPING, RuntimeState.STOPPED):
            time.sleep(0.5)
        time.sleep(1)  # dá ao Streamlit a chance de terminar sozinho
        try:
            asyncio.run_coroutine_threadsafe(_mcp().fechar(), _loop()).result(timeout=3)
        except Exception:
            pass  # o servidor MCP também termina quando o processo pai fecha
        try:
            repositorio.restaurar()
        except Exception:
            pass
        print("\nLivraria encerrada (banco restaurado).", flush=True)
        os._exit(0)  # encerra o processo inteiro, mesmo com threads ainda ativas

    threading.Thread(target=vigiar, name="vigia-encerramento", daemon=True).start()


def _silenciar_erro_conexao_windows() -> None:
    """Esconde o "ConnectionResetError [WinError 10054]" que o asyncio imprime no Windows
    quando o navegador fecha ou recarrega a página (defeito conhecido do Python, inofensivo)."""
    if sys.platform != "win32":
        return
    from asyncio.proactor_events import _ProactorBasePipeTransport

    # Guarda a função original do asyncio (e não aplica o ajuste duas vezes nos reruns).
    original = _ProactorBasePipeTransport._call_connection_lost
    if getattr(original, "_silenciado", False):
        return

    # Versão que chama a original e, se der o ConnectionResetError, termina a limpeza em silêncio.
    def sem_erro(self, exc):
        try:
            original(self, exc)
        except ConnectionResetError:
            # O shutdown() falhou porque o navegador já fechou a conexão: termina a limpeza
            # que o asyncio pulou (fechar o socket e desligá-lo do servidor).
            if self._sock is not None:
                self._sock.close()
                self._sock = None
            if self._server is not None:
                self._server._detach()
                self._server = None
            self._called_connection_lost = True

    # Substitui a função do asyncio pela versão acima.
    sem_erro._silenciado = True
    _ProactorBasePipeTransport._call_connection_lost = sem_erro


_silenciar_erro_conexao_windows()


# ---------- funções de exibição ----------
def _md(texto: str) -> str:
    return texto.replace("$", "\\$")  # senão "R$ ... R$" vira fórmula LaTeX


# Trace do turno: lista numerada "remetente → destinatário · tipo · tool" e o conteúdo em JSON.
def _trace(mensagens: list[dict]) -> None:
    linhas = []
    for i, m in enumerate(mensagens, 1):
        tool = f" · tool `{m['tool']}`" if m.get("tool") else ""
        linhas.append(
            f"{i}. {ICONES.get(m['de'], '')} **{m['de']}** → {ICONES.get(m['para'], '')} "
            f"**{m['para']}** · `{m['tipo']}`{tool}"
        )
    st.markdown("\n".join(linhas))
    with st.popover("Conteúdo das mensagens"):
        st.json(mensagens, expanded=False)


# Mostra uma fala do chat; nas respostas, inclui o expander com o trace e o tempo gasto.
def _mostrar(item: dict) -> None:
    with st.chat_message(item["role"], avatar=ICONES["cliente" if item["role"] == "user" else "atendimento"]):
        st.markdown(_md(item["content"]))
        if item.get("mensagens"):
            with st.expander(f"Mensagens entre agentes ({len(item['mensagens'])}) · {item['tempo']:.1f} s"):
                _trace(item["mensagens"])


# ---------- início da página ----------
# Conexão MCP, vigia do Ctrl+C e histórico do chat (guardado na sessão do navegador).
mcp = _mcp()
_vigiar_encerramento()
if "chat" not in st.session_state:
    st.session_state.chat = []

# ---------- barra lateral ----------
with st.sidebar:
    st.header("⚙️ Sessão")
    cliente = st.text_input("Nome do cliente", value="Cliente")
    # Escolhe um agente para falhar na próxima venda e mostrar a compensação (saga).
    falha = st.radio(
        "Simular falha (demonstra a compensação)",
        ["nenhuma", "logistica", "financeiro"],
        horizontal=True,
        help="O agente escolhido falha ao processar uma venda; o Atendimento desfaz os passos já feitos.",
    )
    # Nova sessão: banco original e chat limpo.
    if st.button("🔄 Nova sessão (restaurar banco)", width="stretch"):
        repositorio.restaurar()
        st.session_state.chat = []
        st.rerun()
    st.caption(f"Modelo: `{MODELO}` (Ollama, local)")

# ---------- chat ----------
st.title("📚 Livraria multiagente")
st.caption(
    "Atendimento (LLM, supervisor) → Estoque · Logística · Financeiro (regras), "
    "trocando mensagens num grafo LangGraph e usando tools de um servidor MCP."
)

# Duas colunas: chat à esquerda, painel com os dados do banco à direita.
col_chat, col_painel = st.columns([3, 2], gap="large")

with col_chat:
    # Redesenha o histórico (o Streamlit apaga a tela a cada rerun).
    for item in st.session_state.chat:
        _mostrar(item)
    # Novo pedido do cliente: roda um turno no grafo e mostra a resposta com o trace.
    if pergunta := st.chat_input("Ex.: Quero 2 Dom Casmurro · Como está o pedido 1? · Cancele o pedido 1"):
        usuario = {"role": "user", "content": pergunta}
        st.session_state.chat.append(usuario)
        _mostrar(usuario)
        try:
            with st.spinner("Os agentes estão trabalhando..."):
                inicio = time.perf_counter()
                falhar = set() if falha == "nenhuma" else {falha}
                estado = rodar(atender(pergunta, mcp, cliente=cliente, falhar=falhar))
            resposta = {
                "role": "assistant",
                "content": estado["resposta"],
                "mensagens": estado["mensagens"],
                "tempo": time.perf_counter() - inicio,
            }
            st.session_state.chat.append(resposta)
            _mostrar(resposta)
        except Exception as e:
            st.error(f"Erro inesperado: {type(e).__name__}: {e}")

# Desenhado depois do chat para já refletir o que os agentes alteraram.
# O painel lê os dados pelas tools do servidor MCP (método ler), sem acessar o banco direto.
with col_painel:
    aba_estoque, aba_pedidos, aba_vendas = st.tabs(["📦 Estoque", "🚚 Pedidos", "💰 Financeiro"])
    # Aba Estoque: catálogo com preço e quantidade.
    with aba_estoque:
        livros = rodar(mcp.ler("consultar_livros"))
        st.dataframe(
            [{"Livro": t.title(), "Preço (R$)": l["preco_unitario"], "Qtd.": l["estoque"]} for t, l in livros.items()],
            hide_index=True,
            height=420,
            column_config={"Preço (R$)": st.column_config.NumberColumn(format="%.2f")},
        )
    # Aba Pedidos: número, cliente, situação e valor de cada pedido.
    with aba_pedidos:
        pedidos = rodar(mcp.ler("listar_pedidos"))
        if pedidos:
            st.dataframe(
                [{"Nº": p["id"], "Cliente": p["cliente"], "Situação": p["situacao"], "Valor (R$)": p["valor"]} for p in pedidos],
                hide_index=True,
                column_config={"Valor (R$)": st.column_config.NumberColumn(format="%.2f")},
            )
        else:
            st.info("Nenhum pedido ainda.")
    # Aba Financeiro: totais vendido, estornado e líquido.
    with aba_vendas:
        totais = rodar(mcp.ler("total_vendas"))
        c1, c2, c3 = st.columns(3)
        c1.metric("Vendido", reais(totais["vendido"]))
        c2.metric("Estornado", reais(totais["estornado"]))
        c3.metric("Líquido", reais(totais["liquido"]))
