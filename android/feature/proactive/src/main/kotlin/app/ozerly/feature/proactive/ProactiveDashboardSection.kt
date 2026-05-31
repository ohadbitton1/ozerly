package app.ozerly.feature.proactive

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.ozerly.core.util.UiState

private val ColorLoadingDot = Color(0xFFF19640)

@Composable
fun ProactiveDashboardSection(
    modifier: Modifier = Modifier,
    viewModel: ProactiveViewModel = hiltViewModel(),
    onSourceTap: (documentId: String, pageNumber: Int?) -> Unit,
    onActionTap: (obligationId: String) -> Unit,
) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val notificationPromptDeferred by viewModel.notificationPromptDeferred
        .collectAsStateWithLifecycle()
    val successData = (state as? UiState.Success)?.data
    var selectedAction by remember { mutableStateOf<ObligationCardUiModel?>(null) }

    LaunchedEffect(successData?.hero?.obligationId) {
        successData?.hero?.obligationId?.let { obligationId ->
            viewModel.markSeen(obligationId)
        }
    }

    Column(
        modifier = modifier
            .padding(horizontal = 20.dp)
            .padding(top = 16.dp)
    ) {
        Text(
            text = "What Matters Now",
            style = MaterialTheme.typography.headlineSmall.copy(
                fontWeight = FontWeight.Bold,
                fontSize = 20.sp
            ),
            modifier = Modifier.padding(bottom = 12.dp)
        )

        when (val current = state) {
            is UiState.Loading -> LoadingReminderRow()

            is UiState.Empty -> EmptyDashboardState()

            is UiState.Success -> {
                val data = current.data
                val openAction: (String) -> Unit = { obligationId ->
                    selectedAction = data.hero?.takeIf { it.obligationId == obligationId }
                        ?: data.upcoming.firstOrNull { it.obligationId == obligationId }
                    onActionTap(obligationId)
                }
                data.hero?.let { hero ->
                    ObligationCard(
                        item = hero,
                        prominent = true,
                        onSourceTap = onSourceTap,
                        onActionTap = openAction
                    )
                }
                NotificationPermissionPrompt(
                    userHasSeenFirstItem = data.userHasSeenFirstItem,
                    userSaidNotNow = notificationPromptDeferred,
                    onPermissionGranted = { viewModel.onNotificationPermissionGranted() },
                    onDeferred = { viewModel.onNotificationDeferred() },
                    modifier = Modifier.padding(top = 12.dp),
                )
                if (data.isStale) {
                    Text(
                        text = "Showing your latest saved reminders. We'll refresh when you're connected.",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(top = 12.dp)
                    )
                }
                if (data.upcoming.isNotEmpty()) {
                    Text(
                        text = "Coming up",
                        style = MaterialTheme.typography.labelMedium.copy(fontWeight = FontWeight.Bold),
                        modifier = Modifier.padding(vertical = 12.dp)
                    )
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        data.upcoming.forEach { item ->
                            ObligationCard(
                                item = item,
                                prominent = false,
                                onSourceTap = onSourceTap,
                                onActionTap = openAction
                            )
                        }
                    }
                }
            }

            is UiState.Error -> {
                Text(
                    text = "What Matters Now is unavailable right now. Your vault is still here - try again in a moment.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                TextButton(onClick = { viewModel.refresh() }) {
                    Text(text = "Try again")
                }
            }
        }
    }

    selectedAction?.let { item ->
        ActionReviewSheet(
            documentId = item.documentId,
            obligationId = item.obligationId,
            initialActionType = item.defaultActionType(),
            onDismiss = { selectedAction = null },
        )
    }
}

@Composable
private fun LoadingReminderRow() {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(120.dp),
        contentAlignment = Alignment.Center
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            repeat(3) {
                Box(
                    modifier = Modifier
                        .size(8.dp)
                        .clip(CircleShape)
                        .background(ColorLoadingDot)
                )
            }
        }
    }
}

