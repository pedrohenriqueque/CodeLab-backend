# CodeLab — Backend

API REST do **CodeLab**, plataforma web de ensino de programação em C com geração automática de programas de teste (*harness*), captura do retorno real das funções e execução isolada via **Judge0**.

## Tecnologias

- **Python 3.14+**
- **FastAPI** + **Uvicorn**
- **Pydantic v2** e **pydantic-settings**
- **SQLAlchemy 2** (assíncrono com **asyncpg**) + **Alembic**
- **PostgreSQL** (local ou gerenciado, ex.: Neon)
- **httpx** (cliente HTTP assíncrono para integração com Judge0)

## Estrutura do projeto

```text
.
├── alembic/                 # Histórico de migrações de banco de dados
├── app/
│   ├── config/              # Settings (CODELAB_V2_*) e engine/sessão asyncpg
│   ├── core/                # Segurança (JWT/bcrypt), exceções e schemas base
│   ├── dependencies/        # Dependências de autenticação e autorização
│   ├── integrations/        # Cliente isolado do Judge0
│   ├── models/              # Modelos ORM (SQLAlchemy)
│   ├── repositories/        # Acesso a dados
│   ├── routes/              # Endpoints FastAPI (/api/*)
│   ├── schemas/             # DTOs Pydantic (camelCase na API)
│   ├── services/            # Regras de negócio, gerador C e avaliador
│   └── main.py              # Entrypoint ASGI e factory create_app
├── tests/                   # Suíte de testes unitários (unittest)
├── check_config.py          # Validação offline das variáveis de ambiente
├── create_first_admin.py    # Criação explícita do primeiro usuário ADMIN
├── manage_db.py             # Execução controlada de migrações Alembic
├── alembic.ini
├── Dockerfile
├── .env.example
└── requirements.txt
```

## Pré-requisitos e instalação

1. Crie e ative um ambiente virtual Python na raiz do repositório:

```bash
python -m venv .venv
```

No Windows (PowerShell):

```powershell
.\.venv\Scripts\Activate.ps1
```

No Linux/macOS:

```bash
source .venv/bin/activate
```

2. Instale as dependências:

```bash
pip install -r requirements.txt
```

## Configuração

1. Copie `.env.example` para `.env` e preencha as variáveis obrigatórias:

```bash
cp .env.example .env
```

Principais variáveis (`CODELAB_V2_*`):

| Variável | Descrição |
| --- | --- |
| `CODELAB_V2_ENVIRONMENT` | `development`, `test` ou `production` |
| `CODELAB_V2_DATABASE_URL` | DSN `postgresql+asyncpg://...` (banco `codelab_v2`, `codelab_v2_test` ou `codelab_v2_prod`) |
| `CODELAB_V2_SECRET_KEY` | Chave secreta JWT com no mínimo 32 caracteres |
| `CODELAB_V2_JUDGE0_API_URL` | URL do Judge0 (instância local/VM ou RapidAPI) |
| `CODELAB_V2_JUDGE0_API_KEY` | Chave de API (obrigatória quando a URL usa RapidAPI) |
| `CODELAB_V2_JUDGE0_API_HOST` | Host cabeçalho RapidAPI, quando aplicável |
| `CODELAB_V2_JUDGE0_TIME_LIMIT_SECONDS` | Limite de tempo de CPU por submissão (padrão `2`) |
| `CODELAB_V2_JUDGE0_MEMORY_LIMIT_KB` | Limite de memória por submissão (padrão `131072`) |
| `CODELAB_V2_JUDGE0_REQUEST_TIMEOUT_SECONDS` | Timeout das requisições HTTP ao Judge0 (padrão `30`) |
| `CODELAB_V2_CORS_ORIGINS` | Array JSON com as origens permitidas do frontend |

2. Valide a configuração sem conectar ao banco ou ao Judge0:

```bash
python check_config.py
```

## Banco de dados e administrador inicial

Execute as migrações informando explicitamente o ambiente e a confirmação:

```bash
python manage_db.py upgrade --environment development --confirm MIGRATE:development:codelab_v2
```

Para criar o primeiro usuário administrador:

```bash
python create_first_admin.py --nome "Admin" --email admin@exemplo.com --matricula ADM001 --environment development --confirm CREATE-FIRST-ADMIN:development:admin@exemplo.com
```

## Execução da API

Suba o servidor localmente a partir da raiz do repositório:

```bash
uvicorn app.main:app --reload
```

- Liveness check: `GET /api/health` → `{"status": "ok"}`
- Documentação OpenAPI: `http://localhost:8000/docs`

## Testes

Execute a suíte unitária completa a partir da raiz do repositório:

```bash
python -m unittest discover tests
```

## Docker

Construa a imagem a partir da raiz do repositório:

```bash
docker build -t codelab-backend .
```

Execute passando o arquivo `.env` com as variáveis `CODELAB_V2_*`:

```bash
docker run --rm --env-file .env -p 8000:8000 codelab-backend
```

- Se o container precisar acessar PostgreSQL ou Judge0 rodando localmente na sua máquina host, utilize `host.docker.internal` no lugar de `localhost`/`127.0.0.1` na URL correspondente.
- A porta configurável via variável `PORT` (padrão `8000`) torna a imagem compatível diretamente com plataformas como GCP Cloud Run, Azure Container Apps e Render.
