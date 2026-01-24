PyAFAR Web Analysis Tool
Descrição do Projeto
Este software é uma aplicação web desenvolvida para a extração automatizada e visualização de dados baseados no Facial Action Coding System (FACS). A ferramenta utiliza a biblioteca PyAFAR para processar vídeos contendo expressões faciais, gerando métricas quantitativas sobre Action Units (AUs).

O projeto é realizado no contexto do Trabalho de Conclusão de Curso de Bacharelado em Sistemas e Mídias Digitais. A arquitetura foi desenhada para facilitar modularidade, clareza no fluxo de dados e reprodutibilidade. Foi codificado majoritariamente em Python 3.9.25. Também utiliza HTML, CSS3 e JS e Flask.

Arquitetura e Funcionalidades
A aplicação atua como uma interface entre o usuário pesquisador e os algoritmos de visão computacional, abstraindo a complexidade do processamento bruto.

Processamento de Vídeo: Obtenção de arquivos de vídeo enviados pelo usuário e decomposição frame-a-frame.

Extração de Dados: Utilização do pipeline do PyAFAR na versão 4.0 para estimativas de detecção de Action Units e outros dados de movimento e geometria facial.

Visualização: Renderização de gráficos para análise temporal das ativações musculares faciais, integrados a painel dinâmico ou vídeo.

Padronização: Considera padrões de design que favorecem a escalabilidade e a manutenção acadêmica.

Usabilidade: Considera bibliografia científica em IHC, UX Design e Design de Interfaces Gráficas na definição dos aspectos visuais, arquiteturais  e de navegação da aplicação.

Configuração e Execução
O ambiente de desenvolvimento requer Python e PyAFAR previamente instalados. Recomenda-se o isolamento das dependências em um ambiente virtual. Recomenda-se o software Anaconda para executar o backend em um ambiente pyafar. Os scripts que chamam o módulo do PyAFAR acessam um caminho 'hardcoded', necessitando de adaptação do código ao caminho dessa biblioteca no seu próprio sistema.

Clone o repositório em seu ambiente local.

Modifique no código o caminho de acesso aos arquivos do PyAFAR.

Instale as dependências listadas no arquivo requirements.txt.

Execute o script principal para inicializar o servidor web.

Acesse a aplicação localmente via navegador para realizar uploads e análises.

Observações
Nesta versão, há inconsistências na interface e alguns botões podem estar quebrados. Há aproximadamente 450mb de arquivos de vídeo e tabelas nas pastas Output e Upload, que registram o histórico de testes da aplicação feitos durante o desenvolvimento. Esses arquivos não são necessários à implementação.

Contexto de desenvolvimento
Desenvolvido por Rafael Torres e orientado pelo prof. Gilvan Maia na Universidade Federal do Ceará em 2026