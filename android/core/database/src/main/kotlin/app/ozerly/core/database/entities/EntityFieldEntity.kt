package app.ozerly.core.database.entities

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.PrimaryKey

/**
 * Room entity for an individual extracted field belonging to a document.
 *
 * Each document can have multiple extracted fields (e.g., "Lease Start Date", "Monthly Rent").
 * Fields are linked to their parent document via document_id foreign key.
 *
 * Low-confidence fields (confidence_score < 0.7) must be displayed with "Check source" label
 * in the UI (PROC-04). The threshold is a UI-layer concern; this entity stores the raw score.
 */
@Entity(
    tableName = "entity_fields",
    foreignKeys = [
        ForeignKey(
            entity = DocumentEntity::class,
            parentColumns = ["document_id"],
            childColumns = ["document_id"],
            onDelete = ForeignKey.CASCADE
        )
    ],
    indices = [Index(value = ["document_id"])]
)
data class EntityFieldEntity(
    @PrimaryKey(autoGenerate = true)
    val id: Long = 0,

    @ColumnInfo(name = "document_id")
    val documentId: String,

    @ColumnInfo(name = "field_name")
    val fieldName: String,

    @ColumnInfo(name = "field_value")
    val fieldValue: String,

    /**
     * Confidence score in [0.0, 1.0]. Values < 0.7 trigger "Check source" display in the UI.
     */
    @ColumnInfo(name = "confidence_score")
    val confidenceScore: Float
)
