# Avaliação

`python3 evaluation/replay.py --split dev` compara regras, Ollama com snapshot fixo
e Ollama selecionando ferramentas de replay. O scorer roda fora do investigador:
apenas `input` é enviado à API, nunca `expected`, nome de arquivo ou split.

Snapshots são sintéticos e claramente marcados. Dev e test são arquivos separados,
com variações de carga, timeout, 5xx, pressão de pool e poucos dados. Não otimizar
prompts nos arquivos de test. A amostra é pequena e não sustenta conclusões sobre
superioridade de modelos. Adicione snapshots reais exportados e revisão humana.

A ferramenta de replay recupera somente evidências já presentes no snapshot;
consultas do agente são contadas, sem acesso a Prometheus/Loki/Tempo ou ao controle
de falhas. O modo fixo recebe todas as evidências de uma vez. O modo tools escolhe
entre as ferramentas permitidas. Nenhum replay executa ação.

Métricas: componente, conclusão, palavras de hipótese (proxy), referências válidas,
sinalizadores de afirmações sem suporte (proxy), insuficiência, ação apropriada,
chamadas, duração, tokens e custo estimado. Preços são configuráveis; padrão zero
representa ausência de cobrança por token local, não custo de eletricidade.
Não há avaliador LLM obrigatório. Validade de referência não garante suporte semântico.

Avaliação ativa: `python3 tests/integration_v2.py` usa sinais reais, PostgreSQL,
aprovação local, executor e observação de recuperação. Ela modifica somente o
laboratório. Não confundir seus resultados com replay. O teste Ollama é separado
em `tests/ollama_smoke.py` e usa inferência real.
