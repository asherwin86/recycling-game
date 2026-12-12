# Bin Day

A 3D recycling truck game for Windows, built in Python. Best played with a controller.

```
pip install -r requirements.txt
python main.py
```

(or double-click `run.bat`)

## Music

Put `.mp3` files in a `music-preset/` folder next to `main.py` and they play as a shuffled playlist. The repo
doesn't include any music (licences vary per track), so a fresh clone is silent until you add some.

When you build the exe (below), everything in `music-preset/` is embedded inside `BinDay.exe`. Players can still add
more tracks by putting a `music-preset/` folder next to the exe.

## Build the exe

```
pip install pyinstaller
build_exe.bat
```

This makes a single `dist\BinDay.exe` with the music embedded. If it ever fails to start, it writes the error to
`crash.log` beside it.

## Jobs

- **Kerbside runs**: recycling (yellow lids), general waste (red) and garden waste (green). Drive the town,
  grab bins with the arm, tip them in the hopper, pack the hopper, and dump the load.
  - **Transfer station**: close and quick to tip, but its bunker fills up and drains slowly.
  - **Landfill**: far away and slow to tip, but never full.
- **Sorting line at the MRF**: two belts, one per stick. Flick toward the right chute.

## Controls

| | Controller | Keyboard |
|---|---|---|
| Steer | Left stick | A / D |
| Drive / brake + reverse | RT / LT | W / S |
| Arm | Right stick | Arrow keys |
| Grab / release bin | A | Space |
| Pack hopper | RB (hold) | F |
| Tip load at a dump site | X (hold) | E |
| Camera: chase / high | Y | Tab |
| Horn | B | H |
| Gyro arm aim (pads with a gyro) | LB (hold) | n/a |
| Pause | Start | Esc |
| Next track | View / Back | N |

## Layout

- `main.py`: window, lighting, HUD compositing, state stack
- `game/world.py`: town layout, houses, bins, facilities (pure simulation)
- `game/truck.py`: driving physics and collisions
- `game/kerbside.py`: the kerbside job (arm, packing, dumping, HUD)
- `game/sorting.py`: the sorting job
- `game/scene3d.py`, `game/meshes.py`: the 3D views, built from code (no model files)
- `game/inputs.py`: controller (SDL) + keyboard + gyro
- `game/audio.py`: music playlist from `music-preset/` and synthesised effects
- `game/config.py`: tunables (shift length, capacities, gyro sensitivity, graphics)
- `tests/smoke.py`: headless scripted play-through that also saves screenshots to `tests/out/`
