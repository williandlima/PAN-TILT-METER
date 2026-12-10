# docs

Documentação do projeto do inclinômetro/azimutímetro eletrônico ESP32,
reunida numa única pasta: os entregáveis formais em padrão ABNT e a
documentação técnica de referência mantida junto ao código.

## Entregáveis formais (padrão ABNT — NBR 14724)

Relatório e lista de materiais, com capa, folha de rosto, histórico de
revisões, sumário automático, margens 3-2-3-2cm, fonte Times New Roman 12pt,
espaçamento 1,5.

| Documento | Rev. | Conteúdo |
|---|---|---|
| [relatorio-tecnico-inclinometro.docx](relatorio-tecnico-inclinometro.docx) | 08 | Relatório técnico do projeto: fundamentação teórica, arquitetura do sistema, cálculos e modelagem matemática, protocolos de comunicação, modos de operação e resultados/validação. |
| [lista-de-materiais-hardware.docx](lista-de-materiais-hardware.docx) | 00 | Lista de materiais (BOM): componentes, especificações técnicas, datasheets dos fabricantes, ligações elétricas do sensor e opções de alimentação em avaliação. |
| [relatorio-analise-dados-reais-20261026.docx](relatorio-analise-dados-reais-20261026.docx) | 02 | Análise técnica dos dados reais do ensaio de 26/10/2026, com o sensor na antena fixada no topo de um mastro elevado a 7 m sobre uma viatura e o motor ligado (relatórios de leitura contínua e de Modo Vibração exportados pelo app): caminhos de filtragem, fases da leitura contínua (maiores valores de tilt durante o embarque e desembarque de pessoas), relação entre leitura em graus e deslocamento do topo do mastro, oscilação de 17,63 Hz no tilt (vibração do motor, hipótese de aliasing de 42,37 Hz a 60 Hz e ordens do motor), estabilidade do pan, conclusões e recomendações de ensaio. |
| [relatorio-ensaio-qualidade-pantilt-meter-pro3600.docx](relatorio-ensaio-qualidade-pantilt-meter-pro3600.docx) ([PDF](relatorio-ensaio-qualidade-pantilt-meter-pro3600.pdf)) | 00 | Relatório de ensaio RE-PTM-001 para a Qualidade: tilt de 0 a ±20° contra o inclinômetro PRO-3600 na mesa de desempeno Mitutoyo 517-165 (máx. 0,16°) e pan de 0 a ±60° contra o PTU-D300E nas duas orientações do medidor (máx. 0,3°), com tabelas, gráficos, critério proposto e pendências. |

A revisão 01 do relatório técnico acompanha o firmware **1.4.0**: taxa de
amostragem do Modo Vibração de até 500 Hz, retransmissão de amostras perdidas
na transferência via BLE e os dois refinamentos do pipeline de análise
espectral (interpolação do pico em decibéis e piso de ruído medido em janela
local). A revisão 02 acompanha o firmware **1.6.0**: filtro adaptativo
"1-euro" na leitura contínua exibida na tela, e extremos (mín./máx.) medidos
pelo próprio firmware a 100 Hz, em caminho de filtragem separado do caminho
de exibição — ver `firmware/README.md`. A revisão 03 acompanha o firmware
**1.6.1**, após o primeiro ensaio em bancada: viés do giroscópio estimado por
eixo (o azimute travava em ±90° ao mudar a inclinação), orçamento de handles
do serviço BLE (as características do Modo Vibração e da versão não eram
registradas), retransmissão adaptativa, e a validação de ponta a ponta do
Modo Vibração via BLE (`sim/run.sh`). As revisões 04 a 06 acompanham os
ensaios de bancada do azimute (firmwares **1.6.14** a **1.6.17**): giro feito
à mão, viés do giroscópio que muda com o eixo parado, sinal da compensação de
tilt, sentido positivo do azimute, aproximação lenta da marca, projeção nos
três eixos do giroscópio (independente da montagem) e sentido da inclinação.
A revisão 07 acompanha os aplicativos **2.2.0**: resolução de exibição de
0,1° selecionável no cartão de cada eixo e lembrada entre sessões. A revisão
08 acompanha o firmware **1.6.18** e o aplicativo desktop **2.3.0**: sentido
positivo da inclinação restaurado (a inversão da 1.6.17 não correspondia à
montagem), conexão BLE com busca prévia do anúncio e novas tentativas
automáticas, e aquisição para o relatório PDF com tempo programado e a tabela
"Aquisição dos dados" no relatório.

