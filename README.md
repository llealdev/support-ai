# support-ai

**Agente de suporte para marketplace de delivery.**

Agente que classifica a intenção do cliente, consulta o pedido em PostgreSQL e decide entre
resolução automática e escalonamento humano; saída validada (Pydantic + Instructor) e
guardrails de negócio.

`github.com/llealdev/support-ai`

**Stack:** FastAPI · PostgreSQL · Docker · Pydantic · Instructor · LLM via Groq

---

## O problema

Um marketplace de delivery (iFood, Rappi, Uber Eats) recebe milhares de tickets por dia, e a
maior parte deles é repetitiva: item errado, item faltando, entrega atrasada, cobrança
duplicada. São casos com contexto suficiente no próprio banco de dados para serem resolvidos
sem intervenção humana.

O resto — reação alérgica, suspeita de fraude, problema de conta — **não deve** ser
automatizado. Errar aqui custa caro.

O `support-ai` faz esse corte: automatiza o que é seguro automatizar e prepara um resumo
pronto para o agente humano quando não é.

## Como funciona

```
POST /support
   │
   ├─ 1. Busca o pedido no PostgreSQL (JOIN orders + restaurants + customers)
   │     └─ pedido não encontrado → resposta imediata, sem chamar LLM
   │
   ├─ 2. Classifica a intenção  ──────────────────────► ClassifierService
   │     ├─ guardrail determinístico: "falar com humano" → escala direto
   │     └─ LLM → IntentCategory (15 categorias)
   │
   ├─ 3a. Intenção automatizável? ────────────────────► ResolutionService
   │      ├─ LLM propõe ação: refund / reship / coupon / explanation
   │      └─ guardrail: reembolso > R$50 → aprovação humana
   │
   └─ 3b. Não automatizável (ou guardrail disparou) ──► EscalationService
          ├─ LLM gera resumo do caso para o agente
          └─ guardrail: prioridade sobrescrita por categoria
```

### Princípio de design: o LLM propõe, o código dispõe

Nenhuma decisão com consequência financeira ou de risco depende só da instrução dentro do
prompt. Toda regra crítica é reforçada em Python **depois** da chamada ao modelo:

| Guardrail | Onde | O que faz |
|---|---|---|
| Pedido de humano | `services/classifier.py` | Detecta "falar com humano", "atendente" antes de qualquer LLM |
| Categoria automatizável | `config/prompts.py` | Só 5 das 15 intenções podem ser resolvidas sozinhas |
| Teto de reembolso | `services/resolution.py` | Acima de `MAX_AUTO_REFUND` (R$50) vai para aprovação |
| Prioridade da escalação | `services/escalation.py` | Alergia e fraude viram `high` independente do que o LLM disse |

A saída de cada chamada é validada contra um schema Pydantic pelo **Instructor**
(`instructor.Mode.JSON`), então o modelo não consegue devolver uma ação fora do conjunto
permitido — o parse falha antes de virar resposta ao cliente.

## Categorias de intenção

**Resolvidas automaticamente:** `wrong_item`, `missing_item`, `late_delivery`,
`duplicate_charge`, `poor_quality`

**Escaladas para humano:** `restaurant_complaint`, `delivery_person_complaint`,
`app_technical_issue`, `account_problem`, `coupon_not_applied`, `payment_method_issue`,
`allergy_incident`, `fraud_suspicion`, `other`

## Rodando o projeto

**Pré-requisitos:** Python 3.13+, [uv](https://docs.astral.sh/uv/), Docker.

```bash
git clone https://github.com/llealdev/support-ai
cd support-ai
uv sync
```

Crie `api/.env`:

```env
API_KEY=sua_chave_groq
DATABASE_URL=postgresql://user:senha@localhost:5432/supportai
LLM_MODEL=llama-3.3-70b-versatile

POSTGRES_DB=supportai
POSTGRES_USER=user
POSTGRES_PASSWORD=senha
```

Suba o banco (o `db/seed.sql` cria o schema e popula cenários de teste na primeira execução):

```bash
docker compose up -d
```

Suba a API — **de dentro de `api/`**, os imports e o `.env` são relativos a essa pasta:

```bash
cd api
uv run uvicorn main:app --reload
```

Docs interativas em `http://localhost:8000/docs`.

## Uso

```bash
curl -X POST http://localhost:8000/support \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Meu pedido chegou faltando a batata frita",
    "order_id": "order-001",
    "customer_id": "cust-001"
  }'
```

```json
{
  "order_id": "order-001",
  "customer_id": "cust-001",
  "intent": "missing_item",
  "resolved_autmoatically": true,
  "message_to_customer": "Sentimos muito pela batata que faltou no seu pedido...",
  "action_taken": "reship",
  "escalation_sumary": null,
  "needs_human_approval": false
}
```

### Cenários no seed

O `db/seed.sql` já traz pedidos montados para exercitar cada caminho:

| Pedido | Cenário | Caminho esperado |
|---|---|---|
| `order-001` | Entregue, R$32,90 | Resolução automática |
| `order-002` | Atrasado, não entregue | Reembolso / cupom |
| `order-003` | R$89,90 | Guardrail de reembolso → aprovação humana |
| `order-004` | Cancelado | Explicação + reembolso |
| `order-005` | Entregue com atraso | Cupom de cortesia |

## Estrutura

```
api/
├── main.py                 # entrypoint FastAPI
├── routers/support.py      # POST /support
├── services/
│   ├── support.py          # orquestrador: banco → classificação → rota
│   ├── classifier.py       # intenção + guardrail de pedido de humano
│   ├── resolution.py       # ação automática + guardrail de valor
│   ├── escalation.py       # resumo para o agente + prioridade
│   └── database.py         # consulta do pedido e formatação do contexto
├── models/support.py       # schemas Pydantic de entrada e saída
└── config/
    ├── prompts.py          # categorias, limites e prompts — as regras de negócio
    └── settings.py         # configuração via .env
db/seed.sql                 # schema + dados de teste
```

Toda política de negócio (categorias automatizáveis, teto de reembolso, prompts) está
centralizada em `api/config/prompts.py` — é o arquivo a mexer para ajustar o comportamento do
agente.

## Status

Projeto em desenvolvimento. O fluxo completo está implementado; ainda não há suíte de testes
automatizados nem camada de persistência das resoluções.
