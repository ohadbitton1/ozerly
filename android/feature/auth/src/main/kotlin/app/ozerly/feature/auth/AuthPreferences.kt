package app.ozerly.feature.auth

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.preferencesDataStore
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import javax.inject.Inject
import javax.inject.Singleton

private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "auth_prefs")

@Singleton
class AuthPreferences @Inject constructor(
    @ApplicationContext private val context: Context
) {
    private val HAS_SEEN_PRIVACY_DISCLOSURE = booleanPreferencesKey("has_seen_privacy_disclosure")

    val hasSeenPrivacyDisclosure: Flow<Boolean> = context.dataStore.data
        .map { prefs -> prefs[HAS_SEEN_PRIVACY_DISCLOSURE] ?: false }

    suspend fun markShown() {
        context.dataStore.edit { prefs ->
            prefs[HAS_SEEN_PRIVACY_DISCLOSURE] = true
        }
    }
}
