"""Utilidades comuns aos agentes."""
import re

from fastmcp.exceptions import ToolError
from langchain_core.runnables import RunnableConfig


class FalhaSimulada(RuntimeError):
    """Falha provocada pela interface para demonstrar a compensação (saga)."""


# Lê os dados extras do turno (cliente MCP, falhas simuladas, LLM de teste) passados pelo grafo.
def opcoes(config: RunnableConfig) -> dict:
    return config.get("configurable", {})


async def usar_tool(config: RunnableConfig, agente: str, tool: str, args: dict | None = None):
    """Chama uma tool MCP em nome do agente.

    Devolve (True, dados) no sucesso ou (False, motivo) quando a tool recusa (regra de negócio)
    ou algo falha (servidor fora do ar, falha simulada). Assim o agente nunca trava o grafo.
    """
    try:
        # Se a interface pediu para este agente falhar, simula o erro antes de chamar a tool.
        if agente in opcoes(config).get("falhar", set()):
            raise FalhaSimulada(f"falha simulada no agente {agente}")
        return True, await opcoes(config)["mcp"].chamar(agente, tool, args)
    except ToolError as e:
        # Recusa de regra de negócio: tira o prefixo técnico e fica só o motivo legível.
        return False, re.sub(r"^Error calling tool '\w+': ", "", str(e))
    except Exception as e:  # falha técnica: isolada no agente e reportada ao Atendimento
        return False, f"{type(e).__name__}: {e}"
