# Two-client loopback probe

Local macOS experiment for this checkout. Requires the existing verified Mac link recipe, matching object files, the USA CHD and Python with Flask-SocketIO, websocket-client and requests. From the parent of shuffle-recomp run

```sh
qa=$HOME/Sonic-Shuffle-Experiments/test-results/netplay
bash shuffle-recomp/tools/netplay_test/build.sh "$qa" "$PWD/workspace/builds/verify.MOYyTd/qt-link.sh"
for route in board1 MG001; do
  "$qa/venv/bin/python" -B shuffle-recomp/tools/netplay_test/test_pair.py "$qa/probe" "$route"
done
```

Only the generated diagnostic boot file is instrumented. Each headless process uses a fresh directory, a separate save, a fixed RTC and two emulated controllers. Two baseline processes receive scripted buttons directly. A third omits player two's Up press at frame 1700. Then two clients send one controller each to a temporary Flask-SocketIO server on loopback. Both clients wait for both masks every tick. The driver checks the returned inputs before passing them to the game.

Each trace.tsv row contains frame, main RAM CRC32, PC, cycles, P1 and P2 masks before Maple polling. In result.json a null difference indicates equal traces. A control difference verifies input sensitivity. This checks sampled state for a short run on one machine. It does not check video output, private card display, WAN latency, cross-platform determinism or recovery from packet loss.

## Two windows with scripted controllers

After building the probe, run from the same parent directory

```sh
"$qa/venv/bin/python" -B shuffle-recomp/tools/netplay_test/test_pair.py "$qa/probe" menu0 --bots
```

This runs the Versus setup for 5400 guest frames. P1 selects two human players and Sonic. P2 moves from Tails to Knuckles and confirms. The scripts continue pressing A independently. Inspect screenshots 006 and 009 for the P2 cursor change. The two SDL windows ignore physical pad input. The Python process compares traces and hashes the captured PPM images in each directory. Closing a window early fails the run.

For a separate 4500-frame rendering test substitute MG001 for menu0. Its debug shortcut skips player setup. In the first seven screenshots disabling P2 input had no visible effect on MG001, so use Versus for the controller test.

## Latency sweep

Append `--ping-sweep` to the Versus command above. Each client sleeps for half the requested round-trip delay before sending its input and half after receiving both inputs. This leaves other applications and network interfaces untouched. The same 5400-frame run samples 0, 50, 100 and 150 ms in three blocks of four 90-tick windows, starting at ticks 1900, 2750 and 4660. Outside these windows the clients exchange input without artificial delay. Each latency gets 270 measured ticks across different parts of Versus.

The file `ping.tsv` contains both clients' exchange times including scheduling and waiting for the peer. The frame interval is the time between two successive input requests on client one. The summary in `result.json` pools both clients' wait times and divides the measured tick count by the sum of those frame intervals. The game runs unthrottled with diagnostic checks enabled. These rates measure guest simulation ticks, independent of display refresh. This is a fixed-delay loopback test without packet loss, deliberate jitter, prediction or input buffering.

## Buffered Versus

Run each fixed RTT separately. Use the same probe and environment as above.

```sh
for ping in 50 100 150; do
  "$qa/venv/bin/python" -B shuffle-recomp/tools/netplay_test/test_pair.py "$qa/probe" menu0 --bots --buffered-ms "$ping" || break
done
```

The Python driver paces both clients at 60 ticks per second. It picks a fixed delay at session start from the configured RTT rounded up to whole ticks plus two safety ticks. For tick F the client samples its own bot and queues that mask for F + delay. The initial delay ticks use neutral masks. No inputs beyond the run are sent. The server pairs inputs by target tick, allowing multiple outstanding ticks. A sender schedules the outbound half of the delay and a receiver timestamps the return path. On a missing pair the game waits. It never predicts or substitutes a command.

Both clients validate received masks against the original input script shifted by the buffer length. The local script is used only for checking the pair after delivery. Compare both clients within the same run because their inputs reach the game later than in the unbuffered run.

Each timing.tsv contains monotonic timestamps at input handoff and per-tick timings. The summary uses all visible ticks starting at 1550. Exchange and input arrays give median and p95 in milliseconds. Exchange measures time from sampling until the pair becomes available. Input measures time from sampling until the driver hands the pair to the game, excluding display latency. Late counts ticks when the pair was unavailable at sampling. Late over 1 ms excludes shorter waits. The interval between handoffs includes rendering, diagnostic checks and screenshot capture. A mean near 60 Hz can include short stalls followed by catch-up.

This is a fixed-RTT test of the harness only. There is no launcher integration, live RTT estimation or mid-game buffer resizing.

## Adaptive input playout

Rebuild the diagnostic executable to enable the external pacing clock. From the parent of shuffle-recomp use the existing virtual environment and Mac link recipe.

```sh
qa=$HOME/Sonic-Shuffle-Experiments/test-results/netplay
bash shuffle-recomp/tools/netplay_test/build.sh "$qa/adaptive" "$PWD/workspace/builds/verify.MOYyTd/qt-link.sh"
for ping in 50 100 150; do
  SS_TEST_DEFER_SHOTS=1 "$qa/venv/bin/python" -B shuffle-recomp/tools/netplay_test/test_pair.py "$qa/adaptive/probe" menu0 --bots --buffered-ms "$ping" --adaptive
done
```

The receiver can queue 64 deliveries independently of the current target depth so slow rendering does not immediately stall timestamps. The two local samplers share a monotonic start time and sample independently at 60 Hz. The test executable skips its second pacing sleep when SS_TEST_CLOCK is set. The tick offset of each input stays fixed so traces remain comparable to fixed buffering. The time at which each numbered pair is handed to the game moves with the measured delay. The target uses the high end of a rolling window of up to 120 delivery times with 6 ms headroom. It can grow immediately and drops one tick after 120 consecutive lower estimates. Each deadline changes by at most +0.10 or -0.02 ticks relative to the nominal interval. There is no prediction or resampling.

Each depth.tsv lists the requested playout delay in ticks, including startup. The measured input time in timing.tsv also includes game stalls. Run `python3 -B -m unittest test_adaptive` in this directory to check the controller against synthetic delay steps and outliers. The shared clock and scripted inputs are local test facilities. A remote deployment would also require peer clock synchronization and a real input source.

The command uses `SS_TEST_DEFER_SHOTS=1` to defer writes. Omit it for synchronous capture. This stores 64 raw RGB images in memory per window (about 75 MiB each window) and writes them at normal process exit. The comparison still requires all expected images. A forced exit can lose the batch.
