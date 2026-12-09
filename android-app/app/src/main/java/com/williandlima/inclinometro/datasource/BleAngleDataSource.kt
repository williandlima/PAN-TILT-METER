package com.williandlima.inclinometro.datasource

import android.annotation.SuppressLint
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothProfile
import android.content.Context
import android.os.Handler
import android.os.Looper
import java.io.IOException
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.CancellableContinuation
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeout

/**
 * Fonte de dados real: conecta via BLE ao inclinômetro ESP32 e escuta
 * notificações de ângulo, conforme [BleContract]. Também suporta calibração
 * e captura de vibração pelo mesmo contrato.
 *
 * O firmware segue esse contrato (ver `firmware/README.md`), mas não foi
 * validado contra hardware real ainda. Seleção de dispositivo é feita por
 * endereço MAC informado pelo usuário, ou pela tela de scan (`BleScanner`).
 *
 * No Android só pode haver UMA operação GATT em andamento por vez na mesma
 * conexão (habilitar notify, escrever característica) — disparar a próxima
 * antes do callback da anterior chegar (`onDescriptorWrite`/
 * `onCharacteristicWrite`) faz a operação seguinte falhar silenciosamente,
 * sem erro nenhum. Por isso todas passam por [enqueueGattOperation] em vez
 * de serem chamadas direto.
 */
