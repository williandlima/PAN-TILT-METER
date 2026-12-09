#pragma once

#include <Arduino.h>

// ============================================================================
// Configuração de hardware — pinagem definida para ESP32-DevKitC V4
// (WROOM-32). Ver firmware/README.md para o mapeamento completo.
//
// Comunicação com o PC é via cabo USB direto (porta serial nativa do ESP32,
// a mesma usada para gravar o firmware) — não usa mais RS485, então não há
// pinos nem módulo transceptor adicionais para essa parte.
// ============================================================================

// I2C do MPU6050 (padrão do ESP32 DevKit). AD0 do sensor deve ir para GND
// (endereço 0x68, o que o driver em Mpu6050.h assume).
constexpr int PIN_I2C_SDA = 21;
constexpr int PIN_I2C_SCL = 22;

// Velocidade do barramento I2C. 400kHz (fast mode) em vez dos 100kHz padrão
// do Arduino — o MPU6050 suporta, e o Modo Vibração em taxa alta depende
// disso (ver Mpu6050::begin).
constexpr uint32_t I2C_CLOCK_HZ = 400000;

// Robustez do sensor (ver Mpu6050::maintain e accelPlausible). O chip pode
// reiniciar sozinho numa queda de alimentação — o rádio BLE puxa picos de
// corrente — e volta em SLEEP, lendo zeros, sem nunca mais ser
// reconfigurado. E o barramento pode devolver bytes corrompidos.
constexpr uint32_t MPU_HEALTH_CHECK_INTERVAL_MS = 1000;
constexpr uint16_t MPU_BUS_RESET_FAILURES = 20;
constexpr float ACCEL_MIN_PLAUSIBLE_G = 0.5f;
constexpr float ACCEL_MAX_PLAUSIBLE_G = 2.0f;

// ============================================================================
// Versão do firmware — bump manual a cada mudança relevante de contrato ou
// comportamento. FIRMWARE_VERSION_CODE codifica a mesma versão como inteiro
// (major*10000 + minor*100 + patch) para caber num único registrador
// Modbus/characteristic BLE de 16 bits (ex: "1.0.0" -> 10000).
// ============================================================================
constexpr char FIRMWARE_VERSION[] = "1.7.1";
constexpr uint16_t FIRMWARE_VERSION_CODE = 10701;

// Memória permanente (NVS) e watchdog — ver main.cpp.
constexpr char NVS_NAMESPACE[] = "inclinometro";
constexpr char NVS_KEY_TILT_OFFSET[] = "tilt_zero";
// Tempo sem o loop principal rodar até o ESP32 reiniciar sozinho. Folgado:
// uma iteração normal leva poucos ms, e a pior espera conhecida (I2C sem
// resposta, gravação na flash) fica bem abaixo de 1 s.
constexpr uint32_t WATCHDOG_TIMEOUT_S = 10;

// ============================================================================
// Parâmetros Modbus RTU — devem bater com python-app/data_source/modbus_source.py
// ============================================================================
constexpr uint8_t MODBUS_SLAVE_ID = 1;
constexpr uint32_t MODBUS_BAUDRATE = 9600;

constexpr uint16_t REG_ANGLE_INPUT = 0;       // input register: ângulo de tilt * ANGLE_SCALE (int16 com sinal, faixa -60~+60°)
constexpr uint16_t REG_PAN_INPUT = 1;         // input register: ângulo de pan * ANGLE_SCALE (int16 com sinal, faixa PAN_MIN_DEG~PAN_MAX_DEG)
// Extremos medidos pelo peak-hold do firmware (ver PeakHold.h), na mesma
// codificação dos ângulos e relativos à mesma calibração. Ficam contíguos aos
// registradores 0 e 1 de propósito: o app lê os seis de uma vez só, numa
// única transação Modbus.
constexpr uint16_t REG_ANGLE_MIN_INPUT = 2;
constexpr uint16_t REG_ANGLE_MAX_INPUT = 3;
constexpr uint16_t REG_PAN_MIN_INPUT = 4;
constexpr uint16_t REG_PAN_MAX_INPUT = 5;
constexpr uint16_t COIL_CALIBRATE = 0;        // coil: write true -> zera os dois eixos (tilt e pan)
constexpr uint16_t COIL_VIBRATION_START = 1;  // coil: write true -> inicia captura de vibração
constexpr uint16_t COIL_RESET_PEAKS = 2;      // coil: write true -> esquece os extremos dos dois eixos
constexpr uint16_t REG_FIRMWARE_VERSION = 40; // input register: FIRMWARE_VERSION_CODE (somente leitura)

constexpr uint16_t REG_VIBRATION_DURATION = 10;  // holding register: duração da captura (s)
constexpr uint16_t REG_VIBRATION_RATE = 11;      // holding register: taxa de amostragem (Hz)

constexpr uint16_t REG_VIBRATION_STATUS = 20;       // input register: 0=ocioso,1=capturando,2=pronto,3=erro
constexpr uint16_t REG_VIBRATION_PROGRESS = 21;     // input register: percentual 0-100
constexpr uint16_t REG_VIBRATION_SAMPLE_COUNT = 22; // input register: total de amostras (quando pronto)
// 1.7.0 (valem quando pronto): taxa REAL da captura em mHz (uint32: 23 = parte
// alta, 24 = parte baixa), medida contra o cristal do ESP32 — o relógio da
// FIFO é o oscilador interno do MPU6050, que erra ~1%, e o app calcula todas
// as frequências do espectro a partir desta taxa. 25 = amostras repetidas
// (quadro de lixo na FIFO, substituído pelo anterior); 26 = código do erro
// quando status = 3 (VibrationCapture::Error); 27 = canais disponíveis
// (bit 0 tilt acelerômetro, bit 1 pan, bit 2 giro do tilt).
constexpr uint16_t REG_VIBRATION_RATE_MHZ_HI = 23;
constexpr uint16_t REG_VIBRATION_RATE_MHZ_LO = 24;
constexpr uint16_t REG_VIBRATION_REPEATED = 25;
constexpr uint16_t REG_VIBRATION_ERROR = 26;
constexpr uint16_t REG_VIBRATION_CHANNELS = 27;

constexpr uint16_t REG_VIBRATION_CURSOR = 30;       // holding register: índice inicial do bloco a ler (vale para os dois eixos)
constexpr uint16_t REG_VIBRATION_BLOCK_START = 31;  // input register: início do bloco de amostras de TILT
constexpr uint16_t VIBRATION_BLOCK_SIZE = 32;       // amostras por bloco de leitura
constexpr uint16_t REG_VIBRATION_PAN_BLOCK_START = 70;  // input register: início do bloco de amostras de PAN (taxa * PAN_RATE_SCALE)
// 1.7.0: bloco do GIRO DO TILT (velocidade angular em torno do eixo do tilt,
// graus/s * PAN_RATE_SCALE), mesmo cursor.
constexpr uint16_t REG_VIBRATION_TILT_RATE_BLOCK_START = 110;

