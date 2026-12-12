# Bin Day

A 3D recycling truck game for Windows, written in Python. Drive round a town emptying kerbside bins into your truck, decide
whether to tip at the nearby transfer station or make the long haul to the landfill, then clock on at the sorting line.
Built for a controller, with a keyboard fallback.

## Play it

1. Download **`BinDay.exe`** from the [latest release](https://github.com/asherwin86/recycling-game/releases/latest).
2. Run it. It's a single file with the music built in. The first launch takes a few seconds to unpack.

Windows may show a SmartScreen warning because the exe isn't code-signed. Choose **More info**, then **Run anyway**.

If the game ever fails to start, it writes the error to `crash.log` next to the exe.

## The jobs

### Kerbside runs
Three runs, one per bin colour: **recycling** (yellow lids), **general waste** (red) and **garden waste** (green). Each
run is a 10 minute shift around a town of about 100 houses.

1. **Grab** a bin with the truck's arm and swing it over the hopper at the back.
2. **Tip** it in. The arm refuses bins of the wrong colour, and the first time you try one you're fined $25 (your balance
   can go negative). Each wrong bin is only fined once.
3. **Pack** the hopper with the compactor blade. The hopper holds 70 kg of loose waste and the truck body holds 420 kg
   packed, so you can't just keep tipping.
4. **Dump** the load when you're full. You have two choices:

| | Transfer station | Landfill |
|---|---|---|
| Distance | Close | Far across town |
| Tip time | 4 seconds | 12 seconds |
| Catch | The bunker holds 1,500 kg and only drains slowly, so it can be full | Never full |

You're paid per bin and per kilogram tipped, so a good shift is about planning your route and your dumps.

### Sorting line at the MRF
Two conveyor belts, one per stick. When an item reaches the pick zone, flick that stick toward the right chute:

| Flick | Material |
|---|---|
| Up | Paper |
| Right | Plastic |
| Down | Glass |
| Left | Metal |

Black bags are contamination, so **leave them on the belt**. Correct sorts build a combo, and mistakes cost points.
The shift is 60 seconds.

### Coming soon
Skip bin truck, front loader, e-waste and bulky pickup are on the menu as placeholders.

## Controls

| | Controller | Keyboard |
|---|---|---|
| Steer | Left stick | A / D |
| Accelerate / brake and reverse | RT / LT | W / S |
| Move the arm | Right stick | Arrow keys |
| Grab or release a bin | A | Space |
| Pack the hopper (hold) | RB | F |
| Tip a load at a dump site (hold) | X | E |
| Camera: chase or high | Y | Tab |
| Horn | B | H |
| Gyro fine-aim for the arm (hold) | LB | not available |
| Gyro steering (tilt like a wheel) | Turn on in the menu | not available |
| Recentre gyro steering | Left stick click (L3) | not available |
| Pause | Start | Esc |
| Next track | View / Back | N |
| Menu | Stick or D-pad, A to select | W / S or arrows, Enter |

Xbox, PlayStation and Switch Pro controllers work through SDL's standard gamepad mapping, including rumble. You can
plug a pad in or out at any time.

### Gyro

If your pad exposes a gyro to games, it can do two things:

- **Arm fine-aim:** hold LB and tilt the controller to nudge the arm.
- **Gyro steering:** turn **Gyro steering** on in the main menu or pause menu, then hold the controller like a steering
  wheel and tilt it left or right (about 40 degrees is full lock). It adds to the left stick, so you can use both.
  The menu shows a live tilt bar so you can check it turns the right way; choose **On (reversed)** if it doesn't.
  Click the left stick (L3) to make your current pose "straight ahead". Steering by tilt pauses while you hold LB. The
  setting is remembered in `settings.json` next to the game.

Gyro steering is off by default, so setting the controller down never steers by accident.

Not every pad shows its gyro to games:

- **Works:** the PlayStation DualShock 4 (gyro steering confirmed working), and the Switch Pro Controller and
  DualSense, which expose their gyro in the same way but haven't been tried.
- **No gyro:** Xbox controllers don't have one at all.
- **Hidden:** some pads have a gyro that games can't read. The 8BitDo Ultimate 2 Wireless (PC model) didn't expose it
  in D-input mode.

When the game can't read a gyro, the menu says **unavailable**. Arm fine-aim (LB) hasn't been confirmed by hand yet.

## Music

The release exe has five tracks built in. Add your own by putting `.mp3` files in a `music-preset/` folder next to
`BinDay.exe`; they join the shuffled playlist.

Music in the release:

- Kevin MacLeod (incompetech.com), "If I Had a Chicken", licensed under [Creative Commons: By Attribution 4.0](https://creativecommons.org/licenses/by/4.0/)
- Silent Partner, "Blue Skies" and "Spring In My Step"
- Media Right Productions, "Jazz In Paris"
- YouTube Audio Library, "Outer Space"

The music is not in this repository, so running from source is silent until you add an `.mp3` to `music-preset/`.
Sound effects are synthesised in code.

## Run from source

You need Windows and a recent Python 3 (developed and tested on 3.14).

```
pip install -r requirements.txt
python main.py
```

Or double-click `run.bat`. The dependencies are [Panda3D](https://www.panda3d.org/) for the 3D view and
[pygame-ce](https://pyga.me/) for controllers, audio and the on-screen HUD.

## Build the exe

```
pip install pyinstaller
build_exe.bat
```

This produces a single `dist\BinDay.exe`. Anything in `music-preset/` is embedded inside it.

## Tuning

Everything you're likely to want to change is in [`game/config.py`](game/config.py): shift length, truck and hopper
capacities, pay rates, transfer station and landfill times, truck speed, arm reach, gyro sensitivity, and graphics
(shadows, shadow quality, MSAA). If the game runs slowly on your GPU, set `MSAA_SAMPLES = 0` or `SHADOWS = False`.

## Tests

```
python tests/smoke.py
python tests/pad_test.py
```

- `smoke.py` plays through the game headlessly with scripted input: driving, grabbing, tipping, packing, both dump
  sites, pausing, the results screens, the sorting line, and a random-input soak test. It saves screenshots to `tests/out/`.
- `pad_test.py` drives the real controller code with an SDL virtual gamepad: connecting, sticks, triggers, buttons,
  unplugging, hot-plugging, and starting the game with a pad already attached.

On real hardware, gyro steering has been tried on a PlayStation DualShock 4 and works well, and an Xbox Series
controller and an 8BitDo Ultimate 2 Wireless are recognised without errors. Rumble and the LB arm fine-aim haven't been
confirmed by hand, so bug reports are welcome.

## How it's put together

| File | What it does |
|---|---|
| `main.py` | Window, lighting, HUD compositing, game state stack |
| `game/world.py` | Town layout, houses, bins, facilities (pure simulation) |
| `game/truck.py` | Driving physics and collisions |
| `game/kerbside.py` | The kerbside job: arm, packing, dumping, HUD |
| `game/sorting.py` | The sorting line |
| `game/screens.py` | Menu, pause and results screens |
| `game/scene3d.py`, `game/meshes.py` | The 3D scenes, built from code with no model files |
| `game/inputs.py` | Controller (SDL), keyboard and gyro |
| `game/audio.py` | Music playlist and synthesised sound effects |
| `game/settings.py` | The few saved settings (gyro steering mode) |
| `game/config.py` | Tunable settings |

The simulation runs in a flat 2D world and the 3D views are drawn from it, which keeps the game logic simple to test.

## Licence

[MIT](LICENSE). The bundled music has its own licences, listed above.
