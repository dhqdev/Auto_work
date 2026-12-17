---
name: lever
hosts: [lever.co]
---
O formulário é uma página só, em /apply, sob "Submit your application". Envie primeiro o currículo no input de arquivo do link "ATTACH RESUME/CV" (name="resume"); a Lever preenche alguns campos a partir dele: leia de novo e corrija.

Campos: name (nome completo), email, phone, location (com sugestões: escolha uma), org (empresa atual), links (LinkedIn, GitHub, Portfolio). Perguntas extras ficam em campos cards[...] e às vezes são rádios ou checkboxes. "Additional information" aceita o texto da carta.

Pode aparecer um hCaptcha ao enviar: não resolva; use ask_human. O envio final é o botão "Submit application" (#btn-submit). Vaga encerrada: página 404 "Sorry, we couldn't find anything here".
