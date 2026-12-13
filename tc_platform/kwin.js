const service = "org.turingcomplete.Automation";
const objectPath = "/org/turingcomplete/Automation";
const interfaceName = "org.turingcomplete.Automation";
const trackedWindows = [];

function windowRecord(window) {
    const frame = window.frameGeometry;
    const client = window.clientGeometry;
    const buffer = window.bufferGeometry;
    return {
        pid: window.pid,
        title: window.caption,
        resourceName: window.resourceName,
        resourceClass: window.resourceClass,
        x: window.x,
        y: window.y,
        width: window.width,
        height: window.height,
        clientX: client.x,
        clientY: client.y,
        clientWidth: client.width,
        clientHeight: client.height,
        bufferX: buffer.x,
        bufferY: buffer.y,
        bufferWidth: buffer.width,
        bufferHeight: buffer.height,
        fullscreen: window.fullScreen,
        minimized: window.minimized
    };
}

function publishWindows() {
    const windows = workspace.stackingOrder.map(windowRecord);
    const geometry = workspace.virtualScreenGeometry;
    const snapshot = {
        windows: windows,
        screen: {
            x: geometry.x,
            y: geometry.y,
            width: geometry.width,
            height: geometry.height
        },
        cursor: {
            x: workspace.cursorPos.x,
            y: workspace.cursorPos.y
        }
    };
    callDBus(service, objectPath, interfaceName, "UpdateWindows", JSON.stringify(snapshot));
}

function publishCursor() {
    callDBus(
        service,
        objectPath,
        interfaceName,
        "UpdateCursor",
        workspace.cursorPos.x,
        workspace.cursorPos.y
    );
}

function trackWindow(window) {
    if (trackedWindows.indexOf(window) !== -1) {
        return;
    }
    trackedWindows.push(window);
    window.frameGeometryChanged.connect(publishWindows);
    window.captionChanged.connect(publishWindows);
    window.fullScreenChanged.connect(publishWindows);
}

function untrackWindow(window) {
    const index = trackedWindows.indexOf(window);
    if (index === -1) {
        return;
    }
    window.frameGeometryChanged.disconnect(publishWindows);
    window.captionChanged.disconnect(publishWindows);
    window.fullScreenChanged.disconnect(publishWindows);
    trackedWindows.splice(index, 1);
}

workspace.windowAdded.connect(function (window) {
    trackWindow(window);
    publishWindows();
});
workspace.windowRemoved.connect(function (window) {
    untrackWindow(window);
    publishWindows();
});
workspace.screensChanged.connect(publishWindows);
workspace.cursorPosChanged.connect(publishCursor);
workspace.stackingOrder.forEach(trackWindow);
publishWindows();
