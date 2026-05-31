package app.ozerly.core.network

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST

@Serializable
data class UserCreateRequest(val email: String)

@Serializable
data class UserResponse(
    val id: String,
    val email: String,
    @SerialName("vault_version") val vaultVersion: Int
)

@Serializable
data class ApiResponse<T>(val data: T, val meta: Map<String, String>)

interface OzerlyApiService {
    @POST("api/v1/users")
    suspend fun registerUser(@Body request: UserCreateRequest): ApiResponse<UserResponse>

    @GET("api/v1/users/me")
    suspend fun getMe(): ApiResponse<UserResponse>
}
