package app.ozerly.feature.proactive

import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import app.ozerly.core.ui.theme.OzerlyTheme
import app.ozerly.core.util.UiState
import org.junit.Rule
import org.junit.Test

class ActionReviewSheetTest {

    @get:Rule
    val composeTestRule = createComposeRule()

    @Test
    fun calendarFallbackKeepsReviewedTextCopyable() {
        composeTestRule.setContent {
            OzerlyTheme {
                ActionReviewSheetContent(
                    uiState = UiState.Success(
                        ActionDraftUiModel(
                            actionType = ActionViewModel.ACTION_TYPE_CALENDAR,
                            responseState = "ready",
                            draftText = "Give notice by July 3.",
                            calendarEvent = CalendarEventDto(
                                title = "Lease notice",
                                beginTimeMs = 1_780_000_000_000,
                                description = "Give notice by July 3.",
                            ),
                            citations = listOf(
                                CitationDto(
                                    chunkId = "chunk-1",
                                    documentId = "doc-1",
                                    documentName = "Lease.pdf",
                                    pageNumber = 2,
                                )
                            ),
                            sourceDocumentName = "Lease.pdf",
                        )
                    ),
                    onDismiss = {},
                    canResolveIntent = { false },
                )
            }
        }

        composeTestRule.onNodeWithText("Review before you use it").assertExists()
        composeTestRule.onNodeWithText("Edit anything before it leaves Ozerly.").assertExists()
        composeTestRule.onNodeWithText("Lease.pdf, p. 2").assertExists()
        composeTestRule.onNodeWithText("Add reminder").performClick()
        composeTestRule.onNodeWithText("Calendar access is off. Copy the reminder details or add it manually.")
            .assertExists()
        composeTestRule.onNodeWithText("Copy text").performClick()
        composeTestRule.onNodeWithText("Copied").assertExists()
    }

    @Test
    fun emailFallbackUsesUnavailableAppCopy() {
        composeTestRule.setContent {
            OzerlyTheme {
                ActionReviewSheetContent(
                    uiState = UiState.Success(
                        ActionDraftUiModel(
                            actionType = ActionViewModel.ACTION_TYPE_EMAIL,
                            responseState = "ready",
                            draftText = "Please cancel my subscription.",
                            calendarEvent = null,
                            citations = emptyList(),
                            sourceDocumentName = "Subscription.pdf",
                        )
                    ),
                    onDismiss = {},
                    canResolveIntent = { false },
                )
            }
        }

        composeTestRule.onNodeWithText("Open email").performClick()
        composeTestRule.onNodeWithText("That app was not available. You can copy the same content instead.")
            .assertExists()
    }
}
