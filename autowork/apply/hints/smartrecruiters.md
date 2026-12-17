---
name: smartrecruiters
hosts: [smartrecruiters.com]
---
Na página da vaga clique em "I'm interested"/"Candidatar-se". O formulário (às vezes em várias etapas) pede nome, e-mail, telefone, localização (com sugestões), currículo (input de arquivo "Resume") e perguntas da empresa. Evite "Apply with LinkedIn/Indeed/SEEK".

Alguns campos ficam dentro de componentes com shadow DOM e listas próprias: se select_option não achar a opção, use type_text e clique na sugestão. O formulário pode rolar dentro de um contêiner próprio: use scroll com ref para chegar aos campos.

O envio final é "Submit"/"Enviar". A confirmação agradece a candidatura.
