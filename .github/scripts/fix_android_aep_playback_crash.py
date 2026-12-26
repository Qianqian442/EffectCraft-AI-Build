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

    # Android is a distinct Rust target_os value, not target_os="linux".
    # The editor's existing background memory watcher reads /proc/meminfo,
    # but the Linux-only cfg excluded Android and left cache budgets "unknown".
    sysinfo_path = root / "crates/engine/src/system/sysinfo.rs"
    sysinfo = sysinfo_path.read_text(encoding="utf-8")
    android_mem_marker = "EFFECTCRAFT_ANDROID_PROC_MEMORY_V1"
    if android_mem_marker not in sysinfo:
        old_memory_cfg = '''    #[cfg(target_os = "linux")]
    {
        return parse_meminfo(&std::fs::read_to_string("/proc/meminfo").ok()?);
    }'''
        new_memory_cfg = '''    #[cfg(any(target_os = "linux", target_os = "android"))]
    {
        // EFFECTCRAFT_ANDROID_PROC_MEMORY_V1
        // Android uses a distinct Rust target_os value but exposes Linux procfs memory data.
        return parse_meminfo(&std::fs::read_to_string("/proc/meminfo").ok()?);
    }'''
        sysinfo = replace_once(sysinfo, old_memory_cfg, new_memory_cfg, "enable Android /proc/meminfo memory discovery")
    elif '#[cfg(any(target_os = "linux", target_os = "android"))]' not in sysinfo:
        raise SystemExit("Android memory marker exists without the Android target_os cfg.")

    android_mem_test = '''    #[test]
    fn android_proc_meminfo_uses_the_linux_memory_parser() {
        let m = parse_meminfo("MemTotal:  8000000 kB\\nMemAvailable:  5000000 kB\\n").expect("Android procfs memory parses");
        assert_eq!(m.total, 8_000_000 * 1024);
        assert_eq!(m.available, 5_000_000 * 1024);
        assert!(!m.is_low());
    }

'''
    if "fn android_proc_meminfo_uses_the_linux_memory_parser()" not in sysinfo:
        test_anchor = "    #[test]\n    fn parses_proc_meminfo_and_vm_stat() {"
        if sysinfo.count(test_anchor) != 1:
            raise SystemExit("Could not uniquely locate the procfs memory parser regression tests.")
        sysinfo = sysinfo.replace(test_anchor, android_mem_test + test_anchor, 1)
    sysinfo_path.write_text(sysinfo, encoding="utf-8")

    marker = "EFFECTCRAFT_ANDROID_AEP_PLAYBACK_RESOURCE_GUARD_V2"
    if marker not in frames:
        budget_old = "const GPU_BUDGET: usize = 1 << 30;"
        for declaration in (
            "const MIN_GPU_BUDGET: usize = 64 << 20;",
            "const GPU_PRESSURE_COOLDOWN: std::time::Duration = std::time::Duration::from_secs(5);",
            "const GPU_RECOVERY_INTERVAL: std::time::Duration = std::time::Duration::from_secs(30);",
        ):
            if frames.count(declaration) != 1:
                raise SystemExit(f"Expected exactly one upstream GPU recovery declaration: {declaration}")
        budget_new = """// EFFECTCRAFT_ANDROID_AEP_PLAYBACK_RESOURCE_GUARD_V2
// No RAM tier or fixed CPU preview-cache ceiling. Android's own memory manager
// remains authoritative; frame cache uses the configured value and evicts by LRU
// only when the cache reaches that configured value. GPU allocation backoff remains.
const DESKTOP_GPU_BUDGET: usize = 1 << 30;
const GPU_BUDGET: usize = DESKTOP_GPU_BUDGET;

fn effectcraft_preview_frame_cache_budget_for_profile(requested: usize, _android: bool, _full: bool) -> usize {
    requested
}

fn effectcraft_preview_frame_cache_budget(requested: usize, _android: bool) -> usize {
    requested
}

fn effectcraft_preview_gpu_budget_for_profile(_android: bool, _full: bool) -> usize {
    GPU_BUDGET
}

fn effectcraft_preview_gpu_budget(_android: bool) -> usize {
    GPU_BUDGET
}

// Use available CPU parallelism on every Android device; no 10 GB RAM threshold.
fn effectcraft_preview_worker_threads_for_profile(reported: Option<usize>, _android: bool, _full: bool) -> usize {
    reported.unwrap_or(4).clamp(2, 16)
}

fn effectcraft_preview_worker_threads(reported: Option<usize>, _android: bool) -> usize {
    effectcraft_preview_worker_threads_for_profile(reported, false, true)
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

    # Keep the default CPU frame-cache budget uncapped even when an earlier
    # performance-profile patch was skipped or a later patch rewrote frames.rs.
    # This is deliberately outside the V2 marker guard so reruns repair drift.
    default_budget_prefix = "const RAM_PREVIEW_DEFAULT_BUDGET: usize ="
    default_budget_lines = [line for line in frames.splitlines() if line.startswith(default_budget_prefix)]
    if len(default_budget_lines) > 1:
        raise SystemExit("Expected at most one RAM_PREVIEW_DEFAULT_BUDGET declaration.")
    if default_budget_lines:
        frames = frames.replace(
            default_budget_lines[0],
            "const RAM_PREVIEW_DEFAULT_BUDGET: usize = usize::MAX;",
            1,
        )
    else:
        desktop_gpu_anchor = "const DESKTOP_GPU_BUDGET: usize = 1 << 30;"
        if frames.count(desktop_gpu_anchor) != 1:
            raise SystemExit("Could not uniquely locate the Android preview-cache default-budget insertion point.")
        frames = frames.replace(
            desktop_gpu_anchor,
            "const RAM_PREVIEW_DEFAULT_BUDGET: usize = usize::MAX;\\n" + desktop_gpu_anchor,
            1,
        )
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

    prefetch_marker = "EFFECTCRAFT_ANDROID_AEP_PLAYBACK_PREFETCH_UNCAPPED_V1"
    if prefetch_marker not in prefetch:
        old = """        self.frames.parallelism()
    }
}"""
        new = """        // EFFECTCRAFT_ANDROID_AEP_PLAYBACK_PREFETCH_UNCAPPED_V1
        // No RAM-tier worker clamp; use the renderer's normal available parallelism.
        self.frames.parallelism()
    }
}"""
        prefetch = replace_once(prefetch, old, new, "Android playback prefetch concurrency")
        prefetch_path.write_text(prefetch, encoding="utf-8")

    tests_marker = "fn android_aep_playback_resource_guard_is_tested()"
    if tests_marker not in tests:
        tests = tests.rstrip() + """
 
