# Auto_work

[![CI](https://github.com/dhqdev/Auto_work/actions/workflows/ci.yml/badge.svg)](https://github.com/dhqdev/Auto_work/actions/workflows/ci.yml)
[![Release](https://github.com/dhqdev/Auto_work/actions/workflows/release.yml/badge.svg)](https://github.com/dhqdev/Auto_work/actions/workflows/release.yml)
[![Versão](https://img.shields.io/github/v/tag/dhqdev/Auto_work?label=vers%C3%A3o&sort=semver)](https://github.com/dhqdev/Auto_work/releases)
![Python](https://img.shields.io/badge/python-3.11%2B-3776ab)
![IA](https://img.shields.io/badge/IA-OpenRouter-6a4ce2)

Seu assistente pessoal de busca de emprego. Você joga o currículo, ele monta o seu perfil com IA, **procura vagas
sozinho** (APIs públicas, Gupy, Emprega Campinas, Vagas.com, LinkedIn, Indeed e qualquer site que você cadastrar),
**dá nota a cada vaga**, adapta currículo e carta para ela e **se candidata**: preenche o formulário tela por tela num
navegador de verdade ou manda o currículo por e-mail quando é assim que a empresa pede. Tudo num painel web bonito,
rodando no seu computador, com a IA da [OpenRouter](https://openrouter.ai) (você escolhe o modelo e paga só o que usar).

![Painel do Auto_work](docs/images/painel.png)

```
 currículo ─► perfil (IA) ─► busca: APIs + sites no navegador ─► filtros ─► nota da IA (0–100)
                                       ▲ monitor (de X em X horas)             │
                                       │                                       ▼
 painel ◄── registro, print e custo ◄── confere ◄── envia ◄── IA preenche as telas / e-mail com currículo
```

> Inspirado no estudo do [Jobs_Applier_AI_Agent (AIHawk)](https://github.com/feder-cr/Jobs_Applier_AI_Agent).
> O código daqui é próprio, escrito do zero, com foco no mercado brasileiro e na OpenRouter.

---

## Sumário

- [O que ele faz](#o-que-ele-faz)
- [Telas](#telas)
- [Instalação rápida](#instalação-rápida)
- [Primeiros passos no painel](#primeiros-passos-no-painel)
- [Onde ele busca](#onde-ele-busca)
- [LinkedIn, Indeed e outros sites com login](#linkedin-indeed-e-outros-sites-com-login)
- [Candidatura por e-mail](#candidatura-por-e-mail)
- [Monitoramento](#monitoramento)
- [Como a IA preenche os formulários](#como-a-ia-preenche-os-formulários)
- [Modelos e custos](#modelos-e-custos)
- [Terminal (CLI)](#terminal-cli)
- [Versionamento e pacotes](#versionamento-e-pacotes)
- [Docker](#docker)
- [Desenvolvimento](#desenvolvimento)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Segurança e privacidade](#segurança-e-privacidade)
- [Avisos](#avisos)

---

## O que ele faz

| Etapa | O que acontece |
|---|---|
| **1. Lê seu currículo** | Arraste o PDF, Word ou texto na tela **Meu perfil**. A IA separa dados pessoais, resumo, experiências, formação, habilidades, idiomas, certificações e projetos e preenche os campos. Você revisa e salva. |
| **2. Busca vagas** | Em APIs públicas (Gupy, quadros remotos, páginas de carreira) e **pelo navegador do robô** em sites como Emprega Campinas, Vagas.com, LinkedIn e Indeed, ou em qualquer site que você cadastrar. |
| **3. Filtra** | Sem IA e sem custo: palavras-chave, palavras proibidas, local, remoto, idade da vaga, empresas excluídas e duplicadas entre fontes. |
| **4. Dá nota** | A IA compara cada vaga com o seu perfil e dá uma nota de 0 a 100, com os motivos e o que falta. Acima da nota que você escolher, a vaga pode ir direto para a fila. |
| **5. Prepara os documentos** | Currículo em PDF adaptado à vaga (mesmos fatos, ordem e palavras certas, no idioma da vaga) e carta de apresentação. |
| **6. Se candidata** | Abre o Chromium, clica em "Candidatar-se", faz login ou cria conta quando o site exige, envia o currículo e responde **todas as perguntas**. Se a vaga pede currículo por e-mail, escreve o e-mail e manda com o PDF anexado. |
| **7. Confere e registra** | Só marca "enviada" se o site confirmar. Guarda print, cada resposta dada, o e-mail enviado e quanto custou. |
| **8. Fica de olho** | O monitor repete busca e avaliação de tempos em tempos (e, se você quiser, as candidaturas também). |

### Princípios

- **Não inventa nada.** Empresas, cargos, datas, diplomas e números vêm do seu perfil. O currículo adaptado passa por
  uma conferência no código que descarta qualquer empresa, instituição ou habilidade que não esteja no perfil.
- **Você no controle.** Três modos: `review` (padrão: preenche tudo e **pergunta antes de enviar**), `auto` (envia
  sozinho) e `dry_run` (preenche e nunca envia, para testar).
- **Seus segredos não vão para a IA.** Senhas de contas e CPF/RG são preenchidos direto pelo robô; o modelo só sabe
  que eles existem. As senhas do LinkedIn e do Indeed nem passam pelo Auto_work: você faz login na janela do robô.
- **Sem truques contra os sites.** Ritmo humano entre páginas e candidaturas, limites diários, nenhuma técnica para
  se esconder de detecção de robôs. CAPTCHA, verificação em duas etapas, testes e vídeos ficam com você: o robô
  **pausa e chama você** no painel.
- **Tudo fica no seu computador.** Banco SQLite, PDFs, prints e perfil ficam na pasta do projeto.

---

## Telas

| Vagas | Detalhe da vaga |
|---|---|
| ![Vagas](docs/images/vagas.png) | ![Detalhe da vaga](docs/images/vaga-detalhe.png) |
| **Meu perfil** (com importação do currículo por IA) | **Fontes** (sites, termos de busca e monitor) |
| ![Meu perfil](docs/images/perfil.png) | ![Fontes](docs/images/fontes.png) |
| **Candidaturas** (cada resposta dada, print e documentos) | **Configurações** |
| ![Candidaturas](docs/images/candidaturas.png) | ![Configurações](docs/images/configuracoes.png) |

O **banco de respostas** guarda o que você respondeu em perguntas frequentes, para o robô repetir sempre igual:

![Banco de respostas](docs/images/respostas.png)

> As telas acima usam dados fictícios (`scripts/demo_data.py`).

---

## Instalação rápida

Você precisa de **Python 3.11+** (o instalador baixa um se faltar), **git** e de uma **chave da OpenRouter**
([criar aqui](https://openrouter.ai/keys); coloque alguns dólares de crédito). Node.js é opcional: sem ele, o
instalador baixa o front-end pronto da última versão publicada.

**Linux e macOS**, num comando só:

```bash
curl -fsSL https://raw.githubusercontent.com/dhqdev/Auto_work/main/install.sh | bash
```

Ou, com o projeto já clonado:

```bash
git clone https://github.com/dhqdev/Auto_work.git
cd Auto_work
./install.sh --abrir
```

**Windows:** use o [WSL](https://learn.microsoft.com/pt-br/windows/wsl/install) (Ubuntu) e rode o mesmo comando.

O `install.sh` confere o Python, cria o `.venv`, instala o Auto_work, baixa o Chromium do Playwright, compila o
front-end, cria `config.yaml` e `.env` e deixa o comando `autowork` disponível no terminal (em `~/.local/bin`).
Rodar de novo **atualiza** tudo sem apagar seus dados.

| Opção | Para quê |
|---|---|
| `--dir PASTA` | Onde clonar quando rodado fora do projeto (padrão `~/Auto_work`) |
| `--deps` | Instala também as bibliotecas de sistema do Chromium (Linux, usa `sudo`) |
| `--sem-navegador` | Não baixa o Chromium (use o seu com `AUTOWORK_CHROMIUM_PATH`) |
| `--abrir` | Abre o painel no final |

Depois, sempre que quiser usar:

```bash
autowork painel        # abre http://127.0.0.1:8765
```

---

## Primeiros passos no painel

1. **Configurações → Inteligência artificial**: cole a chave da OpenRouter e clique em **Testar**. A chave vai para o
   `.env` (que está no `.gitignore` e nunca vai para o GitHub).
2. **Meu perfil**: arraste o currículo. A IA preenche os campos; confira, complete o que faltar (pretensão salarial,
   modelo de trabalho, aviso prévio, documentos) e clique em **Salvar**. Use **Usar nas buscas** para levar as
   palavras-chave sugeridas para as Fontes.
3. **Fontes**: ajuste cargos e cidades, ligue os sites que quer usar e, se quiser, o **monitor**.
4. Clique em **Buscar agora** no topo. Acompanhe ao vivo em **Atividade**.
5. Em **Vagas**, abra cada vaga, leia a nota e os motivos e clique em **Aprovar**. Depois, **Candidatar-se às
   aprovadas**. No modo `review` o painel mostra as respostas antes de cada envio e espera o seu "Enviar".

---

## Onde ele busca

### APIs públicas (rápidas, sem navegador)

| Fonte | Tipo | Configuração |
|---|---|---|
| `gupy` | Maior plataforma do Brasil | ligada por padrão |
| `remotive` | Vagas remotas internacionais | ligada por padrão |
| `himalayas`, `jobicy`, `arbeitnow`, `remoteok` | Quadros de vagas remotas | liga em Fontes |
| `greenhouse`, `lever`, `ashby`, `workable`, `smartrecruiters`, `recruitee` | Páginas de carreira de empresas | liga em Fontes e informa as empresas (como aparecem no link) |

### Sites pelo navegador do robô

O robô abre o site como uma pessoa faria, pesquisa os seus cargos e cidades, lê cada vaga e guarda as que passam nos
filtros. Vagas que ele já conhece são puladas.

| Site | Login | Como ele se candidata | Observação |
|---|---|---|---|
| **Emprega Campinas** | não precisa | Por **e-mail** com o currículo anexado | O robô acha o e-mail e o assunto pedido no texto da vaga |
| **Vagas.com** | sim, na hora de candidatar | Formulário do site | |
| **LinkedIn** | sim | Candidatura simplificada (*Easy Apply*) | Precisa aceitar o aviso dos termos de uso |
| **Indeed** | sim | Candidatura pelo Indeed | Precisa aceitar o aviso dos termos de uso |
| **InfoJobs**, **Catho** | sim | Formulário do site | Precisam aceitar o aviso dos termos de uso |
| **Site personalizado** | você decide | Formulário ou e-mail | Informe a URL de busca com `{keywords}` e `{location}`; a IA acha os links das vagas |

Vagas que você encontrou em outro lugar entram pelo botão **Adicionar vaga** (ou `autowork adicionar URL`).

---

## LinkedIn, Indeed e outros sites com login

> **Leia antes de ligar.** Os termos de uso do LinkedIn, do Indeed, do Glassdoor, da Catho e da InfoJobs proíbem
> automação. Usar o robô nesses sites pode levar a **bloqueio ou suspensão da sua conta**. Por isso eles vêm
> desligados e só funcionam depois que você marca, em **Fontes**, que entende e aceita esse risco
> (`accept_terms_risk: true`). A responsabilidade é de quem usa.

Para reduzir o risco, o Auto_work:

- **nunca guarda nem digita a sua senha** desses sites: em **Fontes → Conectar conta**, o painel abre a janela do
  robô na página de login, você entra normalmente (com 2FA, se tiver) e o login fica salvo no perfil do navegador
  do robô (pasta `data/`);
- anda devagar (pausas de alguns segundos entre páginas), lê poucas páginas por busca e respeita o limite diário;
- **não usa técnicas anti-detecção** e não resolve CAPTCHA. Se aparecer uma verificação, ele pausa e pede que você
  resolva na janela;
- no LinkedIn, por padrão, só busca vagas com candidatura simplificada (`easy_apply_only`).

No terminal, o equivalente do "Conectar conta" é `autowork navegador https://www.linkedin.com/login`.

---

## Candidatura por e-mail

Muitas vagas (no Emprega Campinas, por exemplo) pedem "envie o currículo para rh@empresa.com com o assunto X".
O robô:

1. encontra o endereço e o assunto no texto da vaga;
2. gera o currículo em PDF adaptado (e a carta, se ligada);
3. escreve um e-mail curto e educado com a IA (ou um modelo pronto, se a IA falhar);
4. no modo `review`, mostra o e-mail no painel e espera o seu "Enviar"; no `dry_run`, só salva o `.eml`;
5. envia pelo seu e-mail (SMTP) e registra tudo em **Candidaturas**.

Configure em **Configurações → E-mail**: servidor SMTP (no Gmail, `smtp.gmail.com`, porta `587`), seu endereço e a
senha. No Gmail, use uma [senha de app](https://myaccount.google.com/apppasswords), nunca a senha normal. A mesma
seção configura o IMAP (só leitura), usado para pegar códigos de verificação que os sites mandam por e-mail. Sem
SMTP, a vaga fica parada com o motivo "falta configurar o envio de e-mail".

---

## Monitoramento

Em **Fontes → Monitor** (ou `monitor` no `config.yaml`):

| Opção | Padrão | O que faz |
|---|---|---|
| `enabled` | desligado | Liga o plantão enquanto o painel estiver aberto |
| `interval_minutes` | 180 | De quanto em quanto tempo roda |
| `active_hours` | 8h às 22h | Só roda nesse horário |
| `search` / `score` | ligados | Busca e avalia vagas novas |
| `apply` | desligado | Também se candidata às aprovadas em cada rodada |
| `confirm_timeout_minutes` | 30 | No modo `review`, quanto tempo espera o seu "Enviar" antes de pular |

Sem o painel aberto, use `autowork monitorar` no terminal (dá para deixar num `tmux` ou num serviço do sistema).

---

## Como a IA preenche os formulários

O navegador é controlado pelo [Playwright](https://playwright.dev). A cada tela, o robô "lê" a página e monta uma lista
de **campos, opções e botões**, cada um com uma referência curta (`e12`, ou `f1e3` dentro de iframes), com o rótulo
que uma pessoa leria, se é obrigatório e o valor atual. A IA (via OpenRouter, com *tool calling*) recebe essa lista,
o seu perfil, a vaga, a carta e as respostas salvas, e usa ferramentas como:

`fill`, `select_option` (select, listas customizadas e rádios), `set_checked`, `type_text` (campos com sugestões),
`upload` (currículo/carta), `click` (Candidatar-se, Próximo…), `fill_secret` (senha/CPF sem ver o valor),
`account_info`, `get_email_code`, `ask_human` e `finish`.

Quando só falta o botão final, a IA chama `finish(ready)` e **o código** clica em enviar (ou pergunta antes, no modo
review). Depois, a página é relida: se for outra etapa, a IA continua; se o formulário recusar, ela corrige uma vez;
só uma confirmação na página vira "enviada". Proteções contra gasto e loop: limite de passos, detecção de ações
repetidas e teto de custo por candidatura (`llm.max_cost_per_application_usd`).

**Dicas por site.** A pasta `autowork/apply/hints/` tem instruções para Gupy, Greenhouse, Lever, Ashby, Workable,
Workday, SmartRecruiters, Recruitee, InHire, LinkedIn, Indeed, Emprega Campinas, Vagas.com, InfoJobs e Catho. Para
ajustar ou adicionar um site, crie `hints/<nome>.md` na sua pasta de trabalho com o cabeçalho `hosts: [dominio.com]`.

**Banco de respostas.** Cada pergunta respondida fica registrada. As respostas que a IA deu sozinha entram como
"revisar"; quando você confirma ou corrige (na tela **Respostas**), elas passam a ser usadas em todos os formulários
seguintes, sempre iguais.

**Contas e códigos por e-mail.** Sites como Gupy e Workday exigem conta. Com `apply.allow_account_creation: true`, o
robô cria a conta com o seu e-mail e uma senha forte gerada uma vez (cifrada em `data/`; veja com
`autowork contas --mostrar-senha`). Códigos de verificação são lidos pelo IMAP; sem ele, o robô pede o código a você.

**Quando ele chama você.** CAPTCHA, login com dois fatores, testes, vídeos, ou um dado obrigatório que não pode ser
inventado. O painel mostra um aviso com o que fazer; você faz na janela do navegador e clica em **Pronto**. No modo
`auto` sem ninguém olhando, a vaga fica como "Precisa de você" e o motivo aparece na lista.

### Os modos de candidatura

| Modo | O que faz | Quando usar |
|---|---|---|
| `review` (padrão) | Preenche tudo, mostra cada pergunta e resposta e pergunta "Enviar?". | Sempre, no começo. |
| `auto` | Envia sozinho e segue para a próxima, com pausa entre elas. | Depois de confiar no que ele responde. |
| `dry_run` | Preenche e para antes de enviar. | Para testar um site novo. |

---

## Modelos e custos

Os modelos ficam em **Configurações** (qualquer ID de [openrouter.ai/models](https://openrouter.ai/models)):

| Papel | Padrão | Observação |
|---|---|---|
| `agent_model` | `deepseek/deepseek-v4.1-flash` | Preenche formulários. Precisa suportar *tool calling*. |
| `writer_model` | `anthropic/claude-haiku-5.5` | Currículo, carta e e-mails. |
| `fast_model` | `deepseek/deepseek-v4.1-flash` | Notas, leitura do currículo, leitura de vagas nos sites, conferência do envio. |

O custo de cada chamada vem da própria OpenRouter e é somado por candidatura (aparece no painel e no CSV). Com os
modelos padrão, uma candidatura costuma custar alguns centavos de dólar; formulários longos (Workday) custam mais.
O teto padrão é US$ 0,50 por candidatura.

---

## Terminal (CLI)

Tudo o que o painel faz também existe no terminal:

| Comando | Para quê |
|---|---|
| `autowork painel` | Abre o painel web (`--porta`, `--host`, `--no-abrir`) |
| `autowork rodar` | Busca, avalia, abre a revisão e se candidata às aprovadas |
| `autowork buscar` / `avaliar` / `revisar` / `candidatar` | Cada etapa separada |
| `autowork monitorar --intervalo 120` | Plantão no terminal (`--candidatar`, `--rodadas N`) |
| `autowork perfil importar curriculo.pdf` | Monta o perfil a partir do currículo |
| `autowork vagas --status scored` / `vaga ID` | Lista e detalhes |
| `autowork aprovar ID…` / `ignorar ID…` | Põe ou tira da fila |
| `autowork adicionar URL --titulo "..." --empresa "..."` | Vaga que você achou em outro lugar |
| `autowork documentos ID` | Só gera currículo e carta da vaga |
| `autowork candidatar --modo dry_run --limite 1` | Testa sem enviar |
| `autowork respostas` / `respostas revisar` | Banco de respostas |
| `autowork navegador URL` | Abre o navegador do robô (para login) |
| `autowork contas --mostrar-senha` | Contas criadas pelo robô |
| `autowork status` / `exportar` | Resumo e `candidaturas.csv` |
| `autowork diagnostico --testar-ia` | Confere configuração, chave e navegador |
| `autowork --version` | Versão instalada |

---

## Versionamento e pacotes

Cada push na `main` gera uma **versão nova automaticamente** (tag `vX.Y.Z` + release no GitHub). O número sobe de
acordo com as mensagens de commit desde a última tag ([Conventional Commits](https://www.conventionalcommits.org/pt-br/)):

| Mensagem do commit | Exemplo | Versão |
|---|---|---|
| `feat!:` ou `BREAKING CHANGE` no corpo | `feat!: novo formato do perfil` | 1.4.2 → **2.0.0** |
| `feat:` | `feat: busca na InfoJobs` | 1.4.2 → **1.5.0** |
| qualquer outro (`fix:`, `docs:`, `chore:`…) | `fix: botão de enviar da Gupy` | 1.4.2 → **1.4.3** |

Para um push sem versão nova, coloque `[skip release]` na mensagem. O cálculo fica em `scripts/next_version.sh`.

### GitHub Actions

| Workflow | Quando | O que faz |
|---|---|---|
| `ci.yml` | push em outros branches e pull requests | Testes do backend (com Chromium), build do front-end e das imagens Docker |
| `release.yml` | push na `main` | Roda o CI, cria a tag, gera os pacotes e publica a release |

Pacotes de cada versão:

- **Backend:** `autowork-X.Y.Z-py3-none-any.whl` e `.tar.gz` (Python, já com o front-end embutido), anexados à release;
- **Front-end:** `autowork-frontend-vX.Y.Z.tar.gz` (arquivos estáticos), anexado à release;
- **Imagens Docker** no GitHub Packages: `ghcr.io/dhqdev/auto_work-backend` e `ghcr.io/dhqdev/auto_work-frontend`
  (tags `X.Y.Z` e `latest`).

Instalar uma versão publicada sem clonar: `pip install https://github.com/dhqdev/Auto_work/releases/download/vX.Y.Z/autowork-X.Y.Z-py3-none-any.whl`.

---

## Docker

Bom para deixar buscando e avaliando num servidor. O navegador roda sem janela (`AUTOWORK_HEADLESS=1`), então
"Conectar conta" e CAPTCHA não funcionam ali: use o Docker para APIs e sites sem login, e a instalação local para o
resto.

```bash
docker compose up -d          # painel em http://127.0.0.1:8080 (nginx) e API em 127.0.0.1:8765
```

Os dados ficam em `./workspace`. Coloque a chave em `workspace/.env` (`OPENROUTER_API_KEY=...`) ou pelo painel.

---

## Desenvolvimento

```bash
./install.sh
source .venv/bin/activate
pip install -e ".[dev]"
pytest                                        # tudo (inclui candidaturas completas em formulários locais)
pytest -m "not browser"                       # só o que não abre navegador

autowork painel --no-abrir                    # API em 127.0.0.1:8765
cd frontend && npm install && npm run dev     # front-end com recarga em http://127.0.0.1:5173
```

- Front-end: React 19 + TypeScript + Vite + Tailwind CSS 4 + ícones lucide. `npm run build` gera os arquivos em
  `autowork/web/dist/`, que o `autowork painel` serve.
- Dados de demonstração: `python scripts/demo_data.py /tmp/demo` e depois `AUTOWORK_HOME=/tmp/demo autowork painel`.
- Prints do README: com o painel de demonstração aberto, `python scripts/screenshots.py docs/images 1.5`
  (outro endereço com `AUTOWORK_URL`).
- Os testes de navegador servem páginas locais (formulários, uma busca de vagas, login) e usam um "modelo" de regras
  no lugar da IA: nada é enviado a nenhum site nem à OpenRouter.

---

## Estrutura do projeto

```
autowork/
  cli.py                comandos do terminal
  config.py             config.yaml, .env e segredos
  service.py            fila de tarefas, avisos para você e monitor (usados pelo painel)
  web/app.py            API do painel (FastAPI) e front-end compilado em web/dist/
  llm.py                cliente da OpenRouter (retentativas, JSON estruturado, custo)
  models.py             vaga e perfil
  profile.py            leitura do currículo e perfil
  sources/
    gupy.py, ats.py, remote.py   fontes por API
    sites.py            sites pesquisados pelo navegador (LinkedIn, Indeed, Emprega Campinas…)
    browser_search.py   busca pelo navegador do robô
  filters.py            filtros sem IA
  matching.py           nota das vagas com IA
  documents/            currículo e carta (Jinja2 → PDF pelo Chromium)
  apply/
    snapshot.py         leitura da página (campos, opções, botões, iframes, shadow DOM)
    tools.py, agent.py  ferramentas e o agente que preenche
    runner.py           a candidatura do começo ao fim
    email_apply.py      candidatura por e-mail (SMTP)
    verify.py           conferência da confirmação
    mail.py             códigos de verificação por e-mail (IMAP, só leitura)
    hints/              dicas por site (Markdown)
  db.py                 banco SQLite (vagas, candidaturas, respostas, contas)
  vault.py              senhas das contas, cifradas
  pipeline.py           etapas (usadas pelo terminal e pelo painel)
frontend/               painel web (React + Vite + Tailwind)
scripts/                versão automática, dados de demonstração, prints
install.sh              instalador local
Dockerfile, docker-compose.yml, frontend/Dockerfile
.github/workflows/      CI e release
tests/                  testes (lógica, API, busca nos sites, candidaturas com Chromium real)
```

---

## Segurança e privacidade

- O painel só aceita acesso do seu próprio computador (`127.0.0.1`/`localhost`) e exige um cabeçalho próprio em
  toda ação, para que outro site aberto no navegador não consiga mandar comandos para ele.
- Chave da OpenRouter e senhas de e-mail ficam no `.env` (permissão 600), fora do Git. O painel só mostra se estão
  configuradas, nunca o valor.
- Senhas de contas criadas pelo robô ficam cifradas. CPF/RG e senhas nunca são enviados ao modelo de IA.
- Para expor o painel em outro endereço (ex.: servidor), use `AUTOWORK_ALLOWED_HOSTS` e coloque-o atrás de algo com
  login. Ele não tem usuários e senhas próprios.

## Avisos

- Candidatura automática é responsabilidade de quem usa. Revise o perfil e as respostas, comece no modo `review` e
  use limites razoáveis. Muitas candidaturas genéricas costumam render menos que poucas bem escolhidas.
- LinkedIn, Indeed, Glassdoor, Catho e InfoJobs proíbem automação nos termos de uso. Ligar esses sites é escolha
  sua e pode custar a sua conta.
- Sites mudam: se um formulário ou uma busca parar de funcionar, rode com `--modo dry_run`, veja o print em
  `data/candidaturas/` e ajuste a dica do site em `hints/` ou o site em **Fontes**.
- As APIs públicas de vagas pertencem aos seus donos; o Auto_work guarda sempre o link da vaga original.
