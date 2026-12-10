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

- O banco SQLite (`dados/livraria.db`) é criado automaticamente e volta aos dados originais ao iniciar o app e no botão **Nova sessão**. Os erros das tools do servidor MCP ficam em `dados/servidor_mcp.log`.
- A primeira resposta demora mais porque o Ollama carrega o modelo na memória (cerca de 45 s em CPU; cerca de 3 s com GPU); as seguintes levam poucos segundos em CPU e menos de 1 s com GPU.
- Na barra lateral, **Simular falha** faz a Logística ou o Financeiro falhar durante uma venda, para demonstrar a compensação (saga).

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

Onde conferir:
- abaixo de cada resposta, o expander **"Mensagens entre agentes"** mostra o caminho das mensagens (ex.: no passo 3, `cliente → atendimento → logistica → atendimento → cliente`; no passo 9, a Logística passa para o Estoque, que passa para o Financeiro);
- no painel da direita: a aba **Pedidos** mostra a situação mudando, a aba **Estoque** mostra o Iracema voltando para 9 depois do passo 9 e O primo basílio aparecendo no passo 10 (6 unidades, depois 4 no passo 12) e a aba **Financeiro** mostra "Estornado R$ 22,00".
- os livros cadastrados somem ao clicar em **Nova sessão**, porque o banco volta ao catálogo original.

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
R: Livraria - vendas, consultas, entregas.

2. Por que ele é considerado um sistema multiagente?
R: Ele possui 4 agentes base com responsabilidades definidas.

3. Quem são os agentes e quais são seus objetivos?
R: 
 -3.1 agente atendimento -> realiza o primeiro atendimento do cliente, e conforme o tipo de atendimento se comunica com os demais agentes (bilateral por mensagens) de acordo com as tarefas de cada um;
 -3.2 agente financeiro -> realiza os registros da vendas dos livros;
 -3.3 agente estoque -> realiza consultas, atualizações de estoque, seja saída ou entrada de livros, o cadastro de livros novos no catálogo e a atualização de preço e estoque (valor exato) dos já cadastrados;
 -3.4 agente logística -> realiza as reservas para entregas dos livros vendidos, e atualiza as informações da situação dos livros vendidos ou pedidos realizados;

4. Como os agentes percebem, decidem e agem?
R: 
 -4.1 os agentes se comunicam por mensagens, tendo como principal o **agente atendimento** do sistema;
 -4.2 o "agente financeiro" é acionado apenas para atualizar seu estado financeiro das vendas realizadas e retornar o seu status;
 -4.3 O "agente de estoque" recebe uma notificação do "agente atendimento" para consulta de livros tanto para vendas quanto para filtragem, o mesmo deve manter o estoque de livros atualizado;
 -4.4 o "agente de logística" tem por responsabilidade das entregas dos pedidos, e reportar a atualização dos pedidos.

5. Qual é a arquitetura do sistema?
R: Arquitetura hierárquica (supervisor): o Atendimento centraliza e coordena; os demais agentes têm autonomia no seu domínio.

6. Como os agentes interagem entre si?
R: Por troca de mensagens dentro de um grafo do LangGraph (StateGraph):
   -6.1 cada agente é um nó do grafo; todos compartilham um estado com a lista de mensagens trocadas (remetente, destinatário, tipo e conteúdo);
   -6.2 o Atendimento é o supervisor: recebe a mensagem do cliente e decide qual agente acionar (arestas condicionais);
   -6.3 a comunicação é bilateral: o agente acionado executa a tarefa e devolve uma mensagem de resultado ao Atendimento;
   -6.4 na venda, as mensagens seguem em cadeia: Atendimento → Estoque (dá baixa) → Logística (cria o pedido "pendente") → Financeiro (registra a venda com o nº do pedido) → Atendimento; no cancelamento: Atendimento → Logística (cancela) → Estoque (devolve os livros) → Financeiro (estorna) → Atendimento;
   -6.5 nenhum agente acessa o banco diretamente: todos usam as ferramentas (tools) do servidor MCP.

7. Como as decisões são tomadas?
R: Em dois níveis:
   -7.1 Atendimento (com LLM): interpreta o pedido do cliente, identifica a intenção (venda, consulta de livro, cadastro ou atualização de livro, consulta ou atualização de pedido) e extrai os dados (título, quantidade, preço, estoque, nº do pedido) em formato validado (Pydantic); regras conferem o modelo pequeno: palavras-chave confirmam a situação de entrega (ex.: "despachei" → em trânsito, "o cliente recebeu" → entregue, e uma afirmação sobre o "pedido N" nunca vira consulta nem ação de livro) o preço escrito no texto ("R$ 45,90") prevalece no cadastro e na atualização, e o número após "estoque"/"quantidade" vira o estoque exato ("o estoque de Senhora é 3" é atualização, não consulta);
   -7.2 demais agentes (regras do seu domínio):
       - Estoque: aprova ou recusa a venda conforme a quantidade disponível; recusa cadastrar livro repetido, sem preço ou com preço/quantidade inválidos; recusa atualizar livro inexistente, com preço <= 0 ou estoque negativo;
       - Financeiro: calcula e registra o valor da venda;
       - Logística: só aceita mudanças de situação válidas (pendente → em trânsito → entregue; cancelado apenas antes de entregue);
   -7.3 o Atendimento tem a autoridade sobre o fluxo, mas cada agente pode vetar o que fere sua regra.

 8. Como as tarefas e os recursos são distribuídos?
