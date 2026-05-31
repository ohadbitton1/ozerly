package app.ozerly.core.database.entities

import androidx.room.ColumnInfo
import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey

@Entity(
    tableName = "obligations",
    indices = [Index(value = ["user_id"]), Index(value = ["user_id", "display_date"])]
)
data class ObligationEntity(
    @PrimaryKey @ColumnInfo(name = "obligation_id") val obligationId: String,
    @ColumnInfo(name = "user_id") val userId: String,
    @ColumnInfo(name = "document_id") val documentId: String,
    @ColumnInfo(name = "document_name") val documentName: String,
    @ColumnInfo(name = "obligation_type") val obligationType: String,
    @ColumnInfo(name = "action_prompt") val actionPrompt: String,
    @ColumnInfo(name = "rule_explanation") val ruleExplanation: String,
    @ColumnInfo(name = "calculated_deadline") val calculatedDeadline: String?,
    @ColumnInfo(name = "display_date") val displayDate: String,
    @ColumnInfo(name = "confidence") val confidence: String,
    @ColumnInfo(name = "source_field_name") val sourceFieldName: String,
    @ColumnInfo(name = "source_page_number") val sourcePageNumber: Int?,
    @ColumnInfo(name = "urgency_rank") val urgencyRank: Float,
    @ColumnInfo(name = "is_dismissed") val isDismissed: Boolean,
    @ColumnInfo(name = "fetched_at") val fetchedAt: String,
)
