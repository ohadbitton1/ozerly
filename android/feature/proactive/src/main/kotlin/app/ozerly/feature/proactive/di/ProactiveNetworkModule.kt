package app.ozerly.feature.proactive.di

import app.ozerly.feature.proactive.ActionsApiService
import app.ozerly.feature.proactive.NotificationsApiService
import app.ozerly.feature.proactive.ProactiveApiService
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton
import retrofit2.Retrofit

@Module
@InstallIn(SingletonComponent::class)
object ProactiveNetworkModule {

    @Provides
    @Singleton
    fun provideProactiveApiService(retrofit: Retrofit): ProactiveApiService =
        retrofit.create(ProactiveApiService::class.java)

    @Provides
    @Singleton
    fun provideActionsApiService(retrofit: Retrofit): ActionsApiService =
        retrofit.create(ActionsApiService::class.java)

    @Provides
    @Singleton
    fun provideNotificationsApiService(retrofit: Retrofit): NotificationsApiService =
        retrofit.create(NotificationsApiService::class.java)
}
