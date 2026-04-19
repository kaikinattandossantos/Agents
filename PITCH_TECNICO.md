# Pitch Técnico: Arquitetura, Regras e Modelos de Machine Learning do StatCore

Este documento serve como um guia abrangente sobre a espinha dorsal técnica do projeto. Ele foi criado para explicar, de maneira estruturada e vendedora, como processamos dados granulares e treinamos inteligência artificial para ler o futebol.

---

## 1. Stack Tecnológico: A Fundação do Projeto

Nossa arquitetura foi projetada com o objetivo de **ingerir um alto volume de eventos (Open Data)**, normalizá-los em entidades relacionais e expor predições em tempo real com baixa latência usando Machine Learning puro e embutido.

As tecnologias que compõem a solução são:
- ***Python 3.14***: Linguagem base. O uso de uma versão moderna garante performance excepcional.
- ***FastAPI & Uvicorn***: O motor de servir a API. FastAPI lida perfeitamente com requisições assíncronas de alta performance para a página realtime.
- ***PostgreSQL & SQLAlchemy 2.0 / Alembic***: Optamos por um banco puramente relacional para modelar a alta densidade semântica do futebol (Partida -> Elenco -> Jogador -> Timeline de Eventos e Posições 360). 
- ***Scikit-Learn***: Biblioteca core de Machine Learning que abriga os algoritmos estado-da-arte em processamento de dados tabulares.
- ***Docker e Docker Compose***: Empacotamento para total isolamento, facilitando o disparo da base, jobs de ingestão (Pipeline) e serviço web de forma padronizada em todos os ambientes.

---

## 2. Modelos de Machine Learning Desenvolvidos

Temos atualmente **dois modelos centrais** extraídos do pipeline inicial, voltados para alimentar o backend analítico realtime de cada incidente mapeado pela API em campo:

### Modelo A: **Player Form Index** (Regressor)
- **O que faz?** Mede, em tempo real, a "forma" e o impacto que um único ator (jogador) está tendo baseando-se no que está acontecendo no gramado e quão focado nele o jogo está.
- **Técnica Base:** Classificador Numérico Constínuo.
- **Algoritmo Escolhido**: `HistGradientBoostingRegressor` (Árvores de Decisão Baseadas em Histogramas).

### Modelo B: **Match State Adjuster** (Classificador)
- **O que faz?** Lê o contexto da partida em um determinado segundo da linha do tempo e diz quem irá ganhar o jogo ou se será empate (Probabilidade percentual de Vitória/Empate/Derrota).
- **Técnica Base:** Classificação Multiclasse.
- **Algoritmo Escolhido:** `HistGradientBoostingClassifier`.

---

## 3. Quais Técnicas Modernas Foram Usadas no Treinamento?

Saber apertar o botão de treinar é fácil; o grande diferencial de engenharia deste projeto está em **como geramos os dados** de treino a partir de simples cliques vituais no gramado. Eis os pilares do nosso treinamento (técnicas perfeitas para o Pitch):

### A. Windowing Temporal (Máquina do Tempo)
Não passamos a partida inteira para o modelo. No momento da extração do dataset, iteramos pelos eventos cronologicamente e pausamos a cada *N segundos*. Olhamos apenas para trás num **"Lookback de 5 Minutos"**. Isso força as features a imitar a restrição de cegueira da vida real, gerando simulações ("snapshots") idênticas à forma que os dados chegam da provedora (BetsAPI) a cada minuto do ao vivo.

### B. Feature Engineering Baseada em Heurísticas Fortes / Proxies
Em vez de passar as coordenadas `x, y` crúas, usamos regras algorítmicas combinadas para resumir o perigo:
- **Regras Matemáticas do Perigo (Dangerous Proxy)**: Uma fórmula lógica cruza ações criativas e multiplica por pesos de stress no oponente:
*(Ações Progressivas + Entradas na Área × 1.5 + Chutes no Alvo × 2.0)* = Quantidade de Pressão de Jogo. 
- **Time Pressure (Pressão Temporal)**: Um sinal calculando MinutoAtual / 90.0 para injetar no modelo o peso do "desespero", sabendo que gols no fim valem psicologicamente mais pesado.

### C. Teacher-Student Paradigm e Regras Especialistas (Ground-Truth Distillation)
Muitas vezes, algoritmos ignoram lógica óbvia. Para modelar o futebol, injetamos no treino variáveis que chamamos de **Teacher Score** e **Teacher Confidence**. Nós definimos, usando nossa intuição de negócios, uma pontuação hipotética. O algoritmo (Student) recebe essa pontuação nos validadores ou na loss, além do "XG Gap" verdadeiro. Isso ancora o modelo de predição a leis imutáveis do esporte (exemplo: time de casa ganhando com xG favorável jamais receberá penalidades de probabilidade).

### D. Lookahead Windowing para Geração de Labels (O Alvo Sombrio)
Para ensinar o `Player Form Index` (*o jogador X está bem no jogo?*), não perguntamos para o treinador. Olhamos para o FUTURO dentro do próprio dataset daquela partida:
- O ponteiro congela na janela T (presente).
- O algoritmo vai até T + 5 minutos (futuro) para observar o que o jogador fez.
- Se ele gerou muitos "expected goals", chutes e entradas na área nos minutos seguintes, esse futuro vira o **Target Score** (A resposta correta).
- O modelo entende quais características de sinal presente previram esse impacto no futuro.

---

## 4. O Pitch para Jurados (Como Vender Isso?)

*"Senhores, todos os nossos concorrentes exibem o placar e, na melhor das hipóteses, contam posse de bola.*

*Hoje o StatCore não conta passes. Ele simula o cérebro de um analista.* 
*Usamos Python de última geração e Machine Learning nativo injetado em uma API assíncrona robusta. Alimentamos nosso sistema com bases puríssimas da StatsBomb usando algoritmos que nós chamamos de **Gradient Boosting baseado em Histogramas**. Devido à natureza efêmera de um campo de jogo, não treinamos modelos com o "fim da partida" completo. Ao invés disso, desenvolvemos algoritmos baseados em 'Snapshots Dinâmicos' dos últimos 5 minutos cronológicos e treinamos a Inteligência Artificial projetando uma sombra matemática para o futuro. Ensinamos a rede neural não a descrever o que aconteceu, mas sim a prever de onde virá o próximo impacto. Transformamos eventos crus de GPS de jogadores e X, Y da bola em Probabilidade Multiclasse de Vitória ou Derrota avaliando não o placar, mas a Pressão Dinâmica Temporal. Quando o jogo atinge o minuto 80, o algoritmo recalibra o peso tático cruzando Expected Goals vs Cartões Vermelhos."*

---

Este resumo cobre o fluxo desde a base até os tensores em Python, pronto para impressionar investidores técnicos, júris de hackathon ou curiosos em inteligência artificial para o esporte.