## Procedimentos de teste e instalação (formulário padrão da empresa)

Caixa de identificação (título/tipo/revisão/folha/código/PN) e rodapé de
aprovação (feito por/aprovado por/projeto-contrato/página) em todas as
páginas, fonte Arial, sem capa/sumário separados — modelo fornecido pelo
usuário. Estrutura fixa em 5 seções: Objetivo, Equipamentos e materiais
utilizados, Setup, o procedimento propriamente dito, e Resolução de
problemas.

| Documento | Tipo | Rev. | Conteúdo |
|---|---|---|---|
| [procedimento-teste-funcional-bancada.docx](procedimento-teste-funcional-bancada.docx) | PTE | 02 | Teste funcional completo em bancada: instalação do software desktop (modo notebook), setup de teste e verificação de todos os modos de conexão e funcionalidades, com tabela de registro de resultados e resolução de problemas. |
| [procedimento-instalacao-software-python.docx](procedimento-instalacao-software-python.docx) | PTI | 01 | Instalação e verificação do software desktop (Python/PyQt5) em PC. |
| [procedimento-instalacao-software-android.docx](procedimento-instalacao-software-android.docx) | PTI | 00 | Compilação e instalação do aplicativo Android (Kotlin/Jetpack Compose). |
| [procedimento-gravacao-firmware.docx](procedimento-gravacao-firmware.docx) | PTG | 00 | Compilação e gravação (upload) do firmware do ESP32 via PlatformIO. |
| [procedimento-utilizacao-software-python.docx](procedimento-utilizacao-software-python.docx) | PTO | 01 | Utilização do software desktop (app Python, v2.3.0) do pan-tilt meter em PC Windows: tela principal, configuração da conexão (USB/BLE), leitura, calibração, mínimos/máximos, resolução de exibição, aquisição para o relatório (tempo livre ou programado), Modo Vibração e relatórios PDF, com capturas reais do app (modo Simulação, em [`capturas-app-python/`](capturas-app-python/)) e resolução de problemas. |
| [procedimento-instalacao-utilizacao-app-inclinacao.docx](procedimento-instalacao-utilizacao-app-inclinacao.docx) ([PDF](procedimento-instalacao-utilizacao-app-inclinacao.pdf)) | PTO | 01 | Instalação e utilização do app desktop **só de inclinação** (v2.5.0, mesmo firmware 1.7.1, sem o azimute): instalador próprio, tela principal, conexão, aquisição e relatório PDF, Modo Vibração e relatório de vibração, com capturas do app (modo Simulação, em [`capturas-app-inclinacao/`](capturas-app-inclinacao/)). |
| [procedimento-utilizacao-ble-minimos-maximos.docx](procedimento-utilizacao-ble-minimos-maximos.docx) | PTO | 01 | Utilização do software desktop (app Python, v2.3.0) focada em uma medição: conexão Bluetooth BLE, resolução de exibição de 0,1° nos dois eixos, escolha do tempo da aquisição (livre ou programado), leitura dos mínimos e máximos de inclinação (tilt) e azimute (pan) e emissão do relatório PDF da aquisição, com a conferência numerada da tabela "Aquisição dos dados" (duração, situação, interrupções, origem dos extremos). Capturas com numeração em [`capturas-app-python/`](capturas-app-python/) (prefixo `ble-`), tabelas de registro dos mín/máx e da aquisição e resolução de problemas. Sem USB, Simulação ou Modo Vibração. |
| [procedimento-configuracao-reset-ptu-d300e.docx](procedimento-configuracao-reset-ptu-d300e.docx) | PTC | 01 | Configuração das velocidades de reset do pan-tilt FLIR PTU-D300E em 500 posições/s, via RS-485 (conversor Black Box SP390A-R2) e Docklight no Windows, com os comandos digitados à mão no Keyboard Console (liberado pelo ícone do teclado): RTS500, RPS500, RTS, RPS, DS, desligar/religar a fonte, RTS e RPS. Capturas reais do Docklight com as respostas do PTU (firmware v3.5.0), tabela de registro e resolução de problemas. |
| [procedimento-simplificado-velocidade-ptu-d300e.docx](procedimento-simplificado-velocidade-ptu-d300e.docx) | PTC | 00 | Versão simplificada (2 páginas) do procedimento acima: RPS500, RTS500 e DS pelo Docklight, com tabela de passos e resposta esperada. |
| [procedimento-teste-funcional-ptu-d300e.docx](procedimento-teste-funcional-ptu-d300e.docx) | PTE | 00 | Teste funcional do pan-tilt FLIR PTU-D300E após a configuração de RPS/RTS = 500 pos/s, via RS-485 e Docklight: montagem e cablagem, setup, 9 testes (comunicação, valores programados, permanência após religar, ciclo de reset, posição e movimento dos dois eixos) com critério de aceitação e registro. Tópicos conforme o modelo do procedimento de teste funcional da empresa. |
| [procedimento-teste-posicionamento-ptu-d300e.docx](procedimento-teste-posicionamento-ptu-d300e.docx) | PTC | 00 | Procedimento resumido (5 páginas, com 4 telas reais do Docklight) de teste funcional de posicionamento do PTU-D300E em ASCII pelo Docklight, em passos a), b), c)...: ligar e aguardar o zero; para cada ângulo enviar TP/PP com a posição (ex.: TP833), aguardar o posicionamento e enviar TP/PP para ler a posição ("* Current Tilt/Pan position is …"); eco dos caracteres explicado; tilt ±10°, ±15° e ±20°, pan ±10°, ±20° e ±30°, e tabela de registro contra referência. |

