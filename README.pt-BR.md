[English](README.md) | **Português**

# Job Buddy

[![CI](https://github.com/danielbscholtz/job-buddy/actions/workflows/ci.yml/badge.svg)](https://github.com/danielbscholtz/job-buddy/actions/workflows/ci.yml)

App local que reúne vagas de várias fontes num só lugar, guarda cada vaga uma única vez, avalia
cada uma contra o seu perfil e acompanha cada candidatura num quadro kanban, inclusive as
respostas das empresas lidas no Gmail.

![Job Buddy: aceitar a resposta de uma empresa move a vaga para Entrevista e registra uma nota](docs/images/demo.gif)

*Dados de demonstração: todas as empresas e vagas mostradas são fictícias.*

## O problema

Uma busca por vaga remota se espalha por uma dúzia de lugares: alertas do LinkedIn, Glassdoor e
Indeed na caixa de entrada, sites de vagas, portais brasileiros (Gupy, Sólides), as páginas de
carreira das empresas que você acompanha. A mesma vaga aparece três vezes, a maioria não serve, e
as respostas (uma recusa, um convite para entrevista) chegam semanas depois no meio de outros
e-mails, então a planilha de candidaturas está sempre desatualizada.

O Job Buddy faz esse controle:

- **Coleta** de todas as fontes sob demanda e a cada 4 horas, e grava cada vaga uma vez só.
- **Faz a triagem** de cada vaga com regras num arquivo de configuração (trilha do cargo, anos
  pedidos, idioma, local, idade): GO, GO com ressalvas ou NO-GO. Opcionalmente, o Claude confere
  cada requisito contra o perfil.
- **Acompanha** as candidaturas num kanban com arrastar e soltar, notas, favoritas e lixeira.
- **Lê as respostas das empresas** no Gmail, classifica (recusa, entrevista, teste, recebida) e
  liga cada uma à sua vaga. Nada muda até você aceitar.

Tudo roda em `127.0.0.1`. O acesso ao Gmail é só leitura e o token fica no cofre do sistema.

| Quadro | Respostas das empresas | Detalhe da vaga |
| --- | --- | --- |
| ![Quadro](docs/images/board.png) | ![Atualizações](docs/images/updates.png) | ![Detalhe da vaga com a análise do Claude](docs/images/detail.png) |

A interface é em português, com tema de desktop retrô (claro e escuro).

## Experimente a demo (sem Gmail)

Requisitos: Python 3.12 com [uv](https://docs.astral.sh/uv/) e Node.js 22 ou mais novo.

```bash
cd backend
uv sync
uv run python scripts/seed.py    # cria o demo.db com 18 vagas fictícias
DATABASE_URL=sqlite:///./demo.db SYNC_INTERVAL_HOURS=0 \
  uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm install
npm run dev                      # http://127.0.0.1:5173
```

A demo tem vagas em todas as colunas, uma análise do Claude, notas e duas respostas esperando em
Atualizações. Pare o backend antes de rodar o `seed.py` de novo: ele substitui o `demo.db`.
O script nunca mexe no `job_buddy.db`.

## Arquitetura

```mermaid
flowchart LR
    subgraph Fontes
        A[APIs e feeds públicos<br/>Himalayas, Gupy, Sólides,<br/>We Work Remotely,<br/>Ashby, Greenhouse, Lever]
        G[Gmail, só leitura<br/>alertas LinkedIn, Glassdoor, Indeed<br/>respostas das empresas]
    end
    subgraph Backend [Backend: FastAPI em 127.0.0.1:8000]
        S[Coletores<br/>a cada 4 h + sob demanda]
        T[Regras de triagem<br/>triage.yaml]
        C[Análise opcional do Claude]
        R[Classificador de respostas<br/>regras em pt, en, es, fr]
        DB[(SQLite)]
    end
    UI[Frontend React<br/>kanban, Atualizações]
    A --> S
    G --> S
    G --> R
    S --> T --> DB
    T -.-> C -.-> DB
    R --> DB
    DB <--> UI
```

| Camada   | Tecnologia |
| -------- | ---------- |
| Frontend | React, Vite, TypeScript, TanStack Query, dnd-kit, Radix UI |
| Backend  | Python 3.12, FastAPI, Pydantic, APScheduler, httpx |
| Banco    | SQLite, SQLAlchemy 2.0, Alembic |
| Gmail    | OAuth com `gmail.readonly`, token no cofre do sistema |
| IA (opcional) | SDK da Anthropic, Claude Haiku |
| Testes   | pytest, Vitest, GitHub Actions |
| Qualidade | Ruff, ESLint, Prettier, gitleaks |

## Decisões técnicas

- **SQLite.** Uma pessoa, uma máquina: um arquivo só não precisa de servidor, é fácil de
  copiar e aguenta dezenas de milhares de vagas. SQLAlchemy e Alembic deixam a troca por
  PostgreSQL como mudança de configuração. Uma chave única em (fonte, id externo) é o que
  garante cada vaga uma vez só, mesmo que a fonte mande de novo.
- **Gmail só leitura.** O app pede só `gmail.readonly`, busca só os remetentes dos alertas e os
  sistemas de recrutamento e nunca guarda o corpo de um e-mail: das respostas ele guarda
  remetente, assunto, data, um trecho curto e o ID da mensagem. O token fica no cofre do
  sistema, não em arquivo.
- **Parsers que aguentam mudança de modelo.** Cada parser de alerta se ancora na parte mais
  estável do e-mail, o link da vaga com o id (`/jobs/view/<id>` no LinkedIn), lê a parte em
  texto puro e trata o resto como opcional. Um e-mail que falha é contado e pulado, não a
  coleta inteira, e a janela Coletas mostra e-mails lidos contra vagas encontradas por fonte,
  então uma mudança de modelo aparece como "11 lidos, 0 encontradas" em vez de silêncio. Cada
  parser é testado com e-mails de alerta salvos, anonimizados.
- **Regras primeiro, IA opcional.** A triagem e a classificação das respostas são regras
  simples, testáveis e de graça. O Claude só acrescenta a conferência requisito por requisito
  das vagas que já passaram pelas regras, vem desligado, e quem transforma a resposta dele em
  veredito é o código, não o modelo.
- **Nada muda pelas suas costas.** Uma resposta sugere um status; só o Aceitar move a vaga, e
  ele deixa uma nota dizendo qual e-mail fez isso.
- **Respeito às fontes.** Só APIs e feeds públicos, com pausa entre as requisições; nada de
  raspar páginas atrás de login nem contornar proteção contra robôs.

## Como rodar com os seus dados

```bash
# backend, em http://127.0.0.1:8000 (documentação da API em /docs)
cd backend
uv sync
uv run alembic upgrade head   # cria ou atualiza o job_buddy.db
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

```bash
# frontend, em http://127.0.0.1:5173 (repassa /api para o backend)
cd frontend
npm install
npm run dev
```

## Fontes de vagas e triagem

"Buscar agora", na barra do topo, coleta de todas as fontes ativas. Cada vaga é gravada uma
vez só (por fonte e id), filtrada (cargo, idioma, prazo) e avaliada pelas regras de
`backend/config/triage.yaml`. Esse arquivo tem um perfil pessoal e fica fora do Git: copie
`backend/config/triage.example.yaml` para começar. Depois de editar, "Refazer triagem" na
janela Coletas avalia de novo as vagas abertas.

Com o backend aberto, ele também coleta de todas as fontes ativas a cada 4 horas
(`SYNC_INTERVAL_HOURS` no `backend/.env`; 0 desliga) e, ao abrir, recupera o atraso se a última
coleta for mais antiga que isso. Fontes: Himalayas (API pública), Gupy (vagas remotas da página
pública de busca), Sólides (vagas remotas da API de busca do portal, com os termos da Gupy), We Work
Remotely (feeds RSS por categoria) e os sites de carreira listados em
`collection.company_sites` (APIs do Ashby, Greenhouse e Lever).

As regras encaixam cada cargo numa trilha do perfil (por exemplo desenvolvimento back-end
júnior ou operações financeiras), cada uma com seu limite de anos de experiência pedidos.

Opcionalmente, o Claude (Haiku por padrão) lê as vagas que passam pelas regras e confere cada
requisito contra o perfil. O código transforma isso no veredito: 90% dos obrigatórios
atendidos é GO, 75% é GO com ressalvas. Ferramentas e formação nunca contam contra. Vem
desligado e usa a API paga do Claude, cobrada à parte dos planos do claude.ai: defina
`AI_TRIAGE_ENABLED=true` no `backend/.env` e entre com `ant auth login` (ou defina
`ANTHROPIC_API_KEY`). Os testes nunca chamam a API.

As vagas da Himalayas vêm da [API pública](https://himalayas.app/docs/remote-jobs-api),
apontam para o anúncio original e ficam só na sua máquina.

## Alertas do Gmail (LinkedIn, Glassdoor, Indeed)

Esses sites não têm API pública de busca, então o app lê os e-mails de alerta de vaga
que eles mandam. O acesso é só de leitura (`gmail.readonly`), o app nunca vê a sua senha,
o token fica no cofre do sistema (keyring), nunca em arquivo, e as buscas pedem só os
remetentes dos alertas. Os alertas trazem cargo, empresa e local, sem descrição, então
essas vagas são triadas por cargo e local.

Configuração, uma vez, na sua própria conta Google:

1. Em console.cloud.google.com, crie um projeto e ative a Gmail API.
2. Em "Google Auth Platform", configure a tela de consentimento (Externo), adicione o
   escopo `gmail.readonly` e o seu endereço como usuário de teste. Em "Testing" o login
   dura 7 dias; publicar ("In production", sem verificação) tira esse limite e mostra um
   aviso de app não verificado no primeiro login.
3. Crie um cliente OAuth do tipo "Desktop app", baixe o JSON e salve como
   `backend/credentials.json` (ignorado pelo Git).
4. Entre: `cd backend && uv run python -m app.gmail login`. Abre uma página do Google no
   navegador. `uv run python -m app.gmail status` confere e `logout` apaga o token;
   revogue o acesso em myaccount.google.com/permissions.

## Respostas das empresas (Atualizações)

A cada coleta o app também lê, com o mesmo acesso ao Gmail, as respostas das suas
candidaturas: e-mails de sistemas de recrutamento (Greenhouse, Lever, Ashby, Workday, Gupy,
Sólides e outros) e e-mails que citam a empresa de uma vaga em que você se candidatou.
Regras em português, inglês, espanhol e francês classificam cada um como recusa,
entrevista, teste técnico, candidatura recebida ou outro, e ligam o e-mail a uma vaga pelo
domínio do remetente, pelo nome da empresa ou pelo cargo.

Nada muda sozinho: a janela Atualizações mostra cada resposta com o status sugerido, e
Aceitar move a vaga e registra uma nota com a data e o assunto do e-mail. Uma resposta sem
vaga correspondente espera você vincular. O banco guarda só remetente, assunto, data, um
trecho curto e o ID da mensagem, nunca o corpo. Respostas que não trazem nada novo (a
confirmação de uma vaga que já está em Aplicações, uma recusa que já está no quadro) não
aparecem. A primeira verificação lê 30 dias para trás (`GMAIL_UPDATES_FIRST_DAYS` no `.env`).

## Verificações

As mesmas verificações rodam no GitHub Actions a cada push.

```bash
cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd frontend && npm test && npm run lint && npm run format:check && npm run build
```

Rode `pre-commit install` uma vez depois de clonar. Antes de cada commit, o gitleaks bloqueia
segredos e outro hook recusa arquivos pessoais.

Dados pessoais nunca vão para o repositório. O seu perfil fica em `backend/config/triage.yaml` e
a credencial do Claude no `backend/.env` ou no `ant auth login`; o Git ignora os dois arquivos e
o hook os recusa. O repositório só leva modelos genéricos: `triage.example.yaml` e `.env.example`.

## Licença

[MIT](LICENSE)
