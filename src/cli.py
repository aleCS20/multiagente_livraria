"""Conversa com os agentes no terminal (sem Streamlit), mostrando as mensagens trocadas.

Rodar a partir da raiz:  python -m src.cli
"""
import asyncio
import time

from src.agentes.mcp_cliente import ClienteMCP
from src.banco import repositorio
from src.grafo import atender


# Imprime o caminho das mensagens do turno (de → para, tipo e tool usada) e a resposta final.
def mostrar(estado) -> None:
    for m in estado["mensagens"]:
        tool = f"  [tool: {m['tool']}]" if m.get("tool") else ""
        print(f"  {m['de']:>11} → {m['para']:<11} {m['tipo']}{tool}")
    print(f"\nAtendimento: {estado['resposta']}")


async def main() -> None:
    # Começa com o banco original e uma única conexão com o servidor MCP.
    repositorio.restaurar()
    mcp = await ClienteMCP().conectar()
    print('Digite seu pedido ("sair" encerra e restaura o banco).')
    try:
        # Laço da conversa: cada linha digitada é um turno no grafo; mostra também o tempo gasto.
        while (texto := input("\nVocê: ").strip()).lower() not in {"sair", "exit"}:
            if texto:
                inicio = time.perf_counter()
                mostrar(await atender(texto, mcp))
                print(f"({time.perf_counter() - inicio:.1f} s)")
    except (EOFError, KeyboardInterrupt):
        pass  # Ctrl+C / Ctrl+Z também encerram normalmente
    finally:
        # Sempre fecha a conexão MCP e devolve o banco ao estado original.
        await mcp.fechar()
        repositorio.restaurar()
        print("\nBanco restaurado.")


if __name__ == "__main__":
    asyncio.run(main())
