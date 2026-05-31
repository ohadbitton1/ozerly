package app.ozerly

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Home
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.unit.LayoutDirection
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import app.ozerly.core.ui.theme.OzerlyTheme
import app.ozerly.feature.capture.UploadConfirmationScreen
import app.ozerly.feature.ask.AskScreen
import app.ozerly.feature.vault.DocumentDetailScreen
import app.ozerly.feature.vault.ProfileScreen
import app.ozerly.feature.vault.VaultScreen
import app.ozerly.feature.auth.PrivacyDisclosureScreen
import app.ozerly.feature.auth.SignInScreen
import app.ozerly.feature.auth.SignUpScreen
import app.ozerly.feature.auth.PasswordResetScreen
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.ui.Alignment
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import dagger.hilt.android.AndroidEntryPoint

/**
 * Main entry point for the Ozerly app.
 *
 * Installs the NavHost with exactly three bottom navigation destinations:
 *   - Vault (start destination — T-02-39: processing and queued documents immediately visible)
 *   - Ask (stub shell; Phase 3 fills this in)
 *   - Profile (links to Phase 1 account/settings surface)
 *
 * Navigation structure is final per D-02. No mid-product nav changes.
 *
 * Threat mitigations:
 * - T-02-39 Reliability: Vault is the single start destination so processing and
 *   queued documents remain immediately visible after auth.
 */
@AndroidEntryPoint
class MainActivity : ComponentActivity() {
    private var pendingDeepLink by mutableStateOf<Uri?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        pendingDeepLink = intent.ozerlyDeepLink()

        setContent {
            OzerlyTheme {
                // Phase 3 follow-up: Ozerly is English-only for MVP. Pin layout
                // direction to LTR so RTL device locales (e.g. Hebrew) do not
                // mirror English punctuation in Ask/Vault/Profile.
                CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                    val sessionViewModel: SessionViewModel = hiltViewModel()
                    val sessionState by sessionViewModel.state.collectAsStateWithLifecycle()
                    // Readiness gate: the main app (and FCM device registration)
                    // is withheld until the backend user row is confirmed.
                    when (sessionState) {
                        SessionState.Loading,
                        SessionState.Syncing -> LoadingScreen()
                        SessionState.Unauthenticated -> AuthNavHost()
                        SessionState.SyncError -> SyncErrorScreen(onRetry = sessionViewModel::retrySync)
                        SessionState.Ready -> OzerlyNavHost(
                            pendingDeepLink = pendingDeepLink,
                            onDeepLinkConsumed = { pendingDeepLink = null },
                        )
                    }
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        // Keep getIntent() current so a warm relaunch reads the new deep link
        // rather than the stale launching intent.
        setIntent(intent)
        pendingDeepLink = intent.ozerlyDeepLink()
    }
}

/**
 * Sealed class representing the three bottom navigation destinations.
 *
 * Order: Vault | Ask | Profile (D-02, 02-UI-SPEC.md).
 * Nav structure is final — do not add destinations here in Phase 2.
 */
private sealed class NavDestination(
    val route: String,
    val label: String,
    val icon: ImageVector
) {
    /** Vault — start destination; flat recency-sorted document list (D-01). */
    object Vault : NavDestination("vault", "Vault", Icons.Rounded.Home)

    /** Ask — Phase 3 stub shell. Shows "Ask is coming next." copy until Phase 3. */
    object Ask : NavDestination("ask", "Ask", Icons.Rounded.Search)

    /** Profile — links to account/settings from Phase 1. No subscription scope. */
    object Profile : NavDestination("profile", "Profile", Icons.Rounded.Person)
}

private val bottomNavDestinations = listOf(
    NavDestination.Vault,
    NavDestination.Ask,
    NavDestination.Profile
)

private object DocumentDetailDestination {
    private const val routeBase = "document_detail"
    const val documentIdArg = "document_id"
    const val pageNumberArg = "page_number"
    const val route = "$routeBase/{$documentIdArg}?$pageNumberArg={$pageNumberArg}"

    fun createRoute(documentId: String, pageNumber: Int = 0): String =
        "$routeBase/${Uri.encode(documentId)}?$pageNumberArg=$pageNumber"
}

private object UploadConfirmationDestination {
    private const val routeBase = "upload_confirmation"
    const val sourceUriArg = "source_uri"
    const val hintCategoryArg = "hint_category"
    const val route = "$routeBase/{$sourceUriArg}?$hintCategoryArg={$hintCategoryArg}"

