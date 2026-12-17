---
name: linkedin
hosts: [linkedin.com]
---
O candidato já fez login no LinkedIn neste navegador (se aparecer a tela de login ou uma verificação, use ask_human; nunca digite senha do LinkedIn). Na página da vaga, o botão "Candidatura simplificada" / "Easy Apply" abre um formulário em etapas numa janela sobre a página (modal). Clique nele. Se o botão for só "Candidatar-se" / "Apply" (abre o site da empresa), clique e continue a candidatura no site da empresa, na aba que abrir.

No modal: confira os dados de contato (e-mail e telefone do perfil; código do país +55), escolha o currículo (se houver um já enviado com o nome do candidato, pode usá-lo; se der para enviar arquivo, faça upload do "resume"), responda as perguntas adicionais pelo perfil (anos de experiência com X: número inteiro calculado pelo perfil; sim/não conforme o perfil). Entre etapas, clique você mesmo em "Avançar" / "Next" e "Revisar" / "Review". Na última etapa o botão é "Enviar candidatura" / "Submit application": chame finish com ele. Deixe como está a caixa "Seguir empresa".

Mensagens em vermelho abaixo de um campo ("Insira um número inteiro", "Faça uma seleção") dizem o que corrigir. Se aparecer "Candidatou-se" / "Applied" no topo da vaga, finish already_applied. "Não aceita mais candidaturas" / "No longer accepting applications": finish blocked "closed".