// ============================================================================
// Parâmetros BLE — devem bater com python-app/data_source/ble_source.py e
// android-app/.../datasource/BleContract.kt
// ============================================================================
constexpr char BLE_DEVICE_NAME[] = "Inclinometro-ESP32";
constexpr char SERVICE_UUID[] = "6e6e0001-3c17-4a2e-8f4b-1a2b3c4d5e6f";
constexpr char CHAR_ANGLE_UUID[] = "6e6e0002-3c17-4a2e-8f4b-1a2b3c4d5e6f";
constexpr char CHAR_CALIBRATE_UUID[] = "6e6e0003-3c17-4a2e-8f4b-1a2b3c4d5e6f";
constexpr char CHAR_VIBRATION_CONFIG_UUID[] = "6e6e0004-3c17-4a2e-8f4b-1a2b3c4d5e6f";
constexpr char CHAR_VIBRATION_STATUS_UUID[] = "6e6e0005-3c17-4a2e-8f4b-1a2b3c4d5e6f";
constexpr char CHAR_VIBRATION_DATA_UUID[] = "6e6e0006-3c17-4a2e-8f4b-1a2b3c4d5e6f";
constexpr char CHAR_FIRMWARE_VERSION_UUID[] = "6e6e0007-3c17-4a2e-8f4b-1a2b3c4d5e6f";
// Pan em characteristic própria, e não anexado à de ângulo, de propósito: os
// apps já instalados esperam exatamente 2 bytes em CHAR_ANGLE_UUID: estender
// aquela mensagem quebraria quem não foi atualizado. Assim a mudança é
// puramente aditiva — quem não conhece a characteristic nova simplesmente a
// ignora e continua funcionando.
constexpr char CHAR_PAN_UUID[] = "6e6e0008-3c17-4a2e-8f4b-1a2b3c4d5e6f";
// Dados de vibração do eixo de pan, em characteristic própria e com o mesmo
// formato de pacote da de tilt (índice + amostras int16 LE) — de novo para a
// mudança ser aditiva: um app que não a conhece continua recebendo a captura
// de tilt exatamente como antes.
constexpr char CHAR_VIBRATION_PAN_DATA_UUID[] = "6e6e0009-3c17-4a2e-8f4b-1a2b3c4d5e6f";
// Pedido de retransmissão de amostras da captura de vibração (v1.4.0).
// Write de 3 bytes: índice inicial (uint16 LE) + eixo (0 = tilt, 1 = pan).
// Existe porque notificação BLE não tem confirmação: se a fila do rádio
// encher, o pacote some em silêncio e o app fica com um buraco na série.
// Sem isto, o app não tinha como pedir o pedaço que faltou — e, pior,
// montava a série ignorando o buraco, o que deslocava todas as amostras
// seguintes no tempo e falseava o espectro inteiro.
constexpr char CHAR_VIBRATION_RESEND_UUID[] = "6e6e000a-3c17-4a2e-8f4b-1a2b3c4d5e6f";
// Write de 0x01 -> esquece os extremos dos dois eixos. Separada da de
// calibração porque são ações diferentes: calibrar move o zero, resetar os
// extremos não mexe na leitura.
constexpr char CHAR_RESET_PEAKS_UUID[] = "6e6e000b-3c17-4a2e-8f4b-1a2b3c4d5e6f";
// Read-only, diagnóstico do pan em campo (v1.6.3): 55 bytes LE = 9 float32
// (pan interno, offset, bias gy, bias gz, média gy, média gz, gy, gz, tilt)
// + uint32 amostras + uint32 falhas I2C + uint16 janelas fora do bias +
// uint8 bias pronto + uint32 leituras espúrias (v1.6.4) + uint32
// reconfigurações do MPU6050 (v1.6.5). Versões anteriores mandam menos bytes. Ver PanSensor::Diagnostics e
// python-app/tools/diagnostico_pan.py. Os apps não usam.
constexpr char CHAR_PAN_DIAGNOSTICS_UUID[] = "6e6e000d-3c17-4a2e-8f4b-1a2b3c4d5e6f";
// Dados de vibração do GIRO DO TILT (1.7.0): velocidade angular em torno do
// eixo do tilt, graus/s * PAN_RATE_SCALE, mesmo formato de pacote das outras
// duas. Aditiva como a de pan: app antigo não a assina e não muda nada.
constexpr char CHAR_VIBRATION_TILT_RATE_DATA_UUID[] = "6e6e000e-3c17-4a2e-8f4b-1a2b3c4d5e6f";
// Extremos do peak-hold, num pacote só de 8 bytes (int16 LE, x ANGLE_SCALE):
// tiltMin, tiltMax, panMin, panMax. Os quatro juntos numa characteristic
// porque são sempre lidos juntos e mudam devagar — e, como sempre, aditivo:
// um app antigo simplesmente não a assina. UUID ...000c (não ...000a: já
// usado pela retransmissão de vibração acima).
constexpr char CHAR_PEAKS_UUID[] = "6e6e000c-3c17-4a2e-8f4b-1a2b3c4d5e6f";
constexpr uint32_t BLE_NOTIFY_INTERVAL_MS = 200;  // taxa de notificação do ângulo em modo contínuo
constexpr uint32_t BLE_VIBRATION_STATUS_NOTIFY_INTERVAL_MS = 300;  // limita notify() de status/progresso durante a captura
// Intervalo entre pacotes de dados da captura. Cada pacote leva 8 amostras,
// então 20ms davam só 400 amostras/s: uma captura de 500Hz por 12s (6000
// amostras em cada eixo, o teto do buffer) levaria 30s só para transferir,
// estourando o tempo limite do app. Em 5ms são 1600 amostras/s, e a perda
// eventual de pacote por fila cheia agora é recuperável (ver
// CHAR_VIBRATION_RESEND_UUID), em vez de corromper a série em silêncio.
constexpr uint32_t BLE_VIBRATION_CHUNK_INTERVAL_MS = 5;

// ============================================================================
// Compartilhados entre os dois transportes
// ============================================================================
constexpr float ANGLE_SCALE = 100.0f;  // valor no protocolo = ângulo * ANGLE_SCALE
constexpr float ANGLE_MIN_DEG = -60.0f;
constexpr float ANGLE_MAX_DEG = 60.0f;

// Correção do fator de escala da inclinação. Resolvido pelo atan2 entre os
// dois eixos do acelerômetro (sem singularidade nem necessidade de bias,
// diferente do giroscópio do pan), o erro residual observado em bancada
// ainda assim não era ruído: era uma escala sistemática, proporcional ao
// deslocamento em relação à calibração — mesma assinatura do erro do pan,
// mas aqui provavelmente por um descasamento de sensibilidade entre os
// dois eixos do acelerômetro usados no atan2 (Y e Z), e não por bias.
//
// Valor medido nesta unidade contra o inclinômetro de referência Mitutoyo
// PRO3600 (nº F4020023), 24 pontos entre -8,6° e +7,7° de inclinação
// (firmware 1.6.8): ajuste por escala pura (sem offset) = 0,951 x
// referência — desvio cai de 0,255° (sem correção) para 0,073° (com uma
// correção única para os dois lados).
//
// Firmware 1.6.10: o erro NÃO é simétrico entre inclinação positiva e
// negativa — separando os mesmos 24 pontos por sinal, o fator medido é
// 0,9593 do lado negativo e 0,9408 do lado positivo (uma correção única
// deixava um viés residual de -0,047°/-0,076° em cada lado). Assimetria
// assim não vem de um descasamento Y/Z puro (que seria simétrico, por
// atan2 ser função ímpar) — mais provável é um pequeno desalinhamento de
// montagem do sensor, ou o zero de calibração não coincidir exatamente com
// o zero mecânico. Corrigido com dois fatores, aplicados conforme o sinal
// do ÂNGULO BRUTO ABSOLUTO — o zero mecânico do sensor, e não o ponto de
// calibração (ver correctedAbsDeg() em AngleSensor.cpp: calibrar longe do
// zero mecânico não pode fazer a leitura escolher o lado errado).
//
// Firmware 1.6.11: o lado positivo foi recalibrado com 15 pontos novos
// (0,48° a 21,5°, complementando os 9 originais de até 6,99°) — o fator de
// 1,063 vinha ficando cada vez mais curto acima de uns 4°, chegando a
// -0,30° de erro em 21,5°. Com os 24 pontos positivos juntos (originais +
// novos, todos convertidos para bruto), o fator medido é 0,9291 em vez de
// 0,9408 — a extrapolação para além de 8,6° não era segura com tão poucos
// pontos. TILT_SCALE_CORRECTION_POS passa de 1,063 para 1,076: resíduo cai
// para -0,05°/+0,03° em toda a faixa até 21,5° (era até -0,30°).
//
// Firmware 1.6.12 (REVERTIDO na 1.6.13, ver abaixo): mais uma rodada de
// bancada (0° a 8,03°, 15 pontos) parecia mostrar viés residual com o fator
// 1,076 — crescendo com o ângulo, até -0,14°. TILT_SCALE_CORRECTION_POS foi
// para 1,088 a partir disso. Esse cálculo estava ERRADO: a placa usada
// nessa rodada (e na anterior, de 0,48° a 21,5°) nunca tinha sido regravada
// com o 1.6.11/1.6.10 — ainda estava em 1.6.8, com a correção única de
// 1,051 (não 1,076). Os valores lidos já vinham com 1,051 aplicado, e eu
// os dividia por 1,076 pra "desfazer" e achar o bruto — dividindo pelo
// fator errado, a conversão para bruto saía errada, e o ajuste seguinte
// (1,088) herdava esse erro.
//
// Firmware 1.6.13: mesmas 3 rodadas (9 + 15 + 15 = 39 pontos positivos,
// 0° a 21,5°), agora convertendo as rodadas 2 e 3 para bruto dividindo pelo
// fator que a placa REALMENTE tinha (1,051, não 1,076/1,088). O fator
// medido correto é 0,9383 (não 0,9188). TILT_SCALE_CORRECTION_POS volta
// para 1,066 — o resíduo cai para desvio-padrão 0,062° e viés médio -0,008°
// (o melhor resultado de todas as rodadas; 1,088 dava desvio 0,123°).
// Lição: ao reutilizar uma leitura já corrigida pelo firmware para
// recalibrar, é essencial confirmar a versão REALMENTE gravada na placa
// (characteristic/registrador de versão), não assumir pela palavra do
// operador — o app mostra isso no botão "Testar conexão".
//
// O lado negativo continua com só os 9 pontos originais (até -8,6°, estes
// sim colhidos sem nenhuma correção de firmware, direto do ensaio inicial)
// — mais pontos desse lado, numa faixa maior, teriam o mesmo benefício que
// o positivo já teve. Refazer esta calibração (os dois lados, com mais
// pontos se possível) se o MPU6050 físico for substituído.
//
// 1.6.25 — LADO NEGATIVO RECALIBRADO com a placa montada na PTU e o PRO-3600
// em cima do cabeçote (duas sessões de bancada, 1.6.23 e 1.6.24; pontos
// -10/-12/-20/-30 contra o PRO-3600). Com 1,042 o lado negativo lia até 0,8°
// a menos (-29,3° para -30,1°); o ajuste por mínimos quadrados deu 1,0666, e
// o resíduo cai para no máximo 0,24°. O lado positivo, nas mesmas sessões,
// ficou dentro de 0,3-0,4° com 1,066 (o ajuste daria 1,0716, ganho menor que
// a repetibilidade da bancada) e NÃO foi mexido. Os dois lados ficam iguais:
// a assimetria antiga vinha de pontos só até -8,6° (ver acima).
constexpr float TILT_SCALE_CORRECTION_NEG = 1.066f;  // 1,042 até a 1.6.24
constexpr float TILT_SCALE_CORRECTION_POS = 1.066f;  // 1 / 0,9383

