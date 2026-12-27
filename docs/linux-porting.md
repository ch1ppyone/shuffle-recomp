# Linux Experimental — как перенести другой Dreamcast-рекомп по примеру Sonic Shuffle

Для разработчика, у которого есть рабочий рекомп на macOS или Windows и пока нет Steam Deck. Пример рассчитан на Dreamcomp, CMake, SDL3, Vulkan и лаунчер PyQt6. Для другого движка сохраняется порядок проверок. Имена целей, флаги, загрузчик диска и тестовые сцены берутся из проекта конкретной игры.

## 1. Определи, что уже работает

В Sonic Shuffle уже были переносимый движок, SDL3, Vulkan, кэш графических конвейеров и заготовка скрипта Linux. Мы собрали исполняемый файл Linux x86-64, проверили графический запуск, исправили сборку конвертера CDI, добавили профиль 16:10 и управление лаунчером с геймпада.

Перед переносом найди в своей игре следующие точки.

| Что найти | Где смотреть в Sonic Shuffle | Что адаптировать |
|---|---|---|
| Цель приложения | game/CMakeLists.txt | Имя порта в dreamcomp_add_port, цель sonicshuffle_boot и имя файла sonic-shuffle-recomp |
| Данные для транслятора | game/sonicshuffle.toml | Регион, хеш, исполняемый файл и все пути file. Адреса и таблицы релокаций принадлежат конкретной игре |
| Рендер | dreamcomp/engine/runtime/boot/boot_main.cpp | Размер буфера, проекция, размещение HUD, доступные параметры командной строки |
| Лаунчер | launcher/launcher.py и launcher/pad_navigation.py | Профиль экрана, навигация, запуск процесса, каталоги сохранений |
| Сборка и упаковка | scripts/package-launcher-linux.sh и launcher/package.py | Цели сборки, расположение ресурсов, библиотеки, лицензии |
| Проверки | launcher/test_handheld.py | Выбор пресета, параметры запуска и сохранение настроек |

## 2. Подготовь Linux x86-64

На Mac с Apple Silicon мы использовали Docker с платформой linux/amd64. Внутри работали инструменты Linux x86-64. Готовый ELF запускался без Proton. Виртуализация и программный Vulkan влияют на скорость.

Ниже приведён вариант для чистого контейнера Debian 13. В реальном прогоне использовался локальный образ Debian с пакетами из trixie. Чистый образ отдельно не проверялся. Команды запускаются из корня репозитория игры. На Mac укажи для WORK отдельную папку на внешнем диске. При сборке на нативном Linux контейнер необязателен.

```bash
WORK=$HOME/Recomp-Linux-Test
mkdir -p "$WORK"
docker run --rm -it --platform linux/amd64 \
  -v "$PWD:/src:ro" -v "$WORK:/work" \
  -w /work debian:trixie-slim bash
```

Внутри контейнера установи зависимости. Для иного проекта список может отличаться.

```bash
set -eu
uname -m
apt-get update
apt-get install -y --no-install-recommends \
  cmake ninja-build g++ pkg-config libsdl3-dev libvulkan-dev glslc \
  zlib1g-dev mesa-vulkan-drivers xvfb xauth fonts-dejavu-core \
  python3 python3-pyqt6 python3-pyqt6.qtwebsockets python3-pyqt6.qtsvg \
  pyinstaller libpython3.13 file
```

Ожидаемая архитектура — x86_64. Используй отдельную папку сборки. Объектные файлы, CMakeCache и конвертеры с Mac несовместимы с Linux.

## 3. Проверь доступ к данным игры

