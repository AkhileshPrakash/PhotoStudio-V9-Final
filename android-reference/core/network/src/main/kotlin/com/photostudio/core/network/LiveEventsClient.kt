package com.photostudio.core.network

import com.photostudio.core.model.ContractVersion
import com.photostudio.core.model.LiveEventDto
import java.io.BufferedReader
import java.io.InputStreamReader
import java.nio.charset.StandardCharsets
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton
import kotlin.time.Duration.Companion.milliseconds
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.isActive
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.Request

/**
 * Real-time desktop event listener consuming `/api/mobile/v1/events/stream` over authenticated SSE
 * with `Last-Event-ID` resume, bounded exponential backoff, and automatic `/api/mobile/v1/events/poll`
 * fallback when streaming fails or isn't supported.
 */
@Singleton
class LiveEventsClient private constructor(
    private val directClient: OkHttpClient?,
    private val registry: PinnedOkHttpRegistry?,
    private val apiClient: DesktopApiClient,
    private val json: Json,
) {
    @Inject
    constructor(
        registry: PinnedOkHttpRegistry,
        apiClient: HttpDesktopApiClient,
    ) : this(
        directClient = null,
        registry = registry,
        apiClient = apiClient,
        json = Json { ignoreUnknownKeys = true },
    )

    constructor(
        httpClient: OkHttpClient,
        apiClient: DesktopApiClient,
        json: Json = Json { ignoreUnknownKeys = true },
    ) : this(
        directClient = httpClient,
        registry = null,
        apiClient = apiClient,
        json = json,
    )

    fun observeEvents(
        session: MobileAuthSession,
        initialLastEventId: Long = 0L,
        initialBackoffMs: Long = 1_500L,
        pollFallbackIntervalMs: Long = 8_000L,
    ): Flow<LiveEventDto> = flow {
        var cursor = initialLastEventId
        var backoffMs = initialBackoffMs
        var consecutiveStreamFailures = 0

        while (currentCoroutineContext().isActive) {
            val streamOutcome = runCatching {
                val base = resolveClient(session)
                val sseClient = base.newBuilder()
                    .readTimeout(0, TimeUnit.MILLISECONDS)
                    .build()

                val reqBuilder = Request.Builder()
                    .url(ContractUrls.eventsStreamUrl(session.baseUrl))
                    .header("Accept", "text/event-stream")
                    .header(ContractVersion.HEADER_DEVICE_ID, session.deviceId)
                    .header(ContractVersion.HEADER_AUTH_TOKEN, session.authToken)
                if (cursor > 0L) {
                    reqBuilder.header(ContractVersion.HEADER_LAST_EVENT_ID, cursor.toString())
                }

                sseClient.newCall(reqBuilder.get().build()).execute().use { response ->
                    if (!response.isSuccessful) {
                        throw DesktopApiException(response.code, "SSE stream failed: HTTP ${response.code}")
                    }
                    consecutiveStreamFailures = 0
                    backoffMs = initialBackoffMs

                    val reader = BufferedReader(InputStreamReader(response.body.byteStream(), StandardCharsets.UTF_8))
                    var currentId: Long? = null
                    var currentEvent = "sync_change"
                    val dataLines = StringBuilder()

                    while (currentCoroutineContext().isActive) {
                        val line = reader.readLine() ?: break
                        when {
                            line.startsWith(":") -> Unit
                            line.isBlank() -> {
                                if (dataLines.isNotEmpty()) {
                                    val parsed = parseSsePayload(
                                        id = currentId ?: (cursor + 1L),
                                        eventName = currentEvent,
                                        rawData = dataLines.toString(),
                                    )
                                    if (parsed.id > cursor) {
                                        cursor = parsed.id
                                    }
                                    emit(parsed)
                                    dataLines.setLength(0)
                                }
                                currentId = null
                                currentEvent = "sync_change"
                            }
                            line.startsWith("id:") -> {
                                currentId = line.removePrefix("id:").trim().toLongOrNull()
                            }
                            line.startsWith("event:") -> {
                                currentEvent = line.removePrefix("event:").trim().ifBlank { "sync_change" }
                            }
                            line.startsWith("data:") -> {
                                if (dataLines.isNotEmpty()) dataLines.append('\n')
                                dataLines.append(line.removePrefix("data:").trimStart())
                            }
                        }
                    }
                }
            }

            val err = streamOutcome.exceptionOrNull()
            if (err is CancellationException) throw err

            if (streamOutcome.isSuccess) {
                consecutiveStreamFailures = 0
                backoffMs = initialBackoffMs
                delay(initialBackoffMs.milliseconds)
            } else {
                consecutiveStreamFailures++
                if (consecutiveStreamFailures >= 2) {
                    val polled = apiClient.pollEvents(session, cursor, limit = 100).getOrNull()
                    if (polled != null) {
                        for (ev in polled.events) {
                            if (ev.id > cursor) cursor = ev.id
                            emit(ev)
                        }
                        if (polled.lastEventId > cursor) cursor = polled.lastEventId
                    }
                    delay(pollFallbackIntervalMs.milliseconds)
                } else {
                    delay(backoffMs.milliseconds)
                    backoffMs = (backoffMs * 2L).coerceAtMost(30_000L)
                }
            }
        }
    }.flowOn(Dispatchers.IO)

    internal fun parseSsePayload(id: Long, eventName: String, rawData: String): LiveEventDto {
        val decoded = runCatching { json.decodeFromString<LiveEventDto>(rawData) }.getOrNull()
        return if (decoded != null) {
            decoded.copy(
                id = if (decoded.id > 0L) decoded.id else id,
                eventType = decoded.eventType.ifBlank { eventName },
            )
        } else {
            LiveEventDto(
                id = id,
                eventType = eventName,
                payload = mapOf("raw" to rawData),
            )
        }
    }

    private fun resolveClient(session: MobileAuthSession): OkHttpClient {
        directClient?.let { return it }
        return registry!!.clientForSession(session)
    }
}