// Modelo FÍSICO do acelerômetro para o tilt (1.6.20 — ver "Tilt: erro maior
// no lado negativo" em firmware/README.md). O erro do atan2(ay, az) vem de
// ganho relativo Y/Z e offsets (zero-g) dos eixos, e um offset no Y gera um
// erro PAR (≈ −b_y·θ²/2): os fatores NEG/POS acima, lineares e ajustados em
// faixas diferentes (−8,6° a 0 contra 0 a +21,5°), o aproximam só dentro de
// cada faixa, e fora dela o erro cresce — sobretudo no lado negativo,
// calibrado com só 9 pontos até −8,6°. Com as constantes abaixo o tilt é
// atan2((ay − OFFSET_Y)/GAIN_Y, az − OFFSET_Z), exato para esse modelo; elas
// saem de python-app/tools/calibra_tilt.py com pontos de bancada dos DOIS
// lados e na faixa toda de uso (referência + ângulo bruto do
// tools/diagnostico_pan.py). Ao preenchê-las, os fatores NEG/POS voltam a
// 1,0. Valores padrão (1, 0, 0) = comportamento anterior, sem mudança.
constexpr float TILT_ACCEL_GAIN_Y = 1.0f;
constexpr float TILT_ACCEL_OFFSET_Y_G = 0.0f;
constexpr float TILT_ACCEL_OFFSET_Z_G = 0.0f;

// Fusão giroscópio + acelerômetro no tilt (1.6.23 — ver AngleSensor.h).
// TILT_FUSION_TAU_S: constante de tempo com que o acelerômetro corrige o
// giro. Aceleração linear na frequência f sobra multiplicada por
// ~1/(2π·f·τ): com 1 s, 16% a 1 Hz e 1% a 17 Hz. O que importa é a faixa de
// 0,5 a 2 Hz (balanço da viatura e do mastro): ali o topo do mastro TRANSLADA,
// e 1 cm de vai-e-vem a 1 Hz já é lido pelo acelerômetro como 2,3° — abaixo
// do corte de 3 Hz do caminho de medida, passava inteiro para os mín/máx. (A
// vibração do motor, a 17 Hz, o caminho de medida já rejeitava quase toda.)
// Maior rejeita mais, mas amplia o efeito de um erro do giro: num movimento
// a velocidade Ω, um erro de escala do giro de 3% dá 0,03·Ω·τ de avanço
// transitório (0,1° a 3°/s). O resíduo de bias do giro b dá b·τ, e o termo
// integral (TILT_FUSION_KI) o remove em segundos.
// TILT_FUSION_ENABLED = false desliga a fusão: o tilt volta a ser só do
// acelerômetro, exatamente como até a 1.6.22.
constexpr bool TILT_FUSION_ENABLED = true;
constexpr float TILT_FUSION_TAU_S = 1.0f;
// TILT_FUSION_KI (1/s²): com τ = 1 s, 0,25 dá amortecimento crítico — um erro
// de bias do giro some em ~5 s. (Até a 1.6.23 era 0,05 e só aprendia com erro
// < 0,2°: não dava conta do bias quando o tilt se movia sem parar.)
constexpr float TILT_FUSION_KI = 0.25f;
constexpr float TILT_FUSION_MAX_BIAS_DPS = 5.0f;
// Salvaguardas: fora delas vale só o acelerômetro (comportamento anterior).
constexpr float TILT_FUSION_ACCEL_TOL_G = 0.15f;         // |a| fora de 1 g ± isto
constexpr float TILT_FUSION_MAX_DIVERGENCE_DEG = 3.0f;   // giro e acelerômetro discordam
constexpr float TILT_FUSION_MAX_DT_S = 0.1f;             // buraco de amostragem
// Tranco do motor do PTU no tilt (1.6.34): divergência só conta se durar
// isto (0,3 s), e com a fusão ativa o filtro da tela assenta com este corte
// mínimo em vez de ANGLE_FILTER_MIN_CUTOFF_HZ. Ver AngleSensor::fuse().
constexpr uint8_t TILT_FUSION_DIVERGE_SAMPLES = 30;
constexpr float TILT_DISPLAY_MIN_CUTOFF_FUSED_HZ = 0.1f;

// Sentido positivo do tilt reportado. O atan2(ay, az) cresce num sentido que
// depende da montagem. A 1.6.17 usou -1 (na bancada com a 1.6.16 subir lia
// negativo), mas em campo, com a 1.6.17 gravada, o tilt positivo passou a
// aparecer negativo — de volta a +1 na 1.6.18. Conferir em bancada: subir
// tem de ler positivo. Aplicado
// só no ângulo REPORTADO (depois da calibração) — os lados NEG/POS acima
// continuam escolhidos pelo sinal do ângulo BRUTO, que é o que a assimetria
// do sensor segue (ver tiltScaleFor() em AngleSensor.cpp). O pan não depende
// disto: ele usa a vertical do acelerômetro direto (PanSensor).
constexpr float TILT_DIRECTION_SIGN = 1.0f;

// ============================================================================
// Filtro da leitura contínua (só do ângulo "normal" — o Modo Vibração NÃO
// passa por aqui, de propósito).
//
// Mesmo com o filtro interno do MPU6050 ligado (ver Mpu6050.h), uma amostra
// isolada do acelerômetro ainda carrega ruído suficiente para a leitura
// tremular nos centésimos de grau. A leitura de ângulo do dia a dia precisa
// ser estável; já a captura de vibração precisa justamente do sinal cru, com
// toda a sensibilidade — por isso os dois caminhos são separados em
// AngleSensor (readAngleDeg filtrado vs readRelativeAngleDeg instantâneo).
//
// O filtro é um "1-euro" (Casiez et al.): uma média móvel exponencial cuja
// frequência de corte NÃO é fixa — ela sobe quando o ângulo está mudando de
// verdade e desce quando o eixo está parado.
//
// Por que não uma média móvel comum: com constante de tempo fixa, estabilidade
// e rapidez são um cabo de guerra — mais suave significa mais lento, sempre.
// Com corte adaptativo dá para ter os dois, porque as duas situações são
// tratadas separadamente. Medido em simulação da cadeia completa (ruído do
// MPU6050 -> DLPF de 21Hz -> atan2 -> filtro), contra a média móvel de 0.5s
// que estava aqui antes:
//
//   ruído com o eixo parado : 0.016° -> 0.006° RMS  (2.5x menos)
//   atraso p/ acompanhar 90%
//   de um movimento real    : 0.63s  -> 0.21s       (3x mais rápido)
//
// Ou seja, melhor nos dois eixos ao mesmo tempo — não é uma troca.
//
// Ajuste dos três parâmetros:
// - MIN_CUTOFF manda no ruído com o eixo parado. Menor = mais estável, e é o
//   primeiro a mexer se a leitura ainda tremular no hardware real.
// - BETA manda na rapidez em movimento. Maior = acompanha mais rápido, mas
//   deixa passar mais ruído (o próprio ruído infla a derivada estimada).
// - DERIV_CUTOFF suaviza a estimativa de velocidade que alimenta o BETA.
//   Baixo de propósito: sem isso, o ruído infla a derivada, que levanta o
//   corte, que deixa passar mais ruído — a realimentação que estraga o ganho.
// ============================================================================
constexpr uint32_t ANGLE_SAMPLE_INTERVAL_MS = 10;  // 100Hz de amostragem interna
constexpr float ANGLE_FILTER_MIN_CUTOFF_HZ = 0.02f;
constexpr float ANGLE_FILTER_BETA = 0.15f;
constexpr float ANGLE_FILTER_DERIV_CUTOFF_HZ = 0.3f;

