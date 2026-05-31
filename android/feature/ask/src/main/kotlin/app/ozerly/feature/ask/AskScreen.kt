package app.ozerly.feature.ask

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.InfiniteTransition
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.MoreVert
import androidx.compose.material.icons.rounded.Send
import androidx.compose.material3.AssistChip
import androidx.compose.material3.AssistChipDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.minimumInteractiveComponentSize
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
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle

// Q&A-specific color constants (local — not in OzerlyTheme base tokens)
private val ColorAnswerBubble = Color(0xFFE9EFF0)           // surface-container
private val ColorCitationChipFill = Color(0xFFE3E9EB)       // surface-container-high
private val ColorCitationChipText = Color(0xFF3C494C)       // on-surface-variant
private val ColorWarningBannerFill = Color(0xFFFDF0E6)      // tertiary-container 20% alpha effect
private val ColorWarningIcon = Color(0xFF8F4E00)            // tertiary
private val ColorSuggestionChipFill = Color(0xFFCDF14C)     // secondary-container (lime)
private val ColorSuggestionChipText = Color(0xFF171E00)     // on-secondary-fixed
private val ColorLoadingDot = Color(0xFFF19640)             // tertiary-container (peach)
private val ColorUserBubble = Color(0xFFDDF5F8)             // primary-fixed tinted

