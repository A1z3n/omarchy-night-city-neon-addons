# Night City Neon Addons

The two visual extras for the [Night City Neon](https://github.com/A1z3n/omarchy-night-city-neon-theme)
Omarchy theme, in one plugin:

- **Wallpaper aura** — the bright pixels in the wallpaper lift with the music
  and bloom on a kick, and the picture flinches a little. It is drawn by the
  shell on the Bottom layer, above the still and below every window, and only
  while an MPRIS player (or `forceActive`) is running.
- **Bar spectrum** — five audio bars next to the playing track in the bar.

Both read the default sink with `parec` and FFTW; nothing else is required.

## Install

After installing the theme:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/A1z3n/omarchy-night-city-neon-addons/main/install.sh)
```

or manually:

```bash
omarchy plugin add https://github.com/A1z3n/omarchy-night-city-neon-addons --enable --yes
omarchy bar move alexey.night-city-neon --after omarchy.media
omarchy restart shell
```

The plugin has id `alexey.night-city-neon`; it installs to
`~/.config/omarchy/plugins/alexey.night-city-neon`.

## Tune

`Service.qml`:

```qml
property real glowBase: 0.0
property real glowLevel: 0.3
property real glowFlash: 0.2
property real glowDark: 0.35
property real glowBright: 0.65
property var glowGains: ({ "1": 1.0, ... })   // per wallpaper
property real zoomLevel: 0.01
property real zoomFlash: 0.05
property bool forceActive: false              // run for players without MPRIS
```

Apply with `omarchy restart shell`. Rebuild the shader only if its code
changes:

```bash
/usr/lib/qt6/bin/qsb -o shaders/wall.frag.qsb --qt6 shaders/wall.frag
```

`bin/pulse.py` holds the audio analysis (bass auto-range, kick detection,
spectrum bands); `bin/spectrum.py` feeds the bar widget.

## Off / on

```bash
omarchy plugin disable alexey.night-city-neon
omarchy plugin enable alexey.night-city-neon
```

Disabling turns off both the aura and the spectrum.