@Composable
private fun EmptyDashboardState() {
    Column(modifier = Modifier.padding(bottom = 12.dp)) {
        Text(
            text = "Nothing needs action right now.",
            style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Bold),
            color = MaterialTheme.colorScheme.onSurface
        )
        Spacer(modifier = Modifier.height(8.dp))
        Text(
            text = "Ozerly will surface renewals, warranties, payments, and notice windows here as your vault grows.",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}

/**
 * A single What Matters Now obligation card.
 *
 * Both the hero and the "Coming up" items render the SAME content and the SAME
 * controls (type chip + source, action prompt, plain-language explanation,
 * "View source", "Review action") so every actionable document has an
 * understandable, directly-actionable representation — not an ambiguous compact
 * row. [prominent] controls visual emphasis ONLY, preserving the urgency
 * hierarchy: the hero (most urgent) uses a 28sp prompt and 24dp padding; the
 * rest use a smaller 20sp prompt and 20dp padding.
 *
 * Content order mirrors 04-UI-SPEC.md (urgency/source row → prompt → explanation
 * → source affordance → action row).
 */
@Composable
private fun ObligationCard(
    item: ObligationCardUiModel,
    prominent: Boolean,
    onSourceTap: (documentId: String, pageNumber: Int?) -> Unit,
    onActionTap: (obligationId: String) -> Unit,
) {
    val promptStyle = if (prominent) {
        MaterialTheme.typography.headlineLarge.copy(
            fontWeight = FontWeight.Bold,
            fontSize = 28.sp,
            lineHeight = 36.sp
        )
    } else {
        MaterialTheme.typography.headlineSmall.copy(
            fontWeight = FontWeight.Bold,
            fontSize = 20.sp,
            lineHeight = 28.sp
        )
    }
    val contentPadding = if (prominent) 24.dp else 20.dp

    Card(
        modifier = Modifier.fillMaxWidth(),
        shape = MaterialTheme.shapes.large,
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLow),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(contentPadding)
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                AssistChip(
                    onClick = {},
                    label = {
                        Text(
                            text = item.obligationType.replace('_', ' ')
                                .replaceFirstChar { it.uppercase() },
                            style = MaterialTheme.typography.labelMedium
                        )
                    },
                )
                Spacer(Modifier.width(8.dp))
                Text(
                    text = "From ${item.documentName}",
                    style = MaterialTheme.typography.labelMedium,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
            Spacer(Modifier.height(12.dp))
            Text(
                text = if (item.isUncertain) {
                    "Check ${item.sourceFieldName.replace('_', ' ')} on ${item.documentName}"
                } else {
                    item.actionPrompt
                },
                style = promptStyle,
            )
            Spacer(Modifier.height(8.dp))
            Text(
                text = if (item.isUncertain) {
                    "I found this date, but could not confirm the deadline rule. Check the source before acting."
                } else {
                    item.ruleExplanation
                },
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 16.sp, lineHeight = 24.sp),
            )
            Spacer(Modifier.height(16.dp))
            TextButton(
                onClick = { onSourceTap(item.documentId, item.sourcePageNumber) },
                modifier = Modifier.heightIn(min = 48.dp),
            ) {
                Text(
                    text = "View source",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.primary
                )
            }
            Spacer(Modifier.height(8.dp))
            Surface(
                onClick = { onActionTap(item.obligationId) },
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 56.dp)
                    .semantics { contentDescription = "Review action" },
                color = MaterialTheme.colorScheme.primary,
                shape = MaterialTheme.shapes.medium,
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.Center,
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(horizontal = 16.dp)
                ) {
                    Text(
                        text = "Review action",
                        style = MaterialTheme.typography.labelMedium.copy(fontWeight = FontWeight.Bold),
                        color = MaterialTheme.colorScheme.onPrimary
                    )
                }
            }
        }
    }
}

private fun ObligationCardUiModel.defaultActionType(): String =
    when (obligationType) {
        "lease_notice",
        "payment_due",
        "cancellation_window",
        "warranty_expiry" -> ActionViewModel.ACTION_TYPE_CALENDAR
        "contact_deadline" -> ActionViewModel.ACTION_TYPE_EMAIL
        else -> ActionViewModel.ACTION_TYPE_SUMMARY
    }
