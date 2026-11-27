# herewego responsiveness check - 12 November 2026

## What the Android reports show

The emulator's stored DropBox records contain three System UI ANRs at
08:19:31, 08:20:12 and 08:20:36 (Asia/Kuala_Lumpur). All identify
`com.android.systemui`, not herewego's package `com.example.cp2`.
The navigation bar and edge-swipe gesture handler exceeded the approximately
five-second input-dispatch deadline.

During these incidents, Android reported 100% total CPU use. The first report
also showed substantial memory stalls (memory pressure `some avg10=46.11`)
and CPU scheduling stalls (`some avg10=84.36`). This is evidence of emulator-wide
resource contention, rather than proof of a blocking hotel API request.
No `data_app_anr` entries were retained at the time of inspection. That does not
rule out an intermittent herewego problem outside the retained logs.

The Mac has 8 GB of physical RAM. The initial inspection observed active swap
traffic and approximately 3 GB of compressed memory. An idle Gradle build
daemon had a reported memory footprint of approximately 1.5 GB. It was stopped
through Gradle's normal shutdown command; unrelated applications were not closed.

Raw diagnostic output is local at `/tmp/herewego-system-anr-2026-11-12.txt`.
It is not committed or uploaded, and temporary files may disappear after reboot.

## Changes made

- Updated the existing Pixel 3a API 34 AVD from one to two CPU cores and from
  1536 MB to 2048 MB RAM. The device remains Android 14, with the same screen
  resolution, application data and installed package. No data wipe was used.
- Set that AVD to cold boot rather than restore Quick Boot snapshots. Snapshot
  saving had separately crashed this emulator during the previous investigation.
- Reduced this project's Gradle maximum heap from 4 GB to 2 GB, capped build
  workers at two, and limited the idle daemon lifetime to one minute. These
  settings reduce competition between build tools and the emulator on this Mac.
- Fixed the camera lifecycle: the previous resume handler returned early after
  the inactive handler cleared the controller, so the preview could not restart.
- Serialized camera initialization and disposal and reject stale initialization
  results after a lifecycle change. Rapid camera-switch and capture taps no
  longer create overlapping operations.
- Release the camera preview before opening the gallery, during image analysis,
  and while showing candidate results. Recreate it after returning to the camera.
- Move base64, JSON and UTF-8 image-request encoding to Flutter `compute`, which
  uses a background isolate on Android. A large image no longer needs to be
  encoded on the UI isolate before the request starts.
- Check image file size before reading it into memory and constrain gallery
  resizing in both dimensions. The existing 6 MB upload limit is unchanged.

Google Cloud Vision, live provider pricing, hotel matching, API credentials and
screen design were not changed by this work.

## Automated verification

- 78 Flutter tests pass, including eight new tests for lifecycle recovery,
  initialization cancellation, duplicate capture/switch prevention, preview
  release during analysis, 6 MB image encoding, oversize rejection and responsive
  controls while a text-search request is pending.
- `flutter analyze`: no issues.
- `git diff --check`: no whitespace errors.
- The Android emulator hypervisor check succeeds.
- The local backend health endpoint responds successfully.

## Emulator retest

The updated ARM64 debug APK built and installed successfully on the existing
Pixel 3a emulator. Android reports two online CPU cores and approximately 2 GB
of RAM. The herewego home screen was visually checked after installation.

The first launch during the busy post-boot period reported an activity-start
timeout after 12.483 seconds, although the home screen then appeared. This delay
is not being counted as a successful fast launch. After Android settled, two
independent process restarts reported successful launches in 3.921 seconds and
2.524 seconds respectively. These are development-emulator observations, not
production performance targets or a controlled before/after benchmark.

In a subsequent two-core `top` sample, idle CPU was 190 out of 200 percent
(approximately 95% of total CPU capacity); herewego's sampled CPU usage was zero
while the home screen was idle. At the end of this short retest,
`dumpsys activity lastanr` reported no ANR since boot and DropBox still had no
`data_app_anr` records. The app was left open for further user testing.

These checks do not constitute a long-duration stability guarantee or a physical
Android-device performance benchmark. The installed development build remains
a debug build, suitable for hot reload and local HTTP development. Release-mode
performance should be evaluated separately on a physical Android device using
an appropriate HTTPS backend.

## When checking a future freeze

First record the exact message: **System UI isn't responding** refers to Android
navigation/desktop services; **herewego isn't responding** refers to this app.
Capture `adb shell dumpsys activity lastanr` before restarting the emulator, plus
`adb shell dumpsys dropbox --print data_app_anr` for retained application reports.
Do not hide ANR warnings or lengthen their timeout to mask a freeze.

Run one emulator at a time. On this 8 GB Mac, closing unused browser tabs, Teams,
or other heavy applications before testing can leave more memory for Android.
Wait for Android to finish booting before launching the app. API loading messages
can still occur while an external service responds; the screen and back controls
should remain responsive during those requests.

References: [Android ANR diagnosis](https://developer.android.com/topic/performance/anrs/diagnose-and-fix-anrs)
and [Flutter performance profiling](https://docs.flutter.dev/perf/ui-performance).

## Follow-up: native emulator crash later on 12 November

The subsequent `emulator exited with code -11` error is a crash of the native
emulator process, not a Flutter exception or an Android ANR. The machine was
still using emulator 32.1.15, build 10696886, from 2023. The native crash report
was retained locally; the messages about missing crash-report attachment folders
are secondary crash-reporter output, not sufficient evidence of the original
faulting instruction.

Updated only the Android Emulator SDK package through Google's stable SDK
Manager channel to **37.2.13**, build **16740729**. Android API 34, its virtual
device userdata, the installed herewego APK, backend databases, and project code
were not replaced or wiped. The previous emulator tools and AVD configuration
were backed up at:

`/Users/leechunkit/Library/Application Support/herewego/emulator-backups/2026-11-12/`

Two normal launches using only `emulator -avd
Pixel_3a_API_34_extension_level_7_arm64-v8a` completed successfully, with a normal
shutdown between them. No special Vulkan-disable or no-snapshot command-line
workaround was needed. The previously configured cold-boot preference remains.
The upgraded emulator automatically raises this device's runtime RAM to
2560 MB; the earlier 2048 MB figure describes the pre-update configuration.

The new logs show the Vulkan library loading successfully and authenticated
gRPC access enabled by default. The SupportPixelFold warning did not recur.
Some nonfatal Qt warnings and a graphics-context cleanup message on shutdown
remain, so this is not a claim that every log warning has disappeared.

herewego opened successfully after both boots in **2.620 s** and **2.574 s**.
The home screen was visually checked. After the second boot there were no new
ANRs, and the new emulator's pending/completed crash-report directories were
empty. This is a startup/restart smoke test, not proof of indefinite stability.
The second session was left running with herewego open.

Local logs: `/tmp/herewego-emulator-37-startup.log` and
`/tmp/herewego-emulator-37-restart.log`.

Available host disk space was about 7 GB after the update. Google's emulator
troubleshooting guide requires at least 5 GB free for startup, so disk headroom
remains limited. No user documents or unrelated applications were deleted.

Sources: [Emulator release notes](https://developer.android.com/studio/releases/emulator)
and [Emulator troubleshooting](https://developer.android.com/studio/run/emulator-troubleshooting).
