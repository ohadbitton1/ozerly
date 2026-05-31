package app.ozerly.feature.vault

/**
 * UI models for the vault feature.
 *
 * These are the presentation-layer representations derived from DocumentEntity
 * and VaultRepository. They are NOT 1:1 with network DTOs — they carry
 * pre-mapped status labels for direct display in the Compose UI.
 *
 * Status labels are the exact copy-contract strings from 02-UI-SPEC.md and 02-CONTEXT.md D-07/D-08/D-09.
 */

/**
 * A single document card as it appears in the vault list.
 *
 * [statusLabel] carries one of the exact processing status strings for the UI:
 *   "Uploading", "Reading text", "Extracting info", "Ready",
 *   "Waiting for connection", "Couldn't read clearly"
 */
data class VaultDocument(
    val documentId: String,
    val displayName: String,
    val category: String,
    val statusLabel: String,
    val updatedAt: String,
    val fieldConfidenceSummary: Float? = null,
    val isProcessing: Boolean = false,
    val isOfflineQueued: Boolean = false,
    val isFailed: Boolean = false,
    val needsBackendReconciliation: Boolean = false
)

/**
 * Top-level UI model for the vault screen.
 *
 * [documents] is always recency-sorted (newest first — VAULT-01 D-01).
 * [searchQuery] is the currently active search string (debounced before it reaches the repo).
 * [selectedCategory] is the currently active category filter ("All" means no filter).
 */
data class VaultUiModel(
    val documents: List<VaultDocument>,
    val searchQuery: String = "",
    val selectedCategory: String = "All"
)

/**
 * Maps a raw backend/local processing_status string to the exact UI copy-contract label.
 *
 * Source: 02-UI-SPEC.md copywriting contract + 02-CONTEXT.md D-07/D-08/D-09.
 * These exact strings are acceptance criteria in the plan.
 */
fun mapProcessingStatus(rawStatus: String): String = when (rawStatus.uppercase()) {
    "QUEUED", "UPLOADING" -> "Uploading"
    "READING_TEXT" -> "Reading text"
    "EXTRACTING_INFO" -> "Extracting info"
    "READY", "COMPLETE" -> "Ready"
    "WAITING_FOR_CONNECTION" -> "Waiting for connection"
    "FAILED", "NEEDS_REPLACEMENT" -> "Couldn't read clearly"
    else -> "Uploading"
}

/**
 * Returns true when the document is still being processed and shows an animated status chip.
 */
fun isProcessingStatus(rawStatus: String): Boolean = when (rawStatus.uppercase()) {
    "QUEUED", "UPLOADING", "READING_TEXT", "EXTRACTING_INFO" -> true
    else -> false
}

/**
 * Returns true when the document is offline-queued ("Waiting for connection" state).
 */
fun isOfflineQueuedStatus(rawStatus: String): Boolean =
    rawStatus.uppercase() == "WAITING_FOR_CONNECTION"

/**
 * Returns true when the document processing failed ("Couldn't read clearly" state).
 */
fun isFailedStatus(rawStatus: String): Boolean =
    rawStatus.uppercase() == "FAILED" || rawStatus.uppercase() == "NEEDS_REPLACEMENT"

/**
 * Category filter chip order as specified in 02-UI-SPEC.md Screen And Interaction Contract.
 */
val VAULT_CATEGORY_FILTER_ORDER = listOf(
    "All", "Contracts", "Bills", "Warranties", "Insurance",
    "Receipts", "Subscriptions", "Manuals", "Other"
)

private val CATEGORY_LABEL_TO_API_VALUE = mapOf(
    "All" to null,
    "Contracts" to "contracts",
    "Bills" to "bills",
    "Warranties" to "warranties",
    "Insurance" to "insurance",
    "Receipts" to "receipts",
    "Subscriptions" to "subscriptions",
    "Manuals" to "manuals",
    "Other" to "other",
    "Lease" to "contracts",
    "Warranty" to "warranties",
    "Receipt" to "receipts",
)

private val CATEGORY_API_VALUE_TO_LABEL = mapOf(
    "contracts" to "Contracts",
    "bills" to "Bills",
    "warranties" to "Warranties",
    "insurance" to "Insurance",
    "receipts" to "Receipts",
    "subscriptions" to "Subscriptions",
    "manuals" to "Manuals",
    "other" to "Other",
)

fun categoryLabelToApiValue(label: String?): String? {
    val trimmed = label?.trim().orEmpty()
    if (trimmed.isBlank() || trimmed == "All") return null
    return CATEGORY_LABEL_TO_API_VALUE[trimmed]
        ?: CATEGORY_LABEL_TO_API_VALUE[trimmed.replaceFirstChar { it.uppercaseChar() }]
        ?: trimmed.lowercase()
}

fun categoryApiValueToDisplayLabel(value: String?): String {
    val trimmed = value?.trim().orEmpty()
    if (trimmed.isBlank()) return "Other"
    return CATEGORY_API_VALUE_TO_LABEL[trimmed.lowercase()]
        ?: trimmed.replace('_', ' ').replaceFirstChar { it.uppercaseChar() }
}
