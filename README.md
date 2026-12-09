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
 3.1 agente atendimento -> realiza o primeiro atendimento do cliente, e conforme o tipo de atendimento se comunica com os demais agentes (bilateral por mensagens) de acordo com as tarefas de cada um;
 3.2 agente financeiro -> realiza os registros da vendas dos livros;
 3.3 agente estoque -> realiza consultas, atualizações de estoque, seja saída ou entrada de livros;
 3.4 agente logística -> realiza as reservas para entregas dos livros vendidos, e atualiza as informações da situação dos livros vendidos ou pedidos realizados;

4. Como os agentes percebem, decidem e agem?
R: 
 4.1 os agentes se comunicam por mensagens, tendo como principal o **agente atendimento** do sistema;
 4.2 o "agente financeiro" é acionado apenas para atualizar seu estado financeiro das vendas realizadas e retornar o seu status;
 4.3 O "agente de estoque" recebe uma notificação do "agente atendimento" para consulta de livros tanto para vendas quanto para filtragem, o mesmo deve manter o estoque de livros atualizado;
 4.4 o "agente de logística" tem por responsabilidade das entregas dos pedidos, e reportar a atualização dos pedidos.

5. Qual é a arquitetura do sistema?
R: Arquitetura hierárquica (supervisor): o Atendimento centraliza e coordena; os demais agentes têm autonomia no seu domínio.

6. Como os agentes interagem entre si?
R: Por troca de mensagens dentro de um grafo do LangGraph (StateGraph):
   6.1 cada agente é um nó do grafo; todos compartilham um estado com a lista de mensagens trocadas (remetente, destinatário, tipo e conteúdo);
   6.2 o Atendimento é o supervisor: recebe a mensagem do cliente e decide qual agente acionar (arestas condicionais);
   6.3 a comunicação é bilateral: o agente acionado executa a tarefa e devolve uma mensagem de resultado ao Atendimento;
   6.4 na venda, as mensagens seguem em cadeia: Atendimento → Estoque → Financeiro → Logística → Atendimento;
   6.5 nenhum agente acessa o banco diretamente: todos usam as ferramentas (tools) do servidor MCP.

7. Como as decisões são tomadas?
R: Em dois níveis:
   7.1 Atendimento (com LLM): interpreta o pedido do cliente, identifica a intenção (venda, consulta de livro, consulta  ou atualização de pedido) e extrai os dados (título, quantidade, nº do pedido) em formato validado (Pydantic);
   7.2 demais agentes (regras do seu domínio):
       - Estoque: aprova ou recusa a venda conforme a quantidade disponível;
       - Financeiro: calcula e registra o valor da venda;
       - Logística: só aceita mudanças de situação válidas (pendente → em trânsito → entregue; cancelado apenas antes de entregue);
   7.3 o Atendimento tem a autoridade sobre o fluxo, mas cada agente pode vetar o que fere sua regra (ex.: o Estoque recusa a venda sem livros).

 8. Como as tarefas e os recursos são distribuídos?
R: Por especialidade:
   8.1 cada agente executa apenas as tarefas do seu domínio e só tem acesso às suas tools no servidor MCP;
   8.2 o banco SQLite (livros, vendas, pedidos) é um recurso compartilhado, acessado somente pelo servidor MCP;
   8.3 o modelo de LLM (Ollama, local, CPU) é único e compartilhado, usado principalmente pelo Atendimento para
  economizar processamento.

9. Como conflitos são tratados, quando existem?
R:
   9.1 falta de estoque: o Estoque recusa e o fluxo é interrompido; Financeiro e Logística não são acionados e o Atendimento informa o cliente;
   9.2 livro inexistente ou pedido ambíguo: o Atendimento pede esclarecimento ao cliente ou mostra as opções disponíveis;
   9.3 situação de pedido inválida (ex.: entregue → pendente): a Logística recusa a alteração;
   9.4 cancelamento: a Logística muda o pedido para "cancelado", o Estoque devolve os livros e o Financeiro registra o estorno; pedido já entregue não pode ser cancelado;
   9.5 ordem do fluxo: a venda só é registrada depois da baixa no estoque, evitando vender o que não existe.

10. O que acontece quando algum componente falha?
R: As falhas ficam isoladas no agente que falhou:
   10.1 Ollama fora do ar ou lento demais: o Atendimento responde com uma mensagem de erro amigável e nenhum dado é alterado;
   10.2 resposta inválida do LLM: a validação (Pydantic) detecta, o sistema tenta mais uma vez e, se falhar, pede ao cliente para reformular;
   10.3 falha do servidor MCP: o agente devolve o erro ao Atendimento, que avisa o cliente em vez de travar;
   10.4 falha no meio de uma venda (ex.: estoque baixado e Financeiro falhou): ação de compensação, devolvendo os livros ao estoque (padrão saga);
   10.5 dados inconsistentes: o botão "Nova sessão" restaura o banco original;
   10.6 cada passo e cada erro aparecem no trace da interface, facilitando a demonstração.

11. Quais conceitos estudados foram aplicados?
R: Conceitos aplicados: 
  mensagens entre agentes, arquitetura supervisor, ferramentas via MCP, LangGraph (estado compartilhado e roteamento), isolamento de falhas e compensação.

12. Onde esses conceitos aparecem na implementação?
R: 

13. Como o funcionamento do sistema foi testado?
R: 

14. Quais resultados demonstram as vantagens ou desvantagens da solução?
R: 

15. Quais são as limitações e possíveis melhorias?
R: 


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

2. agente estoque: é responsável pela consulta, baixa e entrada de livros; devolve livros de pedidos cancelados Atendimento → Estoque (verifica e dá baixa) → Financeiro (registra a venda) → Logística (cria o pedido como "pendente") → Atendimento (confirma ao cliente)

3. agente financeiro: o agente financeiro terá comunicação diretamente com o agente atendimento, e será responsável por apenas atualizar os valores das vendas realizadas;

4. agente logística: o agente tratará das diretivas de entregas dos pedidos recebidos pela vendas e atualizará a situação das entregas, se realizadas, em trâmite ou pendente, fluxo:  pedido cancelado/devolvido e devolve o livro ao estoque.

5. fluxo de venda: 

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





