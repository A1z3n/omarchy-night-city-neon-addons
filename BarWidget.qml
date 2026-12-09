import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Mpris
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "alexey.night-city-neon"

  readonly property var players: Mpris.players ? Mpris.players.values : []
  readonly property var activePlayer: {
    for (let i = 0; i < players.length; i++) {
      const player = players[i]
      if (player && player.isPlaying && (player.trackTitle || player.trackArtist)) return player
    }
    return null
  }
  readonly property bool hasMedia: {
    for (let i = 0; i < players.length; i++) {
      const player = players[i]
      if (player && (player.trackTitle || player.trackArtist)) return true
    }
    return false
  }
  readonly property bool isPlaying: activePlayer !== null
  readonly property string helper: Qt.resolvedUrl("bin/spectrum.py").toString().replace(/^file:\/\//, "")

  readonly property int barCount: 5
  property var levelList: [0, 0, 0, 0, 0]
  // Draw a fixed level list like "20 60 40 90 30" without a player, which is
  // how `omarchy agent look plugin` checks the widget.
  property string demo: ""
  readonly property bool shown: hasMedia || demo !== ""

  visible: shown && !(root.bar ? root.bar.vertical : false)
  implicitWidth: shown ? spectrumRow.implicitWidth + Style.space(10) : 0
  implicitHeight: barSize

  function applyLevels(line) {
    const parts = String(line).trim().split(/\s+/)
    const next = []
    for (let i = 0; i < root.barCount; i++) {
      const value = i < parts.length ? Number(parts[i]) : 0
      next.push(isFinite(value) ? Math.min(1, Math.max(0, value / 100)) : 0)
    }
    root.levelList = next
  }

  function barLevel(index) {
    if (root.demo !== "") {
      const parts = root.demo.trim().split(/\s+/)
      const value = index < parts.length ? Number(parts[index]) : 0
      return isFinite(value) ? Math.min(1, Math.max(0, value / 100)) : 0
    }
    return root.levelList[index] || 0
  }

  onIsPlayingChanged: if (!isPlaying) root.levelList = [0, 0, 0, 0, 0]

  Row {
    id: spectrumRow
    anchors.centerIn: parent
    spacing: Style.space(2)

    Repeater {
      model: root.barCount

      Item {
        required property int index
        width: Style.space(3)
        height: Style.space(14)

        Rectangle {
          anchors.bottom: parent.bottom
          width: parent.width
          height: Math.max(Style.space(2), parent.height * root.barLevel(parent.index))
          radius: width / 2
          color: Commons.Color.accent
          opacity: root.isPlaying ? 1 : 0.45

          Behavior on height {
            NumberAnimation {
              duration: Style.duration(90)
              easing.type: Easing.OutCubic
            }
          }
        }
      }
    }
  }

  Process {
    id: spectrum
    running: root.isPlaying && root.visible && root.demo === "" && !restartTimer.running
    command: ["/usr/bin/python3", root.helper]
    stdout: SplitParser {
      onRead: line => root.applyLevels(line)
    }
    onExited: if (root.isPlaying) restartTimer.restart()
  }

  Timer {
    id: restartTimer
    interval: 1200
  }
}