/**
 * Ask tab screen — full grounded Q&A interface.
 *
 * Implements QA-01–QA-10, NFR-02, NFR-16, NFR-26.
 *
 * Thread is ViewModel-only (D-02). Scoped document entry from Document Detail (D-03).
 *
 * Threat mitigations:
 * - T-03-20: Citation chip documentId comes from server-controlled source_nodes metadata,
 *   not from LLM answer text parsing.
 * - T-03-22: Thread is ViewModel-only; no sensitive content written to disk in Phase 3.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AskScreen(
    onNavigateToDocumentDetail: (documentId: String, pageNumber: Int) -> Unit,
    onNavigateToVaultCapture: () -> Unit,
    viewModel: AskViewModel = hiltViewModel(),
) {
    val thread by viewModel.thread.collectAsStateWithLifecycle()
    val isLoading by viewModel.isLoading.collectAsStateWithLifecycle()
    val scopedDocument by viewModel.scopedDocument.collectAsStateWithLifecycle()

    var inputText by remember { mutableStateOf("") }
    var showOverflowMenu by remember { mutableStateOf(false) }

    val listState = rememberLazyListState()

    // Auto-scroll to bottom when thread changes or loading starts
    LaunchedEffect(thread.size, isLoading) {
        if (thread.isNotEmpty() || isLoading) {
            val targetIndex = if (isLoading) thread.size else thread.size - 1
            listState.animateScrollToItem(maxOf(0, targetIndex))
        }
    }

    Scaffold(
        topBar = {
            CenterAlignedTopAppBar(
                title = {
                    Text(
                        text = "Ask Ozerly",
                        style = MaterialTheme.typography.titleLarge.copy(
                            fontWeight = FontWeight.Bold,
                            fontSize = 20.sp
                        )
                    )
                },
                actions = {
                    IconButton(
                        onClick = { showOverflowMenu = true },
                        modifier = Modifier.semantics {
                            contentDescription = "More options"
                        }
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.MoreVert,
                            contentDescription = "More options"
                        )
                    }
                    DropdownMenu(
                        expanded = showOverflowMenu,
                        onDismissRequest = { showOverflowMenu = false }
                    ) {
                        DropdownMenuItem(
                            text = {
                                Text(
                                    text = "New conversation",
                                    style = MaterialTheme.typography.bodyLarge,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            },
                            onClick = {
                                showOverflowMenu = false
                                inputText = ""
                                viewModel.clearThread()
                            }
                        )
                    }
                },
                colors = TopAppBarDefaults.centerAlignedTopAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background
                )
            )
        },
        bottomBar = {
            AskInputBar(
                inputText = inputText,
                onInputChanged = { inputText = it },
                onSend = {
                    val query = inputText.trim()
                    if (query.isNotBlank()) {
                        viewModel.ask(query)
                        inputText = ""
                    }
                },
            )
        },
        containerColor = MaterialTheme.colorScheme.background
    ) { paddingValues ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
        ) {
            // Scope indicator — slides in/out between top bar and thread (D-03)
            AnimatedVisibility(
                visible = scopedDocument != null,
                enter = expandVertically(
                    animationSpec = tween(200, easing = FastOutSlowInEasing)
                ) + fadeIn(tween(200)),
                exit = shrinkVertically(
                    animationSpec = tween(200, easing = FastOutSlowInEasing)
                ) + fadeOut(tween(200))
            ) {
                scopedDocument?.let { scoped ->
                    ScopeIndicatorBanner(
                        documentName = scoped.displayName,
                        onClearScope = { viewModel.clearThread() }
                    )
                }
            }

            // Thread area
            if (thread.isEmpty() && !isLoading) {
                // Empty state
                AskEmptyState(
                    onStarterChipTap = { starterText ->
                        viewModel.ask(starterText)
                        inputText = ""
                    },
                    modifier = Modifier.fillMaxSize()
                )
            } else {
                LazyColumn(
                    state = listState,
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(
                        horizontal = 20.dp,
                        vertical = 16.dp
                    ),
                    verticalArrangement = Arrangement.spacedBy(16.dp)
                ) {
                    items(thread) { message ->
                        when (message) {
                            is QaMessageUiState.UserQuestion -> {
                                UserQuestionBubble(text = message.text)
                            }
                            is QaMessageUiState.Answer -> {
                                AnswerItemCard(
                                    message = message,
                                    onCitationTap = { documentId, pageNumber ->
                                        onNavigateToDocumentDetail(documentId, pageNumber)
                                    },
                                    onSuggestionTap = { suggestion ->
                                        viewModel.submitSuggestion(suggestion)
                                        inputText = ""
                                    }
                                )
                            }
                            is QaMessageUiState.Error -> {
                                LlmUnavailableCard()
                            }
                            is QaMessageUiState.NoResult -> {
                                NoResultCard(
                                    suggestedDocumentType = message.suggestedDocumentType,
                                    onUploadTap = onNavigateToVaultCapture
                                )
                            }
                        }
                    }
                    // Loading placeholder
                    if (isLoading) {
                        item {
                            LoadingAnswerCard()
                        }
                    }
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Input bar
// ---------------------------------------------------------------------------

@Composable
private fun AskInputBar(
    inputText: String,
    onInputChanged: (String) -> Unit,
    onSend: () -> Unit,
    modifier: Modifier = Modifier
) {
    Row(
        modifier = modifier
            .fillMaxWidth()
            .background(MaterialTheme.colorScheme.background)
            .padding(horizontal = 20.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        OutlinedTextField(
            value = inputText,
            onValueChange = onInputChanged,
            placeholder = {
                Text(
                    text = "Ask anything about your documents…",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            },
            singleLine = false,
            maxLines = 3,
            shape = RoundedCornerShape(percent = 50),
            modifier = Modifier.weight(1f)
        )
        FilledIconButton(
            onClick = onSend,
            enabled = inputText.isNotBlank(),
            modifier = Modifier
                .size(48.dp)
                .semantics { contentDescription = "Send message" },
            colors = IconButtonDefaults.filledIconButtonColors(
                containerColor = MaterialTheme.colorScheme.primary,
                contentColor = MaterialTheme.colorScheme.onPrimary,
                disabledContainerColor = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.12f)
            )
        ) {
            Icon(
                imageVector = Icons.Rounded.Send,
                contentDescription = "Send message"
            )
        }
    }
}

// ---------------------------------------------------------------------------
// Scope indicator banner
// ---------------------------------------------------------------------------

@Composable
private fun ScopeIndicatorBanner(
    documentName: String,
    onClearScope: () -> Unit,
    modifier: Modifier = Modifier
) {
    Row(
        modifier = modifier
            .fillMaxWidth()
            .background(ColorCitationChipFill)
            .padding(horizontal = 20.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            text = "Asking about: ",
            style = MaterialTheme.typography.labelMedium.copy(
                fontWeight = FontWeight.Bold,
                fontSize = 14.sp
            ),
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
        Text(
            text = documentName,
            style = MaterialTheme.typography.labelMedium.copy(
                fontWeight = FontWeight.Bold,
                fontSize = 14.sp
            ),
            color = MaterialTheme.colorScheme.primary,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f)
        )
        IconButton(
            onClick = onClearScope,
            modifier = Modifier
                .size(48.dp)
                .semantics {
                    contentDescription = "Clear document scope, return to all documents"
                }
        ) {
            Icon(
                imageVector = Icons.Rounded.Close,
                contentDescription = "Clear document scope, return to all documents",
                modifier = Modifier.size(20.dp),
                tint = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

// ---------------------------------------------------------------------------
// Empty state
// ---------------------------------------------------------------------------

@Composable
private fun AskEmptyState(
    onStarterChipTap: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    val starterQuestions = listOf(
        "When does my lease expire?",
        "What's my insurance deductible?",
        "What warranties do I have?"
    )

    Box(
        modifier = modifier,
        contentAlignment = Alignment.Center
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier.padding(horizontal = 20.dp)
        ) {
            Spacer(modifier = Modifier.height(48.dp))

            Text(
                text = "What would you like to know?",
                style = MaterialTheme.typography.titleLarge.copy(
                    fontWeight = FontWeight.Bold,
                    fontSize = 20.sp
                ),
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurface
            )

            Spacer(modifier = Modifier.height(16.dp))

            Text(
                text = "Ask anything about your household documents — your lease, insurance, warranties, and more.",
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 16.sp),
                textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )

            Spacer(modifier = Modifier.height(40.dp))

            // Phase 3 follow-up: wrap rather than horizontal-scroll so chips
            // never get visually clipped on narrow phones.
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                starterQuestions.forEach { question ->
                    AssistChip(
                        onClick = { onStarterChipTap(question) },
                        label = {
                            Text(
                                text = question,
                                style = MaterialTheme.typography.labelMedium.copy(
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 14.sp
                                )
                            )
                        },
                        colors = AssistChipDefaults.assistChipColors(
                            containerColor = ColorCitationChipFill,
                            labelColor = ColorCitationChipText
                        ),
                        modifier = Modifier.semantics {
                            contentDescription = "Ask: $question"
                        }
                    )
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// User question bubble
// ---------------------------------------------------------------------------

@Composable
private fun UserQuestionBubble(
    text: String,
    modifier: Modifier = Modifier
) {
    Row(
        modifier = modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.End
    ) {
        Box(
            modifier = Modifier
                .widthIn(max = 280.dp) // ~80% of typical phone width
                .clip(
                    RoundedCornerShape(
                        topStart = 20.dp,
                        topEnd = 20.dp,
                        bottomStart = 20.dp,
                        bottomEnd = 4.dp
                    )
                )
                .background(ColorUserBubble)
                .padding(16.dp)
        ) {
            Text(
                text = text,
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 16.sp),
                color = MaterialTheme.colorScheme.onSurface
            )
        }
    }
}

// ---------------------------------------------------------------------------
// Answer item card
// ---------------------------------------------------------------------------

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun AnswerItemCard(
    message: QaMessageUiState.Answer,
    onCitationTap: (documentId: String, pageNumber: Int) -> Unit,
    onSuggestionTap: (suggestion: String) -> Unit,
    modifier: Modifier = Modifier
) {
    val response = message.response
    val hasWarning = response.warningState != "none"
    val isHighConfidence = response.confidenceLevel == "high"

    Column(modifier = modifier) {
        Card(
            shape = RoundedCornerShape(20.dp),
            colors = CardDefaults.cardColors(containerColor = ColorAnswerBubble),
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(modifier = Modifier.padding(24.dp)) {
                // 1. High-stakes warning banner (conditional)
                if (hasWarning) {
                    WarningBanner(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(bottom = 8.dp)
                            .semantics {
                                liveRegion = LiveRegionMode.Polite
                            }
                    )
                }

                // 2. Answer text
                Text(
                    text = response.answerText,
                    style = MaterialTheme.typography.bodyLarge.copy(
                        fontSize = 18.sp,
                        lineHeight = 28.sp
                    ),
                    textAlign = TextAlign.Start,
                    color = MaterialTheme.colorScheme.onSurface
                )

                // 3. Citation chips (if present)
                if (response.citations.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(8.dp))
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(4.dp),
                        verticalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        response.citations.forEach { citation ->
                            CitationChip(
                                citation = citation,
                                onTap = { onCitationTap(citation.documentId, citation.pageNumber) }
                            )
                        }
                    }
                }

                // 4. Confidence label — hidden when backend signals "none"
                // (e.g. no_result), so the user never sees a confidence claim
                // attached to an unanswered question.
                if (message.confidenceLabel.isNotBlank() && response.confidenceLevel != "none") {
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = message.confidenceLabel,
                        style = MaterialTheme.typography.labelMedium.copy(
                            fontWeight = FontWeight.Bold,
                            fontSize = 14.sp
                        ),
                        color = if (isHighConfidence) {
                            MaterialTheme.colorScheme.primary
                        } else {
                            MaterialTheme.colorScheme.onSurfaceVariant
                        }
                    )
                }
            }
        }

        // 5. Follow-up suggestion chips (outside card) — wrap rather than
        // horizontal-scroll so chips do not clip off-screen on narrow phones.
        if (response.followUpSuggestions.isNotEmpty()) {
            Spacer(modifier = Modifier.height(8.dp))
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                response.followUpSuggestions.forEach { suggestion ->
                    AssistChip(
                        onClick = { onSuggestionTap(suggestion) },
                        label = {
                            Text(
                                text = suggestion,
                                style = MaterialTheme.typography.labelMedium.copy(
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 14.sp
                                ),
                                color = ColorSuggestionChipText
                            )
                        },
                        colors = AssistChipDefaults.assistChipColors(
                            containerColor = ColorSuggestionChipFill,
                            labelColor = ColorSuggestionChipText
                        ),
                        modifier = Modifier.semantics {
                            contentDescription = "Ask: $suggestion"
                        }
                    )
                }
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Warning banner
// ---------------------------------------------------------------------------

@Composable
private fun WarningBanner(
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(ColorWarningBannerFill)
            .padding(16.dp)
    ) {
        Row(
            verticalAlignment = Alignment.Top,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Icon(
                imageVector = Icons.Rounded.Info,
                contentDescription = null,
                tint = ColorWarningIcon,
                modifier = Modifier.size(20.dp)
            )
            Text(
                text = "This answer includes low-confidence source passages — verify against the original document before acting.",
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 16.sp),
                color = MaterialTheme.colorScheme.onSurface
            )
        }
    }
}

// ---------------------------------------------------------------------------
// Citation chip
// ---------------------------------------------------------------------------

@Composable
private fun CitationChip(
    citation: CitationChipData,
    onTap: () -> Unit,
    modifier: Modifier = Modifier
) {
    val chipLabel = "[${citation.documentName} p.${citation.pageNumber}]"
    val chipDescription = "${citation.documentName}, page ${citation.pageNumber} — tap to view source"

    AssistChip(
        onClick = onTap,
        label = {
            Text(
                text = chipLabel,
                style = MaterialTheme.typography.labelMedium.copy(
                    fontWeight = FontWeight.Bold,
                    fontSize = 14.sp
                ),
                color = ColorCitationChipText,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.widthIn(max = 240.dp)
            )
        },
        colors = AssistChipDefaults.assistChipColors(
            containerColor = ColorCitationChipFill,
            labelColor = ColorCitationChipText
        ),
        modifier = modifier
            .minimumInteractiveComponentSize()
            .semantics {
                contentDescription = chipDescription
            }
    )
}

// ---------------------------------------------------------------------------
// No-result state
// ---------------------------------------------------------------------------

@Composable
private fun NoResultCard(
    suggestedDocumentType: String?,
    onUploadTap: () -> Unit,
    modifier: Modifier = Modifier
) {
    Card(
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = ColorAnswerBubble),
        modifier = modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(24.dp)) {
            Text(
                text = "I don't have documents that answer this yet.",
                style = MaterialTheme.typography.bodyLarge.copy(
                    fontSize = 18.sp,
                    lineHeight = 28.sp
                ),
                color = MaterialTheme.colorScheme.onSurface
            )
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = "Add the relevant document and I'll be able to help.",
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 16.sp),
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            Spacer(modifier = Modifier.height(16.dp))

            val uploadLabel = if (suggestedDocumentType != null) {
                "Add your $suggestedDocumentType"
            } else {
                "Add a document"
            }
            val uploadDescription = if (suggestedDocumentType != null) {
                "Add $suggestedDocumentType to vault"
            } else {
                "Add document to vault"
            }

            AssistChip(
                onClick = onUploadTap,
                label = {
                    Text(
                        text = uploadLabel,
                        style = MaterialTheme.typography.labelMedium.copy(
                            fontWeight = FontWeight.Bold,
                            fontSize = 14.sp
                        ),
                        color = ColorSuggestionChipText
                    )
                },
                leadingIcon = {
                    Icon(
                        imageVector = Icons.Rounded.Add,
                        contentDescription = null,
                        modifier = Modifier.size(20.dp),
                        tint = ColorSuggestionChipText
                    )
                },
                colors = AssistChipDefaults.assistChipColors(
                    containerColor = ColorSuggestionChipFill,
                    labelColor = ColorSuggestionChipText
                ),
                modifier = Modifier.semantics {
                    contentDescription = uploadDescription
                }
            )
        }
    }
}

// ---------------------------------------------------------------------------
// LLM unavailable state
// ---------------------------------------------------------------------------

@Composable
private fun LlmUnavailableCard(
    modifier: Modifier = Modifier
) {
    Card(
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = ColorAnswerBubble),
        modifier = modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(24.dp)) {
            Text(
                text = "Answers aren't available right now. Your vault is still here.",
                style = MaterialTheme.typography.bodyLarge.copy(
                    fontSize = 18.sp,
                    lineHeight = 28.sp
                ),
                color = MaterialTheme.colorScheme.onSurface
            )
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = "Try again in a moment.",
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 16.sp),
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

// ---------------------------------------------------------------------------
// Loading answer card
// ---------------------------------------------------------------------------

@Composable
private fun LoadingAnswerCard(
    modifier: Modifier = Modifier
) {
    Card(
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = ColorAnswerBubble),
        modifier = modifier
            .fillMaxWidth()
            .semantics {
                liveRegion = LiveRegionMode.Polite
                contentDescription = "Ozerly is thinking"
            }
    ) {
        Row(
            modifier = Modifier
                .padding(24.dp)
                .height(24.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            val infiniteTransition = rememberInfiniteTransition(label = "loading_dots")
            listOf(0, 200, 400).forEach { delayMs ->
                LoadingDot(infiniteTransition = infiniteTransition, delayMs = delayMs)
            }
        }
    }
}

@Composable
private fun LoadingDot(
    infiniteTransition: InfiniteTransition,
    delayMs: Int
) {
    val alpha by infiniteTransition.animateFloat(
        initialValue = 0.3f,
        targetValue = 1.0f,
        animationSpec = infiniteRepeatable(
            animation = tween(
                durationMillis = 400,
                delayMillis = delayMs,
                easing = FastOutSlowInEasing
            ),
            repeatMode = RepeatMode.Reverse
        ),
        label = "dot_alpha_$delayMs"
    )

    Box(
        modifier = Modifier
            .size(8.dp)
            .clip(CircleShape)
            .background(ColorLoadingDot.copy(alpha = alpha))
    )
}