R: Por especialidade:
   -8.1 cada agente executa apenas as tarefas do seu domínio e só tem acesso às suas tools no servidor MCP;
   -8.2 o banco SQLite (livros, vendas, pedidos) é um recurso compartilhado, acessado somente pelo servidor MCP;
   -8.3 o modelo de LLM (Ollama, local, CPU) é único e compartilhado, usado principalmente pelo Atendimento para
  economizar processamento.

9. Como conflitos são tratados, quando existem?
R:
   -9.1 falta de estoque: o Estoque recusa e o fluxo é interrompido; Financeiro e Logística não são acionados e o Atendimento informa o cliente;
   -9.2 livro inexistente ou pedido ambíguo: o Atendimento pede esclarecimento ao cliente ou mostra as opções disponíveis;
   -9.3 situação de pedido inválida (ex.: entregue → pendente): a Logística recusa a alteração;
   -9.4 cancelamento: a Logística muda o pedido para "cancelado", o Estoque devolve os livros e o Financeiro registra o estorno; pedido já entregue não pode ser cancelado;
   -9.5 ordem do fluxo: a venda só é registrada depois da baixa no estoque, evitando vender o que não existe;
   -9.6 cadastro de livro que já existe (ignorando maiúsculas, acentos e artigo): o Estoque recusa e orienta a registrar uma entrada de estoque; cadastro sem preço: o Atendimento pede os dados antes de acionar o Estoque;
   9.7 mudança de preço depois de uma venda: as vendas já registradas não mudam (cada venda guarda o próprio valor), então um cancelamento estorna o valor pago, não o preço novo.

10. O que acontece quando algum componente falha?
R: As falhas ficam isoladas no agente que falhou:
   -10.1 Ollama fora do ar ou lento demais: o Atendimento responde com uma mensagem de erro amigável e nenhum dado é alterado;
   -10.2 resposta inválida do LLM: a validação (Pydantic) detecta, o sistema tenta mais uma vez e, se falhar, pede ao cliente para reformular;
   -10.3 falha do servidor MCP: o agente devolve o erro ao Atendimento, que avisa o cliente em vez de travar;
   -10.4 falha no meio de uma venda (ex.: estoque baixado, pedido criado e Financeiro falhou): o Atendimento executa as compensações em ordem inversa, cancelando o pedido e devolvendo os livros ao estoque (padrão saga); nenhum valor é cobrado;
   -10.5 dados inconsistentes: o botão "Nova sessão" restaura o banco original;
   -10.6 cada passo e cada erro aparecem no trace da interface, facilitando a demonstração.

11. Quais conceitos estudados foram aplicados?
R: Conceitos aplicados: 
  mensagens entre agentes, arquitetura supervisor, ferramentas via MCP, LangGraph (estado compartilhado e roteamento), isolamento de falhas e compensação.

12. Onde esses conceitos aparecem na implementação?
R:
   -12.1 arquitetura supervisor: `src/agentes/atendimento.py` recebe o cliente, escolhe o agente responsável (`_despachar`) e redige a resposta; os demais agentes sempre devolvem o resultado a ele;
   -12.2 mensagens entre agentes: `src/agentes/estado.py` define a mensagem (remetente, destinatário, tipo, conteúdo) e o estado compartilhado com a lista de mensagens do turno;
   -12.3 LangGraph: `src/grafo.py` monta o StateGraph com os 4 agentes como nós; o destinatário da última mensagem decide o próximo nó (arestas condicionais);
   -12.4 MCP: `src/servidor_mcp/servidor.py` expõe 13 tools, cada uma com a tag do agente dono (o Estoque tem 6: consultar, cadastrar, atualizar, baixar, devolver e repor); `src/agentes/mcp_cliente.py` só deixa cada agente chamar as tools da sua tag;
   -12.5 decisão com LLM e validação: `src/agentes/llm.py` usa o Ollama para devolver a intenção em JSON validado pelo Pydantic (`Intencao`);
   -12.6 regras e veto: `src/agentes/estoque.py`, `logistica.py` e `financeiro.py`, com as validações do servidor (estoque insuficiente, transições de situação permitidas);
   -12.7 isolamento de falhas e compensação: `src/agentes/base.py` (`usar_tool` transforma qualquer erro em mensagem, sem travar o grafo) e a lista `compensacoes` do estado, executada pelo Atendimento em ordem inversa;
   -12.8 interface: `src/ui/app.py` mostra o chat, o trace das mensagens entre agentes e o painel de estoque, pedidos e financeiro.

