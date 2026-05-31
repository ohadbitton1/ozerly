package app.ozerly.core.network.di

import android.util.Log
import app.ozerly.core.network.AuthInterceptor
import app.ozerly.core.network.BuildConfig
import app.ozerly.core.network.DocumentApiService
import app.ozerly.core.network.DocumentUploadApiService
import app.ozerly.core.network.OzerlyApiService
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import kotlinx.serialization.json.Json
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {

    private const val TAG = "OzerlyNetwork"

    @Provides
    @Singleton
    fun provideJson(): Json = Json {
        ignoreUnknownKeys = true
        explicitNulls = false
    }

    @Provides
    @Singleton
    fun provideOkHttpClient(authInterceptor: AuthInterceptor): OkHttpClient =
        OkHttpClient.Builder()
            .addInterceptor(authInterceptor)
            .build()

    @Provides
    @Singleton
    fun provideRetrofit(
        okHttpClient: OkHttpClient,
        json: Json
    ): Retrofit {
        val baseUrl = BuildConfig.OZERLY_API_BASE_URL.withTrailingSlash()
        logResolvedBaseUrl(baseUrl)
        return Retrofit.Builder()
            .baseUrl(baseUrl)
            .client(okHttpClient)
            .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
            .build()
    }

    @Provides
    @Singleton
    fun provideDocumentApiService(retrofit: Retrofit): DocumentApiService =
        retrofit.create(DocumentApiService::class.java)

    @Provides
    @Singleton
    fun provideDocumentUploadApiService(retrofit: Retrofit): DocumentUploadApiService =
        retrofit.create(DocumentUploadApiService::class.java)

    @Provides
    @Singleton
    fun provideOzerlyApiService(retrofit: Retrofit): OzerlyApiService =
        retrofit.create(OzerlyApiService::class.java)

    private fun String.withTrailingSlash(): String =
        if (endsWith("/")) this else "$this/"

    private fun logResolvedBaseUrl(baseUrl: String) {
        if (!BuildConfig.DEBUG) return
        runCatching {
            Log.d(TAG, "Resolved API base URL=${baseUrl.sanitizedForLog()}")
        }
    }

    private fun String.sanitizedForLog(): String {
        val url = toHttpUrlOrNull() ?: return substringBefore("?").substringBefore("#")
        val defaultPort = when (url.scheme) {
            "http" -> 80
            "https" -> 443
            else -> url.port
        }
        val explicitPort = if (url.port != defaultPort) ":${url.port}" else ""
        return "${url.scheme}://${url.host}$explicitPort${url.encodedPath}"
    }
}
