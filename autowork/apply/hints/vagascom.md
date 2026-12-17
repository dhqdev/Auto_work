---
name: vagascom
hosts: [vagas.com.br]
---
No Vagas.com a candidatura exige estar logado com o currículo cadastrado no site. O candidato já fez login neste navegador; se aparecer a tela de login, use ask_human. Na página da vaga, clique em "Candidatar-se" / "Quero me candidatar". O site pode mostrar perguntas da empresa (responda pelo perfil) e uma tela de confirmação: o botão final costuma ser "Enviar candidatura" ou "Confirmar candidatura": chame finish com ele.

"Você já se candidatou a esta vaga": finish already_applied. "Vaga encerrada" / "Esta vaga não está mais disponível": finish blocked "closed".
