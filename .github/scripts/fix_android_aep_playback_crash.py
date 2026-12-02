#!/usr/bin/env python3
"""Bound Android preview frame bursts that can OOM-kill playback of imported AEP projects.

Desktop preview scheduling is unchanged. This is a per-frame-worker/GPU-preview-cache
scheduling guard, not an application-wide memory limit and not an export quality cap.
"""
from __future__ import annotations

import os
from pathlib import Path


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one exact anchor, found {count}")
    return source.replace(old, new, 1)


def main() -> None:
    root = Path(os.environ["EFFECTCRAFT_DIR"]).resolve()
    frames_path = root / "crates/ui-egui/src/frames.rs"
    tests_path = root / "crates/ui-egui/src/frames/tests.rs"
    prefetch_path = root / "crates/ui-egui/src/app/prefetch.rs"
    cache_prefs_path = root / "crates/engine/src/settings/prefs/queries.rs"
    for path in (frames_path, tests_path, prefetch_path, cache_prefs_path):
        if not path.is_file():
            raise SystemExit(f"Required Android preview source is missing: {path}")

    frames = frames_path.read_text(encoding="utf-8")
    tests = tests_path.read_text(encoding="utf-8")
    prefetch = prefetch_path.read_text(encoding="utf-8")
    cache_prefs = cache_prefs_path.read_text(encoding="utf-8")

    marker = "EFFECTCRAFT_ANDROID_AEP_PLAYBACK_RESOURCE_GUARD_V1"
    if marker not in frames:
        budget_old = "const GPU_BUDGET: usize = 1 << 30;"
        for declaration in (
            "const MIN_GPU_BUDGET: usize = 64 << 20;",
            "const GPU_PRESSURE_COOLDOWN: std::time::Duration = std::time::Duration::from_secs(5);",
            "const GPU_RECOVERY_INTERVAL: std::time::Duration = std::time::Duration::from_secs(30);",
        ):
            if frames.count(declaration) != 1:
                raise SystemExit(f"Expected exactly one upstream GPU recovery declaration: {declaration}")
        budget_new = """// EFFECTCRAFT_ANDROID_AEP_PLAYBACK_RESOURCE_GUARD_V1
// Ae remains usable below 10 GB. Ten decimal GB of physical RAM unlocks the
// full-performance tier; lower-RAM phones use a constrained, stable preview tier.
const ANDROID_FULL_RAM_THRESHOLD_BYTES: u64 = 10_000_000_000;
const ANDROID_LIMITED_FRAME_CACHE_BUDGET: usize = 768 << 20;
const ANDROID_FULL_FRAME_CACHE_BUDGET: usize = 2 << 30;
const ANDROID_LIMITED_GPU_BUDGET: usize = 512 << 20;
const ANDROID_FULL_GPU_BUDGET: usize = 1 << 30;
const DESKTOP_GPU_BUDGET: usize = 1 << 30;
const GPU_BUDGET: usize = DESKTOP_GPU_BUDGET;

static ANDROID_FULL_RAM_PROFILE: std::sync::OnceLock<bool> = std::sync::OnceLock::new();

fn effectcraft_android_total_ram_bytes() -> Option<u64> {
    if !cfg!(target_os = "android") {
        return Some(u64::MAX);
    }
    let meminfo = std::fs::read_to_string("/proc/meminfo").ok()?;
    let total_kb = meminfo.lines()
        .find(|line| line.starts_with("MemTotal:"))?
        .split_whitespace()
        .nth(1)?
        .parse::<u64>()
        .ok()?;
    total_kb.checked_mul(1024)
}

fn effectcraft_android_full_ram_profile_for(total_ram_bytes: Option<u64>, android: bool) -> bool {
    !android || total_ram_bytes.is_some_and(|bytes| bytes >= ANDROID_FULL_RAM_THRESHOLD_BYTES)
}

pub(crate) fn effectcraft_android_full_ram_profile() -> bool {
    if !cfg!(target_os = "android") {
        return true;
    }
    *ANDROID_FULL_RAM_PROFILE.get_or_init(|| {
        effectcraft_android_full_ram_profile_for(effectcraft_android_total_ram_bytes(), true)
    })
}

fn effectcraft_preview_frame_cache_budget_for_profile(requested: usize, android: bool, full: bool) -> usize {
    if !android {
        requested
    } else if full {
        requested.min(ANDROID_FULL_FRAME_CACHE_BUDGET)
    } else {
        requested.min(ANDROID_LIMITED_FRAME_CACHE_BUDGET)
    }
}

fn effectcraft_preview_frame_cache_budget(requested: usize, android: bool) -> usize {
    effectcraft_preview_frame_cache_budget_for_profile(
        requested, android, effectcraft_android_full_ram_profile()
    )
}

fn effectcraft_preview_gpu_budget_for_profile(android: bool, full: bool) -> usize {
    if !android {
        DESKTOP_GPU_BUDGET
    } else if full {
        ANDROID_FULL_GPU_BUDGET
    } else {
        ANDROID_LIMITED_GPU_BUDGET
    }
}

fn effectcraft_preview_gpu_budget(android: bool) -> usize {
    effectcraft_preview_gpu_budget_for_profile(android, effectcraft_android_full_ram_profile())
}

// Imported AEP timelines can trigger many expensive frame decodes/composites at once.
// Below 10 GB Android uses one worker; at 10 GB+ it restores the normal 2..16 pool.
// Desktop scheduling is unchanged.
fn effectcraft_preview_worker_threads_for_profile(reported: Option<usize>, android: bool, full: bool) -> usize {
    if android && !full {
        1
    } else {
        reported.unwrap_or(4).clamp(2, 16)
    }
}

fn effectcraft_preview_worker_threads(reported: Option<usize>, android: bool) -> usize {
    effectcraft_preview_worker_threads_for_profile(
        reported, android, effectcraft_android_full_ram_profile()
    )
}"""
        frames = replace_once(frames, budget_old, budget_new, "Android GPU preview budget")

        threads_old = "let threads = std::thread::available_parallelism().map(|n| n.get()).unwrap_or(4).clamp(2, 16);"
        threads_new = """let reported_threads = std::thread::available_parallelism().map(|n| n.get()).ok();
        let threads = effectcraft_preview_worker_threads(reported_threads, cfg!(target_os = "android"));"""
        frames = replace_once(frames, threads_old, threads_new, "Android preview worker count")

        # Keep the RAM preview cache and GPU-texture cache independently bounded on Android.
        init_old = "budget: 3 << 30, gpu_budget: GPU_BUDGET,"
        init_full = "budget: RAM_PREVIEW_DEFAULT_BUDGET, gpu_budget: GPU_BUDGET,"
        init_new = "budget: effectcraft_preview_frame_cache_budget(RAM_PREVIEW_DEFAULT_BUDGET, cfg!(target_os = \"android\")), gpu_budget: effectcraft_preview_gpu_budget(cfg!(target_os = \"android\")),"
        if frames.count(init_full) == 1:
            frames = frames.replace(init_full, init_new, 1)
        elif frames.count(init_old) == 1:
            frames = frames.replace(init_old, init_new, 1)
        else:
            raise SystemExit("Could not uniquely locate Frames::default preview-cache initialization.")
        frames = frames.replace("c.budget = bytes;", "c.budget = effectcraft_preview_frame_cache_budget(bytes, cfg!(target_os = \"android\"));")
        frames = frames.replace("c.gpu_budget = GPU_BUDGET;", "c.gpu_budget = effectcraft_preview_gpu_budget(cfg!(target_os = \"android\"));")
        frames = frames.replace(".min(GPU_BUDGET);", ".min(effectcraft_preview_gpu_budget(cfg!(target_os = \"android\")));")
        frames = frames.replace('/// Bytes of GPU frames to keep at most ([`GPU_BUDGET`]).', '/// Bytes of GPU frames to keep at most (platform-specific preview budget).')
        if any(token in frames for token in ('budget: 3 << 30, gpu_budget: GPU_BUDGET,', 'c.budget = bytes;', 'c.gpu_budget = GPU_BUDGET;', '.min(GPU_BUDGET)')):
            raise SystemExit("A stale preview-cache budget reference remains after Android budget conversion.")
        if "effectcraft_preview_frame_cache_budget(RAM_PREVIEW_DEFAULT_BUDGET, cfg!(target_os = \"android\"))" not in frames:
            raise SystemExit("Android RAM preview cache budget was not applied at cache initialization.")
        if "effectcraft_preview_frame_cache_budget(bytes, cfg!(target_os = \"android\"))" not in frames:
            raise SystemExit("Android RAM preview cache cap is not applied when Settings changes the budget.")
        if "effectcraft_preview_gpu_budget(cfg!(target_os = \"android\"))" not in frames:
            raise SystemExit("Android GPU preview budget was not applied at cache initialization.")
        frames_path.write_text(frames, encoding="utf-8")

    cache_prefs_marker = "EFFECTCRAFT_ANDROID_RAM_RESERVATION_CAP_V1"
    if cache_prefs_marker not in cache_prefs:
        old_reserved = "            let reserved = (self.memory.ram_reserved_gb as u64) << 30;"
        new_reserved = """            // EFFECTCRAFT_ANDROID_RAM_RESERVATION_CAP_V1
            // A desktop-style 6 GiB reserve can consume the whole reported RAM on a phone,
            // collapsing every cache to its 64 MiB floor. On Android keep at least 25% of
            // physical RAM reserved for the OS and other apps, while respecting lower user values.
            let configured_reserved = (self.memory.ram_reserved_gb as u64) << 30;
            let reserved = if cfg!(target_os = "android") {
                configured_reserved.min(mem.total.saturating_mul(3) / 4)
            } else {
                configured_reserved
            };"""
        cache_prefs = replace_once(cache_prefs, old_reserved, new_reserved, "Android RAM reservation cap")
        cache_prefs_path.write_text(cache_prefs, encoding="utf-8")

    prefetch_marker = "EFFECTCRAFT_ANDROID_AEP_PLAYBACK_PREFETCH_GUARD_V1"
    if prefetch_marker not in prefetch:
        old = """        self.frames.parallelism()
    }
}"""
        new = """        // EFFECTCRAFT_ANDROID_AEP_PLAYBACK_PREFETCH_GUARD_V1
        // Lower-RAM Android uses one prefetch worker; 10 GB+ restores normal parallelism.
        let workers = self.frames.parallelism();
        if cfg!(target_os = "android") && !crate::frames::effectcraft_android_full_ram_profile() {
            workers.min(1).max(1)
        } else {
            workers
        }
    }
}"""
        prefetch = replace_once(prefetch, old, new, "Android playback prefetch concurrency")
        prefetch_path.write_text(prefetch, encoding="utf-8")

    tests_marker = "fn android_aep_playback_resource_guard_is_tested()"
    if tests_marker not in tests:
        tests = tests.rstrip() + """

/// Basic Ae use remains supported below 10 GB; 10 GB+ unlocks the full profile.
#[test]
fn android_aep_playback_resource_guard_is_tested() {
    assert!(!super::effectcraft_android_full_ram_profile_for(Some(9_999_999_999), true));
    assert!(super::effectcraft_android_full_ram_profile_for(Some(10_000_000_000), true));
    assert!(super::effectcraft_android_full_ram_profile_for(Some(16_000_000_000), true));
    assert!(super::effectcraft_android_full_ram_profile_for(None, false));

    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(16), true, false), 1);
    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(8), true, false), 1);
    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(8), true, true), 8);
    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(None, true, true), 2);
    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(32), true, true), 16);
    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(8), false, false), 8);

    assert_eq!(super::effectcraft_preview_gpu_budget_for_profile(true, false), 512 << 20);
    assert_eq!(super::effectcraft_preview_gpu_budget_for_profile(true, true), 1 << 30);
    assert_eq!(super::effectcraft_preview_gpu_budget_for_profile(false, false), 1 << 30);

    assert_eq!(super::effectcraft_preview_frame_cache_budget_for_profile(2 << 30, true, false), 768 << 20);
    assert_eq!(super::effectcraft_preview_frame_cache_budget_for_profile(2 << 30, true, true), 2 << 30);
    assert_eq!(super::effectcraft_preview_frame_cache_budget_for_profile(256 << 20, true, false), 256 << 20);
    assert_eq!(super::effectcraft_preview_frame_cache_budget_for_profile(2 << 30, false, false), 2 << 30);
}
"""
        tests_path.write_text(tests, encoding="utf-8")

    final_frames = frames_path.read_text(encoding="utf-8")
    final_tests = tests_path.read_text(encoding="utf-8")
    final_prefetch = prefetch_path.read_text(encoding="utf-8")
    final_cache_prefs = cache_prefs_path.read_text(encoding="utf-8")
    required = (
        "effectcraft_preview_worker_threads(reported_threads, cfg!(target_os = \"android\"))",
        "const ANDROID_FULL_RAM_THRESHOLD_BYTES: u64 = 10_000_000_000;",
        "pub(crate) fn effectcraft_android_full_ram_profile() -> bool",
        "const ANDROID_LIMITED_FRAME_CACHE_BUDGET: usize = 768 << 20;",
        "const ANDROID_FULL_FRAME_CACHE_BUDGET: usize = 2 << 30;",
        "effectcraft_preview_frame_cache_budget(RAM_PREVIEW_DEFAULT_BUDGET, cfg!(target_os = \"android\"))",
        "effectcraft_preview_frame_cache_budget(bytes, cfg!(target_os = \"android\"))",
        "effectcraft_preview_gpu_budget(cfg!(target_os = \"android\"))",
        "effectcraft_preview_worker_threads(reported_threads, cfg!(target_os = \"android\"))",
    )
    for token in required:
        if token not in final_frames:
            raise SystemExit(f"Android preview guard is incomplete: {token}")
    if "workers.min(1).max(1)" not in final_prefetch or "effectcraft_android_full_ram_profile()" not in final_prefetch or prefetch_marker not in final_prefetch:
        raise SystemExit("Android preview prefetch is not constrained to one worker.")
    if tests_marker not in final_tests:
        raise SystemExit("Android preview scheduling regression test is missing.")
    if "EFFECTCRAFT_ANDROID_RAM_RESERVATION_CAP_V1" not in final_cache_prefs:
        raise SystemExit("Android RAM reservation cap is missing from Prefs::cache_budgets_in.")

    print("Android RAM tiers: below 10 GB remains usable with 768 MiB preview cache, 512 MiB GPU cache and one worker.")
    print("Android 10 GB+ tier: full 2 GiB preview cache, 1 GiB GPU cache and normal 2..16 worker pool.")
    print("Desktop cache, GPU budget and worker scheduling remain unchanged.")
    print("Added regression tests; export resolution/quality and application-wide memory settings are unchanged.")


if __name__ == "__main__":
    main()