    fun createRoute(sourceUri: Uri, hintCategory: String?): String {
        val encodedUri = Uri.encode(sourceUri.toString())
        val encodedHint = Uri.encode(hintCategory.orEmpty())
        return "$routeBase/$encodedUri?$hintCategoryArg=$encodedHint"
    }
}

@Composable
private fun OzerlyNavHost(
    pendingDeepLink: Uri? = null,
    onDeepLinkConsumed: () -> Unit = {},
) {
    val navController = rememberNavController()
    val navBackStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = navBackStackEntry?.destination?.route

    LaunchedEffect(pendingDeepLink) {
        val uri = pendingDeepLink ?: return@LaunchedEffect
        when {
            uri.host == "documents" && uri.pathSegments.isNotEmpty() -> {
                val documentId = uri.pathSegments.first()
                val pageNumber = uri.getQueryParameter("page_number")?.toIntOrNull() ?: 0
                navController.navigate(DocumentDetailDestination.createRoute(documentId, pageNumber)) {
                    launchSingleTop = true
                }
            }

            uri.host == "proactive" || uri.host == "vault" -> {
                navController.navigate(NavDestination.Vault.route) {
                    launchSingleTop = true
                    popUpTo(navController.graph.findStartDestination().id) {
                        saveState = true
                    }
                }
            }
        }
        onDeepLinkConsumed()
    }

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        bottomBar = {
            NavigationBar {
                bottomNavDestinations.forEach { destination ->
                    NavigationBarItem(
                        selected = currentRoute != null && (currentRoute == destination.route || currentRoute.startsWith(destination.route + "?")),
                        onClick = {
                            navController.navigate(destination.route) {
                                // Pop up to start destination to avoid building a large back stack.
                                popUpTo(navController.graph.findStartDestination().id) {
                                    saveState = true
                                }
                                launchSingleTop = true
                                restoreState = true
                            }
                        },
                        icon = {
                            Icon(
                                imageVector = destination.icon,
                                contentDescription = destination.label
                            )
                        },
                        label = {
                            Text(text = destination.label)
                        }
                    )
                }
            }
        }
    ) { innerPadding ->
        // NavHost with Vault as the single start destination (T-02-39).
        NavHost(
            navController = navController,
            startDestination = NavDestination.Vault.route,
            modifier = Modifier.padding(innerPadding)
        ) {
            composable(NavDestination.Vault.route) { backStackEntry ->
                val openCapture by backStackEntry.savedStateHandle
                    .getStateFlow("replace_capture", false)
                    .collectAsStateWithLifecycle()
                val refreshNonce by backStackEntry.savedStateHandle
                    .getStateFlow("vault_refresh_after_upload", 0L)
                    .collectAsStateWithLifecycle()
                VaultScreen(
                    openCaptureSheet = openCapture,
                    refreshNonce = refreshNonce,
                    onCaptureSheetOpened = {
                        backStackEntry.savedStateHandle["replace_capture"] = false
                    },
                    onDocumentClick = { documentId ->
                        navController.navigate(DocumentDetailDestination.createRoute(documentId))
                    },
                    onPhotoCaptured = { photoUri, hintCategory ->
                        navController.navigate(
                            UploadConfirmationDestination.createRoute(photoUri, hintCategory)
                        )
                    }
                )
            }
            composable(
                route = DocumentDetailDestination.route,
                arguments = listOf(
                    navArgument(DocumentDetailDestination.documentIdArg) {
                        type = NavType.StringType
                    },
                    navArgument(DocumentDetailDestination.pageNumberArg) {
                        type = NavType.IntType
                        defaultValue = 0
                    }
                )
            ) { backStackEntry ->
                val documentId = backStackEntry.arguments
                    ?.getString(DocumentDetailDestination.documentIdArg)
                    .orEmpty()
                val pageNumber = backStackEntry.arguments
                    ?.getInt(DocumentDetailDestination.pageNumberArg) ?: 0
                DocumentDetailScreen(
                    documentId = documentId,
                    pageNumber = pageNumber,
                    onNavigateBack = { navController.popBackStack() },
                    onReplaceDocument = {
                        navController.getBackStackEntry(NavDestination.Vault.route)
                            .savedStateHandle["replace_capture"] = true
                        navController.popBackStack()
                    },
                    onAskAboutDocument = { docId, docName ->
                        navController.navigate(
                            NavDestination.Ask.route + "?document_id=${Uri.encode(docId)}&document_name=${Uri.encode(docName)}"
                        ) {
                            launchSingleTop = true
                        }
                    }
                )
            }
            composable(
                route = NavDestination.Ask.route + "?document_id={document_id}&document_name={document_name}",
                arguments = listOf(
                    navArgument("document_id") { nullable = true; defaultValue = null },
                    navArgument("document_name") { nullable = true; defaultValue = null },
                )
            ) { backStackEntry ->
                // Optional scoped document args from "Ask about this document" CTA (D-03)
                val documentId = backStackEntry.arguments?.getString("document_id")
                val documentName = backStackEntry.arguments?.getString("document_name")
                AskScreen(
                    onNavigateToDocumentDetail = { docId, pageNumber ->
                        navController.navigate(
                            DocumentDetailDestination.createRoute(docId, pageNumber)
                        )
                    },
                    onNavigateToVaultCapture = {
                        navController.navigate(NavDestination.Vault.route) {
                            launchSingleTop = true
                        }
                    },
                )
            }
            composable(NavDestination.Profile.route) {
                ProfileScreen()
            }
            composable(
                route = UploadConfirmationDestination.route,
                arguments = listOf(
                    navArgument(UploadConfirmationDestination.sourceUriArg) {
                        type = NavType.StringType
                    },
                    navArgument(UploadConfirmationDestination.hintCategoryArg) {
                        type = NavType.StringType
                        defaultValue = ""
                    }
                )
            ) { backStackEntry ->
                val sourceUri = Uri.parse(
                    backStackEntry.arguments?.getString(
                        UploadConfirmationDestination.sourceUriArg
                    ).orEmpty()
                )
                val hintCategory = backStackEntry.arguments
                    ?.getString(UploadConfirmationDestination.hintCategoryArg)
                    ?.takeIf { it.isNotBlank() }

                UploadConfirmationScreen(
                    sourceUri = sourceUri,
                    hintCategory = hintCategory,
                    onConfirmed = {
                        navController.getBackStackEntry(NavDestination.Vault.route)
                            .savedStateHandle["vault_refresh_after_upload"] =
                            System.currentTimeMillis()
                        navController.popBackStack(
                            route = NavDestination.Vault.route,
                            inclusive = false
                        )
                    },
                    onCanceled = {
                        navController.popBackStack(
                            route = NavDestination.Vault.route,
                            inclusive = false
                        )
                    }
                )
            }
        }
    }
}

