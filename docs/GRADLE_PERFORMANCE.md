# Gradle performance settings — benchmark and decision

**Measured:** 9 December 2026  
**Repository baseline:** Court Pace 4.2.8, versionCode 70  
**Runner:** GitHub-hosted Ubuntu 26.04, JDK 21, Gradle wrapper 9.9.3, Android SDK 37.2  
**Command:** `./gradlew clean :app:assembleDebug --no-configuration-cache`

## Baseline

Three consecutive clean-build measurements using the checked-in `gradle.properties`:

| Attempt | Wall time |
|---:|---:|
| 1 | 14.21 s |
| 2 | 11.85 s |
| 3 | 11.78 s |
| **Median** | **11.85 s** |

The first run was slower than the two warm-cache runs; the median is used for comparison.

## Isolated setting experiments

Each variant changed only one setting from the baseline and ran three clean builds. The variants were not combined.

| Variant | Runs (seconds) | Median | Change vs baseline |
|---|---|---:|---:|
| `org.gradle.parallel=true` | 11.08, 11.32, 11.31 | 11.31 s | −0.54 s (−4.6%) |
| `org.gradle.workers.max=4` | 10.91, 11.45, 11.44 | 11.44 s | −0.41 s (−3.5%) |
| `kotlin.compiler.execution.strategy=daemon` | 11.64, 11.70, 11.72 | 11.70 s | −0.15 s (−1.3%) |
| Remove `-XX:+UseSerialGC` | 12.00, 11.61, 11.81 | 11.81 s | −0.04 s (−0.3%) |

All 15 successful builds produced a debug APK of **23,653,377 bytes** with the same SHA-256:

`b95ad55ae98672b102400be206dc8cc9390cd6b987fbdf4e5e2518872a9c50b1`

No build failed or ran out of memory in these debug-assembly experiments.

## Decision

**Retain the existing Gradle settings unchanged.**

The largest observed improvement was 0.54 seconds (4.6%) on an approximately 12-second warm debug build. That is too small to justify increasing parallelism or worker count in a repository whose history records memory-pressure workarounds. The Kotlin daemon and GC changes showed no material improvement.

The current `gradle.properties` therefore remains:

```properties
org.gradle.jvmargs=-Xmx2g -XX:MaxMetaspaceSize=1024m -XX:+UseSerialGC -Dfile.encoding=UTF-8
kotlin.compiler.execution.strategy=in-process
org.gradle.parallel=false
org.gradle.caching=true
org.gradle.configuration-cache=true
org.gradle.workers.max=1
android.useAndroidX=true
android.nonTransitiveRClass=true
kotlin.code.style=official
```

The existing build cache and configuration cache remain enabled. The benchmark command deliberately disabled configuration cache to isolate clean-build task behavior, so it does not claim to quantify configuration-cache savings.

## Limits of this measurement

- This measures clean **debug** APK assembly on a GitHub-hosted runner; it does not represent every developer machine.
- No release APK was built and no signing configuration was touched.
- R8/minified release memory use was not benchmarked; the in-process compiler, serial GC, single worker and 2 GB heap remain unchanged.
- Identical debug APK hashes show that each tested setting produced the same output for this task, not that every release artifact or machine has been proven identical.
