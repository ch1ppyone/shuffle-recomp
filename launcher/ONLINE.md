# Sonic Shuffle Recompiled — Online Versus

**BETA · 2–4 players · One device per player**

If a friend sent you an invite, prepare your game and go straight to [Join a room](#join-a-room). Only one person needs to run a server for the group.

## Join from Android (beta)

Use the ARM64 crossplay build and the same USA game revision on both devices. A desktop player creates a fresh Versus room on a protocol 6 relay. Ask the host for the relay address and six-character code.

1. Select your game image on Android. If the launcher needs to prepare it, let preparation finish.
2. Tap **Online Versus · Join Room**. Enter the code, a unique nickname and the relay address. For a trusted LAN, use the host's private IPv4 address, for example `ws://192.168.1.25:27888`. For internet play, use `wss://`. A desktop invite like `CODE@tunnel-name` uses the address `wss://tunnel-name.trycloudflare.com` and the code before the @ sign.
3. Tap **Join & Ready** and keep the game open. The desktop host starts the match once everyone is ready. Use the on-screen controls or a paired controller.

Android joins new games only. It uses a temporary save. If disconnected, leave and join a new room. Hosting, rejoining an active game, checkpoint recovery and rematches are desktop features. A failed state check stops the Android session.

## Before you play on desktop

1. Use a desktop build with **Online** support (USA-5.0, relay protocol 6) and the same USA disc revision on every computer. Each player needs their own game image.
2. Open the launcher. If you run the launcher from source, see [Source setup](#source-setup).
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

1. Select **Custom server or LAN** if shown and enter the operator's `wss://` address.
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
| A new temporary server is unreachable | Allow a few minutes for the address to become reachable. Check that the relay and tunnel are both running. |
| A LAN guest cannot connect | Use the host's displayed LAN address. On the guest computer, `127.0.0.1` points back to the guest. Confirm the host enabled LAN hosting before creating the room. |
| Ready fails or Start Match stays disabled | Check **Game → Prepare image** on each computer. Wait for every ping, then check readiness again after any roster change. Only the host can start. |
| The game slows down or stalls | Each computer waits for inputs from all players. The buffer adapts to timing changes, but a stalled connection can pause the group. Check each player's connection. |
| Incompatible game or protocol | Update the launcher, native game and relay together. The lobby compares online compatibility tags. Check disc revisions separately. |
| Recovery fails | Return to the lobby, check builds and disc revisions and start a new match. Create a new room if the previous server closed. |

## Run a server

**Online Versus is a beta.** Use a trusted group. The relay has no accounts, moderation or built-in TLS. A code is a temporary invitation, not an identity check. Do not expose the plain WebSocket port to the internet. Use the same build, protocol 6 and USA-5.0 on every device. A game image is only required by players.

| Scenario | Host | Address for guests |
| --- | --- | --- |
| Two clients on one computer | Built-in relay, LAN unchecked | `ws://127.0.0.1:27888` |
| Home network | Built-in LAN mode or standalone LAN relay | `ws://192.168.1.25:27888` (replace the IP) |
| One evening online | Local relay plus Quick Tunnel | `wss://<random>.trycloudflare.com` |
| Persistent hostname at home | Local relay plus named tunnel | `wss://play.example.com` |
| VPS | Relay plus Caddy or a named tunnel | `wss://play.example.com` |

Run commands from the extracted **OnlineServer** directory or the repository root. Start **one** relay per port. Choose Python or Docker, then add a tunnel or reverse proxy for internet access. No game build, GPU or disc is needed to host. Rooms live in memory. Restarting the process disconnects players and clears rooms. Coordinate updates between matches.

### Python on macOS, Linux or Windows

Install Python 3.11 or 3.12 with venv. On Debian install `python3-venv` if missing. The standalone relay requires only PyQt6 with Qt WebSockets and runs without a desktop session.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r server/requirements.txt
.venv/bin/python launcher/relay.py --bind 127.0.0.1 --port 27888
```

On Windows use PowerShell in the same folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements.txt
.\.venv\Scripts\python.exe launcher\relay.py --bind 127.0.0.1 --port 27888
```

Wait for **Listening on**. Keep this terminal open. Stop with Ctrl+C. For LAN only, replace 127.0.0.1 with the host's private IPv4 address and allow inbound TCP 27888 only from your subnet. Every client, including the host, uses that private address with LAN hosting unchecked. Avoid guest Wi-Fi isolation. A phone's localhost points to the phone.

### Docker Compose

Install Docker Engine with Compose v2 or Docker Desktop. The build context is the parent of the server folder. Keep the launcher and server folders together.

```sh
docker compose -f server/compose.yaml config
docker compose -f server/compose.yaml up -d --build
docker compose -f server/compose.yaml ps
docker compose -f server/compose.yaml logs --tail 50
```

The container runs as an unprivileged user with a read-only filesystem. The default mapping binds only host loopback. Wait for healthy status. For a trusted LAN change only the host IP in `127.0.0.1:27888:27888` to the host LAN IP and run up again. Review [Docker port publishing](https://docs.docker.com/engine/network/port-publishing/) before changing firewall rules. To stop, run `docker compose -f server/compose.yaml down`. To upgrade, replace the server sources and run up with --build again.

### Temporary Cloudflare Tunnel

Install [cloudflared](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/) on the relay host. Keep the Python process or Compose service listening on loopback. In a second terminal run

```sh
cloudflared tunnel --url http://127.0.0.1:27888
```

Copy the generated https hostname and change the scheme to wss. For example, enter `wss://sample-name.trycloudflare.com` on all devices, leave LAN hosting off, then create the room. Keep both services running. No router port forwarding is required. Stop the tunnel with Ctrl+C. The next launch gets a different name. [Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) are temporary and can conflict with an existing cloudflared configuration. Use a named tunnel for repeat sessions.

### Named Cloudflare Tunnel

Use a domain managed in Cloudflare. Follow [Create a remotely managed tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/) to create a cloudflared connector. Run the provided service installation command on the relay machine and keep its token private. Add a published application route for `play.example.com` with service type HTTP and URL `127.0.0.1:27888`. Run the connector on the host when using the default Compose mapping. A separate container has its own loopback. Confirm the connector is healthy and WebSockets are enabled. Browser login pages and interactive challenges block the game client. Use `wss://play.example.com` and test from outside your LAN.

### VPS with Docker and Caddy

Use a supported Linux server with SSH access. Follow the [Docker installation guide](https://docs.docker.com/engine/install/) and [Caddy installation guide](https://caddyserver.com/docs/install). Copy the extracted OnlineServer directory to the VPS. Run the Compose steps above unchanged. Set a DNS A record for your hostname to the VPS and publish AAAA only if IPv6 works. Allow incoming TCP 80 and 443, retain your SSH access and leave 27888 private. Use a named tunnel instead if inbound ports are unavailable.

Add this site to the host Caddyfile, preserving existing sites and replacing the example name.

```caddyfile
play.example.com {
    reverse_proxy 127.0.0.1:27888
}
```

```sh
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl enable --now caddy
sudo systemctl reload caddy
sudo journalctl -u caddy -n 40 --no-pager
```

[Caddy](https://caddyserver.com/docs/quick-starts/reverse-proxy) obtains TLS certificates and proxies WebSocket upgrades. Use `wss://play.example.com` without a port or extra path. Route a room to a single relay process. Multiple independent replicas do not share room state.

### Verify the setup

1. Confirm the relay listener or container health. A blank browser page is not a WebSocket test.
2. On desktop create a room using the advertised address. Join from another network using that same address and code. Check both names, seat numbers and live ping, then ready up and start.
3. For connection refused check the process, IP, binding and firewall. For a 502 check that the proxy can reach the loopback port. For TLS failures check DNS, the hostname, certificate and system clock. For a failed handshake check WebSocket support and remove redirects on this hostname.
4. If play stalls, check each client's frame rate and network stability. The slowest client can hold up the group. Record the platform, release, relay version and failing frame when reporting a mismatch. Remove codes, tokens and addresses from logs.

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

The optional native integration check needs the local USA disc image and a graphical session. Set `ONLINE_GAME` to the absolute path of the newly built executable and `ONLINE_PREVIEW` to a fresh writable directory for both clients' captures. The offscreen setting applies only to the launcher. The game opens actual windows.