A revisão 01 do PTE (aplicativos 2.2.0) inclui, no item 4.3, a verificação
da resolução de exibição de 0,25°/0,1° em cada eixo. A revisão 02 (firmware
1.6.18, aplicativo desktop 2.3.0) exige firmware mínimo 1.6.18, verifica o
sentido da inclinação (subir lê positivo, item 4.3), a reconexão automática
via BLE (item 4.2) e, no item 4.7, a aquisição programada de 1 min com a
tabela "Aquisição dos dados" do relatório e uma interrupção provocada. A
revisão 01 do PTI cita o Setup da versão atual, o `criar_atalho.bat` para o
ícone na instalação pelo código-fonte, a conferência da versão no topo da
tela e o caso do ícone que abre uma versão antiga. As revisões 01 dos dois
PTO acompanham o aplicativo desktop 2.3.0 (aquisição para o relatório e
relatório novo), com as capturas refeitas.

Os códigos de tipo (PTE/PTI/PTG/PTC/PTO), revisão, folha, código e PN nas caixas de
identificação são inferência própria a partir do modelo mostrado (campos
deixados em branco no original) — ajustar conforme a numeração real da
empresa antes de uso formal.

**Instalação e gravação nunca usam internet no computador de destino**, em
nenhum dos três procedimentos (Python, Android, firmware) — a mídia sempre
traz tudo. O padrão de identificação da empresa é CD(1) DAD (Ambiente de
Desenvolvimento — só o IDE e as ferramentas usadas para criar/editar o
software, ex.: VSCodium/VS Code e um Python completo para desenvolvimento),
CD(2) DSF (Código Fonte) e CD(3) DSE (Executável). Para deixar isso à
prova de leitura apressada, os três procedimentos seguem a mesma estrutura:

- um **RESUMO RÁPIDO** (caixa de destaque) logo no início, com o fluxo do
  caso comum em 2-3 frases;
- os passos da instalação/gravação em si, sempre offline, com o caminho do
  operador final em primeiro lugar quando existe um caminho separado
  (Python: seção 4.1 = instalador Setup.exe; os caminhos de
  desenvolvimento/manutenção vêm depois, claramente rotulados como tais);
