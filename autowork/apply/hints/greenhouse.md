---
name: greenhouse
hosts: [greenhouse.io]
---
A vaga e o formulário ficam na mesma página (às vezes o formulário está num iframe: as referências começam com f1, f2). Não use "Autofill with MyGreenhouse", Dropbox nem Google Drive.

Básicos: first_name, last_name, email, phone. Currículo: o input de arquivo do bloco "Resume/CV" (às vezes escondido; se recusar, use o botão "Attach" ao lado). A carta (Cover Letter) é opcional na maioria: envie se houver arquivo de carta.

Perguntas da empresa têm ids como question_123456. Muitas parecem campo de texto mas são listas ("Select...", role=combobox): use select_option. País, localização (candidate-location, com sugestões), gênero, raça, veterano e deficiência são listas; para os demográficos sem resposta no perfil escolha "I don't wish to answer"/"Decline to self identify".

Educação pode repetir ("Add another"). O envio final é o botão "Submit application" (ou "Submit"). Uma vaga encerrada redireciona para a página do quadro com error=true.
