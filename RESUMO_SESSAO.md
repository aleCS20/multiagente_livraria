# Resumo do projeto até 11/12/2026 (para continuar em sala de aula)

O `README.md` é a fonte de verdade do projeto (instalação, roteiro de teste e respostas da defesa).

## Situação atual: projeto completo
- 4 agentes num grafo LangGraph: **Atendimento** (supervisor, único com LLM), **Estoque**, **Logística** e **Financeiro** (regras).
- Servidor MCP com **14 tools**; cada agente só chama as tools da sua tag.
- Interface Streamlit (chat + trace das mensagens + painel) e conversa pelo terminal (`python -m src.cli`).
- Todos os arquivos de código estão comentados, trecho a trecho, em português.

### Papel de cada agente
| Agente | Responsabilidade | Tools |
|---|---|---|
| Atendimento | Entende o pedido (LLM + regras de conferência), aciona o agente certo, responde ao cliente e coordena a compensação (saga) | — |
| Estoque | CRUD de livros e estoque: consultar, cadastrar, atualizar (preço/estoque exato), **remover**, baixa, entrada e devolução | 7 |
| Logística | Só as entregas: cria o pedido e reporta a situação (pendente → em trânsito → entregue; cancelado só antes de entregue) | 4 |
| Financeiro | Registra vendas e estornos e informa o total | 3 |

### Fluxos
- Venda: Atendimento → Estoque (baixa) → Logística (cria o pedido) → Financeiro (registra) → Atendimento.
- Cancelamento: Atendimento → Logística (cancela) → Estoque (devolve) → Financeiro (estorna) → Atendimento.
- Falha no meio da venda: o Atendimento desfaz os passos em ordem inversa (botão **Simular falha** na barra lateral).

## O que foi feito em cada sessão
- **08 e 09/12 (PC de casa):** estrutura `src/`, agentes, servidor MCP, grafo, interface, testes, compensação (saga) e correção do Ctrl+C do Streamlit no Windows.
- **10/12 (notebook do curso):**
  - testes rodados no notebook;
  - novas tools `cadastrar_livro` e `atualizar_livro`;
  - regras que conferem o LLM no preço ("R$ 45,90") e no estoque exato;
  - roteiro do README ampliado até o passo 15.
- **11/12 (PC de casa):**
  - comentários em todos os códigos (só comentários: a lógica não mudou);
  - nova tool `remover_livro`, completando o CRUD do Estoque. Ela **recusa** remover um livro que está num pedido pendente ou em trânsito;
  - README: papéis dos agentes corrigidos, respostas 1 a 15 resumidas e roteiro ampliado até o passo 18 (remoção).

## Resultados dos testes (11/12)
| Teste | Resultado |
|---|---|
| `python -m tests.teste_fluxos` (sem LLM) | Todos passaram |
| `python -m tests.teste_llm` (llama3.2:3b, CPU) | **38/38**; ~4,5 s por pedido (1ª chamada ~1 min) |
| Roteiro do README (18 passos) com o LLM real | Todos com a resposta esperada |
| Notebook do curso com GPU (10/12) | 35/35, ~0,5 s por pedido |
| qwen3.5:2b (alternativo) | 10/11, ~17 s por pedido |

## Rodar em sala de aula
Siga **"Rodando o Projeto"** no início do `README.md`. Resumo (PowerShell):
```
git pull
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m tests.teste_fluxos
python -m tests.teste_llm
python -m streamlit run src/ui/app.py
```
- Num computador novo: `git clone`, `python -m venv .venv`, `ollama pull llama3.2:3b` e `copy .env.example .env` (o `.env` e a pasta `dados/` não vão para o GitHub).
- Antes da demonstração, clique em **Nova sessão** (o banco volta ao original e os pedidos voltam a contar do nº 1).
- Se o Ctrl+C não encerrar o Streamlit, feche o terminal pela lixeira do VS Code.

## Próximos passos
1. Commit e push das mudanças de 11/12 (feito pelo usuário).
2. Ensaiar a demonstração com o roteiro do README (passos 1 a 18) e o **Simular falha**.
3. Se o prompt do LLM (`src/agentes/llm.py`) mudar, rodar o `teste_llm` de novo: o modelo pequeno muda de comportamento com os exemplos.
4. Defesas: **11/12** e **15/12**.

## Como retomar com o Claude Code
Abra o Claude Code na pasta do projeto e peça:
> "Leia o RESUMO_SESSAO.md, o README.md e o arquivo exportado mais recente, e vamos continuar o projeto multiagentes."
