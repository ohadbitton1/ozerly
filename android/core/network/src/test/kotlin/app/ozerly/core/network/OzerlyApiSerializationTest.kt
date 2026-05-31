package app.ozerly.core.network

import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Test

class OzerlyApiSerializationTest {

    private val json = Json { ignoreUnknownKeys = true }

    @Test
    fun `user create request serializes to expected payload`() {
        val encoded = json.encodeToString(
            UserCreateRequest.serializer(),
            UserCreateRequest(email = "user@example.com")
        )

        assertEquals("""{"email":"user@example.com"}""", encoded)
    }

    @Test
    fun `user response envelope decodes backend snake_case fields`() {
        val decoded = json.decodeFromString<ApiResponse<UserResponse>>(
            """
            {
              "data": {
                "id": "uid-123",
                "email": "user@example.com",
                "vault_version": 7
              },
              "meta": {
                "request_id": "req-123",
                "timestamp": "2026-05-27T00:00:00Z"
              }
            }
            """.trimIndent()
        )

        assertEquals("uid-123", decoded.data.id)
        assertEquals("user@example.com", decoded.data.email)
        assertEquals(7, decoded.data.vaultVersion)
    }
}
