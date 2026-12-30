<div align="center">

<img src="docs/images/logo.png" width="325" alt="Sonic Shuffle Recompiled">

# Sonic Shuffle Recompiled

**The Dreamcast party game on desktop and Android. Play together on the couch or across the internet.**

[![Release](https://img.shields.io/badge/release-3.0-1267cf?style=flat-square&logo=github)](https://github.com/ch1ppyone/shuffle-recomp/releases/tag/v3.0.0)
[![Online](https://img.shields.io/badge/Online_Versus-BETA-ffca34?style=flat-square)](launcher/ONLINE.md)
[![HD](https://img.shields.io/badge/HD_textures-4%C3%97-007a82?style=flat-square)](#hd-textures)
![Disc](https://img.shields.io/badge/Dreamcast-USA_%C2%B7_Europe_%C2%B7_Japan-343943?style=flat-square)
[![AI-assisted](https://img.shields.io/badge/AI--assisted-7950f2?style=flat-square)](#ai-usage--contribution-policy)

[Downloads](#downloads) · [Discs](#supported-discs) · [Quick start](#quick-start) · [Mods](#version-30) · [Online](#online-versus-beta) · [HD textures](#hd-textures) · [Saves](#controls-and-saves) · [Build guide](docs/BUILD.md) · [AI policy](#ai-usage--contribution-policy)

</div>

> **Bring your own game.** Use your own [supported Dreamcast disc](#supported-discs). The downloads contain no disc image. Sonic the Hedgehog and Sonic Shuffle © SEGA. Unofficial, non-commercial fan project by ch1ppyone.

> **AI-assisted development:** This project was developed with extensive assistance from AI coding tools, including OpenAI Codex.
>
> **Experimental project:** This project is an experiment exploring how far AI-assisted reverse engineering, game recompilation, and software development can go.

## Downloads

**New in 3.0** · Play with up to 27 characters, watch Station Square flood over seven stages, or race downhill in City Escape. Each addition is optional. For a first game, download just the application for your device and select your own disc.

**Русская локализация 1.0 для Dreamcast**. [Скачайте патчер для Windows, macOS или Linux](#standalone-dreamcast-patcher) либо [архив с тремя патчами xdelta и инструкциями](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-RU-1.0-All-Regions.zip). Для установки нужен свой диск США, Европы или Японии. Мы уточнили диалоги по японскому оригиналу, обновили подписи к снимкам в альбоме и перевели финальные титры. [Инструкция на русском](launcher/STATION.md).

**30 December update** · Story mode now continues after character selection with the gameplay client. The card table shows the extra characters’ portraits. In a solo match against CPUs, you can see your own cards without a VMU. We also fixed running animations in character select, updated Windows video playback and reduced GPU work on Android. See [Windows mods and saves](#windows-mods-and-saves) and [Android performance settings](android/README.md).

**Updating an existing 3.0 installation?** Finish your match and back up your saves. Install the latest client and keep your packs. If you have an older Russian translation, download [Russian 1.0](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Russian-3.0.zip) in **Mods**. To update a translated Dreamcast disc, create a fresh CDI from your original copy.

**Upgrading from 0.2.0?** Finish any ongoing match in the old build, back up your saves and extract 3.0 into a fresh folder. Keep the previous installation until you have checked your slots. Update everyone in an online group together. On Android, read [which APK to install](#android-saves) before changing anything.

| Platform | Download 3.0 | Start here |
| --- | --- | --- |
| macOS · Apple silicon | [ZIP](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Mod-Loader-3.0-macOS-arm64.zip) | Extract and open **Sonic Shuffle Recompiled.app**. The app is ad-hoc signed and has not been notarized. |
| Windows · x64 | [ZIP](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Mod-Loader-3.0-Windows-x64.zip) | Extract the entire archive and open `SonicShuffleLauncher.exe`. [Install mods and copy saves](#windows-mods-and-saves). The Windows executables are unsigned. |
| Linux · x86-64 | [tar.gz](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Mod-Loader-3.0-Linux-x86_64.tar.gz) | Extract and run `./SonicShuffleLauncher`. [Dependencies and Steam Deck notes](launcher/LINUX.md). |
| Android · arm64 | [APK](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Shuffle-3.0-Android-arm64.apk) | Android 8 or later with Vulkan. The main APK uses the new release certificate. |
| Online server | [Python and Docker](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Shuffle-Server-3.0.zip) | Extract and follow the [hosting guide](launcher/ONLINE.md#run-a-server). |

[Optional mods](#version-30) · [English guide](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-3.0-Guide-EN.pdf) · [Инструкция на русском](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-3.0-Guide-RU.pdf) · [SHA-256](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/SHA256SUMS.txt) · [Release notes](https://github.com/ch1ppyone/shuffle-recomp/releases/tag/v3.0.0) · [Report a problem](https://github.com/ch1ppyone/shuffle-recomp/issues)

## Supported discs

Install one application for your platform and select one supported image. The launcher detects the region from the boot program and starts the matching client automatically. Save slots stay separate between regions.

| Disc | Product and revision | Local languages |
| --- | --- | --- |
| USA | MK-51060 V1.000 | English |
| Europe | MK-5106050 V1.000 | English, French, German and Spanish |
| Japan | HDR-0125 V1.001 | Japanese |

**One disc is enough.** If you own the European or Japanese release, you can play with people using the other two regions without supplying a second image. The launcher leaves your original image untouched.

| What you launch | Which game data and saves you use |
| --- | --- |
| Local play with the base game, HD textures or the Russian translation alone | The selected region's own client, languages and local slots. |
| Online play, any of the four gameplay packs, or desktop AI Upscale | A shared English client with optional Russian. Europe and Japan use a separate set of local slots in this mode. Online checkpoints are separate too. |

On Europe and Japan, the launcher uses the bundled `Europe.sscompat` or `Japan.sscompat` patch and your disc to prepare a local cache for the shared client. Allow up to **1.1 GB per region** in addition to the image and your packs. Let preparation finish. If a local save seems to have disappeared, return to the same disc, gameplay packs and movie setting you used to start that game.

With **Russian** enabled, USA and Japan gain a **Language** entry below **File Select**. Europe gains a fifth language in its existing menu. Selecting a language restarts the game. Check your slot again when the menu returns. [Exporting a Russian Dreamcast disc](#export-a-russian-dreamcast-disc) is a separate desktop option for all three regions.

For a build from source, see [regional clients and optional data](docs/BUILD.md#regional-clients). Release downloads below refer to the full distribution.

## Quick start

1. Install the build for your device. Keep your image and track files together. The launcher accepts **CHD v5, GDI, CUE, CDI or a ZIP containing one GDI and its tracks**. An image must match the supported game revision.
2. On desktop open **Game → Browse → Prepare image**. On Android use **Select Disc** and include all tracks when selecting a multi-file dump.
3. Choose a save slot and press **Launch Game**. Start with the original textures. You can install the optional HD pack later.
4. For local multiplayer, connect your controllers and assign them under **Controls**. Versus supports up to four local players on desktop.

### Windows mods and saves

`Mod-Loader-3.0-Windows-x64.zip` includes the launcher and the game client. Use **Extract All** to unpack it into a fresh folder. Keep your old installation and saves until you have checked your progress.

1. Open **Sonic Shuffle Recompiled → SonicShuffleLauncher.exe** in the new folder. Under **Game → Browse…**, select your Dreamcast disc image. Wait for **Ready to launch** or click **Prepare image** if needed.
2. To add [Characters](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Characters-3.0.zip), leave `Characters-3.0.zip` compressed. In **Mods → Install a Mod**, select **19 extra characters**, click **Import ZIP** and pick that file. Check that **19 extra characters** is ticked under **Active Mods**.
3. Choose a slot in **Saves**, click **Launch Game** and open **VS Mode** to see the expanded roster. Story keeps its four original heroes. Repeat step 2 with the matching menu entry for each additional [pack](#version-30).

**Bring over a completed base-game save**

Use a 2,080-byte `.sav` slot from Sonic Shuffle Recompiled for the same disc region. A full 128 KiB Dreamcast VMU image needs extraction first. Renaming it to `.sav` will fail validation.

1. Close the game and keep the launcher open. Select the original disc, turn off the four gameplay packs and **AI Upscale**, then choose **Game → Start at → Main Menu** if available. Check **Saves** first. Your progress may already be there.
2. Choose a slot marked **New game**, for example **Save File 2**, and click **Open folder**. If all slots are occupied, select the one you want to replace and click **Back up now** first.
3. In the folder that opens, create `Backups\Slot-2` if needed. Copy your old save into it as `Completed.sav`. Keep the original file. For another slot, use its number throughout.
4. Click **Save File 2** again to refresh the list. Under **Backups**, select **Completed**, click **Restore selected backup** and confirm. The launcher checks the file before writing `Slot-2.sav`. Launch the game and check your progress in slot 2.

**Where did my save go?** Each disc region and gameplay pack combination has its own slots. With a USA disc and only Characters enabled, slot 2 uses `StationSquare\Packs\R\Profile-2\Versus.sav` under `%LOCALAPPDATA%\SonicShuffle`. Turning Characters off returns to `Saves\Slot-2.sav`. Europe and Japan also use separate **Common** slots with AI Upscale alone. Use **Saves → Open folder** after setting your disc and packs to find the active folder, including under [RecompLauncher](#recomplauncher).

## Version 3.0

Choose any combination in **Mods**. On desktop use **Download from GitHub** or select the matching archive with **Import ZIP**. On Android use **Import ZIP** and match the host’s gameplay and translation packs for online play. Keep each ZIP compressed. See the [installation guide](launcher/STATION.md) and [online compatibility](launcher/ONLINE.md#optional-mods-on-desktop).

| Optional pack | What it adds |
| --- | --- |
| [VS Modes](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/VS-Modes-3.0.zip) | House rules, Board Remix, Duel VS, tournaments and card duels |
| [Characters](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Characters-3.0.zip) | 19 additional playable characters with board abilities and Battle attacks |
| [Station Square](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Station-Square-3.0.zip) | A sixth VS board, rising water, guardians and the Chaos Escape finale |
| [City Escape](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/City-Escape-3.0.zip) | A bonus downhill race that can appear on any board |
| [Russian](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Russian-3.0.zip) | Russian text and graphics for the original game and mods in SD and HD |
| [AI Upscale](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/AI-Upscale-3.0.zip) | Six optional AI-upscaled movies at 1440 × 1080 on desktop. The original videos remain available. |

**First game with mods** · Enable **Station Square** and **Characters** in the launcher, then press **Launch Game**. Start **VS Mode**, pick your players and scroll past Fourth Dimension Space in the board carousel. If you also enabled **New VS modes**, choose **Board Game → Classic** first. Story keeps its original four heroes and boards.

### Station Square and Chaos Escape

Station Square is a sixth VS board. Follow the train, take a manhole down to the sewers or ride the lift to Twinkle Park. The stone count changes the routes you can take.

| Stones | What changes |
| --- | --- |
| 0/7 | The streets are dry. Watch for traffic outside the station. |
| 1/7–2/7 | Rain starts. Water bursts through manholes and the tunnel floods more often. |
| 3/7–4/7 | Water reaches the lower streets. A shortcut closes, but players already there can still leave. |
| 5/7–6/7 | Traffic stops, Chaos 0 appears more often and the last train departs automatically as the alarm sounds. |
| 7/7 | Void calls forth Perfect Chaos. Race down Speed Highway to the fountain in **Chaos Escape** before the final standings. |

At night, face **ZERO**, **E-101 Beta Mk II** and **Chaos 4** near City Hall. **Chaos 6** guards the seventh stone. To practise the finale directly, choose **Sonic’s Room → Mini Game Select → Stage Clear → Chaos Escape**.

### Characters and abilities

The Characters pack adds **Shadow, Metal Sonic, Tikal, Chaos 0, Mephiles, Dr. Eggman, Vector, Espio, Charmy, Jet, Rouge, E-123 Omega, Blaze, Cream with Cheese, Silver, Infinite, Zavok, Storm and Wave**. Cheese accompanies Cream and shares her slot. The 19 newcomers have individual Battle moves and no voice lines.

Highlight a new character in VS and press **Y** to read their board ability and S-card attack. Vector earns three rings at the first junction on his route and breathes fire in Battle. Cream directs Cheese to attack once with a regular card and twice with an S card.

### New VS modes and Card Clash

| Choose in VS | What you can do |
| --- | --- |
| **Board Game** | Play Classic, Party, Blitz or Chaos Mode. Use Board Remix to edit spaces on the five original boards. |
| **Duel VS** | Play a board with two local players, no CPU turns and a pool of mini-games suited to two players. |
| **Competitions** | Start a Tournament, Teams 2×2 or Elimination series. Between tournament boards, choose **Continue** to resume. |
| **Mini-Games** and **Minigame Marathon** | Pick from 49 original mini-games or play a series. Use **Play again** for a rematch with the same players. In Chaos Escape choose **Race again**. |
| **Card Duels** | Practise without staking rings. To trigger a duel during a board game, follow the steps below. |

**Try Card Clash on a board**

1. Enable **New VS modes**. Choose **VERSUS → Board Game → Party → House rules**.
2. Set **Game** to **Card Clash**. Change **Extra duels** from 0% to 25% for occasional duels or 100% to try it on the next eligible space. Set **Stake** and choose **Done → Play**.
3. Pick a board and land on a regular blue or red ring space. Traps and special events can take priority. Choose a rival, then match the top card by colour or symbol. Empty your hand first to win the stake.

When you play against three CPUs, your cards appear on the board and in the card picker. Press **F6** on desktop to hide or show the fan. With multiple local players, the game keeps the shared display rules.

Classic and Duel VS skip House rules. With **Fair CPU** enabled, the CPU can plan around cards in its own hand. If Amy holds a six, she can choose it. If she takes one of your hidden cards, she has to pick blind.

### City Escape

Enable **City Escape** to add the race to the random mini-game draw on every available board, including two-player Duel VS. It works without Station Square. You have **45 seconds** to score as many cars as possible.

Steer with the stick or D-pad, press **A** to ram and **B** to jump. Jump through the double arrows for a speed boost. You score one point for each car you ram, land on or hit in a chain reaction. A rolling car can keep the chain going until it breaks apart.

### Movies, textures and title screen

On desktop, uncheck **Game → Skip intro** to see the opening. The six original 320 × 240 movies play in a centred 640 × 480 area. **AI Upscale** plays them at 1440 × 1080 in 4:3 with the original game audio. Windows uses Media Foundation for playback. The updated player handles format changes and decoders that report 1088 rows for a 1080-line frame.

You can enable **AI Upscale** on its own. If you updated over an older installation, check that **Mods → AI Upscale** points to the folder containing `MV000.mp4` through `MV005.mp4`. Start **Launch Game** with **Skip intro** off. The game log records the selected folder and whether the intro was skipped. On Windows, look for `Movie MV000: AI Upscale active` followed by the resolution and pixel format. If the log says `Movie MV000: using the original video.`, the game played the original movie. Include the preceding decoder messages when reporting a problem.

Under **Extras → Title screen logo**, choose **Original · Dreamcast** or **New · Recompiled**. For the HD assets bundled with Station Square and City Escape, enable **HD texture pack** and leave the folder empty. The [two-part HD download](#hd-textures) covers the original game.

### Export a Russian Dreamcast disc

**Windows, macOS and Linux** can export a Russian 1.0 disc from any [supported USA, European or Japanese copy](#supported-discs). The latest desktop archives include all three patches. For the recompiled game on desktop or Android, install [Russian-3.0.zip](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Russian-3.0.zip) directly in **Mods**.

1. Open **Extras → Dreamcast → Export Russian CDI · 1.0**.
2. Select your original CHD, a GDI with its tracks alongside it, or the raw third track (`track03.bin`, 2,352 bytes per sector). The launcher checks track 3 and picks the matching patch.
3. Choose a new `.cdi` filename on a drive with **2 GB free**. Wait for **Russian CDI verified and saved**. The launcher leaves the source intact and refuses to overwrite an existing file.

The CDI keeps the original disc’s boot header and region. All three versions use the US game code and files with Russian text and graphics and the original US voice tracks. We tested all three images in Flycast with a Dreamcast BIOS through the first Russian dialogue in Story Mode. We also checked 338 distinct lines across 17 story episodes in Flycast. Physical hardware remains untested. CD-R use requires MIL-CD support. If a dark stripe appears during the title animation, try **Video → Full Framebuffer Emulation** in Flycast. This limits the internal resolution to 640 × 480.

#### Standalone Dreamcast patcher

[Windows x64](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-RU-Patcher-1.0-Windows-x64.exe) · [macOS arm64](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-RU-Patcher-1.0-macOS-arm64.zip) · [Linux x64](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-RU-Patcher-1.0-Linux-x64.tar.gz)

Open your disc image and choose a new CDI filename. The patcher detects the region, downloads the matching delta and verifies the result. It leaves the original disc intact and works without the recompilation. If you already have the matching `.xdelta` from GitHub or the author's repository, keep its original filename and put it next to your disc image. The patcher checks the file and works offline.

[Patcher source and build instructions](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-RU-Patcher-1.0-source.zip)

[All three patches and both PDF guides](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-RU-1.0-All-Regions.zip) · [English guide](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-3.0-Guide-EN.pdf) · [Инструкция на русском](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-3.0-Guide-RU.pdf)

For manual installation, use the patch for your disc with xdelta3. Page 3 of either guide has the commands. Page 4 lists the file sizes and SHA-256 checksums.

[USA .xdelta](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-USA-RU-1.0-track3.xdelta) · [Europe .xdelta](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-Europe-RU-1.0-track3.xdelta) · [Japan .xdelta](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Sonic-Shuffle-Japan-RU-1.0-track3.xdelta) · [Build requirements](docs/BUILD.md#dreamcast-translation)

### RecompLauncher

Desktop packages include [recomplauncher.json](recomplauncher.json) next to the executable
or the macOS app. Select your disc in [RecompLauncher](https://recomplauncher.com/).
Play opens the Shuffle launcher, which prepares the image automatically. Choose your mods
or online room there, then press **Launch Game**.

RecompLauncher can set the aspect ratio, display mode, MSAA, interpolation, master volume
and save slot. It uses a separate profile. The backup list covers the three local save slots,
mod profiles and online checkpoints. Your disc image, installed packs and local paths stay
out of that list. Starting Shuffle normally keeps using your existing profile.

## Online Versus (Beta)

**2–4 players · One device per player · Crossplay beta · Protocol 6**

Players can mix regions in one room. Use matching online builds and gameplay packs. One desktop player hosts. Android joins new matches. There is no permanent public server. Room codes work on the relay that created them.

**Playing with mods** · On desktop, enable **Online → Play online with active mods**. Everyone should enable the same gameplay packs and versions. Match the host’s Russian translation setting too. External HD textures and desktop AI Upscale can differ. On Android, import the matching ZIPs and set the same options before joining. For an original-game room, leave the modded online option off.

| Where you play | How to connect |
| --- | --- |
| Same Wi-Fi or Ethernet | On **Online**, enter a nickname, enable **Host on my local network** and create a room. Send the displayed LAN address and six-character code. |
| Over the internet | Use a [temporary Cloudflare Tunnel](launcher/ONLINE.md#temporary-internet-session-on-macos), [named tunnel](launcher/ONLINE.md#over-the-internet) or [VPS](launcher/ONLINE.md#run-a-server). Everyone enters the same `wss://` address. |
| Dedicated server | Run the [Python relay](launcher/ONLINE.md#standalone-relay) or [Docker Compose](launcher/ONLINE.md#docker-compose). The server source is in [launcher/relay.py](launcher/relay.py). |

Guests select **Join Room**. Once everyone is ready, the host starts the match. Your hand appears on your device without a VMU. Desktop players can move it to a separate window before sharing their game screen. Classic online play uses original textures.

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

### Desktop video and saves

**Resume a local VS game** · Select the same disc, slot, packs, language and HD settings. In **Mods → Local VS**, check **Continue the unfinished VS game in this profile**, then launch. The game replays the match to the beginning of the saved turn. A long game can take several minutes to restore. For an online match use [the online recovery steps](launcher/ONLINE.md#continue-a-saved-match).

On desktop, select **16:9**, **MSAA 4×** and **60 FPS** on the Video tab.
The equivalent command-line options are `--wide-view --msaa 4 --smooth60`.
The camera shows more geometry at the sides while the interface stays centred.
The main menu's animated tunnel fills the wider view. The in-game picker lets you switch files with Left and Right, then confirm with A.
A star marks an existing file. The launcher’s Saves tab chooses the initial highlight.
Quick launches use temporary saves. [Transfer a completed save](#windows-mods-and-saves) using the desktop launcher's backup controls.
Outside RecompLauncher, starting a USA disc at **Main Menu** with **Save File 1** and gameplay packs off imports a compatible legacy save into an empty first slot and keeps the original VMU image. On Windows the launcher checks `%APPDATA%\dreamcomp\sonicshuffle\vmu_a1.bin`.
Some scenes only supply graphics for the original 4:3 area. Use 4:3 for those
scenes. MSAA falls back to a supported sample count.

Vulkan uses up to 16× anisotropic filtering for linearly filtered textures
that repeat, have mipmaps or request trilinear filtering. Point sampling stays
unchanged. Set `DREAM_NO_ANISO=1` before launch to disable anisotropy.

The 60 FPS option uses the game's original clock. It inserts an intermediate
view between consecutive 30 Hz draws and leaves native 60 Hz sequences alone.
It skips interpolation on detected cuts and when a CPU overlay or framebuffer
write-back requires a readback. On slower GPUs, try **Video → Fast · 1×**.
It sets resolution and filtering to 1× and disables MSAA, outline smoothing and interpolation.
When the game draws the same frame across two refreshes, Fast can reuse the displayed
image. Input, audio and network updates keep their original timing. Scenes that supply
a new frame every refresh still display each frame. Press F10 to see the frame rate
and game speed. A speed of 1.00× means the game clock is keeping up.

### Android saves

Android keeps three save files in the app’s private files directory. For example, the first slot is stored here.

```text
Android/data/dev.ch1ppy.sonicshuffle/files/saves/Slot-1.sav
```

**Keep the installed app and its data until you have verified your backup.** Clearing storage or uninstalling removes the copied image and saves.

- **New installation or an existing release-signed installation** — install the main APK.
- **Android 9 or later, upgrading from the previous development certificate** — install the [one-time transition APK](https://github.com/ch1ppyone/shuffle-recomp/releases/download/v3.0.0/Shuffle-3.0-Android-arm64-transition.apk) over the existing app. Open the launcher, check your saves, then install the main APK over it. If Android rejects either update, stop and keep the installed copy.
- **Android 8 or 8.1, upgrading from the previous development certificate** — these versions cannot switch signing keys in place. The transition APK still uses the previous certificate on these devices. Back up and verify the whole saves folder before migrating to a clean installation.

The SHA-256 fingerprint of the 3.0 release certificate is `76bb89673a2002633b1910d8785565c3015b26719afb31726f850866ae3f5396`.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Image rejected | Check the [disc revision](#supported-discs), include every track and prepare the image again. |
| Local game only | Check free space and keep the whole extracted launcher folder together. On desktop choose **Prepare image** again. If needed, use **Rebuild**. |
| Station Square is missing | Enable the Station Square pack, start VS and check the regular board carousel. The board sits between Fourth Dimension Space and Emerald Coast. |
| Card Clash never starts | In Party, check **House rules → Extra duels**. At 0% the extra encounters are disabled. |
| Online packs do not match | Compare all four gameplay packs and Russian with the host. Reimport the matching 3.0 ZIPs, then rejoin the room. |
| Black window or slow rendering | Update your Vulkan driver. Try a lower resolution with MSAA and interpolation disabled. Include launcher logs when reporting a crash. |
| Room unavailable | Check that everyone uses the same server and build. A local address only works on that host. [Connection checklist](launcher/ONLINE.md#troubleshooting). |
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

3.0 runs the recompiled SH-4 game code natively. The [source build](docs/BUILD.md) covers the base port, launcher and relay. Building a specific regional client requires the matching disc. The full downloadable packages also contain NativeVS, compatibility patches and other resources built separately. Use the [platform downloads](#downloads) to play with the optional packs.

[Build from source](docs/BUILD.md) · [Server sources](server) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Code license](LICENSE)

Built with [dreamcomp](https://github.com/danielgomesvieira2000/dreamcomp), [SDL3](https://github.com/libsdl-org/SDL), [MoltenVK](https://github.com/KhronosGroup/MoltenVK), [PyQt6](https://www.riverbankcomputing.com/software/pyqt/) and [cdirip](https://github.com/jozip/cdirip).

**Sonic the Hedgehog and Sonic Shuffle © SEGA. Unofficial, non-commercial fan project by ch1ppyone.** This project is independent of SEGA and has no official endorsement. All other rights belong to their respective owners. The source code license does not grant rights to the game, characters, artwork, trademarks or music.