// ============================================================================
// Caminho de MEDIDA (mín/máx, histórico e relatório) — separado do caminho de
// TELA logo acima, e de propósito.
//
// O filtro da tela precisa ser pesado: o display tem passo de 0,25° (ou 0,1°,
// opção de bancada dos apps 2.2.0+) e não pode tremular. Só que o mesmo valor suavizado alimentava os extremos — e aí uma
// rajada de vento real entrava no relatório achatada. Simulação da cadeia
// completa, rajada verdadeira de 2,0°, percentual do pico que chegava ao
// mín/máx:
//
//   duração da rajada       : 0,3s   0,5s   1,0s   2,0s
//   valor da tela, a 4-5 Hz :  24%    39%    64%    80%
//   este caminho, a 100 Hz  :  76%    88%    96%    99%
//
// São dois problemas somados: o filtro pesado achata o pico, e o app só
// amostra a 4-5 Hz, então nem o que sobra ele pega. Por isso o extremo é
// calculado aqui dentro, a 100 Hz (ver PeakHold.h), e transmitido pronto.
//
// PEAK_CUTOFF é o corte do filtro leve que alimenta o peak-hold. 3 Hz cobre a
// banda física do balanço do mastro (1-5 Hz) sem deixar passar o ruído de
// alta frequência do acelerômetro.
//
// PEAK_PERSIST_SAMPLES é o que impede o ruído restante de virar extremo: com
// o eixo parado por 10 min, a faixa mín/máx falsa sai de 0,34° (só o filtro
// de 3 Hz) para 0,24° (com 100 ms de persistência) — abaixo de um passo de
// tela — sem perder captura de rajada.
// ============================================================================
constexpr float ANGLE_PEAK_CUTOFF_HZ = 3.0f;
constexpr uint8_t ANGLE_PEAK_PERSIST_SAMPLES = 10;  // 10 amostras a 100 Hz = 100 ms

// Amostras por canal da captura de vibração (limite de RAM: 3 canais int16 =
// 60 KB). 10 s a 1000 amostras/s, 20 s a 500. Era 6000 em 2 canais até a
// 1.6.34.
constexpr uint16_t VIBRATION_MAX_SAMPLES = 10000;

// Taxa máxima da captura de vibração (1.7.0; era 500). Desde a 1.7.0 quem
// amostra é a FIFO do MPU6050, a 1 kHz pelo relógio do próprio chip (ver
// Mpu6050::startFifo); as taxas menores saem de 1 a cada N amostras
// (N = 1000 / taxa, arredondado): 1000, 500, 333, 250, 200, 167, 143, 125,
// 111, 100 ... 50 ... amostras/s. A taxa real é medida e informada ao app.
constexpr uint16_t VIBRATION_MAX_RATE_HZ = 1000;

// Sem nenhuma amostra nova na FIFO por este tempo, a captura é abortada com
// erro (MPU6050 reiniciado no meio da captura volta com a FIFO desligada).
constexpr uint32_t VIBRATION_STALL_TIMEOUT_US = 100000;

// Pan durante a captura do Modo Vibração (1.7.1, ver PanSensor::
// setCaptureHold): se andou menos que isto entre o início e o fim da
// captura, o eixo estava parado e o acumulado é descontado.
constexpr float PAN_CAPTURE_STILL_DEG = 0.3f;

// ============================================================================
// Eixo de azimute (pan) — medido pelo GIROSCÓPIO do MPU6050 (ver PanSensor.h).
//
// O acelerômetro é fisicamente cego a rotação em torno da vertical, mas o
// giroscópio não é: integrando a velocidade angular sai o ângulo de pan
// relativo ao zero calibrado. O que torna isso confiável aqui é o padrão de
// uso — o eixo fica parado a maior parte do tempo e se move em rajadas de
// poucos segundos — combinado com ZUPT (re-estimar o bias do giro sempre que
// está parado). Sem ZUPT, o bias viraria uma rampa de graus por minuto.
// ============================================================================

// Limite do pan: NÃO é a faixa mecânica, é só a trava contra disparo do
// integrador (anti-windup, ver PanSensor::clampIntegrator) e o teto do
// protocolo (int16 × ANGLE_SCALE = ±327,67°). Até a 1.6.27 era ±90°, e o
// limite CORTAVA movimento real: ir a +90° com o pan lendo 1,5% a mais (91,4°)
// prendia em 90,0° e a volta ao zero lia −1,3° (bancada, firmware 1.6.27). Com
// ±320°, nenhum movimento dentro do curso da PTU-D300E (±180°, com folga para
// erro de escala e deriva) chega perto da trava; ela só segura um integrador
// disparado (bias muito errado, lixo no barramento).
constexpr float PAN_MIN_DEG = -320.0f;
constexpr float PAN_MAX_DEG = 320.0f;

// Janela de avaliação do ZUPT. Também define o menor movimento preservado:
// um deslocamento total abaixo de PAN_ZUPT_RATE_THRESHOLD_DPS * janela
// (0,1°/s * 1,0s = 0,1°) é interpretado como ruído e cancelado — exceto nas
// bordas de um giro (ver PAN_ZUPT_EDGE_*). Diminuir a janela melhora esse
// piso, mas piora a média usada para estimar o bias.
constexpr uint32_t PAN_ZUPT_WINDOW_MS = 1000;

// Limiar de "parado", aplicado à MÉDIA da janela (não ao pico). Usar a média
// deixa o detector imune a vibração, que é de média zero: o mastro pode estar
// balançando sob vento que a janela ainda é corretamente classificada como
// parada.
//
// Até a 1.6.13 valia 1,0°/s, e um giro feito À MÃO na bancada (devagar, com
// partida e parada suaves) caía inteiro abaixo dele: cada janela era tida
// como parada, o que fora integrado nela era apagado e ainda 10% da
// velocidade do giro era absorvida no bias por janela (PAN_ZUPT_BIAS_ALPHA).
// sim/pan_sim.cpp, cenários K-N: +8° em 16 s lia 0,00°, com excursão até
// -0,64° (o bias contaminado puxando para o lado oposto ao giro); em 4 s
// perdia 20% e oscilava por ~40 s depois de parar, até o bias se recuperar.
// O giro do motor (20-30°/s) não sofria porque está muito acima do limiar.
//
// 0,1°/s fica acima do ruído da média de uma janela (~0,005-0,008°/s no
// MPU6050 com DLPF de 21 Hz) e do atraso com que o filtro de bias abaixo
// acompanha a deriva térmica no pior caso de sim/soak_sim.cpp (±3°/s em
// 5 min: até 0,08°/s), e abaixo de qualquer giro manual realista. Isso só é
// seguro porque o bias não aprende com janelas fora deste limiar — e, desde
// a 1.6.15, porque um bias que andou além dele com o eixo parado é
// reconhecido e readotado (PAN_ZUPT_SHIFT_*). Sem isso (1.6.14), bastava o
// zero do giro passear um pouco para o bias nunca mais voltar ao limiar e a
// diferença ser integrada sem fim. Este é o PISO: com um giro que passeia,
// o limiar efetivo sobe (PAN_ZUPT_WANDER_*).
constexpr float PAN_ZUPT_RATE_THRESHOLD_DPS = 0.1f;

