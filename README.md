# Auto_work

Seu assistente pessoal de busca de emprego: **encontra vagas, dá nota a cada uma, adapta o seu currículo e a carta
de apresentação para a vaga e preenche o formulário de candidatura sozinho**, tela por tela, num navegador de
verdade. A inteligência artificial vem da [OpenRouter](https://openrouter.ai), então você escolhe o modelo e paga só
o que usar.

```
 seu currículo ─► perfil ─► busca (Gupy, Remotive, Greenhouse, Lever…) ─► filtros ─► nota da IA (0–100)
                                                                                       │
     painel / terminal ◄── registro + print ◄── confere a confirmação ◄── envia ◄── IA preenche cada tela
```

> Inspirado no estudo do [Jobs_Applier_AI_Agent (AIHawk)](https://github.com/feder-cr/Jobs_Applier_AI_Agent).
> O código daqui é próprio, escrito do zero, com foco no mercado brasileiro e na OpenRouter.

---

## O que ele faz

| Etapa | O que acontece |
|---|---|
| **1. Lê seu currículo** | PDF, Word ou texto. A IA organiza tudo num `profile.yaml` que você revisa. Ela só usa o que está lá. |
| **2. Busca vagas** | Em 12 fontes públicas: Gupy (a maior do Brasil), quadros de vagas remotas e páginas de carreira de empresas (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee). |
| **3. Filtra** | Sem IA e sem custo: palavras-chave, palavras proibidas no título, local, remoto, idade da vaga, empresas excluídas, duplicadas entre fontes. |
| **4. Dá nota** | A IA compara cada vaga com o seu perfil e dá uma nota de 0 a 100, com os motivos e o que falta. |
| **5. Você escolhe** | No terminal (`autowork revisar`) ou no painel web. Ou ligue a aprovação automática acima de uma nota. |
| **6. Prepara os documentos** | Currículo em PDF adaptado à vaga (mesmos fatos, ordem e palavras certas, no idioma da vaga) e carta de apresentação. |
| **7. Se candidata** | Abre o Chromium, clica em "Candidatar-se", faz login ou cria conta quando o site exige, envia o currículo, responde **todas as perguntas** (listas, sim/não, perguntas abertas, pretensão, disponibilidade, diversidade…), avança as etapas e envia. |
| **8. Confere e registra** | Lê a página depois do envio e só marca "enviada" se o site confirmar. Guarda um print, o que foi respondido em cada pergunta e quanto custou. |

### Princípios

- **Não inventa nada.** Empresas, cargos, datas, diplomas e números vêm do seu perfil. O currículo adaptado passa por
  uma conferência no código que descarta qualquer empresa, instituição ou habilidade que não esteja no perfil.
- **Você no controle.** Três modos: `review` (padrão: preenche tudo e **pergunta antes de enviar**), `auto` (envia
  sozinho) e `dry_run` (preenche e nunca envia, para testar).
- **Seus segredos não vão para a IA.** A senha das contas em sites de vaga e o CPF/RG são preenchidos direto pelo
  robô; o modelo só sabe que eles existem.
- **Respeito aos sites.** Ritmo humano entre candidaturas, limite diário, cache nas buscas e limite de requisições.
  Não automatiza LinkedIn, Indeed, Glassdoor, Catho nem InfoJobs (os termos de uso deles proíbem). Não tenta resolver
  CAPTCHA: **pausa e chama você** para resolver na janela. Testes (lógica, inglês, perfil comportamental), vídeos e
  entrevistas automáticas também ficam com você: o robô não os faz no seu lugar.
- **Tudo fica no seu computador.** Banco SQLite, PDFs, prints e perfil ficam na pasta `data/` e nos seus arquivos YAML.

---

## Instalação

Precisa de **Python 3.11 ou mais novo** e de uma **chave da OpenRouter** ([criar aqui](https://openrouter.ai/keys);
coloque alguns dólares de crédito).

**Windows (PowerShell):**

```powershell
git clone https://github.com/dhqdev/Auto_work.git
cd Auto_work
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .
playwright install chromium
```

**Linux / macOS:**

```bash
git clone https://github.com/dhqdev/Auto_work.git
cd Auto_work
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
playwright install chromium
```

## Configuração (5 minutos)

```bash
autowork iniciar                          # cria config.yaml, profile.yaml e .env de exemplo
```

1. **Chave da OpenRouter**: abra o `.env` e preencha `OPENROUTER_API_KEY=sk-or-v1-...`.
   O `.env` está no `.gitignore` e nunca vai para o GitHub.
2. **Seu perfil**: `autowork perfil importar meu-curriculo.pdf`. Depois **revise o `profile.yaml`**, principalmente:
   - `preferences.salary_expectation` (pretensão salarial; sem ela, campos numéricos param para te perguntar);
   - `preferences` (modelo de trabalho, contrato, aviso prévio, disponibilidade);
   - `work_authorization`, `diversity` (opcional; vazio = "Prefiro não informar");
   - `documents.cpf` (opcional; a Gupy pede no cadastro);
   - `extra_answers` (respostas prontas para perguntas frequentes).
3. **O que buscar**: no `config.yaml`, ajuste `search.keywords`, `search.locations`, `exclude_keywords` e as fontes.
4. **Confira**: `autowork diagnostico --testar-ia`.

## Uso

```bash
autowork rodar                 # busca, avalia, abre a revisão e se candidata às aprovadas (modo review)
```

Ou passo a passo:

```bash
autowork buscar                # busca e filtra
autowork avaliar               # nota de 0 a 100 com motivos
autowork revisar               # aprova (a) ou ignora (i) uma a uma
autowork candidatar            # candidata-se às aprovadas
autowork painel                # painel web em http://127.0.0.1:8765
```

Outros comandos úteis:

| Comando | Para quê |
|---|---|
| `autowork vagas --status scored` | Lista vagas (new, scored, approved, submitted, blocked…) |
| `autowork vaga gupy:123` | Detalhes, nota, motivos e histórico de uma vaga |
| `autowork aprovar ID…` / `ignorar ID…` | Põe ou tira da fila |
| `autowork adicionar URL --titulo "..." --empresa "..."` | Uma vaga que você achou em outro lugar |
| `autowork documentos ID` | Só gera o currículo e a carta da vaga (PDF em `data/documentos/`) |
| `autowork candidatar --modo dry_run --limite 1` | Testa sem enviar nada |
| `autowork candidatar ID --modo auto` | Envia sem perguntar |
| `autowork respostas` / `respostas revisar` | Banco de respostas (veja abaixo) |
| `autowork navegador https://portal.gupy.io` | Abre o navegador do robô para você fazer login uma vez |
| `autowork contas --mostrar-senha` | Sites onde o robô criou conta, e a senha usada |
| `autowork status` / `exportar` | Resumo e `candidaturas.csv` para Excel/Planilhas |

### Os modos de candidatura

| Modo | O que faz | Quando usar |
|---|---|---|
| `review` (padrão) | Preenche tudo, mostra uma tabela com cada pergunta e resposta e pergunta "Enviar?". Você pode corrigir algo na janela antes de responder. | Sempre, no começo. |
| `auto` | Envia sozinho e segue para a próxima, com pausa entre elas. | Depois de confiar no que ele responde. |
| `dry_run` | Preenche e para antes de enviar. | Para testar um site novo. |

Defina o padrão em `apply.mode` no `config.yaml` ou use `--modo` em cada comando.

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
só uma confirmação na página (ou um endereço de confirmação) vira "enviada". Proteções contra gasto e loop: limite de
passos, detecção de ações repetidas e teto de custo por candidatura (`llm.max_cost_per_application_usd`).

**Dicas por site.** A pasta `autowork/apply/hints/` tem instruções para Gupy, Greenhouse, Lever, Ashby, Workable,
Workday, SmartRecruiters, Recruitee e InHire (onde fica cada coisa, armadilhas, o botão final). Para ajustar ou
adicionar um site, crie `hints/<nome>.md` na sua pasta de trabalho com o cabeçalho `hosts: [dominio.com]`.

**Banco de respostas.** Cada pergunta respondida fica registrada. As respostas que a IA deu sozinha entram como
"revisar"; quando você confirma ou corrige (`autowork respostas revisar` ou no painel), elas passam a ser usadas em
todos os formulários seguintes, sempre iguais.

**Contas e códigos por e-mail.** Sites como Gupy e Workday exigem conta. Com `apply.allow_account_creation: true`, o
robô cria a conta com o seu e-mail e uma senha forte gerada uma vez (cifrada em `data/`; veja com
`autowork contas --mostrar-senha`). Se o site mandar um código por e-mail, configure a seção `email` do `config.yaml`
(IMAP, só leitura) e `AUTOWORK_IMAP_PASSWORD` no `.env` (no Gmail, use uma
[senha de app](https://myaccount.google.com/apppasswords)). Sem isso, o robô pausa e pede o código a você.
Se preferir, faça login você mesmo uma vez com `autowork navegador`: o login fica salvo no perfil do navegador.

**Quando ele chama você.** CAPTCHA, login com dois fatores, testes, vídeos, ou um dado obrigatório que não pode ser
inventado (número de documento, endereço completo, referências). No terminal aparece o que fazer; você faz na janela
do navegador e aperta Enter. No modo `auto` sem ninguém olhando, a vaga fica como "bloqueada" com o motivo.

---

## Fontes de vagas

| Fonte | Tipo | Configuração |
|---|---|---|
| `gupy` | Maior plataforma do Brasil (busca pública do portal) | ativada por padrão |
| `remotive` | Vagas remotas internacionais | ativada por padrão |
| `himalayas`, `jobicy`, `arbeitnow`, `remoteok` | Quadros de vagas remotas | `enabled: true`; jobicy aceita `options: {geo: brazil}` |
| `greenhouse`, `lever`, `ashby`, `workable`, `smartrecruiters`, `recruitee` | Páginas de carreira de empresas | `enabled: true` e `companies: [nome-da-empresa]` (como aparece no link) |

Vagas remotas com restrição de região (ex.: "USA only") são descartadas quando não aceitam quem mora no seu país.
Para uma vaga de qualquer outro site, use `autowork adicionar URL`.

## Modelos e custos

Os modelos ficam em `llm` no `config.yaml` (qualquer ID de [openrouter.ai/models](https://openrouter.ai/models)):

| Papel | Padrão | Observação |
|---|---|---|
| `agent_model` | `deepseek/deepseek-v4.1-flash` | Preenche formulários. Precisa suportar *tool calling*. |
| `writer_model` | `anthropic/claude-haiku-5.5` | Currículo e carta. |
| `fast_model` | `deepseek/deepseek-v4.1-flash` | Notas, leitura do currículo, conferência do envio. |

O custo de cada chamada vem da própria OpenRouter e é somado por candidatura (aparece no terminal, no painel e no
CSV). Com os modelos padrão, uma candidatura costuma custar alguns centavos de dólar; formulários longos (Workday)
custam mais. O teto padrão é US$ 0,50 por candidatura.

## Estrutura do projeto

```
autowork/
  cli.py              comandos do terminal
  config.py           config.yaml + .env
  llm.py              cliente da OpenRouter (retentativas, JSON estruturado, custo)
  models.py           vaga e perfil
  profile.py          leitura do currículo e profile.yaml
  sources/            fontes de vagas (gupy, ats, remote)
  filters.py          filtros sem IA
  matching.py         nota das vagas com IA
  documents/          currículo e carta (Jinja2 → PDF pelo Chromium)
  apply/
    snapshot.py       leitura da página (campos, opções, botões, iframes, shadow DOM)
    tools.py          ferramentas que a IA usa no navegador
    agent.py          o agente (loop, proteções)
    runner.py         a candidatura do começo ao fim
    verify.py         conferência da confirmação
    liveness.py       vaga ainda aberta?
    mail.py           códigos de verificação por e-mail (IMAP, só leitura)
    hints/            dicas por site (Markdown)
  db.py               rastreador SQLite (vagas, candidaturas, respostas, contas)
  vault.py            senha das contas, cifrada
  pipeline.py         etapas sem tela (usadas pelo terminal e pelo painel)
  web/                painel web (FastAPI)
tests/                testes, incluindo candidaturas completas em formulários locais com Chromium real
```

## Testes

```bash
pip install -e ".[dev]"
pytest                      # tudo
pytest -m "not browser"     # só o que não abre navegador
```

Os testes de navegador servem formulários locais (de uma página, em etapas, com listas customizadas e iframe) e
rodam a candidatura inteira com um "modelo" de regras no lugar da IA: nada é enviado a nenhum site nem à OpenRouter.

## Avisos

- Candidatura automática é responsabilidade de quem usa. Revise o perfil e as respostas, comece no modo `review` e
  use limites razoáveis. Muitas candidaturas genéricas costumam render menos que poucas bem escolhidas.
- Sites mudam: se um formulário parar de funcionar, rode com `--modo dry_run`, veja o print em
  `data/candidaturas/` e ajuste a dica do site em `hints/`.
- As APIs públicas de vagas pertencem aos seus donos; o Auto_work guarda sempre o link da vaga original.
