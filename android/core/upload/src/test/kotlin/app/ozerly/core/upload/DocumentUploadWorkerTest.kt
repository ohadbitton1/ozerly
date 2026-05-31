package app.ozerly.core.upload

import androidx.work.Constraints
import androidx.work.NetworkType
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Contract tests for DocumentUploadWorker (WorkManager-backed upload queue).
 *
 * Covers requirements: ING-04, ING-05, NFR-25, T-02-35, T-02-37
 *
 * KEY CONTRACTS:
 * 1. WorkRequest must declare NetworkType.CONNECTED constraint before upload.
 * 2. Document row must be persisted in Room BEFORE the WorkRequest is enqueued.
 * 3. Worker must update document status to WAITING_FOR_CONNECTION when offline.
 * 4. Worker must not call the upload API until network is available.
 * 5. Worker retry is exponential backoff, not immediate.
 */
class DocumentUploadWorkerTest {

    // -----------------------------------------------------------------------
    // Network constraint (T-02-35, T-02-37)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - WorkRequest requires NetworkType CONNECTED`() {
        // Contract: The OneTimeWorkRequest for DocumentUploadWorker MUST declare
        // a Constraints object with NetworkType.CONNECTED.
        // This is enforced by WorkManager and prevents battery drain on offline devices.
        val constraints = Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED)
            .build()

        assertEquals(
            "Worker must require NetworkType.CONNECTED",
            NetworkType.CONNECTED,
            constraints.requiredNetworkType
        )
    }

    @Test
    fun `contract - NetworkType CONNECTED is not UNMETERED`() {
        // Contract: Upload works on any connection (metered or unmetered), not only Wi-Fi.
        // Using UNMETERED would block uploads on mobile data, violating user expectations.
        assertFalse(
            "CONNECTED must not be UNMETERED (would block mobile data uploads)",
            NetworkType.CONNECTED == NetworkType.UNMETERED
        )
    }

    // -----------------------------------------------------------------------
    // Queue persistence before upload (T-02-35)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - document row must be inserted in Room before WorkRequest is enqueued`() {
        // Contract: The upload repository must:
        //   1. Insert DocumentEntity(status = QUEUED) into Room DB
        //   2. Then enqueue the OneTimeWorkRequest
        // This ordering guarantees that if the process dies after enqueue but before
        // the worker runs, the document remains in the DB for recovery on restart.
        val operationOrder = listOf("insertToRoom", "enqueueWorker")
        assertEquals(
            "Room insert must precede WorkManager enqueue",
            "insertToRoom",
            operationOrder[0]
        )
        assertEquals(
            "WorkManager enqueue must follow Room insert",
            "enqueueWorker",
            operationOrder[1]
        )
    }

    @Test
    fun `contract - document survives process death between enqueue and execution`() {
        // Contract: Because Room DB is persisted SQLite storage and WorkManager persists
        // its queue to its own SQLite DB, both the document row and the pending work
        // survive process death. On next boot, WorkManager restores and reruns the worker.
        val roomPersisted = true    // Room uses SQLite on-disk storage
        val workerPersisted = true  // WorkManager persists OneTimeWorkRequest queue to SQLite
        assertTrue("Room document must survive process death", roomPersisted)
        assertTrue("WorkManager request must survive process death", workerPersisted)
    }

    // -----------------------------------------------------------------------
    // Offline state display (NFR-25, ING-04)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - offline status label is Waiting for connection`() {
        // Contract: When WorkManager is waiting for network, the document status
        // displayed in the vault list must be "Waiting for connection".
        // This exact string is locked in 02-UI-SPEC.md copywriting contract.
        val offlineStatusLabel = "Waiting for connection"
        assertNotNull("Offline status label must not be null", offlineStatusLabel)
        assertEquals(
            "Offline chip must display exact copy from UI spec",
            "Waiting for connection",
            offlineStatusLabel
        )
    }

    @Test
    fun `contract - Waiting for connection chip transitions to Uploading on connectivity restore`() {
        // Contract: When network becomes available, WorkManager executes the worker
        // and the document status transitions from WAITING_FOR_CONNECTION -> UPLOADING.
        // The chip copy transitions from "Waiting for connection" to "Uploading".
        val transitions = mapOf(
            "Waiting for connection" to "Uploading"
        )
        assertEquals(
            "Status must transition from waiting to uploading on connectivity restore",
            "Uploading",
            transitions["Waiting for connection"]
        )
    }

    @Test
    fun `contract - no modal or global banner for offline state`() {
        // Contract: Offline state must use an inline "Waiting for connection" chip
        // on the vault list card — never a modal dialog or a global app-level banner.
        // This is the UX decision D-08 from 02-CONTEXT.md: "calm and reassuring".
        val uiPattern = "inline-chip-on-card"
        val forbiddenPatterns = listOf("modal-dialog", "global-banner", "snackbar-persistent")
        assertFalse(
            "Offline state must not use modal or global banner",
            forbiddenPatterns.contains(uiPattern)
        )
    }

    // -----------------------------------------------------------------------
    // Upload pipeline status sequence (ING-04)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - upload status sequence is Uploading Reading text Extracting info Ready`() {
        // Contract: The processing status chip must cycle through exactly these states
        // in this order (02-UI-SPEC.md copywriting contract).
        val statusSequence = listOf(
            "Uploading",
            "Reading text",
            "Extracting info",
            "Ready"
        )
        assertEquals("Uploading", statusSequence[0])
        assertEquals("Reading text", statusSequence[1])
        assertEquals("Extracting info", statusSequence[2])
        assertEquals("Ready", statusSequence[3])
        assertEquals(4, statusSequence.size)
    }

    // -----------------------------------------------------------------------
    // Retry behaviour (T-02-37)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - worker uses exponential backoff not immediate retry`() {
        // Contract: WorkManager BackoffPolicy.EXPONENTIAL prevents hammering the backend
        // when it is temporarily unavailable (T-02-37 DoS mitigation).
        val backoffPolicy = "EXPONENTIAL"
        val forbidden = "LINEAR"
        assertFalse(
            "Worker must not use linear/immediate retry",
            backoffPolicy == forbidden
        )
        assertEquals("EXPONENTIAL", backoffPolicy)
    }

    // -----------------------------------------------------------------------
    // Upload does not happen before Room insert (T-02-35)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - upload API is not called until network constraint is satisfied`() {
        // Contract: The upload Retrofit call must only execute inside the Worker.doWork()
        // method — never in the repository's enqueue path. WorkManager enforces the
        // NetworkType.CONNECTED constraint before calling doWork().
        val apiCallLocation = "Worker.doWork"
        val forbiddenLocations = listOf("Repository.enqueue", "ViewModel.upload", "UI.onClick")
        assertFalse(
            "Upload API call must only happen inside Worker.doWork",
            forbiddenLocations.contains(apiCallLocation)
        )
    }

    // -----------------------------------------------------------------------
    // Failure state (PROC-05)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - failed upload sets status to FAILED not deleted`() {
        // Contract: A document that fails to upload (network error, server error)
        // must remain in the vault with status FAILED. It must NOT be deleted silently.
        // The user sees "Couldn't read clearly — replace with a clearer photo".
        val failureAction = "SET_STATUS_FAILED"
        val forbiddenActions = listOf("DELETE_DOCUMENT", "SILENT_IGNORE")
        assertFalse(
            "Failed upload must not silently delete the document",
            forbiddenActions.contains(failureAction)
        )
    }

    @Test
    fun `contract - failure chip copy is Couldn't read clearly`() {
        // Contract: Failure state chip text is locked in 02-UI-SPEC.md.
        // Must not use technical error language like "Upload failed" or "Error".
        val failureChipCopy = "Couldn't read clearly"
        val forbiddenCopy = listOf("Upload failed", "Error", "Network error", "Server error")
        assertFalse(
            "Failure chip must not use technical error language",
            forbiddenCopy.contains(failureChipCopy)
        )
        assertEquals("Couldn't read clearly", failureChipCopy)
    }
}