// Sob vibração, a média de uma janela não zera, e o desvio é proporcional à
// amplitude. Duas origens: a fração de período que sobra na janela e, pior,
// a mediana anti-picos ("LEITURAS ESPÚRIAS" em PanSensor.h), que RETIFICA
// vibração perto de submúltiplos da amostragem de 100 Hz — a 33 Hz (100/3)
// a saída dela fica quase constante, um desvio sem oscilação nenhuma. Isso
// aparece como um bias falso que muda devagar: no soak (semente 96, 0,55°/s
// a 14,3 Hz = 100/7) as médias paradas oscilavam ±0,06°/s em torno do bias
// real, e com limiar fixo de 0,1°/s a placa parada derivava ~2°.
//
// O limiar efetivo é o maior entre PAN_ZUPT_RATE_THRESHOLD_DPS e este fator
// vezes a parte RÁPIDA da dispersão das amostras brutas da janela (diferença
// entre amostras sucessivas: o giro em si, mesmo acelerando à mão, quase não
// aparece nela, e um limiar que crescesse com ele cancelaria o próprio
// giro). Medido para senoides de 4 a 50 Hz com a mediana real: o desvio da
// média chega a 0,53x essa dispersão. Abaixo de ~4 Hz (balanço lento) a
// oscilação é deslocamento angular de verdade: é integrada, com média zero.
// Antes de aplicar o fator, desconta-se em quadratura o ruído próprio do
// giro (PAN_ZUPT_NOISE_SPREAD_DPS, os dois eixos juntos; o MPU6050 com DLPF
// de 21 Hz tem ~0,05°/s por eixo): sem isso, o simples ruído abriria o
// limiar e apagaria as bordas lentas de um giro. Sem vibração o limiar fica
// nos 0,1°/s; sob vibração forte ele se aproxima do 1°/s fixo da 1.6.13 —
// e a 1,2x (folga sobre os 0,53x medidos), o soak de 100 sementes dá o mesmo
// resultado da 1.6.13 (mediana 0,29°, pior 0,96°), inclusive com loop
// parado, quando a janela tem menos amostras e o resíduo é maior.
constexpr float PAN_ZUPT_VIBRATION_FACTOR = 1.2f;
constexpr float PAN_ZUPT_NOISE_SPREAD_DPS = 0.1f;

// Bordas de um giro feito à mão. A partida e a frenagem suaves passam
// algumas janelas abaixo do limiar, como se fosse parado; o detector as
// reconhece pela forma: mesmo sentido do giro, acima do ruído
// (EDGE_MIN), do resíduo de vibração, e com a velocidade crescendo (partida)
// ou caindo (frenagem) pelo menos EDGE_STEP por janela — a deriva térmica é
// praticamente igual de uma janela para a outra, e não forma essa rampa.
// - Partida: quando o giro é detectado, o que foi cancelado nas janelas da
//   rampa volta, e o que elas (e até EDGE_PRE_WINDOWS janelas antes)
//   ensinaram ao bias é desfeito. Guardam-se as últimas UNDO_WINDOWS
//   janelas paradas para isso.
// - Frenagem: até TAIL_MAX_WINDOWS janelas depois do giro, cada vez mais
//   lentas, continuam sendo giro (não são canceladas nem ensinam o bias).
constexpr uint16_t PAN_ZUPT_BIAS_UNDO_WINDOWS = 10;
constexpr float PAN_ZUPT_EDGE_MIN_DPS = 0.03f;
constexpr float PAN_ZUPT_EDGE_STEP_DPS = 0.02f;
constexpr int PAN_ZUPT_EDGE_PRE_WINDOWS = 2;
constexpr uint16_t PAN_ZUPT_TAIL_MAX_WINDOWS = 10;

// Movimento DENTRO de uma janela "parada" (1.6.30). A janela de 1 s é julgada
// pela média: um passo curto e rápido (5-10° em menos de 1 s, bancada de
// 18/11/2026) deixa na janela seguinte só a frenagem final (~0,1° em 0,1 s,
// média de 0,1°/s), ou na anterior só a partida. Abaixo do limiar, a janela
// era dada como parada: o giro era cancelado e o bias aprendia 30% dele como
// deriva, extrapolada depois pela inclinação. Com paradas curtas entre os
// passos não há janela parada limpa que corrija, e o erro somava a cada
// passo (simulação, 1.6.29: até 1,8° na volta ao zero em 30 passos de 2-12°;
// 1.6.30: 0,3°). A janela é dividida em blocos de SUB_MS, e ela é MOVIMENTO
// (giro mantido, bias não aprende) quando o bloco de maior giro:
//  - passa de SUB_MOTION_DPS ou do resíduo de vibração (VIBRATION_FACTOR x
//    dispersão medida com a 2ª diferença no eixo de pan, que não vê a
//    rampa de aceleração do próprio giro);
//  - ficou na janela (pelo menos SUB_NET_FRACTION dele, mesmo sentido);
//  - concentra o giro da janela (pelo menos SUB_CONCENTRATION dela): bias
//    errado constante se espalha igual pelos blocos e segue para o
//    reaprendizado, como antes;
//  - é coerente: |giro| >= SUB_COHERENCE x soma dos |incrementos|. Vibração
//    vai e volta dentro do bloco; giro de verdade tem um sentido só.
//  - e a janela também é coerente entre blocos (1.6.32): |giro da janela| >=
//    SUB_WINDOW_COHERENCE x soma dos |giro| de cada bloco. Na frenagem os
//    outros blocos ficam quietos; numa torção lenta do mastro no eixo de pan
//    (1-2 Hz), meio período cabe num bloco com um sentido só e passava nos
//    testes acima, mas os blocos alternam de sinal. Sem isto (1.6.30/1.6.31),
//    0,3°/s a 1,3 Hz com o PTU parado derivava 12° em 5 min (1.6.29: 0,08°).
// Janela com buraco de amostragem fica de fora (ver closeWindow()).
// SUB_MOTION_DPS = 0,1 já quebra o balanço do V5 (pan_sim); 0,15 e 0,2 dão o
// mesmo resultado nos passos curtos — 0,2 tem o dobro de margem.
constexpr uint32_t PAN_ZUPT_SUB_MS = 250;
constexpr float PAN_ZUPT_SUB_MOTION_DPS = 0.2f;
constexpr float PAN_ZUPT_SUB_NET_FRACTION = 0.5f;
constexpr float PAN_ZUPT_SUB_CONCENTRATION = 0.5f;
constexpr float PAN_ZUPT_SUB_COHERENCE = 0.6f;
constexpr float PAN_ZUPT_SUB_WINDOW_COHERENCE = 0.7f;

// Bias que MUDOU com o eixo parado (aquecimento logo depois de ligar,
// passeio do zero do giro). Com o limiar de "parado" baixo, basta o bias
// andar um pouco mais que ele entre duas janelas paradas para TODAS as
// seguintes saírem do limiar: como janela em movimento não ensina o bias,
// ele não acompanhava mais, e a diferença era integrada sem fim. Foi o que
// o ensaio de bancada da 1.6.14 mostrou: -30/+90/+30/+60/0 leu
// -35,6/+83,5/+20,2/+49,1/-7,5 (cenários P-Q de sim/pan_sim.cpp).
//
// Saída: SHIFT_WINDOWS janelas seguidas sem giro de verdade (todas abaixo de
// SHIFT_MAX_DPS, e sem pico de giro), com médias sobre uma reta lisa (resíduo
// RMS abaixo de SHIFT_RESIDUAL_DPS, mais a parcela de vibração e de passeio
// medido) e pouco inclinada (abaixo de SHIFT_SLOPE_MAX_DPS2 — o flanco de um
// giro à mão sobe/desce bem mais rápido), só podem ser o eixo parado sob um
// bias que andou. Ou então SHIFT_FORCE_WINDOWS janelas seguidas, todas
// abaixo de SHIFT_FORCE_MAX_DPS (o limiar da 1.6.13), mesmo sem reta lisa:
// é o que garante a saída com o zero passeando forte, e nunca é pior que a
// 1.6.13, que tomava tudo isso por parado. O bias passa a ser o da reta (com
// SHIFT_SLOPE_GAIN da inclinação dela: em 6 janelas metade é passeio, e
// adotá-la inteira e extrapolá-la levou a leitura a -65° em simulação), e o
// que foi integrado desde o começo da excursão é desfeito — por inteiro nas
// janelas sem giro, e só a parte do bias errado nas que tinham giro (e no
// trecho lento de um giro, ver SHIFT_MOTION_*). A parte do bias em cada
// janela vem da reta nas últimas janelas e, antes delas, de uma interpolação
// até o começo da excursão, quando o bias ainda estava certo. Até
// SHIFT_HISTORY janelas são lembradas.
//
// Na 1.6.15 as janelas "sem giro" saíam sempre inteiras — e a aproximação
// final da marca, feita devagar à mão logo depois de um giro, também passa
// abaixo de 2°/s: cada vez que o bias era readotado depois de um giro, ela
// era apagada (bancada: erro de 6° somado, constante; simulado: cenário T).
// A inclinação máxima da reta subiu de 0,04 para 0,08°/s²: um zero que
// passeia forte chega a 0,05°/s², e um giro à mão de 16 s sobe a 0,2°/s².
//
// Custo: um giro à mão contínuo e muito lento — velocidade quase constante
// abaixo de ~0,5°/s por vários segundos, ou abaixo de 1°/s por mais de 20 s
// — é indistinguível de um zero que andou e é apagado. +8° em 16 s passa
// (cenário N); em 24 s ou mais, não.
constexpr int PAN_ZUPT_SHIFT_WINDOWS = 6;
constexpr float PAN_ZUPT_SHIFT_MAX_DPS = 2.0f;
constexpr float PAN_ZUPT_SHIFT_RESIDUAL_DPS = 0.02f;
constexpr float PAN_ZUPT_SHIFT_SLOPE_MAX_DPS2 = 0.08f;
constexpr float PAN_ZUPT_SHIFT_SLOPE_GAIN = 0.5f;
constexpr int PAN_ZUPT_SHIFT_HISTORY = 60;
constexpr int PAN_ZUPT_SHIFT_FORCE_WINDOWS = 20;
constexpr float PAN_ZUPT_SHIFT_FORCE_MAX_DPS = 1.0f;
constexpr float PAN_ZUPT_SHIFT_FORCE_RESIDUAL_DPS = 0.1f;
constexpr float PAN_ZUPT_SHIFT_WANDER_FACTOR = 1.0f;
// Janela sem giro a até MOTION_REACH janelas de uma janela de giro, no mesmo
// sentido dele e mais que MOTION_BAND_DPS acima do nível do bias errado, é o
// trecho lento do giro (aproximação final da marca, à mão): dela sai só a
// parte do bias, não tudo. Ver tryShiftEscape().
constexpr float PAN_ZUPT_SHIFT_MOTION_BAND_DPS = 0.1f;
constexpr int PAN_ZUPT_SHIFT_MOTION_REACH = 3;  // janelas de distância

