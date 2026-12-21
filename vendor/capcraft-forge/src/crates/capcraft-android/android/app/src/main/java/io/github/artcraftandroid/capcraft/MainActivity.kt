package io.github.artcraftandroid.capcraft

import androidx.compose.ui.unit.dp
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.TextButton
import androidx.compose.ui.platform.LocalContext
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.core.content.IntentCompat
import io.github.artcraftandroid.capcraft.engine.userMessage
import io.github.artcraftandroid.capcraft.ui.CapCraftTheme
import io.github.artcraftandroid.capcraft.ui.Palette
import io.github.artcraftandroid.capcraft.ui.Type
import io.github.artcraftandroid.capcraft.ui.editor.EditorScreen
import io.github.artcraftandroid.capcraft.ui.home.HomeScreen

/** Where the app is. */
sealed interface Screen {
    data object Home : Screen
    /** The editor on a project; [incoming] are files to add to its main track first. */
    data class Editor(val path: String, val incoming: List<Uri> = emptyList(), val then: String? = null) : Screen
}

class MainActivity : ComponentActivity() {
    /** Files shared to the app while it runs, for the home screen to turn into a project. */
    private val shared = mutableStateOf<List<Uri>>(emptyList())

    /** What a button of the widget asked to start. */
    private val start = mutableStateOf<String?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.BLACK),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.BLACK),
        )
        super.onCreate(savedInstanceState)
        shared.value = sharedUris(intent)
        if (savedInstanceState == null) start.value = intent?.getStringExtra(io.github.artcraftandroid.capcraft.engine.StartWidget.START)
        val app = application as CapCraftApplication
        setContent {
            CapCraftTheme {
                var ready by remember { mutableStateOf<Result<Unit>?>(null) }
                LaunchedEffect(Unit) { ready = app.engine.await() }
                when (val r = ready) {
                    null -> Loading()
                    else -> r.fold(
                        onSuccess = { App(shared.value, { shared.value = emptyList() }, start.value) { start.value = null } },
                        onFailure = { Failed(it.userMessage) },
                    )
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        shared.value = sharedUris(intent)
        start.value = intent.getStringExtra(io.github.artcraftandroid.capcraft.engine.StartWidget.START)
    }

    private fun sharedUris(intent: Intent?): List<Uri> {
        intent ?: return emptyList()
        return when (intent.action) {
            Intent.ACTION_SEND -> listOfNotNull(IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java))
            Intent.ACTION_VIEW, Intent.ACTION_EDIT -> listOfNotNull(intent.data)
            Intent.ACTION_SEND_MULTIPLE ->
                IntentCompat.getParcelableArrayListExtra(intent, Intent.EXTRA_STREAM, Uri::class.java).orEmpty()
            else -> emptyList()
        }
    }
}

@Composable
private fun App(shared: List<Uri>, consumeShared: () -> Unit, start: String?, consumeStart: () -> Unit) {
    var screen by remember { mutableStateOf<Screen>(Screen.Home) }
    Box(Modifier.fillMaxSize()) {
        CrashReportDialog()
        when (val s = screen) {
            Screen.Home -> HomeScreen(
                shared = shared,
                consumeShared = consumeShared,
                start = start,
                consumeStart = consumeStart,
                open = { path, incoming, then -> screen = Screen.Editor(path, incoming, then) },
            )
            is Screen.Editor -> EditorScreen(
                path = s.path,
                incoming = s.incoming,
                then = s.then,
                close = { screen = Screen.Home },
            )
        }
        io.github.artcraftandroid.capcraft.ui.common.MediaPickerHost()
    }
}

@Composable
private fun Loading() {
    Box(Modifier.fillMaxSize().background(Palette.Black), contentAlignment = Alignment.Center) {
        CircularProgressIndicator(color = Palette.Accent)
    }
}

@Composable
private fun Failed(message: String) {
    Box(Modifier.fillMaxSize().background(Palette.Black), contentAlignment = Alignment.Center) {
        Text("The editor could not start: $message", style = Type.Body)
    }
}

/** The last crash, offered once: copy it, report it on GitHub, or let it go. */
@Composable
private fun CrashReportDialog() {
    val context = LocalContext.current
    var report by remember { mutableStateOf(CrashReport.pending(context)) }
    val text = report ?: return
    fun close() {
        CrashReport.dismiss(context)
        report = null
    }
    androidx.compose.material3.AlertDialog(
        onDismissRequest = ::close,
        title = { Text("CapCraft Forge closed unexpectedly") },
        text = {
            Column {
                Text("This is what went wrong. Copy it into a report so it can be fixed; check it first, as it may name a file you were editing.")
                Text(
                    text,
                    style = io.github.artcraftandroid.capcraft.ui.Type.Small,
                    modifier = Modifier.padding(top = 12.dp).heightIn(max = 220.dp).verticalScroll(rememberScrollState()),
                )
            }
        },
        confirmButton = {
            TextButton({
                val clipboard = context.getSystemService(android.content.ClipboardManager::class.java)
                clipboard?.setPrimaryClip(android.content.ClipData.newPlainText("CapCraft Forge crash", text))
                runCatching {
                    context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/android-forge/capcraft-forge/discussions/new?category=q-a")))
                }
                close()
            }) { Text("Copy and report") }
        },
        dismissButton = { TextButton(::close) { Text("Dismiss") } },
    )
}
