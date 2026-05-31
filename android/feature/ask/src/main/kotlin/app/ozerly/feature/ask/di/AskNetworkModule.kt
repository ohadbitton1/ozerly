package app.ozerly.feature.ask.di

import app.ozerly.feature.ask.QAApiService
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import retrofit2.Retrofit
import javax.inject.Singleton

/**
 * Hilt DI module providing QAApiService.
 *
 * Reuses the shared Retrofit singleton from core NetworkModule. AuthInterceptor
 * is already wired on that client, so no feature-specific OkHttpClient is added.
 */
@Module
@InstallIn(SingletonComponent::class)
object AskNetworkModule {

    @Provides
    @Singleton
    fun provideQAApiService(retrofit: Retrofit): QAApiService =
        retrofit.create(QAApiService::class.java)
}