// Limiar de "parado" adaptado à estabilidade do PRÓPRIO giro: o quanto a
// média muda de uma janela parada para a seguinte (passeio do zero, deriva)
// é medido continuamente (média móvel do quadrado, WANDER_WINDOWS janelas —
// também nas janelas que a saída acima provou paradas), e o limiar não fica
// abaixo de WANDER_FACTOR vezes esse passo. Com o sensor estável o limiar
// continua em PAN_ZUPT_RATE_THRESHOLD_DPS; com um giro que passeia, sobe na
// medida para o bias não escapar do limiar a toda hora — à custa de deixar
// de ver giros mais lentos.
constexpr float PAN_ZUPT_WANDER_FACTOR = 4.0f;
constexpr int PAN_ZUPT_WANDER_WINDOWS = 30;

// Coerência exigida entre as médias de duas janelas seguidas para ADOTAR o
// bias inicial (boot e calibração; ver "BOOT E RECUPERAÇÃO" em
// PanSensor.h). Mais folgado que o limiar de "parado" de propósito: sob
// vibração de baixa frequência relativa à janela, a média de janelas
// seguidas alterna de sinal (ex.: 5,5 Hz em janelas de 1 s), e um limiar
// apertado aqui podia não aceitar NENHUM par — o pan nunca sairia do zero.
// A adoção usa a média das duas janelas, o que cancela essa alternância.
constexpr float PAN_BIAS_ADOPT_COHERENCE_DPS = 1.0f;

// Segundo critério de "parado": nenhuma amostra da janela (já passada pela
// mediana) pode se afastar do bias mais que isto. Só com a média, um
// movimento que terminava logo no começo de uma janela (ex.: 30 ms a 20°/s
// = média de 0,6°/s) passava por parado e tinha até ~1° cancelado — perda
// que se acumulava a cada movimento. O motor gira a 20-30°/s, bem acima;
// vibração do mastro (~1°/s) fica bem abaixo, então a imunidade a
// vibração do critério da média continua valendo.
constexpr float PAN_ZUPT_PEAK_DPS = 8.0f;

// Velocidade com que o bias persegue a média das janelas paradas. O começo
// suave de um giro que passe por parado e o ensine é desfeito quando o giro
// é detectado (PAN_ZUPT_EDGE_*). Até a 1.6.14 era 0,1: lento demais para um
// zero de giro que passeia — o atraso do bias chegava ao limiar de 0,1°/s e
// o eixo parado deixava de ser reconhecido. Com 0,3 o atraso cai à metade,
// e o ruído da média de uma janela (~0,005°/s) continua irrelevante.
constexpr float PAN_ZUPT_BIAS_ALPHA = 0.3f;

// O bias do giro deriva com a temperatura (o chip esquenta por minutos
// depois de ligado; o datasheet dá até ±20°/s na faixa de temperatura).
// Durante um giro não há janela parada para corrigi-lo, e com o bias parado
// no último valor a deriva virava erro de ângulo proporcional ao quadrado
// da duração do giro. Filtro alfa-beta: além do nível (ALPHA), estima a
// velocidade de deriva (BETA) e a extrapola entre janelas paradas — por no
// máximo PAN_BIAS_EXTRAPOLATION_MAX_S, e limitada a ±PAN_BIAS_SLOPE_MAX_DPS2.
//
// O limite é o da física: o pior aquecimento simulado (±3°/s em 5 min,
// sim/soak_sim.cpp) começa a 0,01°/s². Até a 1.6.13 valia 0,05 — e uma
// deriva falsa aprendida (um giro lento sob vibração forte, que o bias
// absorve) era extrapolada a 0,03°/s² por 30 s depois de parar, afastando o
// bias e disparando a leitura em dezenas de graus.
constexpr float PAN_ZUPT_SLOPE_BETA = 0.01f;
constexpr float PAN_BIAS_SLOPE_MAX_DPS2 = 0.015f;
constexpr float PAN_BIAS_EXTRAPOLATION_MAX_S = 30.0f;
// Zona morta da inclinação projetada durante o movimento (1.6.31). Parado,
// o ruído da estimativa da inclinação é ~0,00008°/s² (desvio-padrão,
// simulação com o ruído do MPU6050); projetada por até 30 s de giro
// contínuo, essa ilusão de deriva virava erro de ângulo — na varredura do
// reset do PTU (pan de limite a limite, 40-80 s sem parar) era a maior parte
// da perda. Aquecimento real que importa passa de 0,001°/s². 2,5 desvios:
// abaixo disso a inclinação não é projetada; acima, só o excedente.
constexpr float PAN_BIAS_SLOPE_DEADBAND_DPS2 = 0.0002f;
// A zona morta só vale depois disto de movimento contínuo (1.6.32): mais de
// uma janela sem parada. Entre janelas paradas a inclinação é usada inteira,
// como até a 1.6.30 — senão o filtro alfa-beta perdia a força que traz a
// estimativa de volta a zero.
constexpr float PAN_BIAS_DEADBAND_AFTER_S = 1.5f;

// Rede de segurança contra bias errado (ver "BOOT E RECUPERAÇÃO" em
// PanSensor.h): quantas janelas SEGUIDAS fora do limiar de "parado", com
// médias que caem sobre uma reta (bias constante ou derivando com a
// temperatura), provam que o eixo está parado sob um bias errado. Tem de ser
// maior que a varredura mais longa possível a velocidade constante: 180° de
// curso a 20°/s (motor) duram 9 s — 20 janelas dão folga mais que dupla.
constexpr uint16_t PAN_BIAS_RELEARN_WINDOWS = 20;

