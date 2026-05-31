package app.ozerly.feature.proactive

import app.ozerly.core.database.ObligationDao
import java.time.OffsetDateTime
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

@Singleton
open class ProactiveRepository @Inject constructor(
    private val obligationDao: ObligationDao,
    private val api: ProactiveApiService,
) {

    open fun observeDashboard(userId: String): Flow<List<ObligationCardUiModel>> =
        obligationDao.observeForUser(userId).map { rows ->
            rows.map { entity -> entity.toUiModel() }
        }

    open suspend fun refreshDashboard(userId: String): Boolean {
        val response = api.getDashboard()
        val now = OffsetDateTime.now().toString()
        val entities = buildList {
            response.data.hero?.let { dto ->
                add(dto.toEntity(userId = userId, fetchedAt = now, urgencyRank = 0f))
            }
            response.data.upcoming.forEachIndexed { index, dto ->
                add(dto.toEntity(userId = userId, fetchedAt = now, urgencyRank = (index + 1).toFloat()))
            }
        }

        if (entities.isEmpty()) {
            obligationDao.deleteAllForUser(userId)
        } else {
            obligationDao.upsertAll(entities)
            obligationDao.deleteMissingForUser(userId, entities.map { it.obligationId })
        }

        return response.data.userHasSeenFirstItem
    }

    open suspend fun dismiss(obligationId: String) {
        api.dismiss(obligationId)
    }

    open suspend fun markSeen(obligationId: String) {
        api.markSeen(obligationId)
    }
}
