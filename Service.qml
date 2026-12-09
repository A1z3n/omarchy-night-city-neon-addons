import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Services.Mpris

// Renders the current wallpaper itself and lets the light in it answer the
// music: the bright pixels lift with the level and bloom on a kick, with a
// small flinch of the whole picture. The wallpaper is otherwise still.
//
// The layer is opaque and sits on the Bottom layer, above the OWE still and
// below every window. It is hidden while no music plays, during a background
// change (so the stock transition and intros stay visible), and while a video
// background is selected.
Item {
  id: root

  readonly property var players: Mpris.players ? Mpris.players.values : []
  readonly property bool mprisPlaying: {
    for (let i = 0; i < players.length; i++) {
      if (players[i] && players[i].isPlaying) return true
    }
    return false
  }

  // Flip to true to preview the effect with synthetic levels, without music.
  property bool forceDemo: false
  // Keep the effect running for players that do not publish MPRIS (mpv, games).
  property bool forceActive: false
  readonly property bool playing: forceActive || forceDemo || mprisPlaying

  property real level: 0
  property real flash: 0

  // Glow tuning. The shader reads these as uniforms, so editing them needs
  // only a shell restart, no qsb rebuild.
  property real glowBase: 0.0      // in silence
  property real glowLevel: 0.3      // added by the smoothed loudness
  property real glowFlash: 0.2      // added by a kick
  property real glowDark: 0.35       // share of the glow a black pixel gets
  property real glowBright: 0.65     // the extra a white pixel gets (dark+bright = 1)

  // Per-wallpaper glow gain, keyed by the file's stem (name without the
  // extension). It scales the whole glow, so a bright picture can be tamed and
  // a dim one pushed without touching the coefficients above. Files not listed
  // use 1.0.
  property var glowGains: ({
    "1": 1.0,
    "2": 1.0,
    "3": 1.0,
    "4": 0.8,
    "5": 1.2,
    "6": 1.0,
    "7": 1.0
  })
  readonly property string wallpaperStem: {
    const name = String(wallpaperPath).split("/").pop()
    const dot = name.lastIndexOf(".")
    return dot > 0 ? name.slice(0, dot) : name
  }
  readonly property real glowGain: {
    const value = glowGains ? glowGains[wallpaperStem] : undefined
    const number = Number(value)
    return (value === undefined || value === null || !isFinite(number)) ? 1.0 : number
  }

  // The flinch (zoom) tuning.
  property real zoomLevel: 0.01
  property real zoomFlash: 0.05

  // The kick: `flash` jumps to the punch and falls in about a fifth of a
  // second.
  Behavior on flash {
    NumberAnimation { duration: 150; easing.type: Easing.OutCubic }
  }

  property string wallpaperPath: ""
  property bool hold: true
  property bool tail: false

  readonly property bool isVideo: /\.(mp4|m4v|mov|webm|mkv|avi)$/i.test(wallpaperPath)
  readonly property bool shown: (playing || tail) && !hold && wallpaperPath !== "" && !isVideo

  // The music's flinch.
  readonly property real zoom: 1 + level * zoomLevel + flash * zoomFlash

  readonly property string helper: Qt.resolvedUrl("bin/pulse.py").toString().replace(/^file:\/\//, "")

  function noteWallpaper(path) {
    path = String(path || "").trim()
    if (!path || path === wallpaperPath) return
    wallpaperPath = path
    hold = true
    holdTimer.restart()
  }

  onPlayingChanged: {
    if (!playing) {
      tail = true
      level = 0
      tailTimer.restart()
    } else {
      tail = false
      tailTimer.stop()
    }
  }

  // Keep the layer mapped for a moment after the music stops so the zoom
  // settles back to 1.0 instead of snapping away.
  Timer {
    id: tailTimer
    interval: 280
    onTriggered: root.tail = false
  }

  // A background change stages the new still and plays its intro; keep this
  // layer out of the way until that has settled.
  Timer {
    id: holdTimer
    interval: 3600
    running: root.hold
    onTriggered: root.hold = false
  }

  Process {
    id: backgroundWatch
    running: true
    command: [
      "bash", "-c",
      'while :; do readlink -f "$HOME/.local/state/omarchy/current/background" 2>/dev/null; sleep 1; done'
    ]
    stdout: SplitParser {
      onRead: line => root.noteWallpaper(line)
    }
  }

  Process {
    id: pulse
    running: root.playing && !restartTimer.running
    command: ["/usr/bin/python3", root.helper]
    stdout: SplitParser {
      onRead: line => {
        const parts = String(line).trim().split(/\s+/)
        if (parts.length < 4) return
        const l = Number(parts[0])
        root.level = isFinite(l) ? Math.min(1, Math.max(0, l / 100)) : 0
        if (Number(parts[2]) > 0) {
          const p = Number(parts[3])
          root.flash = isFinite(p) ? Math.min(1, Math.max(0.25, p / 100)) : 0.5
          flashTimer.restart()
        }
      }
    }
    onExited: if (root.playing) restartTimer.restart()
  }

  Timer {
    id: flashTimer
    interval: 120
    onTriggered: root.flash = 0
  }

  Timer {
    id: restartTimer
    interval: 1200
  }

  // Synthetic levels for previewing the effect without a player.
  property real demoT: 0
  property int demoBeat: 0
  Timer {
    running: root.forceDemo
    interval: 40
    repeat: true
    onTriggered: {
      root.demoT += 0.04
      root.level = 0.30 + 0.25 * Math.sin(root.demoT * 1.6)
      if (++root.demoBeat >= 14) {
        root.demoBeat = 0
        root.flash = 0.85
        flashTimer.restart()
      }
    }
  }

  Variants {
    model: Quickshell.screens

    PanelWindow {
      id: win
      required property var modelData

      screen: modelData
      visible: root.shown
      color: "transparent"
      anchors { top: true; bottom: true; left: true; right: true }
      exclusionMode: ExclusionMode.Ignore
      WlrLayershell.namespace: "omarchy-aura"
      WlrLayershell.layer: WlrLayer.Bottom
      WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
      mask: Region {}

      Item {
        id: scene
        anchors.fill: parent
        // Zoom the composited output: ShaderEffectSource captures the source
        // item's texture and ignores its own scale.
        scale: root.zoom

        Behavior on scale {
          NumberAnimation { duration: 220; easing.type: Easing.OutCubic }
        }

        Image {
          id: baseImage
          anchors.fill: parent
          source: root.wallpaperPath
          fillMode: Image.PreserveAspectCrop
          smooth: true
        }

        ShaderEffectSource {
          id: baseTexture
          sourceItem: baseImage
          hideSource: true
          live: true
        }

        ShaderEffect {
          id: wall
          anchors.fill: parent
          fragmentShader: Qt.resolvedUrl("shaders/wall.frag.qsb")
          property var source: baseTexture
          property real level: root.level
          property real flash: root.flash
          property real glowBase: root.glowBase
          property real glowLevel: root.glowLevel
          property real glowFlash: root.glowFlash
          property real glowDark: root.glowDark
          property real glowBright: root.glowBright
          property real glowGain: root.glowGain
        }
      }
    }
  }
}