// Resíduo máximo (RMS, °/s) das médias dessas janelas em torno da reta
// ajustada. Com o bias JÁ CONFIRMADO por uma janela parada, só um sinal
// praticamente liso (ruído de ~0,01°/s) é aceito: um giro à mão nunca
// mantém a velocidade tão constante por 20 s, e era exatamente ele que a
// regra antiga (só coerência de 1°/s entre janelas vizinhas) apagava — um
// giro lento e suave tem janelas vizinhas sempre "coerentes". Enquanto o
// bias ainda é provisório (adotado com a placa mexendo ou sob vibração),
// aceita-se resíduo maior, como antes, para não ficar preso num bias de boot
// errado.
constexpr float PAN_BIAS_RELEARN_RESIDUAL_DPS = 0.05f;
// Com o bias JÁ CONFIRMADO, o reaprendizado só vale se a troca de bias for
// fisicamente possível desde a última janela parada: o zero do giro só anda
// por deriva, no máximo PAN_BIAS_SLOPE_MAX_DPS2 por segundo, mais
// PAN_BIAS_RELEARN_MAX_JUMP_DPS de folga. Sem isso (até a 1.6.28), um giro
// CONTÍNUO a velocidade constante por mais de 20 s — 360° a 12°/s, ou 120° a
// 5°/s — passava por "parado sob bias errado": o firmware adotava a
// velocidade do giro como bias, apagava o que tinha integrado e passava a
// girar ao contrário (simulado: leitura em −320° com o eixo em +320°).
//
// A trava só vale para bias CONFIRMADO DE VERDADE: pelo menos
// PAN_BIAS_TRUST_STILL_WINDOWS janelas paradas desde que ele foi adotado. O
// "confirmado" da adoção não basta: ligar com o eixo girando devagar e
// constante (cenário G) adota a velocidade do giro como bias, com as duas
// janelas da adoção perfeitamente coerentes — e é exatamente esse bias
// errado que o reaprendizado existe para corrigir. Um giro no boot só engana
// esta regra se durar mais que a adoção (2 s) + estas janelas (5 s); a
// premissa do firmware é a placa parada ~2 s ao ligar.
constexpr float PAN_BIAS_RELEARN_MAX_JUMP_DPS = 0.3f;
constexpr uint16_t PAN_BIAS_TRUST_STILL_WINDOWS = 5;
constexpr float PAN_BIAS_RELEARN_RESIDUAL_PROVISIONAL_DPS = 0.5f;
// Sob vibração as médias ondulam em torno da reta; o limite de resíduo
// cresce com a medida de vibração das janelas (a mesma de
// PAN_ZUPT_VIBRATION_FACTOR), senão um bias errado sob vento nunca seria
// reaprendido.
constexpr float PAN_BIAS_RELEARN_VIBRATION_FACTOR = 0.5f;

// Diferença entre a amostra crua do giro e a mediana (ver "LEITURAS
// ESPÚRIAS" em PanSensor.h) acima da qual a amostra é contada como espúria
// no diagnóstico — e deixada de fora da medida de vibração da janela
// (PAN_ZUPT_VIBRATION_FACTOR). O descarte em si é feito pela mediana, sempre.
constexpr float PAN_SPIKE_REPORT_DPS = 30.0f;

// Maior variação fisicamente possível do giro entre duas amostras (10 ms):
// com o DLPF de 21 Hz, nem um giro de 90° em 0,3 s à mão passa de ~70°/s por
// amostra. Um quadro de lixo do barramento I2C que passe pelo teste de
// plausibilidade do acelerômetro (metade deles passa) traz giro aleatório
// em todo o fundo de escala (±1000°/s), e três seguidos venciam a mediana:
// ~2,5° de pan num instante, com o eixo parado. Amostra com salto maior que
// isto é descartada como leitura falha; depois de MAX_REJECTS seguidas, a
// referência é que está velha, e a amostra é aceita.
constexpr float PAN_GYRO_SLEW_MAX_DPS = 100.0f;

// Janela com movimento de TILT (ver closeWindow()): o giro fora da vertical
// passa de TILT_MOVE_DPS e a vertical vista pelo acelerômetro girou pelo
// menos TILT_MOVE_MATCH disso, no mesmo sentido.
constexpr float PAN_TILT_MOVE_DPS = 0.5f;
constexpr float PAN_TILT_MOVE_MATCH = 0.5f;
constexpr uint8_t PAN_GYRO_SLEW_MAX_REJECTS = 3;

// TRANCO DO MOTOR (1.6.33). Na partida e na parada do motor de passo do PTU
// a placa balança numa ressonância mecânica (captura de vibração de
// 24/11/2026: o acelerômetro chega a ver o tilt saltar 180°). O pan real não
// se move, mas o giro oscila forte por alguns décimos de segundo, e duas
// proteções contra leitura espúria estragavam a integral justamente aí: o
// limitador de salto descartava amostras reais (subamostrando a oscilação)
// e a mediana de 5 a retificava num desvio de sinal fixo. Bancada: degraus de
// 0,03-0,14° no pan a cada partida/parada do tilt, 0,3-0,6° por sessão, com
// sinal variando de sessão para sessão. Simulado (oscilação de 30-180 Hz,
// 30-300°/s, posição voltando ao ponto de partida, filtro de 21 Hz do MPU):
// 4 trancos davam RMS 0,74° e pior 4,8°; integrando a amostra crua com o
// limite de salto alto durante o tranco, RMS 0,05° e pior 0,27°.
// Tranco = pelo menos MIN_HITS das últimas WINDOW_SAMPLES leituras com salto
// (entre leituras consecutivas) acima de JUMP_DPS e abaixo de SLEW_MAX_DPS; o
// modo dura HOLD_MS depois da última detecção. Lixo do barramento (1 a 3
// quadros) dá no máximo 4 saltos e quase sempre acima de SLEW_MAX; giro
// feito à mão ou pelo PTU muda menos de 8°/s por amostra. Ao entrar em
// tranco, as últimas leituras guardadas (SHOCK_REC_LEN em PanSensor.h) são
// reintegradas cruas — a parte mais forte do balanço é o começo, antes de o
// detector ter certeza. Oscilação acima de ~80 Hz chega dobrada (aliasing a
// 100 Hz de amostragem) e não tem correção sem mudar o filtro do MPU, que é
// o mesmo do tilt.
constexpr float PAN_SHOCK_JUMP_DPS = 8.0f;
constexpr int PAN_SHOCK_WINDOW_SAMPLES = 8;
constexpr int PAN_SHOCK_MIN_HITS = 5;
constexpr uint32_t PAN_SHOCK_HOLD_MS = 150;
constexpr float PAN_SHOCK_SLEW_MAX_DPS = 700.0f;
// Replay só com assinatura de balanço (ver PanSensor::shockReplay()).
constexpr int PAN_SHOCK_MIN_SIGN_CHANGES = 1;
constexpr float PAN_SHOCK_MAX_RATE_DPS = 500.0f;
constexpr float PAN_SHOCK_MAX_REPLAY_DEG = 2.5f;

// Desacoplamento do tilt (1.6.19 — item 5 de PanSensor.h). Com a viatura fora
// do nível, o eixo de pan sai da vertical e o eixo do tilt deixa de ser
// horizontal: projetar o giro na gravidade somava ao pan até sen(β) de todo
// movimento de tilt (3° de desnível e 60° de tilt = 3,1° de erro, e um erro
// que fica para sempre se o pan girar com o tilt inclinado — cenários V de
// sim/pan_sim.cpp). O eixo do tilt é aprendido das janelas de tilt (média
// fora da vertical acima de PAN_TILT_AXIS_LEARN_DPS), passa a valer depois
// de PAN_TILT_AXIS_MIN_DEG de movimento de tilt com um eixo dominante
// (autovalor principal >= PAN_TILT_AXIS_DOMINANCE do traço), e a taxa de pan
// é projetada na vertical sem a componente dele. PAN_TILT_AXIS_MIN_COS é a
// norma mínima dessa vertical corrigida (cos de ~25°): abaixo, a estimativa é
// descartada e vale a projeção clássica.
constexpr float PAN_TILT_AXIS_LEARN_DPS = 4.0f;
constexpr float PAN_TILT_AXIS_MIN_DEG = 10.0f;
constexpr float PAN_TILT_AXIS_DOMINANCE = 0.9f;
constexpr float PAN_TILT_AXIS_MIN_COS = 0.9f;
// Fração máxima da média da janela ao longo da vertical para ela ensinar o
// eixo do tilt (num tilt puro é sen do desnível; 0,2 aceita até ~11°).
constexpr float PAN_TILT_AXIS_MAX_PAN_FRACTION = 0.2f;