- a preparação da mídia (que exige internet) mora só no **ANEXO A**, ao
  final do documento, fora da sequência numerada — nunca é confundida com
  um passo da instalação.

O CD(2) DSF do software Python (usado na instalação para desenvolvimento
e manutenção, seção 4.3 do procedimento) inclui, pronta, uma distribuição
**Python 3.10 portátil (sem instalador)** — o runtime necessário para
rodar o software a partir do código-fonte — sem precisar ser baixado no
computador de destino, exceto quando a mídia for gerada de novo (ANEXO A).
**O CD(1) DAD não é usado em nenhum passo da instalação**, nem mesmo no
caminho de desenvolvimento/manutenção: contém só o(s) instalador(es) do
IDE (ex.: VSCodium/VS Code) e um instalador completo do Python — ambos
necessários para desenvolver/editar o software, mas não para apenas
instalá-lo e rodá-lo — sem código-fonte e sem os arquivos do CD(2) DSF.
Fica arquivado como garantia/regra da fábrica e é retirado do repositório
físico apenas em auditoria, nunca durante a instalação. O CD(3) DSE do
aplicativo Android deve incluir,
junto com o `.apk`, a pasta do **Android Platform Tools** (`adb.exe`) pelo
mesmo motivo — mídias antigas sem essa pasta ainda funcionam pela
instalação manual do `.apk` (sem `adb`), descrita como alternativa no
próprio procedimento.

**Para o operador final (sem conhecimento de programação), o único
caminho de instalação do software Python é o CD(3) DSE via instalador
(Setup.exe)** — cria ícone na Área de Trabalho e no Menu Iniciar, com a
logo da Avibras Aeroco, abrindo por duplo clique como qualquer programa
do Windows. Os caminhos por código-fonte (CD1+CD2) ou pasta executável
solta são só para desenvolvimento/manutenção do software — nenhum dos
dois cria ícone de atalho.

No firmware, o **CD(3) DSE** traz os três binários já compilados
(`firmware.bin`, `bootloader.bin`, `partitions.bin`) e o `esptool` — único
material necessário para a gravação em campo/fábrica (seção 4.2 do
procedimento). O **CD(2) DSF** (a pasta `firmware/` do projeto PlatformIO)
só é retirado do repositório físico quando for preciso recompilar ou
alterar o firmware, nunca durante a gravação. O **CD(1) DAD** (instalador
do VSCodium/VS Code com a extensão PlatformIO) segue a mesma regra dos
outros dois procedimentos — arquivado só por garantia/rastreabilidade,
nunca usado na gravação.

Na gravação de firmware, o `esptool` (standalone, no CD(3) DSE) precisa
estar acessível pelo **PATH do Windows** na máquina de gravação — o
procedimento traz o passo com `setx PATH` para isso (seção 3, passo 5);
sem isso, o comando `esptool` só funciona se o terminal for aberto
exatamente na pasta onde o executável foi copiado.

O procedimento de teste funcional (seção 3) e o de instalação do software
Python (seção 3) trazem cada um um diagrama em blocos do respectivo setup,
com fonte editável em vetor (SVG) em [`diagramas/`](diagramas/) — abre e
edita em Inkscape, Illustrator, ou colado no PowerPoint/Word como imagem
editável.

## Documentação técnica de referência

Mantida junto ao código, e atualizada primeiro (é a fonte da verdade de
engenharia — os entregáveis formais acima devem refletir o que está aqui, não
o contrário):

| Documento | Conteúdo |
|---|---|
| [pinout.md](pinout.md) | Mapeamento completo de pinos do ESP32 (MPU6050 via I²C, comunicação USB). |
| [fluxograma-python-app.md](fluxograma-python-app.md) | Arquitetura e fluxos de execução do software desktop (`python-app/`, PyQt5). |
| [`HARDWARE/README.md`](../HARDWARE/README.md) | Versão de consulta rápida da lista de materiais (BOM), com datasheets linkados. |
| README de cada módulo (`python-app/`, `android-app/`, `firmware/`) | Instalação, uso e detalhes de implementação específicos de cada software. |
