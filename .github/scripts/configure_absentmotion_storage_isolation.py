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
    new_ai = 'val ai = context.getExternalFilesDir(null)?.resolve("ai")'
    if old_ai in backup_source:
        if backup_source.count(old_ai) != 2:
            raise SystemExit("Expected the two AM AI backup roots in BackupUi.kt.")
        backup_source = backup_source.replace(old_ai, new_ai)
        backup_ui.write_text(backup_source, encoding="utf-8")
    else:
        # The broad storage sweep may already have rewritten these expressions
        # to the shared AM helper before this targeted backup-path check runs.
        helper_ai = 'app.absentmotion.library.amExternalFilesDir(context)?.resolve("ai")'
        if backup_source.count(new_ai) + backup_source.count(helper_ai) != 2:
            raise SystemExit("AM AI backup paths are not consistently namespaced.")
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
    linked_media_path = root / "android/src/main/kotlin/app/absentmotion/platform/LinkedMediaTrees.kt"
    linked_media_source = linked_media_path.read_text(encoding="utf-8")
    linked_meta_legacy = 'java.io.File(context.noBackupFilesDir, "linked-media-meta.txt")'
    linked_meta_isolated = 'java.io.File(app.absentmotion.library.amNoBackupFilesDir(context), "linked-media-meta.txt")'
    if linked_meta_isolated not in linked_media_source:
        linked_media_source = replace_once(
            linked_media_source,
            linked_meta_legacy,
            'java.io.File(app.absentmotion.library.amNoBackupFilesDir(context), "linked-media-meta.txt")',
            "linked media metadata",
        )
        linked_media_path.write_text(linked_media_source, encoding="utf-8")
    patch(root, "android/src/main/kotlin/app/absentmotion/MainActivity.kt", [
        ('getExternalFilesDir(null)?.resolve("ai")',
         'app.absentmotion.library.amExternalFilesDir(this)?.resolve("ai")',
         "MainActivity AI external root"),
    ])
    patch(root, "android/src/main/kotlin/app/absentmotion/export/ExportStore.kt", [
        ('File(app.noBackupFilesDir, "export-pending.txt")',
         'File(app.noBackupFilesDir, "ae_am-export-pending.txt")',
         "MediaStore pending export journal"),
        ('File(appContext.noBackupFilesDir, "export-pending.txt")',
         'File(appContext.noBackupFilesDir, "ae_am-export-pending.txt")',
         "SAF pending export journal"),
    ])
    patch(root, "shared/kotlin/app/absentmotion/editor/PreviewCache.kt", [
        ('val folder = app.cacheDir',
         'val folder = java.io.File(app.cacheDir, "ae_am/preview").apply { mkdirs() }',
         "preview frame cache"),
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

    # Handle nullable/parenthesized Android Context expressions that the
    # conservative qualifier matcher intentionally does not rewrite.
    crash_logs = root / "shared/kotlin/app/absentmotion/library/CrashLogs.kt"
    crash_source = crash_logs.read_text(encoding="utf-8")
    crash_replacements = (
        ("File(app.filesDir,", "File(app.absentmotion.library.amFilesDir(app),"),
        ("RandomAccessFile(File(app.filesDir,", "RandomAccessFile(File(app.absentmotion.library.amFilesDir(app),"),
        ("(app ?: return null).filesDir", "app.absentmotion.library.amFilesDir(app ?: return null)"),
        ("File(context.filesDir,", "File(app.absentmotion.library.amFilesDir(context),"),
    )
    for old, new in crash_replacements:
        crash_source = crash_source.replace(old, new)
    # CrashLogs.kt is already in app.absentmotion.library; use the local
    # helper name because its local variable "app" shadows the root package.
    crash_source = crash_source.replace(
        "app.absentmotion.library.amFilesDir(app)", "amFilesDir(app)"
    ).replace(
        "app.absentmotion.library.amFilesDir(app ?: return null)",
        "amFilesDir(app ?: return null)"
    ).replace(
        "app.absentmotion.library.amFilesDir(context)", "amFilesDir(context)"
    )
    crash_logs.write_text(crash_source, encoding="utf-8")

    engine_thread = root / "android/src/main/kotlin/app/absentmotion/engine/EngineThread.kt"
    engine_source = engine_thread.read_text(encoding="utf-8")
    engine_source = engine_source.replace(
        "private val gpuCache = context?.cacheDir",
        "private val gpuCache = context?.let { app.absentmotion.library.amCacheDir(it) }",
    )
    engine_thread.write_text(engine_source, encoding="utf-8")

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
