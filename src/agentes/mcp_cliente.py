"""Cliente MCP compartilhado pelos agentes.

Abre UMA conexão stdio com o servidor e a mantém aberta (abrir um processo por chamada
seria lento no Windows). Cada agente só pode chamar as tools com a sua tag no servidor.
"""
import sys

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from src.config import RAIZ

ARQUIVO_LOG = RAIZ / "dados" / "servidor_mcp.log"


class ClienteMCP:
    def __init__(self):
        ARQUIVO_LOG.parent.mkdir(parents=True, exist_ok=True)
        transporte = StdioTransport(
            sys.executable,
            ["-m", "src.servidor_mcp.servidor"],
            cwd=str(RAIZ),
            log_file=ARQUIVO_LOG,  # stderr do servidor (erros das tools) vai para o log
        )
        self._client = Client(transporte)
        self.permissoes: dict[str, set[str]] = {}  # agente -> tools permitidas

    async def conectar(self) -> "ClienteMCP":
        await self._client.__aenter__()
        for tool in await self._client.list_tools():
            for tag in (tool.meta or {}).get("fastmcp", {}).get("tags", []):
                self.permissoes.setdefault(tag, set()).add(tool.name)
        return self

    async def fechar(self) -> None:
        await self._client.__aexit__(None, None, None)

    async def chamar(self, agente: str, tool: str, args: dict | None = None):
        """Chama uma tool em nome de um agente. Erros de regra chegam como ToolError."""
        if tool not in self.permissoes.get(agente, set()):
            raise PermissionError(f"O agente {agente} não tem acesso à tool {tool}.")
        resultado = await self._client.call_tool(tool, args or {})
        return resultado.data

    async def ler(self, tool: str, args: dict | None = None):
        """Leitura usada pela interface (painel lateral), fora do fluxo dos agentes."""
        return (await self._client.call_tool(tool, args or {})).data