13. Como o funcionamento do sistema foi testado?
R:
   -13.1 `tests/teste_fluxos.py`: testa os fluxos sem LLM (intenções fixas) e confere o banco a cada passo: venda, falta de estoque, livro inexistente com sugestão, transição de situação inválida, falha simulada no Financeiro e na Logística (compensação), cancelamento com devolução e estorno, cadastro de livro novo (e venda dele em seguida), cadastro repetido ou sem preço recusado, atualização de preço e de estoque exato (com estorno pelo valor original da venda), livro inexistente e estoque negativo recusados, e permissão negada a tool de outro agente;
   -13.2 `tests/teste_llm.py`: mede se o Atendimento identifica a intenção certa em 35 frases com variações (compra, consulta, pedido a caminho, pedido entregue, cancelamento, entrada, cadastro e atualização de livro etc.) e quanto tempo leva;
   -13.3 teste manual pela interface Streamlit, acompanhando o trace das mensagens e o painel lateral.

14. Quais resultados demonstram as vantagens ou desvantagens da solução?
R:
   -14.1 llama3.2:3b (padrão): em CPU (PC de casa), 23/23 intenções corretas, média de cerca de 3 s por pedido (a 1ª chamada leva cerca de 45 s para carregar o modelo); no notebook do curso com GPU (RTX 4050, 6 GB), 35/35 corretas (já com o cadastro e a atualização de livros), média de 0,5 s (1ª chamada cerca de 3 a 6 s);
   -14.2 qwen3.5:2b (alternativo): 10/11 corretas no teste inicial, cerca de 17 s por pedido, e confundiu "saiu para entrega" com "entregue";
   -14.3 sem a regra de conferência, o llama3.2:3b errou 3 de 14 variações sobre a situação de entrega, o que mostra o limite de um modelo pequeno e o ganho de combinar LLM com regras; ao acrescentar os exemplos de cadastro no prompt, o modelo passou a errar 2 frases que acertava antes ("me vê 3 exemplares…" virou consulta e "pedido 1 enviado pela transportadora" virou entrada de estoque); e "O cliente recebeu o pedido 1" (com maiúscula) virou consulta; foi corrigido deixando um único exemplo de cadastro no fim do prompt e reforçando a regra de conferência (uma afirmação sobre o "pedido N" com palavras de uma única situação é atualização; perguntas não mudam nada), por isso o teste_llm deve ser rodado de novo a cada mudança no prompt;
   -14.4 vantagens: só 1 chamada ao LLM por pedido (os outros agentes usam regras), por isso o sistema roda em CPU; falhas não deixam o banco inconsistente (compensação testada); cada agente é testável isoladamente;
   -14.5 desvantagens: mais componentes e mensagens que a versão com 1 agente; as respostas ao cliente são textos fixos (menos naturais); o modelo pequeno depende de exemplos no prompt.

15. Quais são as limitações e possíveis melhorias?
R:
   -15.1 limitações: o Atendimento não lembra os turnos anteriores (ex.: "cancele aquele pedido" sem o número); um cliente por vez; sem login nem pagamento real; não há controle de quem pode mudar a situação do pedido ou cadastrar livros (cliente ou funcionário); não é possível remover livros do catálogo;
   -15.2 melhorias: memória da conversa (checkpointer do LangGraph), LLM também para redigir as respostas (com GPU), remoção de livros, perfis de usuário (cliente/funcionário), agentes em processos separados e mais testes automatizados.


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

2. agente estoque: é responsável pela consulta, baixa e entrada de livros; devolve livros de pedidos cancelados;

3. agente financeiro: o agente financeiro terá comunicação diretamente com o agente atendimento, e será responsável por apenas atualizar os valores das vendas realizadas;

4. agente logística: o agente tratará das diretivas de entregas dos pedidos recebidos pela vendas e atualizará a situação das entregas, se realizadas, em trâmite ou pendente, fluxo:  pedido cancelado/devolvido e devolve o livro ao estoque.

5. fluxo de venda: Atendimento → Estoque (verifica e dá baixa) → Logística (cria o pedido como "pendente") → Financeiro (registra a venda com o nº do pedido) → Atendimento (confirma ao cliente). O pedido é criado antes da venda porque cada venda guarda o nº do seu pedido (vendas.pedido_id).

**As ferramentas (tools) serão tratadas pelo servidor de MCP com as seguintes funcionalidades**

1. cálculo de vendas conforme os pedidos dos clientes;
 1.1 agente de atendimento/vendas
2. vendas totais para mostrar o valor atualizado das vendas;
 2.1 agente de atendimento/vendas
 2.2 agente financeiro
3. CRUD de estoque de acordo com as vendas e entradas de novos ou mais livros;
 3.1 agente de estoque
4. atualizar situação de pedidos, "entregue", "pendente", "cancelado" e "em trânsito";
 4.1 agente de estoque
 4.2 agente de logística
 4.3 consultar pedidos do agente atendimento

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





