---
name: empregacampinas
hosts: [empregacampinas.com.br]
---
O Emprega Campinas publica vagas como posts. Quase sempre não há formulário: o texto diz para enviar o currículo para um e-mail (às vezes com um assunto específico, ex.: "assunto: AUXILIAR ADMINISTRATIVO"). Nesse caso, chame finish blocked "email_only" com missing_field = "<e-mail> | <assunto pedido>" (sem o assunto, só o e-mail). O sistema escreve e envia o e-mail pelo candidato.

Se o texto mandar para um link de candidatura (Gupy, formulário Google, site da empresa), abra esse link com open_url ou clique nele e siga a candidatura lá. Se pedir para comparecer pessoalmente ou ligar, finish blocked "other" explicando no summary. Requisitos como "residir em <cidade>" que o perfil não cumpre: finish blocked "other" com o motivo.
