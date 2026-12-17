---
name: gupy
hosts: [gupy.io]
---
A página da vaga na Gupy (empresa.gupy.io/jobs/ID) mostra a descrição e o botão "Candidatar-se" (ou "Candidatar-me"). Clique nele. A candidatura exige conta na Gupy: se aparecer a tela de login, use o e-mail do candidato e fill_secret("account_password"). Não use "Entrar com Google/LinkedIn/Facebook". Se não houver conta, há a opção de cadastro: crie com o e-mail do candidato, a senha das contas e o CPF (fill_secret("cpf")), aceite os termos de uso obrigatórios e chame account_created. A Gupy pode pedir um código enviado por e-mail: use get_email_code("gupy").

Depois do login, a candidatura passa por etapas: confirmação de dados pessoais (geralmente já preenchidos do cadastro: confira), currículo (a Gupy usa o currículo do cadastro; se pedir, envie o arquivo), perguntas da empresa e às vezes "Testes" ou "Etapa de testes". Perguntas personalizadas de sim/não, múltipla escolha e texto: responda pelo perfil. Testes de perfil comportamental, de lógica, de inglês, jogos, vídeos e "Gupy Testes" são do candidato: use ask_human; se ele não estiver, finish blocked com blocked_reason "assessment".

Botões entre etapas: "Continuar", "Salvar e continuar", "Próximo". O envio final costuma ser "Enviar candidatura" ou "Finalizar candidatura": chame finish com ele.

Se a página diz que a vaga foi encerrada ou que as inscrições acabaram, finish blocked "closed". Se diz que o candidato já se candidatou, finish already_applied.