Подготовь исходники и извлечённые данные своей копии игры по инструкции её рекомпа. У Sonic Shuffle транслятор использует game/extracted/fs/1ST_READ.BIN и extracted/disc/fs/SUBPROG/*.BIN. Для запуска положи собственный образ в WORK под именем game.chd.

В нашем проекте extracted ссылался на каталог рядом с репозиторием. Внутри контейнера ссылка оказалась битой. Мы скопировали нужные файлы в рабочую папку с сохранением относительных путей. Ещё один вариант — явно подключить целевой каталог при запуске Docker. Проверь регистр имён на Linux.

Если все данные доступны в /src, можно собирать прямо из него. Иначе подготовь рабочую копию в /work/source и укажи SRC=/work/source. Данные игры не включай в распространяемый архив.

```bash
SRC=/src
test -r "$SRC/game/extracted/fs/1ST_READ.BIN"
test -r "$SRC/extracted/disc/fs/SUBPROG/TITLE.BIN"
test -r /work/game.chd
```

## 4. Собери игру и проверь графический движок

Ниже и далее команды относятся к Sonic Shuffle. Для другой игры замени цель, конфигурацию, имя бинарника и опции на имеющиеся в её исходниках.

```bash
cmake -S "$SRC" -B /work/native -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG" \
  -DDREAM_RENDERER=ON -DDREAMCOMP_FRONTEND=OFF \
  -DDREAM_BUILD_TESTS=OFF -DDREAM_WERROR=OFF > /work/configure.log 2>&1
grep 'Vulkan backend enabled' /work/configure.log
cmake --build /work/native --target sonicshuffle_boot --parallel 4
EXE=/work/native/game/sonic-shuffle-recomp
CFG="$SRC/game/sonicshuffle.toml"
file "$EXE"
ldd "$EXE"
"$EXE" --help
```

Проверь, что получился ELF x86-64, ldd находит библиотеки, а в конфигурации включён Vulkan. Dreamcomp может собрать консольную версию без графики, если пропущен glslc, SDL3 или Vulkan. При нехватке памяти уменьши число параллельных заданий. Самый тяжёлый файл транслятора у нас занимал около 62 МБ исходного C++.

## 5. Проверь запуск без графики, затем с графикой

```bash
cd /work
export HOME=/work/home
mkdir -p "$HOME"
"$EXE" --config "$CFG" --disc /work/game.chd --no-audio \
  --max-frames 650 --rtc-seed 123456789 --save-file /work/probe.sav >headless.log 2>&1
grep 'guest:' headless.log
```

Далее используй Xvfb как виртуальный монитор и Mesa Lavapipe как программный Vulkan. Проверь имя файла драйвера через ls /usr/share/vulkan/icd.d. Эти переменные нужны только для теста без GPU.

```bash
export VK_DRIVER_FILES=/usr/share/vulkan/icd.d/lvp_icd.json
export XDG_RUNTIME_DIR=/tmp/shuffle-runtime
mkdir -p "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
export SS_ORIGINAL=1 SS_EN_FONT="$SRC/launcher/assets/english-font.png"
export SS_AF=4 SS_EDGE_AA=1 SS_SKIP_BOOT=1
xvfb-run -a -s '-screen 0 1280x800x24' "$EXE" \
  --config "$CFG" --disc /work/game.chd --window --no-audio \
  --wide-view --render-aspect 1.6 --height 800 --msaa 1 --smooth60 \
  --rtc-seed 123456789 --save-file /work/probe.sav --max-frames 385 \
  --unthrottled --fullscreen --screenshot-at 140,320 >x11.log 2>&1
grep -E 'video:|window:|wrote screenshot' x11.log
```

Для второй проверки выбери игровую сцену с текстом и персонажами. В Shuffle мы создали отдельную папку для кадров, включили SS_DEBUG_MENU=1, SS_MG_CLEAR=1 и SS_QUICK_FRAMES=1375. В команде выше заменили предел на 3120, номера снимков на 200,400 и добавили параметры ниже.

```text
--press down@1000,down@1050,down@1100,a@1350 --hide-until-frame 2620
```

Для другого рекомпа запиши собственную последовательность ввода. В Shuffle снимки отсчитываются от показа окна. Проверь изображения вручную, включая края экрана, субтитры, кнопки и HUD. В нашем прогоне мини-игры было 500 показанных кадров, из них 250 интерполированных. Это счётчик кадров. Определять FPS по нему нельзя.

## 6. Добавь профиль и управление

- Добавь 16:10 в список форматов и 800 в список высот. Передавай 1.6 в проекцию и создавай буфер 1280×800. Проверь, что обработчик широкого экрана не заменяет 1.6 на 16/9 при запуске.
- В Shuffle профиль использует полный экран, AF ×4, MSAA выключен, сглаживание контуров включено, интерполяция в офлайне. Сначала проверь игровой таймер, физику и ввод. Менять скорость симуляции для повышения FPS нельзя.
- Проверь повторную загрузку Vulkan-кэша со второго запуска. Не включай локальный кэш драйвера в архив.
- Для лаунчера на Qt мы подключили SDL3. LB/RB меняют вкладки, крестовина и левый стик управляют фокусом, A подтверждает, B возвращает, Start запускает игру. Опрос действий приостанавливается на время игры. Проверь модальные окна и переподключение. Если Steam Input уже имитирует клавиатуру, доступен флаг --no-pad.
- Храни настройки и сохранения в каталоге пользователя. Проверь запуск из произвольной рабочей папки, пути с пробелами и отсутствие прав на запись в каталог приложения.

## 7. Собери архив и протестируй его отдельно

Для Shuffle вспомогательную программу cdirip пришлось пересобрать в режиме GNU C99. Скрипт упаковки рассчитан на структуру этого репозитория. При установке зависимостей через apt можно вызвать упаковщик напрямую без pip.

```bash
cd "$SRC"
bash scripts/build-cdirip.sh /work/tools
QT_QPA_PLATFORM=offscreen python3 -B -m unittest launcher.test_handheld launcher.test_profiles
python3 -B launcher/package.py --game "$EXE" --output /work/release \
  --cdirip /work/tools/cdirip
cd /work/release
./game/sonic-shuffle-recomp --config game/sonicshuffle.toml \
  --disc /work/game.chd --max-frames 650 --no-audio --save-file /work/packed.sav
xvfb-run -a -s '-screen 0 1280x800x24' ./SonicShuffleLauncher
```

Последняя команда держит окно открытым в виртуальном дисплее. Для ручной проверки на Linux с рабочим столом открой новый терминал и запусти ./SonicShuffleLauncher без Xvfb и без переменных тестового драйвера. Проверь, что архив содержит нужные лицензии, исходники распространяемых утилит и ресурсы, а временные адреса сервера, образы, дампы и сохранения исключены.

## 8. Что означает Linux Experimental

Уровень проверки Sonic Shuffle — Linux x86-64 в Docker на Apple Silicon, кадры мини-игры через программный Vulkan, запуск упакованного лаунчера и проверка навигации виртуальным геймпадом. Архив рассчитан на современную Linux-среду с SDL3 и Vulkan. На более старых системах проверь совместимость glibc и libstdc++.

До заявления о поддержке Steam Deck нужен тест на самом устройстве. Попроси тестировщика проверить запуск без Proton, звук, сон и пробуждение, раскладку, сохранения, время кадра и управление в меню и в игре. Запиши версию ОС, режим питания, частоту дисплея и результаты с интерполяцией и без неё. Для сетевой игры отдельно проверь синхронизацию с другой платформой.
