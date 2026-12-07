package com.strasserco.printrelay

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.strasserco.printrelay.data.Api
import com.strasserco.printrelay.data.ApiException
import com.strasserco.printrelay.data.Job
import com.strasserco.printrelay.data.Printer
import com.strasserco.printrelay.data.Store
import com.strasserco.printrelay.data.User
import com.strasserco.printrelay.share.DirectShare

class PrintRelayApp : Application() {
    lateinit var store: Store
        private set
    lateinit var api: Api
        private set
    lateinit var state: AppState
        private set

    override fun onCreate() {
        super.onCreate()
        instance = this
        store = Store(this)
        api = Api(store)
        state = AppState(this)
    }

    companion object {
        lateinit var instance: PrintRelayApp
            private set
    }
}

enum class Tab { PRINTERS, PRINT, JOBS, SETTINGS }

/** App-wide UI state (lives in the Application, so it survives rotation and is shared with the share sheet). */
class AppState(private val app: PrintRelayApp) {
    private val store get() = app.store
    private val api get() = app.api

    var signedIn by mutableStateOf(app.store.signedIn)
    var user by mutableStateOf<User?>(app.store.user)
    var printers by mutableStateOf(app.store.cachedPrinters)
    var jobs by mutableStateOf<List<Job>>(emptyList())
    var jobsEveryone by mutableStateOf(false)
    var tab by mutableStateOf(Tab.PRINTERS)
    var selectedPrinterId by mutableStateOf(app.store.lastPrinterId)
    var loading by mutableStateOf(false)
    var error by mutableStateOf<String?>(null)

    val server: String get() = store.server ?: ""
    val selectedPrinter: Printer?
        get() = printers.firstOrNull { it.id == selectedPrinterId }
            ?: printers.firstOrNull { it.isDefault } ?: printers.firstOrNull { it.online }
    val activeJobs: Int get() = jobs.count { it.isActive }

    fun didSignIn(u: User) {
        user = u
        signedIn = true
        tab = Tab.PRINTERS
        error = null
    }

    suspend fun signOut() {
        api.signOut()
        DirectShare.clear(app)
        signedIn = false
        user = null
        printers = emptyList()
        jobs = emptyList()
    }

    suspend fun refreshPrinters() {
        if (!signedIn) return
        loading = true
        try {
            printers = api.printers()
            if (user == null) user = runCatching { api.me() }.getOrNull()
            DirectShare.publish(app, printers, store.lastPrinterId)
            error = null
        } catch (e: ApiException) {
            if (e.status == 401) {
                store.clearSession()
                signedIn = false
                error = "You were signed out. Sign in again."
            } else error = e.message
        } catch (e: Exception) {
            error = "Can't reach the server (${e.javaClass.simpleName})"
        } finally {
            loading = false
        }
    }

    suspend fun refreshJobs() {
        if (!signedIn) return
        runCatching { api.jobs(everyone = jobsEveryone && (user?.isAdmin == true)) }.onSuccess { jobs = it }
    }

    suspend fun makeDefault(p: Printer) {
        runCatching { api.makeDefault(p) }.onFailure { error = it.message }
        refreshPrinters()
    }
}