private object AuthRoute {
    const val Privacy = "auth_privacy"
    const val SignUp = "auth_signup"
    const val SignIn = "auth_signin"
    const val PasswordReset = "auth_reset?email={email}"
    fun passwordReset(email: String) = "auth_reset?email=${Uri.encode(email)}"
}

/**
 * Onboarding/auth graph shown while [SessionState.Unauthenticated].
 *
 * Screens emit Firebase sign-in/sign-up success; the resulting auth-state change
 * is picked up by [SessionViewModel], which swaps this graph for the readiness
 * gate. `onNavigateToHome` is therefore a no-op — the state drives the swap.
 */
@Composable
private fun AuthNavHost() {
    val navController = rememberNavController()
    NavHost(
        navController = navController,
        startDestination = AuthRoute.Privacy,
        modifier = Modifier.fillMaxSize(),
    ) {
        composable(AuthRoute.Privacy) {
            PrivacyDisclosureScreen(
                onNavigateToSignUp = {
                    navController.navigate(AuthRoute.SignUp) { launchSingleTop = true }
                },
            )
        }
        composable(AuthRoute.SignUp) {
            SignUpScreen(
                onBack = { navController.popBackStack() },
                onNavigateToSignIn = {
                    navController.navigate(AuthRoute.SignIn) { launchSingleTop = true }
                },
                onNavigateToHome = {},
            )
        }
        composable(AuthRoute.SignIn) {
            SignInScreen(
                onBack = { navController.popBackStack() },
                onNavigateToSignUp = {
                    navController.navigate(AuthRoute.SignUp) { launchSingleTop = true }
                },
                onNavigateToHome = {},
                onNavigateToPasswordReset = { email ->
                    navController.navigate(AuthRoute.passwordReset(email))
                },
            )
        }
        composable(
            route = AuthRoute.PasswordReset,
            arguments = listOf(navArgument("email") { nullable = true; defaultValue = null }),
        ) { backStackEntry ->
            PasswordResetScreen(
                email = backStackEntry.arguments?.getString("email").orEmpty(),
                onBackToSignIn = { navController.popBackStack() },
            )
        }
    }
}

@Composable
private fun LoadingScreen() {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        CircularProgressIndicator()
    }
}

@Composable
private fun SyncErrorScreen(onRetry: () -> Unit) {
    Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
        Column(
            modifier = Modifier.padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text(text = "Couldn't finish setting up your account.")
            Spacer(Modifier.height(8.dp))
            Text(text = "Check your connection and try again.")
            Spacer(Modifier.height(24.dp))
            Button(onClick = onRetry) { Text(text = "Try again") }
        }
    }
}

private fun Intent?.ozerlyDeepLink(): Uri? =
    this?.data?.takeIf { action == Intent.ACTION_VIEW && it.scheme == "ozerly" }
