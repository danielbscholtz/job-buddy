[English](README.md) | **Português**

# Job Buddy

App local que reúne vagas de várias fontes num só lugar, guarda cada vaga uma única vez e acompanha
cada candidatura num quadro kanban.

> Em construção. As etapas 1 a 7 de 8 estão prontas: o esqueleto, o banco e a API, o quadro kanban com o tema desktop retrô, a primeira fonte (Himalayas) com triagem automática, e mais fontes (Gupy, We Work Remotely, sites das empresas salvas) com coleta automática, os alertas de vaga do Gmail (LinkedIn, Glassdoor, Indeed) e as respostas das empresas lidas no Gmail.

## O que ele vai fazer

- Coletar vagas dos alertas no Gmail (LinkedIn, Glassdoor, Indeed) e de APIs e feeds públicos
  (Himalayas, Gupy, We Work Remotely), sob demanda e a cada 4 horas.
- Dar um veredito para cada vaga (GO, GO com ressalvas, NO-GO) com regras num arquivo de configuração.
- Ler no Gmail as respostas das empresas (recusas, entrevistas, testes) e sugerir o novo status para
  você confirmar.
- Mostrar tudo num quadro kanban com arrastar e soltar.

Tudo roda em `127.0.0.1`. O acesso ao Gmail é só leitura e o token fica no cofre do sistema.

## Stack

| Camada   | Tecnologia                                        |
| -------- | ------------------------------------------------- |
| Frontend | React, Vite, TypeScript, TanStack Query, dnd-kit, Radix UI |
| Backend  | Python 3.12, FastAPI, Pydantic                    |
| Banco    | SQLite, SQLAlchemy 2.0, Alembic                   |
| Testes   | pytest, Vitest                                    |
| Qualidade | Ruff, ESLint, Prettier, gitleaks                 |

## Como rodar

Requisitos: Python 3.12 com [uv](https://docs.astral.sh/uv/) e Node.js 22 ou mais novo.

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
pública de busca), Sólides (vagas remotas da API de busca do portal, com os termos da Gupy), We Work Remotely (feeds RSS por categoria) e os sites de carreira listados em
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

```bash
cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd frontend && npm test && npm run lint && npm run build
```

Rode `pre-commit install` uma vez depois de clonar. Antes de cada commit, o gitleaks bloqueia
segredos e outro hook recusa arquivos pessoais.

Dados pessoais nunca vão para o repositório. O seu perfil fica em `backend/config/triage.yaml` e
a credencial do Claude no `backend/.env` ou no `ant auth login`; o Git ignora os dois arquivos e
o hook os recusa. O repositório só leva modelos genéricos: `triage.example.yaml` e `.env.example`.

## Licença

[MIT](LICENSE)
