# Sonic Shuffle Recompiled — Online Versus

**Experimental · 2–4 players · One device per player**

If a friend sent you an invite, prepare your game and go straight to [Join a room](#join-a-room). Only one person needs to run a server for the group.

## Choose a disc

Each player supplies their own **Sonic Shuffle** image for **Sega Dreamcast**. Players can use different supported regions in the same room.

| Region | Product code | Revision | Original local languages |
|---|---|---|---|
| USA | MK-51060 | V1.000 | English |
| Europe | MK-5106050 | V1.000 | English, French, German and Spanish |
| Japan | HDR-0125 | V1.001 | Japanese |

Select CHD v5, CDI, GDI, CUE or a ZIP containing one GDI and its tracks. Keep the tracks beside their sheet. On Android, select the GDI or CUE sheet and all its tracks together.

The launcher identifies the region automatically. For Europe and Japan, it prepares a private compatibility cache from your image for gameplay mods and online play. Allow up to 1.1 GB per region, plus space for any extracted tracks. Wait for preparation to finish. Your original image stays unchanged.

Online matches, gameplay mods and desktop AI Upscale use the shared English game client. The Russian translation adds Russian to this client. Local games with gameplay mods or AI Upscale use separate save slots on Europe and Japan. Turn those options off to return to the original regional languages and saves. The translation by itself also works in the original regional game.

## Optional mods on desktop

Leave **Online → Play online with active mods** off to play the base game. To host or join a modded room, enable it and choose at least one [pack](STATION.md) from VS Modes, Characters, Station Square, City Escape and Russian. Install version 3.0 for your platform. Everyone must enable the same gameplay packs and versions. **If the host enables Russian, every player must install and enable the same Russian pack.** If the host leaves Russian off, turn it off for that room. HD textures and desktop AI Upscale can differ. The launcher checks compatibility on join and reconnect.

A one-round Station Square Party with three headless players reached the results with 70 matching checkpoints. The local relay and all clients ran on one Mac, with Windows under Wine and Linux in Docker. Crossplay on separate physical devices still needs testing.

## Join from Android (beta)

Use the ARM64 crossplay build and any [supported disc](#choose-a-disc). A desktop player creates a fresh Versus room on a protocol 6 relay. Ask the host for the relay address and six-character code.

A four-player Station Square match passed with Android ARM64 on an emulator, Windows under Wine, Linux in Docker and macOS. All 72 checkpoints matched in one round on a single host. Physical-device testing is still pending. For a modded room, match the host's gameplay and translation packs before joining. The first launch with mods or online play can take longer while Android prepares the compatibility cache. AI Upscale is available on desktop only.

1. Select your game image on Android. If the launcher needs to prepare it, let preparation finish.
2. Tap **Online Versus · Join Room**. Enter the code, a unique nickname and the relay address. For a trusted LAN, use the host's private IPv4 address, for example `ws://192.168.1.25:27888`. For internet play, use `wss://`. A desktop invite like `CODE@tunnel-name` uses the address `wss://tunnel-name.trycloudflare.com` and the code before the @ sign.
3. Tap **Join & Ready** and keep the game open. The desktop host starts the match once everyone is ready. Use the on-screen controls or a paired controller.

Android joins new games only. It uses a temporary save. If disconnected, leave and join a new room. Hosting, rejoining an active game, checkpoint recovery and rematches are desktop features. A failed state check stops the Android session.

## Before you play on desktop

1. Use a desktop build with **Online** support and a protocol 6 relay. All supported disc regions use the same online client tag, `USA-5.0`.
2. Open the launcher. In the macOS workspace app, choose **Online → Open Online Lobby**. If you run the launcher from source, see [Source setup](#source-setup).
3. On the **Game** tab, click **Browse…**, select your disc image and click **Prepare image**. Wait for preparation to finish. Skip this step if the image is already prepared.
4. Open **Online** and enter a nickname of 1–16 characters. Choose a different name from everyone else in the room. Capitalization alone does not distinguish names.

## Join a room

Use the **6-character code** field for both codes and full invites.

| What the host sent | What to do |
| --- | --- |
| A full invite in the form `CODE@tunnel-name` | Paste the entire invite. The launcher selects the temporary server automatically. |
| A six-character code | Enter it if you already use the same server as the host. Otherwise ask for a full invite or the server address. |
| A server address and a code | Select **Custom server or LAN** if shown. Enter the address in the server field and the code in the code field. |

Click **Join Room**. Check your nickname and seat in the lobby, then [start the match](#start-the-match). Accept invites only from people you trust.

## Create a room

Choose how your group will connect before clicking **Create Room**. A room code works only on the server that issued it.

### Over the internet

1. If your launcher already points to an active shared server, leave **Custom server or LAN** unchecked. For a private server, select that option if shown and enter the operator's `wss://` address.
2. Click **Create Room**.
3. On a temporary Cloudflare server, click **Copy Invite** and send the full invite privately to your friends. Use **Copy Code** if everyone already has the same server selected. For a custom server, send the exact server address along with the code.

If the only address you see is `ws://127.0.0.1:27888`, it points to your own computer. To play over the internet, arrange a shared server first. See [Run a server](#run-a-server) if you have the server files.

### On a trusted local network

1. Select **Custom server or LAN** if shown. Keep the host address at `ws://127.0.0.1:27888`.
2. Check **Host on my local network** and click **Create Room**. This starts the built-in server on all IPv4 interfaces.
3. Send guests the displayed LAN address and the code from **Copy Code**. If several addresses appear, use the one on the network you share with your guests.
4. Guests enter that LAN address and the code, leave **Host on my local network** unchecked and click **Join Room**.

## Start the match

1. Wait until everyone has joined. **PING** shows each player's round-trip time to the server in milliseconds. It updates every two seconds.
2. Everyone, including the host, clicks **Ready**. Click **Unready** if you need more time. When someone joins or leaves, everyone must ready up again.
3. Once at least two players are present and everyone has a ping and is ready, the host clicks **Start Match**.

Versus selects the human player count automatically. The CPU fills empty seats. Use your local **Player 1** keyboard or controller bindings even if you occupy seat 2, 3 or 4. Everyone sees the shared Versus display. Online play uses a temporary in-game save and original textures. The launcher stores online autosaves separately.

**Stop Game** ends the current run for the group and returns connected players to the lobby. The room code stays the same. If the host leaves or loses their connection, the next connected player becomes host. Check the **Host** label. Seats stay fixed during play. A returning host keeps their seat and the new host keeps the role. The room closes when everyone leaves. On LAN the original server computer must stay awake with the launcher open even after the host leaves.

## Rematch in the same room

Leave **New game** selected. Each player clicks **Rematch** once. The last vote starts a fresh game automatically. Click **Cancel Rematch** to withdraw your vote before everyone agrees. Changing the selected game or the roster clears votes. If the roster changes, use **Ready** and **Start Match** again.

## Continue a saved match

Every 300 frames (about five seconds of play), the clients compare game state. After a successful check each launcher saves the controller inputs and CPU handoffs locally. Progress since the last shared checkpoint can be lost. To take a break, use **Stop Game** while everyone is connected. Check that the save appears in the lobby before leaving.

1. Stay in the same room or create a new room, even on a different server. Use the same computers, launcher profiles, exact nicknames and seat order. In a new room the original first player creates it and the others join in order.
2. The host opens **New game** and selects **Continue** with a date and play time. The list shows the latest matching checkpoint for each available game. Times use each computer's local clock.
3. Everyone clicks **Ready** again. The host clicks **Continue**.
4. Wait for **Restoring autosave**. Each game replays its own input journal from the start. Longer games take longer to restore. Controls become live once every client reproduces the saved state and the relay confirms that the results agree.

The launcher compares the two most recent verified checkpoints for each of the last four games with this group. If **Continue** is missing, check the seat order, names and local files. A player who missed several saves during a disconnect may need to catch up before you stop. If a copy is missing or damaged, the relay cannot recreate it.

The **OnlineSaves** folder is under `~/Library/Application Support/SonicShuffle` on macOS, `%LOCALAPPDATA%\SonicShuffle` on Windows and `$XDG_CONFIG_HOME/sonicshuffle` (normally `~/.config/sonicshuffle`) on Linux. Back up the folder with the launcher closed. The relay compares checkpoint identifiers and fingerprints. The SQLite files stay on each player's computer. A rematch has its own game ID.

## Your cards

Your cards appear in a fan near the bottom of the game window while the board portraits are visible. Press **F6** to hide or show them. The fan disappears when the board HUD goes away, including during mini-games. The game uses the configured HD card atlas when available and falls back to the original disc artwork. Status effects can change or hide card values.

**Sharing the game window also shares any visible cards.** Before joining or creating a room, select **Show my cards in a separate window** on the Online tab to keep them out of the game capture. Share only the game window. You can move the cards to a second monitor and use **Hide** or **Show** there.

Only the local controller's hand is displayed. The relay never receives card faces. Each game still simulates the whole board, so this is display privacy and cannot prevent inspection of a modified client.

## Connection and recovery

Desktop clients allow three minutes for the initial disc boot. Once play begins, the normal stall timeout is 60 seconds. Restoring a saved game or resynchronizing can take longer.

On the board, each online player's nickname and round-trip time to the server appear above their portrait. The server updates these readings about every two seconds. Green means under 100 ms, amber means 100–179 ms and red means 180 ms or more. An ellipsis means the first reading is pending. Built-in CPU opponents have no network badge.

Brief notices at the top of the game window announce disconnects, CPU takeovers and returns. **CPU** marks a disconnected player's seat. **Syncing** and **Next turn** indicate that the player is reconnecting or waiting for control. If play pauses while waiting for input, the launcher also shows the room status in a floating window. Use windowed mode if your system hides floating windows in fullscreen.

- **Reconnecting** means the launcher is trying to reclaim a seat. Keep the launcher and game open. During active play the server reserves the seat for 30 seconds after detecting the disconnect. Other players wait. A successful reconnect restores missing inputs in order.
- **CPU · Normal** appears after 30 seconds. The game's CPU takes over your character. Keep the same game and launcher open. Your launcher automatically retries for up to five minutes from the original disconnect. Your seat token stays in memory. A room code alone cannot reclaim a seat.
- **Catching up** means your game is processing missed controller inputs. The group may pause at the next 300-frame checkpoint while the clients compare state. A catch-up attempt has 50 seconds to finish. If it times out, the CPU keeps playing and your launcher can retry within the original window.
- **Next turn** means your connection is back. The CPU finishes the current action and keeps control through other players' turns and minigames. Your controls become active when the board starts your next turn. After the reconnect window expires, rejoin between matches. Handoffs during character selection and individual minigames still need in-game testing.
- **Checking local snapshot** appears when one of at least three players disagrees with all the others. Every 300 input frames, clients compare RAM, program counter and cycle fingerprints. Each client retains a local 16 MiB RAM snapshot. If the other clients agree on unchanged pages, the affected client can restore those pages from its own snapshot. It accepts a repair only when the full fingerprint matches. The relay receives a page mask and fingerprint, never a RAM dump.
- **Recovering match** means the fast repair was unavailable or failed. The game restarts and replays local input history. Keep the launcher open. A second mismatch at the same frame stops play.
- The input buffer adapts to jitter and late packets. WebSockets retransmit lost data. When the buffer runs out, play waits for the missing inputs. No commands are guessed or skipped.

Live reconnection requires a running launcher and relay. Closing the launcher discards the seat token and unverified inputs. Verified autosaves survive a restart. A disconnect during initial loading can still cancel the match. If the host runs the built-in server, closing that launcher also shuts down the server.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The room cannot be found | Confirm the server address and code with the host. If the tunnel restarted, ask for a fresh invite. A full room or a match in progress cannot accept new players. |
| A new temporary server is unreachable | Allow a few minutes for the address to become reachable. Check that the server Mac is awake and the tunnel window is still open. |
| A LAN guest cannot connect | Use the host's displayed LAN address. On the guest computer, `127.0.0.1` points back to the guest. Confirm the host enabled LAN hosting before creating the room. |
| Ready fails or Start Match stays disabled | Check **Game → Prepare image** on each computer. Wait for every ping, then check readiness again after any roster change. Only the host can start. |
| The game slows down or stalls | Each computer waits for inputs from all players. The buffer adapts to timing changes, but a stalled connection can pause the group. Check each player's connection. |
| Only local play is available | Check free space and run **Prepare image** again. The original regional game remains available without the compatibility cache. |
| Incompatible game or protocol | Update the launcher, native game and relay together. Verify the supported disc revision and match the host's pack versions. |
| Recovery fails | Return to the lobby, check builds and disc revisions and start a new match. Create a new room if the previous server closed. |

## Run a server

This section is for operators with the server source files. Guests only need the online game build. The room host and server operator can be different people.

### Temporary internet session on macOS

For a temporary session, use the [standalone server package](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Shuffle-Server-3.0.zip) or a source checkout. Open Terminal in the extracted `OnlineServer` directory or the repository root. Install the dependencies in `server/requirements.txt` and make sure `cloudflared` is on your PATH.

Start the relay in one terminal.

```sh
python3 launcher/relay.py --bind 127.0.0.1 --port 27888
```

In a second terminal, start a temporary tunnel to that relay.

```sh
cloudflared tunnel --url http://127.0.0.1:27888
```

1. Copy the generated `https://…trycloudflare.com` address, change `https://` to `wss://` and enter it under **Custom server or LAN**. The address can take a few minutes to resolve.
2. Create a room. Send the address and room code privately to the other players. Everyone uses the same server address.
3. Keep both terminals open and the Mac awake. After the last match, press **Control-C** in the tunnel terminal and then in the relay terminal. Stopping the relay ends all its rooms.

Each tunnel restart gives you a new address. Share it before the next session.

### Standalone relay

With PyQt6 installed, run this from the project root on the server machine.

```sh
python3 launcher/relay.py --bind 127.0.0.1 --port 27888
```

This command listens on loopback only. For internet play, configure a TLS reverse proxy on the same machine to forward WebSocket upgrades to `127.0.0.1:27888`. Give all players the same public `wss://` address. Each player enters it under **Custom server or LAN** before creating or joining a room.

The relay uses Qt WebSockets and keeps rooms in memory. Restarting it clears all rooms. There are no accounts or public matchmaking. The earlier Flask-SocketIO prototype uses a different protocol.

### Docker Compose

With Docker Compose installed, run the following from the project root.

```sh
docker compose -f server/compose.yaml up -d --build
docker compose -f server/compose.yaml ps
docker compose -f server/compose.yaml logs --tail 50
```

The container runs the relay only. It needs no game image or launcher assets. Compose publishes the port on host loopback only. Use the same TLS proxy setup as for the standalone relay. Choose either Compose or the standalone process on port 27888.

After the last match, stop the service with `docker compose -f server/compose.yaml down`. Restarting or replacing the container discards active rooms.

## Source setup

Use a desktop build with the online game executable available. From the project root, run these commands in a Python virtual environment. On Windows, use `python` if your environment does not provide `python3`.

```sh
python3 -m pip install -r launcher/requirements.txt
python3 launcher/launcher.py --online
```

### Developer checks

Run the lobby tests from the project root in a POSIX shell.

```sh
QT_QPA_PLATFORM=offscreen python3 -B -m unittest launcher.test_online
```

The optional native integration check needs the local USA disc image and a graphical session. Set `ONLINE_GAME` to the absolute path of the newly built executable and `ONLINE_PREVIEW` to a fresh writable directory for both clients' captures. Set `ONLINE_DISC` to your USA image. The test uses an isolated profile. Set `ONLINE_HIDDEN=1` for hidden game windows or `ONLINE_TIMEOUT` in seconds on busy hosts. The default timeout is 95 seconds. Run the native check separately from the lobby tests.

```sh
QT_QPA_PLATFORM=offscreen ONLINE_HIDDEN=1 ONLINE_PREVIEW="$(mktemp -d)" \
  ONLINE_GAME="$PWD/build/game/sonic-shuffle-recomp" ONLINE_DISC="/path/USA.chd" \
  python3 -B -m unittest launcher.test_online.OnlineTest.test_native
```