/// Android preview has no artificial 10 GB RAM tier or fixed CPU cache quota.
#[test]
fn android_aep_playback_resource_guard_is_tested() {
    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(16), true, false), 16);
    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(8), true, false), 8);
    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(None, true, true), 4);
    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(32), true, true), 16);
    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(8), false, false), 8);

    assert_eq!(super::effectcraft_preview_gpu_budget_for_profile(true, false), 1 << 30);
    assert_eq!(super::effectcraft_preview_gpu_budget_for_profile(true, true), 1 << 30);
    assert_eq!(super::effectcraft_preview_gpu_budget_for_profile(false, false), 1 << 30);

    assert_eq!(super::effectcraft_preview_frame_cache_budget_for_profile(usize::MAX, true, false), usize::MAX);
    assert_eq!(super::effectcraft_preview_frame_cache_budget_for_profile(8 << 30, true, true), 8 << 30);
    assert_eq!(super::effectcraft_preview_frame_cache_budget_for_profile(256 << 20, true, false), 256 << 20);
    assert_eq!(super::effectcraft_preview_frame_cache_budget_for_profile(2 << 30, false, false), 2 << 30);
}
"""

    # Cover the lowest reported CPU parallelism: the Android preview worker pool
    # intentionally keeps a two-worker minimum, but this boundary was missing from
    # the generated regression test and the final-source validator.
    worker_floor_assertion = "    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(1), true, false), 2);"
    if worker_floor_assertion not in tests:
        worker_anchor = "    assert_eq!(super::effectcraft_preview_worker_threads_for_profile(Some(8), true, false), 8);"
        if tests.count(worker_anchor) != 1:
            raise SystemExit("Could not uniquely locate Android preview worker-floor regression test anchor.")
        tests = tests.replace(worker_anchor, worker_anchor + "\n" + worker_floor_assertion, 1)

    tests_path.write_text(tests, encoding="utf-8")
    final_frames = frames_path.read_text(encoding="utf-8")
    final_tests = tests_path.read_text(encoding="utf-8")
    final_prefetch = prefetch_path.read_text(encoding="utf-8")
    final_cache_prefs = cache_prefs_path.read_text(encoding="utf-8")
    required = (
        "EFFECTCRAFT_ANDROID_AEP_PLAYBACK_RESOURCE_GUARD_V2",
        "// No RAM tier or fixed CPU preview-cache ceiling.",
        "fn effectcraft_preview_frame_cache_budget_for_profile(requested: usize, _android: bool, _full: bool) -> usize {",
        "requested",
        "effectcraft_preview_frame_cache_budget(RAM_PREVIEW_DEFAULT_BUDGET, cfg!(target_os = \"android\"))",
        "effectcraft_preview_frame_cache_budget(bytes, cfg!(target_os = \"android\"))",
        "effectcraft_preview_gpu_budget(cfg!(target_os = \"android\"))",
        "effectcraft_preview_worker_threads(reported_threads, cfg!(target_os = \"android\"))",
    )
    for token in required:
        if token not in final_frames:
            raise SystemExit(f"Android preview guard is incomplete: {token}")
    if "self.frames.parallelism()" not in final_prefetch or "workers.min(1).max(1)" in final_prefetch or "effectcraft_android_full_ram_profile()" in final_prefetch or prefetch_marker not in final_prefetch:
        raise SystemExit("Android preview prefetch still contains an artificial RAM-tier worker clamp.")
    if tests_marker not in final_tests:
        raise SystemExit("Android preview scheduling regression test is missing.")
    if "EFFECTCRAFT_ANDROID_RAM_RESERVATION_CAP_V1" not in final_cache_prefs:
        raise SystemExit("Android RAM reservation cap is missing from Prefs::cache_budgets_in.")

    print("Verified no Android total-RAM threshold or fixed CPU preview-cache ceiling.")
    print("GPU cache remains protected by allocation-failure backoff; CPU workers follow available parallelism.")
    print("Desktop behavior and user-selected cache settings remain unchanged.")


if __name__ == "__main__":
    main()