// Balanço do mastro (1.6.19, ver closeWindow()): resíduo HORIZONTAL máximo
// da média da janela (°/s) para ela ainda contar como parada quando a
// componente ao longo do eixo de pan está abaixo do limiar. Balanço de 1,5°/s
// a 1,2 Hz deixa ~0,25°/s; um bias horizontal muito errado (>1°/s) continua
// indo para o reaprendizado/readoção, como antes.
constexpr float PAN_SWAY_MAX_DPS = 1.0f;
// Peso da parte horizontal (giro − rotação vista pelo acelerômetro) no
// aprendizado do bias nessas janelas, relativo ao da parte vertical: o
// acelerômetro é mais ruidoso que o giro (as duas pontas da janela).
constexpr float PAN_SWAY_HORIZONTAL_GAIN = 0.5f;
// Rotação horizontal vista pelo acelerômetro (°/s, média da janela) abaixo da
// qual uma janela reconhecida como tilt ainda é tratada como balanço.
constexpr float PAN_SWAY_MAX_ROT_DPS = 3.0f;
// Rotação horizontal mínima vista pelo acelerômetro (°/s) para a janela ser
// tratada como balanço. Abaixo dela o resíduo horizontal não é balanço (é
// bias andando) e a janela segue o caminho de sempre — inclusive a readoção
// que desfaz o que a deriva integrou.
constexpr float PAN_SWAY_MIN_SEEN_DPS = 0.1f;
// Amostras do bloco de cada ponta da janela usado para medir a rotação vista
// pelo acelerômetro (par: metade de cada lado do centro do bloco).
constexpr int PAN_ACC_ROT_BLOCK = 8;

// Correção do fator de escala do giroscópio (tolerância de fábrica ~+-3%).
// Este é o erro dominante depois que o ZUPT resolve o bias, e é proporcional
// ao deslocamento atual em relação ao zero — não se acumula com o tempo nem
// com o número de movimentos. Calibração de bancada: girar o eixo entre duas
// posições de separação angular conhecida e usar (ângulo real / integrado).
//
// Calibração PRELIMINAR (firmware 1.6.9), com só 2 pontos, contra mesa
// giratória/goniômetro com escala angular: alvo 8,00° -> lido 7,75°; alvo
// 9,00° -> lido 8,75° (erro crescendo com o deslocamento — assinatura de
// escala, não de offset — e batendo com a tolerância de fábrica do giro).
// Ajuste por escala pura: leitura = 0,9707 x referência (b = Σdr/Σr²).
// PAN_SCALE_CORRECTION = 1/0,9707 ≈ 1,030. Com a correção, o resíduo nos
// dois pontos cai para ±0,02° (de ±0,25° sem ela).
//
// Diferente do TILT_SCALE_CORRECTION (24 pontos contra um inclinômetro
// certificado ±0,02°), isto vem de só 2 pontos contra uma mesa/goniômetro de
// precisão não quantificada aqui — refinar com mais pontos (e idealmente
// mais afastados de zero, ex.: 45°/90°) quando possível, e sempre que o
// MPU6050 físico desta unidade for substituído.
//
// 1.6.25 — RECALIBRADO com giros de 30° da PTU-D300E (tilt em 0, firmware
// 1.6.24 com 1,030): +30 -> +29,7; 30 -> 0 = -29,4; 0 -> -30 = -29,3. A
// leitura saía 1,8% curta nos três giros; 1,030 x 90 / 88,4 = 1,0487. Ainda
// com poucos giros e um só tilt — refinar com tools/calibra_pan.py (giros de
// ±45° a ±80°, vários tilts) para preencher também PAN_SCALE_COS2/_SIN2/_ASYM.
//
// 1.6.26 — com a assimetria por sentido separada (PAN_SCALE_ASYM abaixo), a
// escala média dos mesmos giros é (1,0404 + 1,0529) / 2 = 1,0466.
//
// 1.6.27 — a sessão com a 1.6.26 CONTRADISSE a assimetria: o anti-horário
// passou a ler 2,5% LONGO e um giro horário na mesma sessão leu 0,977 e outro
// 1,007. Juntando os 8 giros das duas sessões (convertidos para a escala
// 1,030 com que foram medidos), horário e anti-horário ficam iguais dentro da
// dispersão (±2% de giro para giro), média 0,988 -> 1,030 / 0,988 = 1,0425.
// A dispersão de giro para giro não é escala: ver firmware/README.md (v1.6.27).
//
// 1.6.28 — sessão com a 1.6.27 (giros de 30° de 0 a ±90°, calibrado em 0):
// todos os giros leram 1,0-2,0% LONGOS, nos dois sentidos. Juntando os 12
// giros das sessões calibradas em 0 (1.6.26 e 1.6.27), a escala necessária
// fica entre 1,022 e 1,033, média 1,027 — de volta perto do 1,030 original.
// A sessão da 1.6.25 (que puxou para 1,0487) começou sem calibrar, com o pan
// em −1,0°, e foi a que desviou a estimativa.
constexpr float PAN_SCALE_CORRECTION = 1.027f;  // 1,030 até 1.6.24; 1,0487 / 1,0466 / 1,0425 de 1.6.25 a 1.6.27

// Escala em função do tilt e do sentido (1.6.21 — ver "Pan: reavaliação" em
// firmware/README.md). A escala efetiva ao longo do eixo de pan é nᵀ·M·n, com
// M a matriz de sensibilidade do giro (±3% por eixo e ±2% de sensibilidade
// cruzada no MPU6050): com a placa montada torta ela MUDA com o tilt — uma
// escala ajustada em tilt 0 erra tipicamente 0,4° (30°) a 0,8° (60°), e até
// ~2° (95%), num giro de 90°. No plano do tilt, nᵀ·M·n = A + B·cos 2t +
// C·sin 2t exatamente (t = tilt bruto): A é PAN_SCALE_CORRECTION, B e C os
// termos abaixo. PAN_SCALE_ASYM: diferença relativa de escala entre os
// sentidos horário (+) e anti-horário (−). Valores de
// python-app/tools/calibra_pan.py com giros de referência (PTU-D300E pelo
// encoder, ou mesa giratória) em vários tilts e nos dois sentidos. Padrão
// (0, 0, 0) = comportamento anterior.
constexpr float PAN_SCALE_COS2 = 0.0f;
constexpr float PAN_SCALE_SIN2 = 0.0f;
// 1.6.26 — ASSIMETRIA MEDIDA na PTU-D300E (tilt em 0, firmware 1.6.24 com
// 1,030): o giro horário de 30° leu 29,7 (0,990) e os anti-horários 29,4 e
// 29,3 (0,978): escala 1,0404 no horário e 1,0529 no anti-horário, ou seja
// 1,0466 x (1 ∓ 0,59%). Sem isso, cada ida e volta de ±30° deixava ~0,7° na
// volta ao zero — 4 vaivéns, ~2,9°, o "erro de 2,7° ao voltar ao zero" da
// bancada (a assimetria não se cancela na volta, ela se acumula).
constexpr float PAN_SCALE_ASYM = 0.0f;  // -0,0059 só na 1.6.26 (desfeito: ver acima)

// Sentido positivo do pan. A projeção (item 1 de PanSensor.h) dá a rotação em
// torno da vertical PARA CIMA pela regra da mão direita: positivo = sentido
// ANTI-HORÁRIO visto de cima, qualquer que seja a montagem da placa. O pan do
// usuário é positivo no sentido HORÁRIO visto de cima (como azimute de
// bússola): -1. Medido em bancada na 1.6.15, que lia todo giro com o sinal
// trocado. Até a 1.6.14 o sentido saía certo por acaso: o termo de gy tinha
// o sinal errado, e com o sensor montado a mais de 45° da posição deitada
// (atan2(ay, az) entre 45° e 135°, a placa mais "em pé" que deitada) esse
// erro invertia o sentido de novo — com a placa deitada, as versões até a
// 1.6.13 também liam o giro horário como negativo, como no primeiro relato
// de bancada.
constexpr float PAN_DIRECTION_SIGN = -1.0f;

// Teto para o dt de uma única integração. Protege contra um loop que atrasou
// muito (ou millis() dando a volta) virar um salto grande no ângulo. Não pode
// ser curto demais: leituras perdidas (falha de I2C, sensor sendo
// reconfigurado) viram um dt maior na amostra seguinte, integrada à taxa
// dela — com 0,1 s, um buraco de 0,3 s durante um giro a 20°/s perdia 4°.
constexpr float PAN_MAX_INTEGRATION_DT_S = 0.3f;

// Escala das amostras de vibração do eixo de pan no protocolo. Diferente do
// tilt, o que trafega aqui é VELOCIDADE ANGULAR (graus/s), não ângulo — ver
// "Modo Vibração no eixo de pan" em firmware/README.md. Com escala 100 e
// int16, a faixa vai a +-327°/s. O giroscópio vai a +-1000°/s desde a 1.6.15
// (por causa dos giros à mão, ver Mpu6050.h); a captura de vibração, feita
// com o eixo parado ou balançando, fica na casa de 1°/s, e o que passar de
// +-327°/s é saturado em VibrationCapture::toInt16.
constexpr float PAN_RATE_SCALE = 100.0f;
