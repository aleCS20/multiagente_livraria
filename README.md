# multiagente_livraria
Multiagente de livraria com atendimento, vendas e estoque

# Atividade de multiagentes de IA #
+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
***O objetivo é fazer um sistema multiagente e explicar os conceitos aplicados no desenvolvimento, podendo ser:***
- Sistema multiagente de LLM.
- Simulações de sistema multiagentes.

#Requisitos mínimos:#
- Ter, no mínimo, 3 agentes interagindo entre si.
- Ser apresentavel.

#Algumas perguntas para ajudar a guiar o projeto e treinar para a defesa:#

1. Qual problema o sistema resolve?
R: Biblioteca de livros - vendas, consultas, entregas.

2. Por que ele é considerado um sistema multiagente?
R: Ele possui 4 agentes base com responsabilidades definidas.

3. Quem são os agentes e quais são seus objetivos?
R: 
 3.1 agente atendimento -> realiza o primeiro antendimento do cliente, e conforme o tipo de atendimento se comunica com os demais agentes (bilateral por mensagens) de acordo com as tarefas de cada um;
 3.2 agente financeiro -> realiza os registros da vendas dos livros;
 3.3 agente estoque -> realiza consultas, atualizações de estoque, seja saída ou entrada de livros;
 3.4 agente logística -> realiza as reservas para entregas dos livros vendidos, e atualiza as informações da situação dos livros vendidos ou pedidos realizados;

4. Como os agentes percebem, decidem e agem?
R: 
 4.1 os agentes se comunicam por mensagens, tendo como principal o **agente atendimento** do sistema;
 4.2 o "agente financeiro" é acionado apenas para atualizar seu estado financeiro das vendas realizadas e retornar o seu status;
 4.3 O "agente de estoque" recebe uma notificação do "agente atendimento" para consulta de livros tanto para vendas quanto para filtragem, o mesmo deve manter o estoque de livros atualizado;
 4.4 o "agente de logística" tem por responsabilidade das entregas dos pedidos, e reportar a atualização dos pedidos, tanto ao estoque quanto ao atendimento, se necessário.

5. Qual é a arquitetura do sistema?
R: Arquitetura híbrida -> centralizada e autoridade entre níveis (agentes).

6. Como os agentes interagem entre si?
R: 

7. Como as decisões são tomadas?
R: 

8. Como as tarefas e os recursos são distribuídos?
R: 

9. Como conflitos são tratados, quando existem?
R: 

10. O que acontece quando algum componente falha?
R: 

11. Quais conceitos estudados foram aplicados?
R: Conceitos aplicados: 
 11.1 - uso de mensagens na comunicação entre os agentes;
 11.2 - escopo de falhas entre agentes;
 11.3 - MCPs com as ferramentas;

12. Onde esses conceitos aparecem na implementação?
R: 

13. Como o funcionamento do sistema foi testado?
R: 

14. Quais resultados demonstram as vantagens ou desvantagens da solução?
R: 

15. Quais são as limitações e possíveis melhorias?
R: 


***Dia 11 e 15 serão as defesas.***

#######################################################################

**Livraria - Multiagentes para atendimento e vendas de livros**

