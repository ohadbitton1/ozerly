package app.ozerly.core.network

import kotlinx.serialization.json.Json
import okhttp3.Call
import okhttp3.Connection
import okhttp3.Interceptor
import okhttp3.Protocol
import okhttp3.Request
import okhttp3.Response
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.util.concurrent.TimeUnit

class AuthInterceptorTest {

    @Test
    fun `skip auth header removes sentinel and authorization before proceeding`() {
        val request = Request.Builder()
            .url("http://127.0.0.1:8000/upload")
            .header(AuthInterceptor.SKIP_AUTH_HEADER, "true")
            .header("Authorization", "Bearer should-not-leak")
            .build()
        val chain = RecordingChain(request)

        AuthInterceptor().intercept(chain)

        assertNull(chain.proceededRequest.header(AuthInterceptor.SKIP_AUTH_HEADER))
        assertNull(chain.proceededRequest.header("Authorization"))
    }

    @Test
    fun `google storage signed url never receives authorization`() {
        val request = Request.Builder()
            .url("https://storage.googleapis.com/ozerly-documents-dev/user-1/doc-123/original.pdf?X-Goog-Signature=abc")
            .header("Authorization", "Bearer should-not-leak")
            .build()
        val chain = RecordingChain(request)

        AuthInterceptor().intercept(chain)

        assertNull(chain.proceededRequest.header(AuthInterceptor.SKIP_AUTH_HEADER))
        assertNull(chain.proceededRequest.header("Authorization"))
    }

    @Test
    fun `upload session response decodes backend data envelope`() {
        val json = Json { ignoreUnknownKeys = true }
        val decoded = json.decodeFromString<UploadApiResponse<CreateUploadSessionResponse>>(
            """
            {
              "data": {
                "document_id": "doc-123",
                "signed_url": "http://127.0.0.1:8000/bucket/user-1/doc-123/original.pdf",
                "expires_in_seconds": 900,
                "processing_status": "pending_upload"
              },
              "meta": {
                "request_id": "req-1",
                "timestamp": "2026-05-19T00:00:00"
              }
            }
            """.trimIndent()
        )

        assertEquals("doc-123", decoded.data.documentId)
        assertEquals(
            "http://127.0.0.1:8000/bucket/user-1/doc-123/original.pdf",
            decoded.data.signedUrl
        )
    }

    private class RecordingChain(
        private val initialRequest: Request
    ) : Interceptor.Chain {
        lateinit var proceededRequest: Request

        override fun request(): Request = initialRequest

        override fun proceed(request: Request): Response {
            proceededRequest = request
            return Response.Builder()
                .request(request)
                .protocol(Protocol.HTTP_1_1)
                .code(200)
                .message("OK")
                .build()
        }

        override fun connection(): Connection? = null
        override fun call(): Call = throw UnsupportedOperationException()
        override fun connectTimeoutMillis(): Int = 0
        override fun readTimeoutMillis(): Int = 0
        override fun writeTimeoutMillis(): Int = 0
        override fun withConnectTimeout(timeout: Int, unit: TimeUnit): Interceptor.Chain = this
        override fun withReadTimeout(timeout: Int, unit: TimeUnit): Interceptor.Chain = this
        override fun withWriteTimeout(timeout: Int, unit: TimeUnit): Interceptor.Chain = this
    }
}
