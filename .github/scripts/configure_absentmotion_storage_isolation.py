#!/usr/bin/env python3
"""Isolate AbsentMotion's files/cache from Ae after it becomes a native AAR."""
from __future__ import annotations

import os
import re
from pathlib import Path


def replace_once(source: str, old: str, new: str, label: str) -> str:
    if new in source and old not in source:
        return source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source anchor, found {count}")
    return source.replace(old, new, 1)


def patch(root: Path, relative: str, pairs: list[tuple[str, str, str]]) -> None:
    path = root / relative
    if not path.is_file():
        raise SystemExit(f"Required AbsentMotion source missing: {relative}")
    source = path.read_text(encoding="utf-8")
    for old, new, label in pairs:
        source = replace_once(source, old, new, label)
    path.write_text(source, encoding="utf-8")


def main() -> None:
    raw = os.environ.get("ABSENTMOTION_DIR")
    if not raw:
        raise SystemExit("ABSENTMOTION_DIR must point to the pinned AbsentMotion checkout.")
    root = Path(raw).resolve()
    if not (root / "LICENSE").is_file():
        raise SystemExit("AbsentMotion checkout is incomplete or missing its license.")

    helper = root / "shared/kotlin/app/absentmotion/library/AmStorage.kt"
    helper.parent.mkdir(parents=True, exist_ok=True)
    helper_text = """package app.absentmotion.library

import app.absentmotion.platform.Context
import java.io.File

/**
 * Private data roots for the embedded AM editor.
 * Ae and AM share one Android application sandbox after AAR integration;
 * every AM-owned file is kept below these roots.
 */
fun amFilesDir(context: Context): File = File(context.filesDir, "ae_am").apply { mkdirs() }

fun amCacheDir(context: Context): File = File(context.cacheDir, "ae_am").apply { mkdirs() }

fun amNoBackupFilesDir(context: Context): File = File(context.noBackupFilesDir, "ae_am").apply { mkdirs() }

fun amExternalFilesDir(context: Context): File? =
    context.getExternalFilesDir(null)?.resolve("ae_am")?.apply { mkdirs() }
"""
    if helper.exists():
        if helper.read_text(encoding="utf-8") != helper_text:
            raise SystemExit("AmStorage.kt exists with unexpected contents.")
    else:
        helper.write_text(helper_text, encoding="utf-8")

    patch(root, "shared/kotlin/app/absentmotion/library/ProjectStore.kt", [
        ('constructor(context: Context) : this(context.filesDir, proxyDropper(context.applicationContext))',
         'constructor(context: Context) : this(amFilesDir(context), proxyDropper(context.applicationContext))',
         "ProjectStore root"),
    ])
    patch(root, "shared/kotlin/app/absentmotion/library/MediaAccess.kt", [
        ('fun forApp(context: Context): MediaAccess = forPhone(context.filesDir)',
         'fun forApp(context: Context): MediaAccess = forPhone(amFilesDir(context))',
         "MediaAccess root"),
    ])
    patch(root, "shared/kotlin/app/absentmotion/library/PresetStore.kt", [
        ('File(context.filesDir, "media/preset-pictures/${asset.substringAfterLast(\'/\')}")',
         'File(amFilesDir(context), "media/preset-pictures/${asset.substringAfterLast(\'/\')}")',
         "preset picture path"),
        ('val cached = File(context.cacheDir, "presets/$key.png")',
         'val cached = File(amCacheDir(context), "presets/$key.png").also { it.parentFile?.mkdirs() }',
         "preset cache path"),
        ('constructor(context: Context) : this(File(context.filesDir, "presets"))',
         'constructor(context: Context) : this(File(amFilesDir(context), "presets"))',
         "preset store root"),
    ])
    patch(root, "shared/kotlin/app/absentmotion/library/TemplateStore.kt", [
        ('constructor(context: Context) : this(File(context.filesDir, "templates"), context.applicationContext.contentResolver)',
         'constructor(context: Context) : this(File(amFilesDir(context), "templates"), context.applicationContext.contentResolver)',
         "template store root"),
    ])
    patch(root, "shared/kotlin/app/absentmotion/tools/custom/ToolStore.kt", [
        ('constructor(context: Context) : this(File(context.filesDir, "tools"), app.absentmotion.BuildConfig.VERSION_CODE)',
         'constructor(context: Context) : this(File(app.absentmotion.library.amFilesDir(context), "tools"), app.absentmotion.BuildConfig.VERSION_CODE)',
         "custom tool store root"),
    ])
    patch(root, "shared/kotlin/app/absentmotion/fonts/FontLibrary.kt", [
        ('File(this.context.filesDir, "fonts/imported")', 'File(app.absentmotion.library.amFilesDir(this.context), "fonts/imported")', "imported font root"),
        ('File(this.context.filesDir, "fonts/google")', 'File(app.absentmotion.library.amFilesDir(this.context), "fonts/google")', "Google font root"),
        ('File(this.context.filesDir, "fonts/builtin")', 'File(app.absentmotion.library.amFilesDir(this.context), "fonts/builtin")', "bundled font root"),
        ('File(this.context.filesDir, "fonts/.unicode-maps")', 'File(app.absentmotion.library.amFilesDir(this.context), "fonts/.unicode-maps")', "font repair metadata"),
        ('File(this.context.cacheDir, "google-fonts.json")', 'File(app.absentmotion.library.amCacheDir(this.context), "google-fonts.json")', "font index cache"),
        ('File(context.cacheDir, "fonts/unicode/${hash(key)}.${file.extension}")',
         'File(app.absentmotion.library.amCacheDir(context), "fonts/unicode/${hash(key)}.${file.extension}").also { it.parentFile?.mkdirs() }',
         "Unicode font cache"),
    ])
    patch(root, "shared/kotlin/app/absentmotion/library/StorageSweep.kt", [
        ('val stamp = File(context.noBackupFilesDir, "storage-sweep")',
         'val stamp = File(amNoBackupFilesDir(context), "storage-sweep")',
         "storage sweep marker"),
        ('val external = context.getExternalFilesDir(null)',
         'val external = context.getExternalFilesDir(null)?.resolve("ae_am")',
         "external AM working root"),
        ('sweepStorage(context.filesDir, listOfNotNull(external?.resolve("ai"), external?.resolve("gif")), now)',
         'sweepStorage(amFilesDir(context), listOfNotNull(external?.resolve("ai"), external?.resolve("gif")), now)',
         "storage sweep root"),
    ])
    backup_ui = root / "shared/kotlin/app/absentmotion/ui/home/BackupUi.kt"
    backup_source = backup_ui.read_text(encoding="utf-8")
    old_ai = 'val ai = context.getExternalFilesDir(null)?.resolve("ai")'
    new_ai = 'val ai = app.absentmotion.library.amExternalFilesDir(context)?.resolve("ai")'
    # Normalize both backup entry points independently. Earlier transformations
    # may already have rewritten one of the two call sites.
    old_count = backup_source.count(old_ai)
    if old_count:
        backup_source = backup_source.replace(old_ai, new_ai)
        backup_ui.write_text(backup_source, encoding="utf-8")
    remaining_ai_roots = [
        line.strip() for line in backup_source.splitlines()
        if 'val ai = context.getExternalFilesDir(null)?.resolve(' in line
        and 'resolve("ae_am/ai")' not in line
    ]
    namespaced_ai_count = backup_source.count(new_ai)
    if remaining_ai_roots or namespaced_ai_count != 2:
        raise SystemExit(
            "AM AI backup paths are not consistently namespaced: "
            f"found {namespaced_ai_count} namespaced roots and "
            f"{len(remaining_ai_roots)} unnamespaced roots."
        )
    patch(root, "shared/kotlin/app/absentmotion/ui/home/BackupUi.kt", [
        ('Backup.files(context.filesDir, includeMedia = true, ai)',
         'Backup.files(app.absentmotion.library.amFilesDir(context), includeMedia = true, ai)',
         "WebDAV backup source"),
        ('File.createTempFile("absentmotion-backup-", ".zip", context.cacheDir)',
         'File.createTempFile("absentmotion-backup-", ".zip", app.absentmotion.library.amCacheDir(context))',
         "WebDAV temporary backup"),
        ('Backup.write(context.filesDir, output, includeMedia = true, ai)',
         'Backup.write(app.absentmotion.library.amFilesDir(context), output, includeMedia = true, ai)',
         "WebDAV backup writer"),
        ('val root = context.filesDir',
         'val root = app.absentmotion.library.amFilesDir(context)',
         "local backup root"),
        ('context.filesDir.usableSpace',
         'app.absentmotion.library.amFilesDir(context).usableSpace',
         "restore free-space check"),
        ('val external = context.getExternalFilesDir(null)',
         'val external = context.getExternalFilesDir(null)?.resolve("ae_am")',
         "restore external root"),
        ('Backup.restore(ProjectStore(context), context.filesDir, input, MediaAccess.forPhone(context.filesDir, external), external?.resolve("ai"))',
         'Backup.restore(ProjectStore(context), app.absentmotion.library.amFilesDir(context), input, MediaAccess.forPhone(app.absentmotion.library.amFilesDir(context), external), external?.resolve("ai"))',
         "restore target roots"),
        ('Backup.files(context.filesDir, includeMedia = false)',
         'Backup.files(app.absentmotion.library.amFilesDir(context), includeMedia = false)',
         "weekly backup source"),
        ('Backup.write(context.filesDir, it, includeMedia = false)',
         'Backup.write(app.absentmotion.library.amFilesDir(context), it, includeMedia = false)',
         "weekly backup writer"),
    ])
    patch(root, "android/src/main/kotlin/app/absentmotion/platform/LinkedMediaTrees.kt", [
        ('private fun metaFile(context: Context) = java.io.File(context.noBackupFilesDir, "linked-media-meta.txt")',
         'private fun metaFile(context: Context) = java.io.File(amNoBackupFilesDir(context), "linked-media-meta.txt")',
         "linked media metadata"),
    ])
    patch(root, "android/src/main/kotlin/app/absentmotion/MainActivity.kt", [
        ('getExternalFilesDir(null)?.resolve("ai")',
         'app.absentmotion.library.amExternalFilesDir(this)?.resolve("ai")',
         "MainActivity AI external root"),
    ])
    export_store = root / "android/src/main/kotlin/app/absentmotion/export/ExportStore.kt"
    export_source = export_store.read_text(encoding="utf-8")
    if "import app.absentmotion.library.amNoBackupFilesDir" not in export_source:
        export_source = replace_once(
            export_source,
            "import app.absentmotion.i18n.txt",
            "import app.absentmotion.i18n.txt\nimport app.absentmotion.library.amNoBackupFilesDir",
            "export storage helper import",
        )
        export_store.write_text(export_source, encoding="utf-8")
    patch(root, "android/src/main/kotlin/app/absentmotion/export/ExportStore.kt", [
        ('private val pending = PendingExports(File(app.noBackupFilesDir, "export-pending.txt"))',
         'private val pending = PendingExports(File(amNoBackupFilesDir(app), "export-pending.txt"))',
         "MediaStore pending export journal"),
        ('private val pending = PendingExports(File(appContext.noBackupFilesDir, "export-pending.txt"))',
         'private val pending = PendingExports(File(amNoBackupFilesDir(appContext), "export-pending.txt"))',
         "SAF pending export journal"),
    ])
    patch(root, "shared/kotlin/app/absentmotion/editor/PreviewCache.kt", [
        ('val folder = app.cacheDir',
         'val folder = java.io.File(app.absentmotion.library.amCacheDir(app), "preview").apply { mkdirs() }',
         "preview frame cache"),
        # On the second run the generic storage sweep has already rewritten
        # app.cacheDir; normalize that intermediate form to the dedicated preview subdirectory.
        ('val folder = app.absentmotion.library.amCacheDir(app)',
         'val folder = java.io.File(app.absentmotion.library.amCacheDir(app), "preview").apply { mkdirs() }',
         "preview frame cache after storage sweep"),
    ])
    # Crash diagnostics use nullable and shadowed Context references that the
    # generic path-expression sweep cannot safely rewrite.
    patch(root, "shared/kotlin/app/absentmotion/library/CrashLogs.kt", [
        ('folder = File(app.filesDir, "crashlogs")', 'folder = File(amFilesDir(app), "crashlogs")', "crash log folder"),
        ('File(app.filesDir, "crash-state")', 'File(amFilesDir(app), "crash-state")', "crash state mapping"),
        ('android.os.StatFs(app.filesDir.path)', 'android.os.StatFs(amFilesDir(app).path)', "crash storage measurement"),
        ('File((app ?: return null).filesDir, "crash-state")', 'File(amFilesDir(app ?: return null), "crash-state")', "previous crash state"),
        ('fun list(context: Context): List<CrashEntry> = crashEntries(File(context.filesDir, "crashlogs"))',
         'fun list(context: Context): List<CrashEntry> = crashEntries(File(amFilesDir(context), "crashlogs"))',
         "crash log listing root"),
        ('crashEntries(File(context.filesDir, "crashlogs")).forEach { it.file.delete() }',
         'crashEntries(File(amFilesDir(context), "crashlogs")).forEach { it.file.delete() }',
         "crash log clear root"),
        ('val dir = File(app.filesDir, "crashlogs")',
         'val dir = File(amFilesDir(app), "crashlogs")',
         "crash collection root"),
    ])
    patch(root, "android/src/main/kotlin/app/absentmotion/engine/EngineThread.kt", [
        ('private val gpuCache = context?.cacheDir',
         'private val gpuCache = context?.let { app.absentmotion.library.amCacheDir(it) }',
         "AM GPU cache root"),
    ])

    # Sweep every remaining Kotlin source path expression, not just the first
    # audited set, so newly discovered stores cannot silently share Ae folders.
    source_dirs = (
        root / "shared/kotlin",
        root / "android/src/main/kotlin",
        root / "android/src/foss/kotlin",
        root / "android/src/debug/kotlin",
        root / "android/src/release/kotlin",
    )
    files = [
        path for directory in source_dirs for path in directory.rglob("*.kt")
        if path.name != "AmStorage.kt"
        and not any(part in {"test", "androidTest", "build"} for part in path.parts)
    ]
    qualifier = r'((?:this@[A-Za-z_][A-Za-z0-9_]*|(?:this\.)?[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*))'
    path_patterns = (
        (re.compile(qualifier + r'\.filesDir\b'), "amFilesDir"),
        (re.compile(qualifier + r'\.cacheDir\b'), "amCacheDir"),
        (re.compile(qualifier + r'\.noBackupFilesDir\b'), "amNoBackupFilesDir"),
        (re.compile(qualifier + r'\.getExternalFilesDir\(null\)(?!\?\.resolve\("ae_am"\))'), "amExternalFilesDir"),
    )
    for path in files:
        source = path.read_text(encoding="utf-8")
        updated = source
        for pattern, helper_name in path_patterns:
            updated = pattern.sub(
                lambda match, h=helper_name: f"app.absentmotion.library.{h}({match.group(1)})",
                updated,
            )
        # FileProvider authorities are app-global after AAR merging. Keep AM's
        # provider distinct from both Ae and CapCraft.
        updated = re.sub(
            r'(\$\{[^}]+\}|\$[A-Za-z_][A-Za-z0-9_]*)\.files(?=["\'])',
            lambda match: match.group(0)[:-6] + ".am.files",
            updated,
        )
        if updated != source:
            path.write_text(updated, encoding="utf-8")

    # A final production-source assertion guarantees no direct host roots remain.
    unresolved: list[str] = []
    for path in files:
        source = path.read_text(encoding="utf-8")
        for token in (".filesDir", ".cacheDir", ".noBackupFilesDir"):
            if token in source:
                unresolved.append(f"{path.relative_to(root)} still contains {token}")
        if re.search(r'\.getExternalFilesDir\(null\)(?!\?\.resolve\("ae_am"\))', source):
            unresolved.append(f"{path.relative_to(root)} still uses an unisolated external files root")
        if re.search(r'(?<![A-Za-z0-9_.])getExternalFilesDir\(null\)(?!\?\.resolve\("ae_am"\))', source):
            unresolved.append(f"{path.relative_to(root)} still uses an unqualified external files root")
    if unresolved:
        raise SystemExit("Unisolated AM storage roots remain:\n" + "\n".join(unresolved[:50]))

    print("Isolated all AM files/cache/external-files roots under ae_am/.")


if __name__ == "__main__":
    main()
