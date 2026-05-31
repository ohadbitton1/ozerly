package app.ozerly.feature.proactive

import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.ozerly.core.database.OzerlyDatabase
import app.ozerly.core.database.entities.DocumentEntity
import app.ozerly.core.database.entities.ObligationEntity
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Instrumented in-memory Room test proving the referential-integrity gate on the
 * proactive dashboard query: an obligation is observable only while its source
 * document row exists locally. This is the data-layer proof that an orphaned
 * "What Matters Now" card can never surface (case a) and that deleting a document
 * immediately drops its obligation from the observed Flow (case b).
 */
@RunWith(AndroidJUnit4::class)
class ObligationDaoJoinTest {

    private lateinit var db: OzerlyDatabase

    private val userId = "user-1"

    @Before
    fun setUp() {
        db = Room.inMemoryDatabaseBuilder(
            ApplicationProvider.getApplicationContext(),
            OzerlyDatabase::class.java,
        ).allowMainThreadQueries().build()
    }

    @After
    fun tearDown() {
        db.close()
    }

    private fun document(id: String) = DocumentEntity(
        documentId = id,
        userId = userId,
        displayName = "Lease.pdf",
        documentCategory = "contract",
        processingStatus = "READY",
        updatedAt = "2026-05-01T00:00:00Z",
    )

    private fun obligation(id: String, documentId: String, rank: Float = 0f) = ObligationEntity(
        obligationId = id,
        userId = userId,
        documentId = documentId,
        documentName = "Lease.pdf",
        obligationType = "lease_notice",
        actionPrompt = "Give notice by June 1",
        ruleExplanation = "lease end minus notice",
        calculatedDeadline = "2026-06-01",
        displayDate = "2026-06-01",
        confidence = "high",
        sourceFieldName = "lease_end_date",
        sourcePageNumber = 2,
        urgencyRank = rank,
        isDismissed = false,
        fetchedAt = "2026-05-01T00:00:00Z",
    )

    @Test
    fun obligationVisibleOnlyWhileSourceDocumentExists() = runBlocking {
        db.documentDao().upsertAll(listOf(document("doc-A")))
        db.obligationDao().upsertAll(listOf(obligation("obl-A", "doc-A")))

        assertEquals(
            listOf("obl-A"),
            db.obligationDao().observeForUser(userId).first().map { it.obligationId },
        )

        // Deleting the source document row immediately drops the obligation from the
        // gated Flow — it is never emitted as an orphan.
        db.documentDao().deleteByDocumentIdOnly("doc-A")
        assertEquals(
            emptyList<String>(),
            db.obligationDao().observeForUser(userId).first().map { it.obligationId },
        )
    }

    @Test
    fun orphanObligationNeverSurfacesEvenWhenPresent() = runBlocking {
        // doc-A present, doc-B absent. Only obl-A (backed by doc-A) may surface.
        db.documentDao().upsertAll(listOf(document("doc-A")))
        db.obligationDao().upsertAll(
            listOf(obligation("obl-A", "doc-A", rank = 0f), obligation("obl-B", "doc-B", rank = 1f)),
        )

        assertEquals(
            listOf("obl-A"),
            db.obligationDao().observeForUser(userId).first().map { it.obligationId },
        )
    }

    @Test
    fun deleteForDocumentRemovesObligationRow() = runBlocking {
        db.documentDao().upsertAll(listOf(document("doc-A")))
        db.obligationDao().upsertAll(listOf(obligation("obl-A", "doc-A")))

        db.obligationDao().deleteForDocument("doc-A")

        // Document still present, but the obligation row is gone -> not emitted.
        assertEquals(
            emptyList<String>(),
            db.obligationDao().observeForUser(userId).first().map { it.obligationId },
        )
    }

    @Test
    fun deleteOrphanedForUserPrunesRowsWithNoDocument() = runBlocking {
        db.documentDao().upsertAll(listOf(document("doc-A")))
        db.obligationDao().upsertAll(
            listOf(obligation("obl-A", "doc-A"), obligation("obl-B", "doc-B")),
        )

        db.obligationDao().deleteOrphanedForUser(userId)

        // Re-add doc-B: if obl-B's row had been pruned it stays gone; if it had
        // survived it would now surface. It must NOT surface -> proves the prune.
        db.documentDao().upsertAll(listOf(document("doc-B")))
        assertEquals(
            listOf("obl-A"),
            db.obligationDao().observeForUser(userId).first().map { it.obligationId },
        )
    }
}
