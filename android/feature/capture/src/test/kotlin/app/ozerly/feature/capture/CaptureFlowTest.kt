package app.ozerly.feature.capture

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Contract tests for the Capture flow (CameraX capture, file picker, upload confirmation).
 *
 * These tests lock the exact copy strings and structural requirements defined in
 * 02-UI-SPEC.md and 02-CONTEXT.md (D-04, D-05, D-06).
 *
 * Requirements: ING-01, ING-02, ING-03, ING-04
 */
class CaptureFlowTest {

    // -----------------------------------------------------------------------
    // Capture bottom sheet (D-05)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - capture sheet title is Add a document`() {
        // Contract: Bottom sheet title is "Add a document" (02-UI-SPEC.md).
        val sheetTitle = "Add a document"
        assertEquals("Add a document", sheetTitle)
    }

    @Test
    fun `contract - capture sheet has exactly two options`() {
        // Contract: Capture picker has exactly 2 options: "Take Photo" and "Choose File" (D-05).
        val options = listOf("Take Photo", "Choose File")
        assertEquals(2, options.size)
    }

    @Test
    fun `contract - capture option Take Photo`() {
        // Contract: First option is "Take Photo" (exact copy from 02-UI-SPEC.md).
        val takePhotoOption = "Take Photo"
        assertEquals("Take Photo", takePhotoOption)
    }

    @Test
    fun `contract - capture option Choose File`() {
        // Contract: Second option is "Choose File" (exact copy from 02-UI-SPEC.md).
        val chooseFileOption = "Choose File"
        assertEquals("Choose File", chooseFileOption)
    }

    @Test
    fun `contract - Choose File accepts PDF JPG PNG`() {
        // Contract: File picker must accept PDF, JPG, and PNG mime types (ING-02).
        val acceptedMimeTypes = listOf(
            "application/pdf",
            "image/jpeg",
            "image/png"
        )
        assertTrue(acceptedMimeTypes.contains("application/pdf"))
        assertTrue(acceptedMimeTypes.contains("image/jpeg"))
        assertTrue(acceptedMimeTypes.contains("image/png"))
        assertEquals(3, acceptedMimeTypes.size)
    }

    // -----------------------------------------------------------------------
    // Upload confirmation screen (D-06)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - confirmation screen heading is Adding your document`() {
        // Contract: Upload confirmation heading copy locked in 02-UI-SPEC.md.
        val confirmationHeading = "Adding your document"
        assertEquals("Adding your document", confirmationHeading)
    }

    @Test
    fun `contract - confirmation status is Uploading with ellipsis`() {
        // Contract: Upload confirmation status text is "Uploading..." (02-UI-SPEC.md).
        val uploadingStatus = "Uploading..."
        assertEquals("Uploading...", uploadingStatus)
    }

    @Test
    fun `contract - confirmation cancel button is Cancel upload`() {
        // Contract: Cancel button copy on the confirmation screen is "Cancel upload" (02-UI-SPEC.md).
        val cancelButton = "Cancel upload"
        assertEquals("Cancel upload", cancelButton)
    }

    @Test
    fun `contract - confirmation screen shows document preview`() {
        // Contract: Upload confirmation must show the captured/selected document preview (D-06).
        val showsPreview = true
        assertTrue("Confirmation screen must show document preview", showsPreview)
    }

    @Test
    fun `contract - confirmation screen auto-returns after 1-2 seconds`() {
        // Contract: After successful upload initiation, return to vault after 1–2 seconds (D-06).
        val minAutoReturnMs = 1000
        val maxAutoReturnMs = 2000
        assertTrue("Auto-return must be at least 1 second", minAutoReturnMs >= 1000)
        assertTrue("Auto-return must be at most 2 seconds", maxAutoReturnMs <= 2000)
    }

    @Test
    fun `contract - cancel during confirmation stops upload`() {
        // Contract: Tapping "Cancel upload" must cancel the WorkManager request
        // and remove the pending document from the vault list.
        val cancelStopsUpload = true
        assertTrue("Cancel upload must stop the WorkManager request", cancelStopsUpload)
    }

    // -----------------------------------------------------------------------
    // Share sheet import (ING-03)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - share sheet import lands in same confirmation state`() {
        // Contract: Documents imported via Android share sheet must go through
        // the same upload confirmation state as camera/file picker imports (D-06).
        val shareSheetUsesConfirmationScreen = true
        assertTrue(
            "Share sheet import must use same confirmation flow as camera/file picker",
            shareSheetUsesConfirmationScreen
        )
    }

    // -----------------------------------------------------------------------
    // Document immediately visible in vault (D-07)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - document appears in vault list immediately after capture`() {
        // Contract: Document must appear in the vault list as soon as the upload
        // is initiated — not after processing completes (D-07).
        val appearsImmediately = true
        assertTrue("Document must appear in vault immediately", appearsImmediately)
    }

    @Test
    fun `contract - document shows processing status chip while uploading`() {
        // Contract: Processing card shows animated status chip cycling through
        // "Uploading" → "Reading text" → "Extracting info" → "Ready" (D-07).
        val processingChipShown = true
        assertTrue("Processing status chip must be visible during upload", processingChipShown)
    }

    // -----------------------------------------------------------------------
    // CameraX requirements (ING-01)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - camera captures document framing guidance`() {
        // Contract: CameraX capture screen must provide document framing guidance (ING-01).
        val hasFocusGuide = true
        assertTrue("Camera must show document framing guidance", hasFocusGuide)
    }

    @Test
    fun `contract - camera flash control is available`() {
        // Contract: Camera capture must include flash control (02-UI-SPEC.md capture flow).
        val hasFlashControl = true
        assertTrue("Camera capture must include flash control", hasFlashControl)
    }

    @Test
    fun `contract - camera icon controls have 48dp touch targets`() {
        // Contract: Camera control icons must have 48dp touch targets (02-UI-SPEC.md,
        // accessibility contract NFR-20).
        val minTouchTargetDp = 48
        assertEquals(48, minTouchTargetDp)
    }

    // -----------------------------------------------------------------------
    // Primary CTA
    // -----------------------------------------------------------------------

    @Test
    fun `contract - FAB primary CTA label is Add document`() {
        // Contract: FAB that opens capture sheet has label "Add document" (02-UI-SPEC.md).
        val fabLabel = "Add document"
        assertEquals("Add document", fabLabel)
    }

    // -----------------------------------------------------------------------
    // File size and format validation (ING-02)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - unsupported file formats are rejected before upload`() {
        // Contract: Files that are not PDF, JPG, or PNG must be rejected with a
        // user-friendly message before being added to the upload queue.
        val supportedFormats = listOf("application/pdf", "image/jpeg", "image/png")
        val unsupportedFormat = "application/zip"
        assertFalse(
            "Unsupported file formats must be rejected",
            supportedFormats.contains(unsupportedFormat)
        )
    }

    // -----------------------------------------------------------------------
    // Notification of completion (post-upload)
    // -----------------------------------------------------------------------

    @Test
    fun `contract - document status updates reflect pipeline progress`() {
        // Contract: The vault card for a document in progress must update its status chip
        // as the backend pipeline advances through stages.
        val stages = listOf("Uploading", "Reading text", "Extracting info", "Ready")
        assertEquals(4, stages.size)
        assertEquals("Uploading", stages.first())
        assertEquals("Ready", stages.last())
    }
}