@SuppressLint("MissingPermission")
class BleAngleDataSource(
    private val context: Context,
    private val deviceAddress: String,
) : AngleDataSource {

    override val label: String = "BLE ($deviceAddress)"

    private var gatt: BluetoothGatt? = null
    private var calibrateCharacteristic: BluetoothGattCharacteristic? = null
    private var resetPeaksCharacteristic: BluetoothGattCharacteristic? = null
    private var vibrationConfigCharacteristic: BluetoothGattCharacteristic? = null

    // Último azimute notificado, anexado à próxima leitura de tilt. Fica
    // `null` até a primeira notificação de pan chegar — e para sempre, se o
    // firmware for anterior à v1.2.0 e não tiver esse eixo.
    @Volatile private var lastPanDeg: Double? = null

    // Lida uma vez ao conectar, para a tela principal (ver [firmwareVersion]).
    @Volatile private var firmwareVersionCode: Int? = null

    override val firmwareVersion: String?
        get() = firmwareVersionCode?.let(BleContract::decodeFirmwareVersion)

    // Idem para os extremos medidos pelo firmware (v1.5.0+): chegam num pacote
    // só e são notificados apenas quando mudam, então o último recebido
    // continua valendo. `peaksIgnoreUntilMs` é o fim da janela de graça após
    // um reset — ver [BleContract.PEAKS_RESET_GRACE_MS].
    @Volatile private var lastPeaks: DoubleArray? = null
    @Volatile private var peaksIgnoreUntilMs: Long = 0L

    private var pendingWriteContinuation: CancellableContinuation<Unit>? = null
    private var vibrationStatusListener: ((status: Int, progress: Int, totalSamples: Int) -> Unit)? = null
    // Firmware >= 1.7.0: taxa REAL da captura (mHz, 0 = não informada) e
    // motivo do erro, que chegam na mesma notificação de status.
    @Volatile private var vibrationRateMilliHz: Long = 0
    @Volatile private var vibrationErrorCode: Int = 0
    private var vibrationDataListener: ((startIndex: Int, samples: ShortArray, pan: Boolean) -> Unit)? = null

    private val gattOperationQueue = ArrayDeque<() -> Unit>()
    private var gattOperationInFlight = false

    private fun enqueueGattOperation(operation: () -> Unit) {
        gattOperationQueue.addLast(operation)
        if (!gattOperationInFlight) {
            processNextGattOperation()
        }
    }

    private fun processNextGattOperation() {
        val next = gattOperationQueue.removeFirstOrNull()
        if (next == null) {
            gattOperationInFlight = false
            return
        }
        gattOperationInFlight = true
        next()
    }

    override fun readings(): Flow<AngleReading> = callbackFlow {
        val bluetoothManager = context.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager
        val adapter = bluetoothManager.adapter
            ?: run {
                close(IOException("Bluetooth não disponível neste dispositivo."))
                return@callbackFlow
            }
        val device = adapter.getRemoteDevice(deviceAddress)

        // As primeiras tentativas de conexão BLE falham com frequência no
        // Android (o clássico status 133, ou o ESP32 ainda trocando de
        // anúncio): antes a primeira falha já derrubava a leitura e o usuário
        // tinha de tocar em "Iniciar" de novo. Enquanto nenhuma leitura
        // chegou, tenta de novo sozinho; depois da primeira leitura, uma queda
        // é perda de conexão de verdade e é reportada.
        val handler = Handler(Looper.getMainLooper())
        var attempt = 1
        var gotReading = false
        var finished = false
        lateinit var callback: BluetoothGattCallback

        fun connect() {
            if (finished) return
            gattOperationQueue.clear()
            gattOperationInFlight = false
            gatt = device.connectGatt(context, false, callback, BluetoothDevice.TRANSPORT_LE)
        }

        callback = object : BluetoothGattCallback() {
            override fun onConnectionStateChange(g: BluetoothGatt, status: Int, newState: Int) {
                when (newState) {
                    BluetoothProfile.STATE_CONNECTED -> g.discoverServices()
                    BluetoothProfile.STATE_DISCONNECTED -> {
                        if (finished) return
                        if (!gotReading && attempt < BleContract.CONNECT_ATTEMPTS) {
                            attempt++
                            g.close()
                            if (gatt === g) gatt = null
                            handler.postDelayed({ connect() }, BleContract.CONNECT_RETRY_DELAY_MS)
                        } else if (gotReading) {
                            close(IOException("Conexão Bluetooth perdida — verifique se o ESP32 está ligado e ao alcance."))
                        } else {
                            close(
                                IOException(
                                    "Não foi possível conectar ao ESP32 (${BleContract.CONNECT_ATTEMPTS} tentativas, " +
                                        "status $status) — verifique se ele está ligado e ao alcance.",
                                ),
                            )
                        }
                    }
                }
            }

            override fun onServicesDiscovered(g: BluetoothGatt, status: Int) {
                val service = g.getService(BleContract.SERVICE_UUID)
                val angleCharacteristic = service?.getCharacteristic(BleContract.ANGLE_CHARACTERISTIC_UUID)
                if (service == null || angleCharacteristic == null) {
                    close(IOException("Serviço/característica BLE do inclinômetro não encontrados."))
                    return
                }
                calibrateCharacteristic = service.getCharacteristic(BleContract.CALIBRATE_CHARACTERISTIC_UUID)
                // Ausentes em firmware anterior à v1.5.0: sem elas o app volta
                // a calcular os extremos a partir das leituras.
                resetPeaksCharacteristic =
                    service.getCharacteristic(BleContract.RESET_PEAKS_CHARACTERISTIC_UUID)
                vibrationConfigCharacteristic =
                    service.getCharacteristic(BleContract.VIBRATION_CONFIG_CHARACTERISTIC_UUID)
                val vibrationStatusChar = service.getCharacteristic(BleContract.VIBRATION_STATUS_CHARACTERISTIC_UUID)
                val vibrationDataChar = service.getCharacteristic(BleContract.VIBRATION_DATA_CHARACTERISTIC_UUID)
                // Ausente em firmware anterior à v1.2.0: nesse caso o app
                // segue só com a inclinação, em vez de derrubar a conexão.
                val panChar = service.getCharacteristic(BleContract.PAN_CHARACTERISTIC_UUID)
                // Ausente em firmware anterior à v1.3.0: a captura sai só com
                // o eixo de tilt, sem derrubar nada.
                val vibrationPanDataChar =
                    service.getCharacteristic(BleContract.VIBRATION_PAN_DATA_CHARACTERISTIC_UUID)
                val peaksChar = service.getCharacteristic(BleContract.PEAKS_CHARACTERISTIC_UUID)

                // Enfileiradas: ver nota da classe sobre operações GATT
                // seriais no Android.
                enqueueGattOperation { enableNotify(g, angleCharacteristic) }
                panChar?.let { c -> enqueueGattOperation { enableNotify(g, c) } }
                peaksChar?.let { c -> enqueueGattOperation { enableNotify(g, c) } }
                vibrationStatusChar?.let { c -> enqueueGattOperation { enableNotify(g, c) } }
                vibrationDataChar?.let { c -> enqueueGattOperation { enableNotify(g, c) } }
                vibrationPanDataChar?.let { c -> enqueueGattOperation { enableNotify(g, c) } }
                // Versão do firmware (só diagnóstico). Ausente em firmware
                // muito antigo: segue sem ela.
                service.getCharacteristic(BleContract.FIRMWARE_VERSION_CHARACTERISTIC_UUID)?.let { c ->
                    enqueueGattOperation {
                        if (!g.readCharacteristic(c)) processNextGattOperation()
                    }
                }
            }

            @Suppress("DEPRECATION")
            override fun onCharacteristicRead(
                g: BluetoothGatt,
                characteristic: BluetoothGattCharacteristic,
                status: Int,
            ) {
                if (characteristic.uuid == BleContract.FIRMWARE_VERSION_CHARACTERISTIC_UUID &&
                    status == BluetoothGatt.GATT_SUCCESS
                ) {
                    val raw = characteristic.value
                    if (raw != null && raw.size >= 2) {
                        firmwareVersionCode = (raw[0].toInt() and 0xFF) or ((raw[1].toInt() and 0xFF) shl 8)
                    }
                }
                processNextGattOperation()
            }

            private fun enableNotify(g: BluetoothGatt, characteristic: BluetoothGattCharacteristic) {
                g.setCharacteristicNotification(characteristic, true)
                val descriptor = characteristic.getDescriptor(BleContract.CLIENT_CHARACTERISTIC_CONFIG_UUID)
                if (descriptor == null) {
                    processNextGattOperation()
                    return
                }
                @Suppress("DEPRECATION")
                descriptor.value = BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE
                @Suppress("DEPRECATION")
                val started = g.writeDescriptor(descriptor)
                if (!started) {
                    processNextGattOperation()
                }
            }

            override fun onDescriptorWrite(g: BluetoothGatt, descriptor: BluetoothGattDescriptor, status: Int) {
                processNextGattOperation()
            }

            @Suppress("DEPRECATION")
            override fun onCharacteristicChanged(g: BluetoothGatt, characteristic: BluetoothGattCharacteristic) {
                val raw = characteristic.value ?: return
                when (characteristic.uuid) {
                    BleContract.ANGLE_CHARACTERISTIC_UUID -> emitAngleFromBytes(raw)
                    // Só sobrescreve com um valor válido: uma notificação
                    // malformada não deve apagar o último azimute conhecido.
                    BleContract.PAN_CHARACTERISTIC_UUID -> decodeAngle(raw)?.let { lastPanDeg = it }
                    BleContract.PEAKS_CHARACTERISTIC_UUID -> decodePeaks(raw)?.let { lastPeaks = it }
                    BleContract.VIBRATION_STATUS_CHARACTERISTIC_UUID -> handleVibrationStatus(raw)
                    BleContract.VIBRATION_DATA_CHARACTERISTIC_UUID -> handleVibrationData(raw, pan = false)
                    BleContract.VIBRATION_PAN_DATA_CHARACTERISTIC_UUID ->
                        handleVibrationData(raw, pan = true)
                }
            }

            override fun onCharacteristicWrite(
                g: BluetoothGatt,
                characteristic: BluetoothGattCharacteristic,
                status: Int,
            ) {
                val continuation = pendingWriteContinuation
                pendingWriteContinuation = null
                if (status == BluetoothGatt.GATT_SUCCESS) {
                    continuation?.resume(Unit)
                } else {
                    continuation?.resumeWithException(IOException("Falha ao escrever característica BLE (status=$status)."))
                }
                processNextGattOperation()
            }

            private fun decodeAngle(raw: ByteArray): Double? {
                if (raw.size < 2) return null
                val rawValue = ((raw[1].toInt() and 0xFF) shl 8) or (raw[0].toInt() and 0xFF)
                return rawValue.toShort() / BleContract.ANGLE_SCALE
            }

            /** 4 int16 LE: tilt mín, tilt máx, pan mín, pan máx. */
            private fun decodePeaks(raw: ByteArray): DoubleArray? {
                if (raw.size < 8) return null
                return DoubleArray(4) { i ->
                    val lo = raw[i * 2].toInt() and 0xFF
                    val hi = raw[i * 2 + 1].toInt() and 0xFF
                    ((hi shl 8) or lo).toShort() / BleContract.ANGLE_SCALE
                }
            }

            private fun emitAngleFromBytes(raw: ByteArray) {
                val angle = decodeAngle(raw) ?: return
                gotReading = true
                // A notificação de tilt é o gatilho da leitura; o pan e os
                // extremos entram com o último valor recebido — ver
                // [BleContract]. Na janela de graça após um reset os extremos
                // do dispositivo são descartados, porque um pacote com os
                // valores antigos pode estar em trânsito.
                val peaks = lastPeaks
                    ?.takeIf { System.currentTimeMillis() >= peaksIgnoreUntilMs }
                trySend(
                    AngleReading(
                        angleDeg = angle,
                        timestamp = System.currentTimeMillis(),
                        panDeg = lastPanDeg,
                        angleMinDeg = peaks?.get(0),
                        angleMaxDeg = peaks?.get(1),
                        panMinDeg = peaks?.get(2),
                        panMaxDeg = peaks?.get(3),
                    )
                )
            }

            private fun handleVibrationStatus(raw: ByteArray) {
                if (raw.size < 2) return
                val status = raw[0].toInt() and 0xFF
                val progress = raw[1].toInt() and 0xFF
                val total = if (raw.size >= 4 && status == 2) {
                    (raw[2].toInt() and 0xFF) or ((raw[3].toInt() and 0xFF) shl 8)
                } else {
                    0
                }
                if (status == 2 && raw.size >= 8) {
                    var rate = 0L
                    for (i in 0 until 4) rate = rate or ((raw[4 + i].toLong() and 0xFFL) shl (8 * i))
                    vibrationRateMilliHz = rate
                }
                if (status == 3) {
                    vibrationErrorCode = if (raw.size >= 3) raw[2].toInt() and 0xFF else 0
                }
                vibrationStatusListener?.invoke(status, progress, total)
            }

            private fun handleVibrationData(raw: ByteArray, pan: Boolean) {
                if (raw.size < 2) return
                val startIndex = (raw[0].toInt() and 0xFF) or ((raw[1].toInt() and 0xFF) shl 8)
                val sampleCount = (raw.size - 2) / 2
                val samples = ShortArray(sampleCount)
                for (i in 0 until sampleCount) {
                    val lo = raw[2 + i * 2].toInt() and 0xFF
                    val hi = raw[2 + i * 2 + 1].toInt() and 0xFF
                    samples[i] = ((hi shl 8) or lo).toShort()
                }
                vibrationDataListener?.invoke(startIndex, samples, pan)
            }
        }

        connect()

        awaitClose {
            finished = true
            handler.removeCallbacksAndMessages(null)
            gatt?.disconnect()
            gatt?.close()
            gatt = null
            calibrateCharacteristic = null
            resetPeaksCharacteristic = null
            vibrationConfigCharacteristic = null
            lastPanDeg = null
            firmwareVersionCode = null
            lastPeaks = null
            peaksIgnoreUntilMs = 0L
            gattOperationQueue.clear()
            gattOperationInFlight = false
        }
    }

    override val supportsCalibration: Boolean = true

    override suspend fun calibrate() {
        val g = gatt ?: throw IOException("Não conectado ao dispositivo.")
        val characteristic = calibrateCharacteristic
            ?: throw IOException("Característica de calibração não encontrada.")
        writeCharacteristic(g, characteristic, byteArrayOf(0x01))
    }

    override val supportsPeakReset: Boolean
        get() = resetPeaksCharacteristic != null

    override suspend fun resetPeaks() {
        val g = gatt ?: throw IOException("Não conectado ao dispositivo.")
        val characteristic = resetPeaksCharacteristic ?: return  // firmware anterior à v1.5.0

        // Abre a janela de graça ANTES da escrita: qualquer notificação com os
        // extremos antigos que chegue daqui em diante é descartada.
        peaksIgnoreUntilMs = System.currentTimeMillis() + BleContract.PEAKS_RESET_GRACE_MS
        lastPeaks = null
        writeCharacteristic(g, characteristic, byteArrayOf(0x01))
    }

    override val supportsVibrationCapture: Boolean = true

    override suspend fun startVibrationCapture(
        durationS: Int,
        rateHz: Int,
        onProgress: (Int) -> Unit,
    ): List<AngleReading> {
        val g = gatt ?: throw IOException("Não conectado ao dispositivo.")
        val characteristic = vibrationConfigCharacteristic
            ?: throw IOException("Característica de configuração de vibração não encontrada.")

        val samples = sortedMapOf<Int, Short>()
        val panSamples = sortedMapOf<Int, Short>()
        var totalExpected: Int? = null
        vibrationRateMilliHz = 0
        vibrationErrorCode = 0

        val config = ByteArray(4)
        config[0] = (durationS and 0xFF).toByte()
        config[1] = ((durationS shr 8) and 0xFF).toByte()
        config[2] = (rateHz and 0xFF).toByte()
        config[3] = ((rateHz shr 8) and 0xFF).toByte()

        // Tempo da transferência incluído (firmware 1.7.0+: até 10000 amostras
        // por canal). Sem MTU negociado saem 8 amostras por pacote, tilt e
        // pan, e cada notificação pode esperar um intervalo de conexão
        // (~50 ms no pior caso): com a margem fixa de 30 s, uma captura de
        // 500 Hz x 20 s estourava o tempo antes do "pronto" (revisão).
        val expectedSamples = minOf(10000L, durationS.toLong() * rateHz.toLong())
        val transferS = (2 * expectedSamples / 8) * 50L / 1000L
        val timeoutS = durationS + BleContract.VIBRATION_CAPTURE_TIMEOUT_MARGIN_S + transferS
        val result = withTimeout(timeoutS * 1000L) {
            // Escreve a config sequencialmente, na mesma coroutine (contexto
            // estruturado) — só depois entra em espera pelas notificações.
            writeCharacteristic(g, characteristic, config)

            suspendCancellableCoroutine { continuation ->
                vibrationStatusListener = { status, progress, total ->
                    when (status) {
                        1 -> onProgress(progress)
                        2 -> {
                            // O firmware só notifica "pronto" depois de enviar
                            // os dois eixos, então aqui o de pan (quando
                            // existe) também já chegou.
                            totalExpected = total
                            if (samples.size >= total && continuation.isActive) {
                                continuation.resume(finishVibrationCapture(samples, panSamples, rateHz))
                            }
                        }
                        3 -> {
                            if (continuation.isActive) {
                                continuation.resumeWithException(
                                    IOException(vibrationErrorMessage(vibrationErrorCode))
                                )
                            }
                        }
                    }
                }
                vibrationDataListener = { startIndex, chunk, pan ->
                    val target = if (pan) panSamples else samples
                    chunk.forEachIndexed { i, value -> target[startIndex + i] = value }
                    val total = totalExpected
                    if (total != null && samples.size >= total && continuation.isActive) {
                        continuation.resume(finishVibrationCapture(samples, panSamples, rateHz))
                    }
                }
                continuation.invokeOnCancellation {
                    vibrationStatusListener = null
                    vibrationDataListener = null
                }
            }
        }

        vibrationStatusListener = null
        vibrationDataListener = null
        return result
    }

    private fun finishVibrationCapture(
        samples: Map<Int, Short>,
        panSamples: Map<Int, Short>,
        rateHz: Int,
    ): List<AngleReading> {
        val total = samples.size
        // Taxa REAL medida pelo firmware >= 1.7.0; firmware antigo amostra na
        // taxa pedida.
        val realRate = if (vibrationRateMilliHz > 0) vibrationRateMilliHz / 1000.0 else rateHz.toDouble()
        val now = System.currentTimeMillis()
        val startMillis = now - Math.round(total * 1000.0 / realRate)
        val angles = samples.entries.sortedBy { it.key }
            .map { it.value / BleContract.ANGLE_SCALE }
            .toDoubleArray()
        // Vazio com firmware anterior à v1.3.0: `build` devolve as amostras
        // sem o eixo de azimute.
        val panRates = if (panSamples.isEmpty()) {
            null
        } else {
            panSamples.entries.sortedBy { it.key }
                .map { it.value / BleContract.PAN_RATE_SCALE }
                .toDoubleArray()
        }
        return VibrationReadings.build(angles, panRates, realRate, startMillis)
    }

    private fun vibrationErrorMessage(code: Int): String {
        val base = "Firmware reportou erro durante a captura de vibração"
        val detail = when (code) {
            1 -> "parâmetros inválidos."
            2 -> "o ESP32 perdeu amostras do sensor. Repita a captura."
            3 -> "o sensor parou de enviar dados. Verifique a ligação e repita."
            4 -> "falha de comunicação com o sensor. Repita a captura."
            else -> null
        }
        return if (detail != null) "$base: $detail" else "$base."
    }

    private suspend fun writeCharacteristic(
        g: BluetoothGatt,
        characteristic: BluetoothGattCharacteristic,
        value: ByteArray,
    ) = suspendCancellableCoroutine<Unit> { continuation ->
        enqueueGattOperation {
            pendingWriteContinuation = continuation
            @Suppress("DEPRECATION")
            characteristic.writeType = BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT
            @Suppress("DEPRECATION")
            characteristic.value = value
            @Suppress("DEPRECATION")
            val started = g.writeCharacteristic(characteristic)
            if (!started) {
                pendingWriteContinuation = null
                processNextGattOperation()
                continuation.resumeWithException(IOException("Falha ao iniciar escrita BLE."))
            }
        }
    }
}
