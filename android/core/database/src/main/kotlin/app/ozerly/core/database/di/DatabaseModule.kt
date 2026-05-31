package app.ozerly.core.database.di

import android.content.Context
import androidx.room.Room
import app.ozerly.core.database.DocumentDao
import app.ozerly.core.database.MIGRATION_2_3
import app.ozerly.core.database.ObligationDao
import app.ozerly.core.database.OzerlyDatabase
import app.ozerly.core.database.UploadQueueDao
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object DatabaseModule {

    @Provides
    @Singleton
    fun provideOzerlyDatabase(
        @ApplicationContext context: Context
    ): OzerlyDatabase = Room.databaseBuilder(
        context,
        OzerlyDatabase::class.java,
        "ozerly.db"
    ).addMigrations(MIGRATION_2_3).build()

    @Provides
    fun provideDocumentDao(database: OzerlyDatabase): DocumentDao =
        database.documentDao()

    @Provides
    fun provideUploadQueueDao(database: OzerlyDatabase): UploadQueueDao =
        database.uploadQueueDao()

    @Provides
    fun provideObligationDao(database: OzerlyDatabase): ObligationDao =
        database.obligationDao()
}
