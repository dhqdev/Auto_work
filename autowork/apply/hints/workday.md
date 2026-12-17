---
name: workday
hosts: [myworkdayjobs.com, myworkdaysite.com]
---
O Workday exige uma conta por empresa. Na vaga, clique em "Apply"/"Candidatar-se" e depois em "Apply Manually" (não use "Autofill with Resume", "Use My Last Application" nem login com LinkedIn/Google). Entre com "Sign In" usando o e-mail do candidato e fill_secret("account_password"), ou crie a conta em "Create Account" com o mesmo e-mail, a senha das contas nos dois campos de senha e o checkbox de concordância; depois chame account_created. Nunca preencha o campo escondido "website" ("This input is for robots only").

Se o login falhar dizendo que a conta existe, NÃO tente outras senhas (o Workday bloqueia a conta): finish blocked "login".

As etapas aparecem numa barra: My Information, My Experience, Application Questions, Voluntary Disclosures, Self Identify, Review. Cada uma termina em "Save and Continue" (clique você). Os ids mudam; os controles se reconhecem pelos rótulos. Erros aparecem em vermelho no topo: leia e corrija antes de continuar. A página se redesenha sem mudar de endereço: leia de novo após cada clique.

Em Review, o botão "Submit" é o envio final: chame finish com ele.
