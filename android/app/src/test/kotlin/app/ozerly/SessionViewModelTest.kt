package app.ozerly

import app.ozerly.core.network.ApiResponse
import app.ozerly.core.network.OzerlyApiService
import app.ozerly.core.network.UserResponse
import app.ozerly.feature.proactive.FcmTokenRegistrar
import com.google.firebase.auth.FirebaseAuth
import com.google.firebase.auth.FirebaseUser
import io.mockk.Runs
import io.mockk.coEvery
import io.mockk.coVerify
import io.mockk.every
import io.mockk.just
import io.mockk.mockk
import io.mockk.slot
import io.mockk.verify
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Before
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class SessionViewModelTest {

    private val dispatcher = StandardTestDispatcher()
    private lateinit var auth: FirebaseAuth
    private lateinit var api: OzerlyApiService
    private lateinit var registrar: FcmTokenRegistrar
    private val listenerSlot = slot<FirebaseAuth.AuthStateListener>()

    @Before
    fun setUp() {
        Dispatchers.setMain(dispatcher)
        auth = mockk(relaxed = true)
        api = mockk()
        registrar = mockk(relaxed = true)
        every { auth.addAuthStateListener(capture(listenerSlot)) } just Runs
        every { auth.removeAuthStateListener(any()) } just Runs
    }

    @After
    fun tearDown() {
        Dispatchers.resetMain()
    }

    private fun build(): SessionViewModel = SessionViewModel(api, registrar, auth)

    private fun fireAuth(user: FirebaseUser?) {
        every { auth.currentUser } returns user
        listenerSlot.captured.onAuthStateChanged(auth)
    }

    private fun emailUser(uid: String = "u1", email: String = "a@b.com"): FirebaseUser {
        val u = mockk<FirebaseUser>()
        every { u.isAnonymous } returns false
        every { u.uid } returns uid
        every { u.email } returns email
        return u
    }

    private fun anonUser(): FirebaseUser {
        val u = mockk<FirebaseUser>(relaxed = true)
        every { u.isAnonymous } returns true
        return u
    }

    private fun okResponse() = ApiResponse(UserResponse("u1", "a@b.com", 0), emptyMap())

    @Test
    fun `no user resolves to Unauthenticated`() {
        val vm = build()
        fireAuth(null)
        assertEquals(SessionState.Unauthenticated, vm.state.value)
    }

    @Test
    fun `anonymous user is signed out and never synced`() {
        val vm = build()
        fireAuth(anonUser())
        verify { auth.signOut() }
        coVerify(exactly = 0) { api.registerUser(any()) }
        coVerify(exactly = 0) { registrar.registerCurrentToken() }
        assertNotEquals(SessionState.Ready, vm.state.value)
    }

    @Test
    fun `email user becomes Ready and registers device exactly once`() = runTest(dispatcher) {
        coEvery { api.registerUser(any()) } returns okResponse()
        val vm = build()
        fireAuth(emailUser())
        advanceUntilIdle()
        assertEquals(SessionState.Ready, vm.state.value)
        coVerify(exactly = 1) { registrar.registerCurrentToken() }
    }

    @Test
    fun `backend sync failure yields SyncError and no device registration`() = runTest(dispatcher) {
        coEvery { api.registerUser(any()) } throws RuntimeException("boom")
        val vm = build()
        fireAuth(emailUser())
        advanceUntilIdle()
        assertEquals(SessionState.SyncError, vm.state.value)
        coVerify(exactly = 0) { registrar.registerCurrentToken() }
    }

    @Test
    fun `retry after failure re-syncs to Ready`() = runTest(dispatcher) {
        coEvery { api.registerUser(any()) } throws RuntimeException("boom")
        val vm = build()
        fireAuth(emailUser())
        advanceUntilIdle()
        assertEquals(SessionState.SyncError, vm.state.value)

        coEvery { api.registerUser(any()) } returns okResponse()
        every { auth.currentUser } returns emailUser()
        vm.retrySync()
        advanceUntilIdle()
        assertEquals(SessionState.Ready, vm.state.value)
        coVerify(exactly = 1) { registrar.registerCurrentToken() }
    }
}
