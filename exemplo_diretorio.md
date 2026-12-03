projeto-langgraph-ollama/
├── .env.example                 # DEFAULT_MODEL=qwen3.5:4b (troque após os testes)
├── pyproject.toml               
├── README.md                    
├── data/
│   └── base_inicial.sqlite      # Banco estático original (somente leitura)
├── config/
│   ├── __init__.py
│   ├── settings.py              # Lista de modelos disponíveis para teste e num_ctx
│   └── llm_factory.py           # Instancia um único ChatOllama reutilizável
├── src/
│   ├── __init__.py
│   ├── database/
│   │   ├── __init__.py
│   │   └── memory_sqlite.py     # Copia o .sqlite para :memory: na sessão do Streamlit
│   ├── state.py                 # TypedDict com o estado compartilhado dos 4 agentes
│   ├── schemas.py               # Modelos Pydantic (validação de saída do modelo pequeno)
│   ├── prompts/                 # Prompts curtos e objetivos para os 4 agentes
│   │   ├── agent_1.md
│   │   ├── agent_2.md
│   │   ├── agent_3.md
│   │   └── agent_4.md
│   ├── tools/
│   │   ├── __init__.py
│   │   └── sql_tools.py         # Tools que operam no SQLite em memória
│   ├── nodes/                   # Os 4 agentes do LangGraph
│   │   ├── __init__.py
│   │   ├── agent_1_node.py
│   │   ├── agent_2_node.py
│   │   ├── agent_3_node.py
│   │   └── agent_4_node.py
│   └── graph.py                 # StateGraph conectando os 4 nós + MemorySaver
├── ui/
│   ├── __init__.py
│   ├── app.py                   # Sidebar com seletor temporário de modelo + chat principal
│   ├── session.py               # Mantém o grafo e o SQLite em memória no st.session_state
│   └── components.py            # Exibe o tempo de resposta e cada passo do grafo
└── benchmark/                   # Opcional: script rápido para testar os 3 modelos
    ├── casos_teste.json         # 5 a 10 perguntas reais para comparar os modelos
    └── comparar_modelos.py      # Roda os casos nos 3 modelos e salva tempo/respostas


