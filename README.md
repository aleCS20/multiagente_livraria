**Rodando o Projeto**

*Pré-requisitos*
- Python 3.12
- [Ollama](https://ollama.com) instalado e em execução (roda em CPU, não precisa de GPU)
- Git

*1. Baixar os modelos do Ollama*
```
ollama pull llama3.2:3b
ollama pull qwen3.5:2b
```
O `llama3.2:3b` é o modelo padrão; o `qwen3.5:2b` é opcional (alternativo, mais lento em CPU).

*2. Clonar o projeto e criar o ambiente virtual* (Windows, PowerShell)
```
git clone <url-do-repositorio> multiagente_livraria
cd multiagente_livraria
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
No Linux/macOS, ative com `source .venv/bin/activate` e remova as linhas `pywin32` e `pywin32-ctypes` do `requirements.txt` antes de instalar (são pacotes só do Windows).

*3. Configurar o `.env`*
```
copy .env.example .env
```
No `.env` é possível trocar o modelo (`MODELO=qwen3.5:2b`), o endereço do Ollama, o tamanho do contexto (`NUM_CTX`) e o arquivo do banco. Sem `.env`, o sistema usa os valores padrão (`llama3.2:3b`).

*4. Rodar* (sempre a partir da raiz do projeto, com o venv ativado)

| O quê | Comando |
|---|---|
| Interface Streamlit (chat + trace das mensagens entre agentes) | `python -m streamlit run src/ui/app.py` |
| Conversa pelo terminal | `python -m src.cli` |
| Testes dos fluxos entre agentes (sem LLM) | `python -m tests.teste_fluxos` |
| Teste de interpretação do LLM (acertos e tempo) | `python -m tests.teste_llm` |

- O banco (`dados/livraria.db`) volta aos dados originais ao iniciar o app e no botão **Nova sessão**. Erros das tools MCP ficam em `dados/servidor_mcp.log`.
- A 1ª resposta é mais lenta (o Ollama carrega o modelo): ~1 min em CPU, ~3 s com GPU. Depois: poucos segundos em CPU, < 1 s com GPU.
- **Simular falha** (barra lateral) faz a Logística ou o Financeiro falhar numa venda, para demonstrar a compensação (saga).

*Exemplos de pedidos no chat*
- `Quero 2 Dom Casmurro e 1 Iracema`
- `Quanto custa Vidas Secas?` · `Quais livros vocês têm?`
- `Como está o pedido 1?` · `Onde está meu pedido 1?` · `Meu pedido 1 já foi entregue?` (só consultam)
- A caminho: `O pedido 1 saiu para entrega` · `Despachei o pedido 1` · `O pedido 1 está a caminho`
- Entregue: `O pedido 1 foi entregue` · `O cliente recebeu o pedido 1` · `O pedido 1 chegou ao cliente`
- `Cancele o pedido 1` · `Desisti do pedido 1` · `Não quero mais o pedido 1`
- Entrada de livro já cadastrado: `Chegaram 10 unidades de Sagarana`
- Livro novo no catálogo: `Cadastre o livro O Primo Basílio, preço R$ 45,90, 6 unidades` · `Novo livro: Dom Quixote, R$ 59,90, 3 exemplares`
- Atualizar livro já cadastrado (preço e/ou estoque exato): `Atualize o preço do livro O Alienista para R$ 25,00` · `Corrija o estoque de Iracema para 7 unidades` · `Altere o livro Iracema: preço R$ 23,00 e estoque 5`
- Remover livro do catálogo: `Remova o livro Senhora do catálogo` · `Tire Macunaíma do catálogo`
- `Qual o total de vendas?`

*Roteiro de teste: situações do pedido (a caminho, entregue, cancelado)*

A ideia é acompanhar a vida de um pedido pelo chat: a compra cria o pedido como **pendente** e as frases seguintes mudam a sua situação. Quem decide se a mudança é permitida é o agente **Logística**:
```
pendente ──► em trânsito ──► entregue
   │              │
   └──────────────┴──► cancelado   (só antes de entregue)
```

Clique em **Nova sessão** (os pedidos voltam a contar do nº 1) e digite, uma por vez:

| # | Digite                 | Resposta esperada                        | O que demonstra       |
|---|------------------------|-------------------------------------------|-----------------------|
| 1 | `Quero 2 Dom Casmurro` | Venda concluída! Pedido nº 1 (situação: pendente). Total R$ 79,80 | Venda: Estoque → Logística → Financeiro |
| 2 | `O pedido 1 foi entregue` | Não foi possível: Pedido nº 1 está 'pendente' e não pode ir para 'entregue' | **Veto** da Logística (não pode pular etapa) |
| 3 | `Despachei o pedido 1` | Pedido nº 1 atualizado: pendente → **em trânsito** | Pedido a caminho |
| 4 | `Onde está meu pedido 1?` | Pedido nº 1 …: **em trânsito**. Itens: 2x Dom casmurro | Pergunta só consulta, não muda nada |
| 5 | `O cliente recebeu o pedido 1` | Pedido nº 1 atualizado: em trânsito → **entregue** | Pedido entregue |
| 6 | `Cancele o pedido 1` | Não foi possível: … está 'entregue' e não pode ir para 'cancelado' | Entregue não pode ser cancelado |
| 7 | `Quero 1 Iracema` | Venda concluída! Pedido nº 2 … R$ 22,00 | Novo pedido para testar o cancelamento |
| 8 | `O pedido 2 está a caminho` | pendente → **em trânsito** | Outra frase para "a caminho" |
| 9 | `Desisti do pedido 2` | Pedido nº 2 cancelado. Livros devolvidos… e R$ 22,00 estornados | Cancelamento: Logística → Estoque → Financeiro |
| 10 | `Cadastre o livro O Primo Basílio, preço R$ 45,90, 6 unidades` | Livro cadastrado: O primo basílio — R$ 45,90, 6 em estoque | Cadastro de livro novo pelo Estoque |
| 11 | `Cadastre o livro Dom Casmurro, preço R$ 39,90, 3 unidades` | Não foi possível: 'dom casmurro' já está no catálogo… | **Veto** do Estoque: livro repetido (para somar unidades, use a entrada) |
| 12 | `Quero 2 Primo Basílio` | Venda concluída! Pedido nº 3 … R$ 91,80 | O livro novo já pode ser vendido |
| 13 | `Atualize o preço do livro O Primo Basílio para R$ 50,00` | O primo basílio atualizado: preço R$ 45,90 → **R$ 50,00** | Atualização de preço pelo Estoque |
| 14 | `Cancele o pedido 3` | Pedido nº 3 cancelado… e R$ 91,80 estornados | O estorno usa o valor da venda, não o preço novo |
| 15 | `Corrija o estoque de Iracema para 7 unidades` | Iracema atualizado: estoque 9 → **7** | Correção de estoque: valor exato (não soma, ao contrário de "Chegaram…") |
| 16 | `Quero 1 Vidas Secas` | Venda concluída! Pedido nº 4 … R$ 35,00 | Pedido em aberto para o próximo passo |
| 17 | `Remova o livro Vidas Secas` | Não foi possível: 'vidas secas' está em pedido em aberto (nº 4)… | **Veto** do Estoque: livro ainda pode voltar por cancelamento |
| 18 | `Remova o livro Senhora do catálogo` | Livro removido do catálogo: Senhora (R$ 27,50, 7 em estoque) | Remoção de livro pelo Estoque |

Onde conferir:
- abaixo de cada resposta, o expander **"Mensagens entre agentes"** mostra o caminho das mensagens (ex.: no passo 3, `cliente → atendimento → logistica → atendimento → cliente`; no passo 9, a Logística passa para o Estoque, que passa para o Financeiro);
- no painel da direita: a aba **Pedidos** mostra a situação mudando, a aba **Estoque** mostra o Iracema voltando para 9 depois do passo 9 e O primo basílio aparecendo no passo 10 (6 unidades, depois 4 no passo 12) e a aba **Financeiro** mostra "Estornado R$ 22,00".
- os livros cadastrados somem e os removidos voltam ao clicar em **Nova sessão**, porque o banco volta ao catálogo original.

Nos passos 3, 5, 8 e 9 é possível trocar por outras variações ("O pedido 1 saiu para entrega", "O pedido 1 chegou ao cliente", "Não quero mais o pedido 2"); o resultado deve ser o mesmo.

O que cada teste automático cobre:
- `python -m tests.teste_llm`: só a **interpretação** das frases (ex.: "despachei o pedido 1" → atualizar_pedido, nº 1, "em trânsito"), sem mexer no banco;
- `python -m tests.teste_fluxos`: as **regras** do roteiro acima, sem LLM (transições, recusas, cancelamento e compensação), conferindo o banco a cada passo.


+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
# multiagente_livraria
Multiagente de livraria com atendimento, vendas e estoque

# Atividade de multiagentes de IA #
+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
***O objetivo é fazer um sistema multiagente e explicar os conceitos aplicados no desenvolvimento, podendo ser:***
- Sistema multiagente de LLM.
- Simulações de sistema multiagentes.

#Requisitos mínimos:#
- Ter, no mínimo, 3 agentes interagindo entre si.
- Ser apresentável.

#Algumas perguntas para ajudar a guiar o projeto e treinar para a defesa:#

1. Qual problema o sistema resolve?
R: Atendimento de uma livraria: vendas, consultas, estoque e entregas.

2. Por que ele é considerado um sistema multiagente?
R: Tem 4 agentes com responsabilidades próprias que cooperam trocando mensagens.

3. Quem são os agentes e quais são seus objetivos?
R:
 -3.1 Atendimento -> recebe o cliente, entende o pedido (LLM) e aciona o agente responsável;
 -3.2 Estoque -> mantém o estoque atualizado: CRUD de livros (consultar, cadastrar, atualizar e remover) e baixa, entrada e devolução de livros;
 -3.3 Logística -> faz as entregas dos pedidos e reporta a situação de cada entrega;
 -3.4 Financeiro -> registra vendas e estornos e informa o total vendido.

4. Como os agentes percebem, decidem e agem?
R: Percebem a mensagem recebida, decidem pelas regras do seu domínio (o Atendimento usa o LLM) e agem chamando as suas tools no servidor MCP; depois respondem com uma nova mensagem.

5. Qual é a arquitetura do sistema?
R: Hierárquica (supervisor): o Atendimento coordena; os demais agentes têm autonomia no seu domínio.

6. Como os agentes interagem entre si?
R: Por mensagens (de, para, tipo, conteúdo) num grafo do LangGraph:
   -6.1 cada agente é um nó; o destinatário da mensagem define o próximo nó;
   -6.2 venda: Atendimento → Estoque (baixa) → Logística (cria o pedido) → Financeiro (registra) → Atendimento;
   -6.3 cancelamento: Atendimento → Logística (cancela) → Estoque (devolve) → Financeiro (estorna) → Atendimento;
   -6.4 nenhum agente acessa o banco: todos usam as tools do servidor MCP.

7. Como as decisões são tomadas?
R: Em dois níveis:
   -7.1 Atendimento: o LLM identifica a intenção e os dados (validados pelo Pydantic), e regras simples corrigem os erros do modelo pequeno;
   -7.2 demais agentes: regras do seu domínio, com direito a veto (Estoque recusa venda sem estoque; Logística recusa situação inválida).

8. Como as tarefas e os recursos são distribuídos?
R: Por especialidade: cada agente só acessa as tools do seu domínio; o banco SQLite é acessado só pelo servidor MCP; o LLM é usado só pelo Atendimento.

9. Como conflitos são tratados, quando existem?
R:
   -9.1 falta de estoque: o Estoque recusa e a venda para ali;
   -9.2 livro inexistente ou dado faltando: o Atendimento sugere o título ou pergunta antes de agir;
   -9.3 situação inválida (ex.: entregue → cancelado): a Logística recusa;
   -9.4 livro repetido no cadastro ou livro em pedido em aberto na remoção: o Estoque recusa;
   -9.5 preço alterado após a venda: o estorno usa o valor pago, não o preço novo.

10. O que acontece quando algum componente falha?
R: A falha fica isolada e vira mensagem: Ollama fora do ar ou resposta inválida do LLM geram aviso ao cliente sem alterar dados; se um agente falha no meio da venda, o Atendimento desfaz os passos já feitos em ordem inversa (padrão saga) e nada é cobrado.

11. Quais conceitos estudados foram aplicados?
R: Arquitetura supervisor, mensagens entre agentes, LangGraph (estado e roteamento), tools via MCP, isolamento de falhas e compensação (saga).

12. Onde esses conceitos aparecem na implementação?
R:
   -12.1 supervisor: `src/agentes/atendimento.py`;
   -12.2 mensagens e estado: `src/agentes/estado.py`;
   -12.3 LangGraph: `src/grafo.py`;
   -12.4 MCP: `src/servidor_mcp/servidor.py` (14 tools, cada uma de um agente) e `src/agentes/mcp_cliente.py` (permissões);
   -12.5 LLM: `src/agentes/llm.py`;
   -12.6 regras e veto: `estoque.py`, `logistica.py` e `financeiro.py`;
   -12.7 falhas e saga: `src/agentes/base.py` e a lista `compensacoes` do estado;
   -12.8 interface: `src/ui/app.py`.

13. Como o funcionamento do sistema foi testado?
R:
   -13.1 `tests/teste_fluxos.py` (sem LLM): todos os fluxos e recusas, conferindo o banco a cada passo;
   -13.2 `tests/teste_llm.py`: acertos e tempo do LLM em 38 frases;
   -13.3 teste manual na interface, seguindo o roteiro acima.

14. Quais resultados demonstram as vantagens ou desvantagens da solução?
R:
   -14.1 llama3.2:3b (padrão): 38/38 corretas; ~4,5 s por pedido em CPU e ~0,5 s com GPU (a 1ª chamada carrega o modelo: ~1 min em CPU);
   -14.2 qwen3.5:2b (alternativo): 10/11 corretas, ~17 s por pedido;
   -14.3 sem as regras, o modelo pequeno errou 3 de 14 frases de entrega: combinar LLM com regras deu mais precisão;
   -14.4 vantagens: 1 chamada ao LLM por pedido (roda em CPU), banco sempre consistente e agentes testáveis isoladamente;
   -14.5 desvantagens: mais componentes que a versão com 1 agente, respostas com texto fixo e modelo sensível a mudanças no prompt.

15. Quais são as limitações e possíveis melhorias?
R:
   -15.1 limitações: sem memória entre turnos, um cliente por vez, sem login, pagamento real ou perfis (cliente/funcionário);
   -15.2 melhorias: memória da conversa (checkpointer do LangGraph), LLM para redigir as respostas, perfis de usuário e agentes em processos separados.


***Dia 11 e 15 serão as defesas.***

##############################################################################

**Será aplicado os seguintes conceitos no sistema de multiagentes**

1. arquitetura hierárquica (supervisor) com autoridade entre agentes
2. ferramentas com uso de MCP (chamadas)
3. uso de mensagens entre agentes (comunicação)
4. uso de langgraph

##############################################################################

**Livraria - Multiagentes para atendimento e vendas de livros**

**Descrição do sistema**

 O sistema será uma evolução do sistema de livraria que possuía apenas um agente, este agora
terá 4 agentes (agente atendimento, agente estoque, agente financeiro e agente logística) com as seguintes atribuições;

1. agente atendimento: sua função será o de realizar as vendas e um primeiro atendimento ao cliente, que será simulado pelo usuário. O agente repassará mensagens e atuações ao demais agentes conforme o atendimento do cliente, então ele será autoridade entre níveis;

2. agente estoque: é responsável por manter o estoque de livros atualizado: CRUD de livros (consulta, cadastro, atualização de preço e estoque e remoção), baixa na venda, entrada de livros e devolução dos livros de pedidos cancelados;

3. agente financeiro: o agente financeiro terá comunicação diretamente com o agente atendimento, e será responsável por apenas atualizar os valores das vendas realizadas;

4. agente logística: trata apenas das entregas: cria o pedido de entrega na venda, atualiza a sua situação (pendente, em trânsito, entregue ou cancelado) e reporta essa situação ao Atendimento; no cancelamento, avisa o Estoque, que devolve os livros.

5. fluxo de venda: Atendimento → Estoque (verifica e dá baixa) → Logística (cria o pedido como "pendente") → Financeiro (registra a venda com o nº do pedido) → Atendimento (confirma ao cliente). O pedido é criado antes da venda porque cada venda guarda o nº do seu pedido (vendas.pedido_id).

**As ferramentas (tools) serão tratadas pelo servidor de MCP com as seguintes funcionalidades**

1. cálculo de vendas conforme os pedidos dos clientes;
 1.1 agente de atendimento/vendas
2. vendas totais para mostrar o valor atualizado das vendas;
 2.1 agente de atendimento/vendas
 2.2 agente financeiro
3. CRUD de livros e estoque: consulta, cadastro de livro novo, atualização de preço e estoque, remoção, baixa, entrada e devolução de livros;
 3.1 agente de estoque
4. situação das entregas dos pedidos: "pendente", "em trânsito", "entregue" e "cancelado";
 4.1 agente de logística (cria, atualiza e consulta os pedidos)
 4.2 o agente atendimento consulta os pedidos por meio da logística

**tecnologias do sistema**

1. o sistema utilizará o sqLite para armazenar o banco de dados, o arquivo "livraria.db" será restaurado aos dados originais ao iniciar a sessão e no botão Nova sessão;
 1.1 o banco de dados constará as seguintes tabelas: vendas, livros e pedidos.
 1.2 campos das tabelas:
     - livros (titulo, preco_unitario, estoque)
     - pedidos (id, cliente, situacao, data)
     - vendas (id, pedido_id, titulo, quantidade, valor, data)
2. como interface vamos usar o streamlit, que simulará uma interface de conversa com LLM;
3. será utilizado o Ollama como sistema de LLM localmente;
4. os modelos a serem utilizados serão locais: llama3.2:3b (padrão) e qwen3.5:2b
     (alternativo), escolhidos pelo .env.
5. a linguagem será o python+langchain-ollama e vamos seguir os pacotes já configurados no arquivo de "requirements.txt"
6. uso de arquivo .example ou .env para armazenar variáveis para os modelos e demais configurações do sistema.

###############################################################





