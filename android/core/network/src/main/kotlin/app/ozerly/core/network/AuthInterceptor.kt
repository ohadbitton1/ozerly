package app.ozerly.core.network

import android.util.Log
import com.google.firebase.Firebase
import com.google.firebase.auth.auth
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.tasks.await
import okhttp3.Interceptor
import okhttp3.Response
import javax.inject.Inject

/**
 * OkHttp interceptor that injects Firebase ID token as Bearer authorization header.
 *
 * getIdToken(false) returns the cached token if still valid; Firebase refreshes automatically.
 * NEVER manually cache or store tokens — Firebase SDK handles Android Keystore storage (NFR-11).
 * runBlocking is safe here: OkHttp interceptors run on background IO threads, not main thread.
 */
class AuthInterceptor @Inject constructor() : Interceptor {
    companion object {
        const val SKIP_AUTH_HEADER = "X-Ozerly-Skip-Auth"
        private const val TAG = "AuthInterceptor"
    }

    override fun intercept(chain: Interceptor.Chain): Response {
        val originalRequest = chain.request()
        if (originalRequest.header(SKIP_AUTH_HEADER) != null || originalRequest.isGoogleStorageRequest()) {
            if (originalRequest.isGoogleStorageRequest()) {
                logDebug("Skipping Firebase auth for GCS request host=${originalRequest.url.host}")
            }
            val request = originalRequest.newBuilder()
                .removeHeader(SKIP_AUTH_HEADER)
                .removeHeader("Authorization")
                .build()
            return chain.proceed(request)
        }

        val currentUser = Firebase.auth.currentUser
        val token = try {
            runBlocking(Dispatchers.IO) {
                currentUser?.getIdToken(false)?.await()?.token
            }
        } catch (e: Exception) {
            logDebug(
                "Token acquisition failed type=${e::class.java.simpleName} " +
                    "message=${e.message.orEmpty()}"
            )
            throw e
        }
        logDebug("Token acquisition userPresent=${currentUser != null} tokenPresent=${!token.isNullOrBlank()}")
        val request = originalRequest.newBuilder()
            .apply { token?.let { addHeader("Authorization", "Bearer $it") } }
            .build()
        return chain.proceed(request)
    }

    private fun okhttp3.Request.isGoogleStorageRequest(): Boolean {
        val host = url.host.lowercase()
        return host == "storage.googleapis.com" || host.endsWith(".storage.googleapis.com")
    }

    private fun logDebug(message: String) {
        if (!BuildConfig.DEBUG) return
        runCatching { Log.d(TAG, message) }
    }
}
