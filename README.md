<div align="center">

<img src="docs/images/logo.png" width="325" alt="Sonic Shuffle Recompiled">

# Sonic Shuffle Recompiled

**The Dreamcast party game on desktop and Android. Play together on the couch or across the internet.**

[![Release](https://img.shields.io/badge/release-v0.2.0-1267cf?style=flat-square&logo=github)](https://github.com/ch1ppyone/shuffle-recomp/releases/tag/v0.2.0)
[![Online](https://img.shields.io/badge/Online_Versus-BETA-ffca34?style=flat-square)](launcher/ONLINE.md)
[![HD](https://img.shields.io/badge/HD_textures-4%C3%97-007a82?style=flat-square)](#hd-textures)
![Disc](https://img.shields.io/badge/MK--51060-USA_1.000-343943?style=flat-square)
[![AI-assisted](https://img.shields.io/badge/AI--assisted-7950f2?style=flat-square)](#ai-usage--contribution-policy)

[Downloads](#downloads) · [Quick start](#quick-start) · [Online beta](#online-versus-beta) · [HD textures](#hd-textures) · [Gallery](#gallery) · [Build guide](docs/BUILD.md) · [AI policy](#ai-usage--contribution-policy)

</div>

> **Bring your own game.** You need a legally obtained USA copy of Sonic Shuffle (MK-51060, V1.000). The downloads contain no disc image. Sonic the Hedgehog and Sonic Shuffle © SEGA. Unofficial, non-commercial fan project by ch1ppyone.

> **AI-assisted development:** This project was developed with extensive assistance from AI coding tools, including OpenAI Codex.
>
> **Experimental project:** This project is an experiment exploring how far AI-assisted reverse engineering, game recompilation, and software development can go.

## Downloads

| Platform | Download v0.2.0 | Start here |
| --- | --- | --- |
| macOS · Apple Silicon | [DMG](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v0.2.0/Shuffle-macOS-arm64.dmg) | Drag the app into Applications. Ad-hoc signed, not notarized. |
| Windows · x64 | [ZIP](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v0.2.0/Shuffle-Windows-x64.zip) | Extract the entire archive and open `SonicShuffleLauncher.exe`. |
| Linux · x86-64 · **Experimental** | [tar.gz](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v0.2.0/Shuffle-Linux-x86_64.tar.gz) | Extract and run `./SonicShuffleLauncher`. [Dependencies and Steam Deck notes](launcher/LINUX.md). |
| Android · ARM64 | [APK](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v0.2.0/Shuffle-Android-arm64.apk) | Install the debug-signed APK on Android 8 or later with Vulkan support. |
| Online server · **Beta** | [Python source and Docker files](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v0.2.0/Shuffle-Server-v0.2.0.zip) | Extract and follow the [hosting guide](launcher/ONLINE.md#run-a-server). |

[SHA-256 checksums](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v0.2.0/SHA256SUMS.txt) · [Release notes](https://github.com/ch1ppyone/shuffle-recomp/releases/tag/v0.2.0) · [Report a problem](https://github.com/ch1ppyone/shuffle-recomp/issues)

## Quick start

1. Install the build for your device. Keep your image and track files together. The launcher accepts **CHD, GDI, CUE and CDI**. An image must match the supported game revision.
2. On desktop open **Game → Browse → Prepare image**. On Android use **Select Disc** and include all tracks when selecting a multi-file dump.
3. Choose a save slot and press **Launch Game**. Start with the original textures. You can install the optional HD pack later.
4. For local multiplayer, connect your controllers and assign them under **Controls**. Versus supports up to four local players on desktop.

## Online Versus (Beta)

**2–4 players · One device per player · Crossplay beta · Protocol 6**

Everyone needs the same build and game revision. One desktop player hosts. Android joins new matches. There is no permanent public server. Room codes work on the relay that created them.

| Where you play | How to connect |
| --- | --- |
| Same Wi-Fi or Ethernet | On **Online**, enter a nickname, enable **Host on my local network** and create a room. Send the displayed LAN address and six-character code. |
| Over the internet | Use a [temporary Cloudflare Tunnel](launcher/ONLINE.md#temporary-cloudflare-tunnel), [named tunnel](launcher/ONLINE.md#named-cloudflare-tunnel) or [VPS](launcher/ONLINE.md#vps-with-docker-and-caddy). Everyone enters the same `wss://` address. |
| Dedicated server | Run the [Python relay](launcher/ONLINE.md#python-on-macos-linux-or-windows) or [Docker Compose](launcher/ONLINE.md#docker-compose). The source is in [launcher/relay.py](launcher/relay.py) and the desktop bundles include `OnlineServer`. |

Guests select **Join Room**. Once everyone is ready, the host starts the match. Your hand appears on your device without a VMU. Desktop players can move it to a separate window before sharing their game screen. Online play uses original textures.

Desktop sessions support ping indicators, CPU takeover, reconnecting, verified autosaves and rematches. **Desyncs, pauses and disconnects are possible.** Android cannot resume a running match. A full cross-platform game has yet to be verified on physical devices.

**[Read the online guide →](launcher/ONLINE.md)** Setup, room invites, privacy, reconnecting, saved games, firewall settings and troubleshooting.

## HD textures

> **HD Texture Pack Disclosure:** The optional HD texture pack was created using AI-assisted upscaling and image processing of the original game textures. It is an experimental visual enhancement, not a replacement of the original artistic work. All rights to the underlying artwork remain with their respective rights holders. The original textures remain available.

The optional 4× pack contains **5,786 PNG textures** in two ZIP files totaling 2.58 GB. It works offline. Allow at least 6 GB of free space for installation.

- **From GitHub** — Open **Extras** on desktop or **Settings** on Android and choose the HD download. The launcher verifies both files before activating the pack.
- **From disk** — Download [Part 1](https://github.com/ch1ppyone/shuffle-recomp/releases/download/hd-4x-v1/Shuffle-HD-4x-1.zip) and [Part 2](https://github.com/ch1ppyone/shuffle-recomp/releases/download/hd-4x-v1/Shuffle-HD-4x-2.zip). Keep both names unchanged. Choose **Import ZIPs** on desktop or **Import both HD ZIPs** on Android and select both together. Leave them compressed.
- **Existing folder on desktop** — Select **Choose folder**, point it at the PNGs and enable **HD texture pack**. Disable the option to return to the original artwork.

[Pack release](https://github.com/ch1ppyone/shuffle-recomp/releases/tag/hd-4x-v1) · [File sizes and SHA-256 values](launcher/assets/hd.json)

| Original | HD 4× |
| --- | --- |
| [![Original textures](docs/images/standard.png)](docs/images/standard.png) | [![HD textures](docs/images/hd.png)](docs/images/hd.png) |

Open either image at full size to compare the same frame and camera.

## Gallery

| Online lobby | Graphics and input |
| --- | --- |
| ![Online lobby](docs/images/online.png) | ![Extras](docs/images/extras.png) |
| **Android launcher** | **Android touch controls** |
| ![Launcher](docs/images/android-launch.png) | ![Android](docs/images/android-play.png) |

## Controls and saves

- Choose 4:3, expanded widescreen or ultrawide. Desktop video options include MSAA, edge smoothing, anisotropic filtering up to 16× and offline interpolation to 60 FPS. The simulation keeps its original timing.
- Configure keyboard and gamepad bindings, button prompts, rumble, HD dialogue text, shadows and separate music, effect and voice levels. Android hides touch controls when a controller is connected.
- Use **Saves** to choose a file and restore backups. Close the game before copying saves. Back up your files before uninstalling on Android. Online checkpoints are separate from regular saves.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Image rejected | Confirm the USA revision, include every track and prepare the image again. |
| Black window or slow rendering | Update your Vulkan driver. Try a lower resolution with MSAA and interpolation disabled. Include launcher logs when reporting a crash. |
| Room unavailable | Check that everyone uses the same server and build. A local address only works on that host. [Connection checklist](launcher/ONLINE.md#verify-the-setup). |
| HD verification failed | Check free space and download both official ZIPs again. The launcher verifies the files against the bundled manifest. |

## AI Usage & Contribution Policy

This project openly embraces AI-assisted development, including reverse engineering, code generation, debugging, optimization, documentation, and tooling.

Both human-written and AI-assisted contributions are welcome, provided they:

- Are properly tested and reviewed.
- Respect third-party licenses and attribution requirements.
- Do not redistribute proprietary game code or assets without authorization.
- Are maintainable and do not introduce unnecessary complexity.

Contributors are responsible for the quality and correctness of their submissions, regardless of the tools used.

**We judge contributions by their quality, functionality, and reliability — not by whether they were written by hand or with AI assistance.**

## Building and credits

[Build from source](docs/BUILD.md) · [Server sources](server) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Code license](LICENSE)

Built with [dreamcomp](https://github.com/danielgomesvieira2000/dreamcomp), [SDL3](https://github.com/libsdl-org/SDL), [MoltenVK](https://github.com/KhronosGroup/MoltenVK), [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) and [cdirip](https://github.com/jozip/cdirip).

**Sonic the Hedgehog and Sonic Shuffle © SEGA. Unofficial, non-commercial fan project by ch1ppyone.** This project is independent of SEGA and has no official endorsement. All other rights belong to their respective owners. The source code license does not grant rights to the game, characters, artwork, trademarks or music.
