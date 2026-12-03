# eFootMatch

Aplicação web para registrar e acompanhar partidas entre César e Breno. O app reúne placares, gols, assistências e destaques individuais em um histórico e em um dashboard.

## Funcionalidades

- Dashboard com vitórias, gols, empates, rankings e partidas recentes.
- Filtro mensal do dashboard, considerando o fuso horário de São Paulo.
- Registro, edição e exclusão de partidas, incluindo gols, gols contra e MOTM.
- Consulta de jogadores e elencos.
- Autenticação com perfis de administrador e visualizador: somente administradores podem alterar dados.
- Interface responsiva em português.

## Tecnologias

- Python 3.9+
- Flask e Jinja2
- Flask-SQLAlchemy e SQLAlchemy
- PostgreSQL com Psycopg
- Flask-Login, Flask-WTF e Flask-Migrate

As dependências Python estão listadas em [`requirements.txt`](requirements.txt).

## Pré-requisitos

- Python 3.9 ou superior.
- PostgreSQL acessível pela máquina onde o app será executado.
- Git.

## Instalação e execução local

Os comandos abaixo usam PowerShell no Windows. Na raiz do projeto:

1. Clone o repositório e entre na pasta:

   ```powershell
   git clone https://github.com/CesarKayoma/efootmatch.git
   Set-Location efootmatch
   ```

2. Crie e ative um ambiente virtual e instale as dependências:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

3. Crie um arquivo `.env` na raiz do projeto com a conexão ao banco e a chave da aplicação:

   ```dotenv
   SECRET_KEY=substitua-por-um-valor-aleatorio-longo
   DATABASE_URL=postgresql+psycopg://usuario:senha@localhost:5432/efootmatch

   ADMIN_EMAIL=admin@example.com
   ADMIN_PASSWORD=substitua-por-uma-senha-segura
   VIEWER_EMAIL=viewer@example.com
   VIEWER_PASSWORD=substitua-por-uma-senha-segura
   ```

   Ajuste a URL, o usuário e a senha do PostgreSQL para o seu ambiente. `SECRET_KEY` e `DATABASE_URL` são necessários para iniciar o app. As quatro variáveis de usuário são necessárias para executar o comando `seed-users`. Não versione o `.env`; ele já está ignorado pelo Git.

4. Aplique as migrações e crie ou atualize os usuários:

   ```powershell
   flask --app run.py db upgrade
   flask --app run.py seed-users
   ```

5. Inicie o servidor de desenvolvimento:

   ```powershell
   flask --app run.py run --debug
   ```

   Abra <http://127.0.0.1:5000> no navegador e entre com uma das contas configuradas.

## Testes

Execute a suíte automatizada a partir da raiz:

```powershell
python -m unittest discover -s tests
```

Os testes usam SQLite em memória; não é necessário configurar um banco PostgreSQL para executá-los.

## Rotas principais

| Método | Rota | Descrição |
| --- | --- | --- |
| `GET`, `POST` | `/login` | Exibe e processa o formulário de autenticação |
| `POST` | `/logout` | Encerra a sessão |
| `GET` | `/` | Dashboard; aceita `?month=AAAA-MM` |
| `GET` | `/matches/` | Lista partidas |
| `GET`, `POST` | `/matches/new` | Registra uma partida |
| `GET`, `POST` | `/matches/<id>/edit` | Edita uma partida |
| `POST` | `/matches/<id>/delete` | Exclui uma partida (administrador) |
| `GET` | `/players/` | Lista jogadores |
| `GET`, `POST` | `/players/new` | Cadastra um jogador |
| `GET`, `POST` | `/players/<id>/edit` | Edita um jogador |
| `POST` | `/players/<id>/delete` | Exclui um jogador (administrador) |
| `GET` | `/teams/` | Consulta os times e seus jogadores |

As rotas que exigem autenticação redirecionam para `/login` quando não há uma sessão ativa. Formulários usam proteção CSRF.

## Estrutura do projeto

```text
app/
├── forms/       # Formulários e validação
├── models/      # Modelos SQLAlchemy
├── routes/      # Rotas Flask organizadas em blueprints
├── services/    # Consultas e regras de negócio
├── static/      # CSS, imagens e outros assets
└── templates/   # Templates Jinja2
migrations/      # Migrações do banco de dados
tests/           # Testes automatizados
run.py           # Aplicação Flask para CLI e servidor
render.yaml      # Configuração de deploy no Render
```

## Deploy

O arquivo [`render.yaml`](render.yaml) configura a instalação, a aplicação das migrações antes do deploy e a inicialização com Gunicorn. No ambiente de produção, configure `DATABASE_URL`, `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `VIEWER_EMAIL` e `VIEWER_PASSWORD`. O comando `flask --app run.py seed-users` deve ser executado para criar ou atualizar as contas.
