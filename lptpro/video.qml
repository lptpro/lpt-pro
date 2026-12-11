// SPDX-License-Identifier: GPL-3.0-or-later
// Video surface for the preview window. Qt Quick draws video on its own render thread,
// paced to the monitor's refresh, so main-window work can't delay frames.
//
// Zoom while it plays: mouse wheel zooms around the cursor, drag moves the picture when
// zoomed in, right-click (or double-click) goes back to the whole picture.
import QtQuick
import QtMultimedia

Rectangle {
    id: root
    color: "black"
    clip: true
    // While a video plays, redraw on EVERY screen refresh (not only when a new video frame
    // arrives). Variable-refresh screens then see a steady rhythm instead of an uneven one.
    property bool steady: false

    readonly property real maxZoom: 8.0
    property real zoom: 1.0
    readonly property bool zoomed: zoom > 1.001

    // back to the whole picture (right-click, double-click, the 0 key, another video)
    function reset(quiet) {
        var was = zoomed
        zoom = 1.0
        out.x = 0
        out.y = 0
        if (!quiet && was) badge.flash()
    }

    // zoom to z, keeping the point under (cx, cy) where it is
    function zoomAt(cx, cy, z) {
        z = Math.max(1.0, Math.min(maxZoom, z))
        if (z <= 1.001) { reset(); return }
        var f = z / zoom
        out.x = cx - (cx - out.x) * f
        out.y = cy - (cy - out.y) * f
        zoom = z
        clamp()
        badge.flash()
    }

    // never move the picture so far that black shows where picture could be
    function clamp() {
        var r = out.contentRect
        var left = r.x * zoom, top = r.y * zoom
        var w = r.width * zoom, h = r.height * zoom
        if (w <= width) out.x = (width - w) / 2 - left
        else out.x = Math.min(-left, Math.max(width - left - w, out.x))
        if (h <= height) out.y = (height - h) / 2 - top
        else out.y = Math.min(-top, Math.max(height - top - h, out.y))
    }

    onWidthChanged: if (zoomed) clamp(); else reset(true)
    onHeightChanged: if (zoomed) clamp(); else reset(true)

    VideoOutput {
        id: out
        objectName: "out"
        width: root.width
        height: root.height
        fillMode: VideoOutput.PreserveAspectFit
        transformOrigin: Item.TopLeft
        scale: root.zoom
    }

    MouseArea {
        id: mouse
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        property real lastX: 0
        property real lastY: 0
        cursorShape: root.zoomed ? (pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor) : Qt.ArrowCursor

        onWheel: function(w) {
            var steps = w.angleDelta.y / 120.0
            if (steps !== 0)
                root.zoomAt(w.x, w.y, root.zoom * Math.pow(1.25, steps))
        }
        onPressed: function(m) {
            if (m.button === Qt.RightButton) { root.reset(); return }
            lastX = m.x
            lastY = m.y
        }
        onPositionChanged: function(m) {
            if (!root.zoomed || !(m.buttons & Qt.LeftButton)) return
            out.x += m.x - lastX
            out.y += m.y - lastY
            lastX = m.x
            lastY = m.y
            root.clamp()
        }
        onDoubleClicked: function(m) {
            if (root.zoomed) root.reset()
            else root.zoomAt(m.x, m.y, 2.0)
        }
    }

    // "200 %" / "Fit" for a moment after zooming, as in the photo viewer
    Rectangle {
        id: badge
        width: 88; height: 34; radius: 8
        color: "#aa000000"
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 16
        visible: false
        function flash() { visible = true; hide.restart() }
        Text {
            anchors.centerIn: parent
            color: "white"
            font.pixelSize: 15
            text: root.zoomed ? Math.round(root.zoom * 100) + " %" : "Fit"
        }
        Timer { id: hide; interval: 1200; onTriggered: badge.visible = false }
    }

    // An invisible 1-pixel item kept animating = a frame drawn every refresh.
    Rectangle {
        width: 1; height: 1
        color: "black"
        opacity: 0.02
        NumberAnimation on rotation {
            from: 0; to: 360; duration: 1000
            loops: Animation.Infinite
            running: root.steady
        }
    }
}
