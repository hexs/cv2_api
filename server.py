# server.py
import json
import cv2
import time
from copy import deepcopy
from flask import Flask, render_template_string, redirect, url_for, Response, request

app = Flask(__name__)

INDEX_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Camera Dashboard</title>
    <style>
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 40px; background-color: #f9f9f9;}
        h1 { color: #333; }

        .camera-list {
            display: flex;
            flex-direction: column;
            gap: 20px;
            max-width: 800px;
        }

        .camera-item {
            background: white;
            border: 1px solid #ddd;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        }

        .header-row {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 15px;
        }

        .camera-info { font-size: 1.1em; }

        /* Video Feed Styling */
        .video-container {
            text-align: center;
            background-color: #000;
            border-radius: 4px;
            overflow: hidden;
            min-height: 0px;
            transition: all 0.3s ease;
        }

        .hidden { display: none; }

        img.live-feed {
            max-width: 100%;
            height: auto;
            display: block;
            margin: 0 auto;
        }

        /* Status Colors */
        .status-STOP { color: #d9534f; font-weight: bold; }
        .status-RUN { color: #5cb85c; font-weight: bold; } 
        .status-START { color: #f0ad4e; font-weight: bold; }

        button {
            padding: 8px 16px;
            border: none;
            border-radius: 4px;
            cursor: pointer;
            font-weight: bold;
            color: white;
            transition: background 0.2s;
        }

        .btn-start { background-color: #5cb85c; }
        .btn-start:hover { background-color: #4cae4c; }

        .btn-stop { background-color: #d9534f; }
        .btn-stop:hover { background-color: #d43f3a; }

    </style>
</head>
<body>

    <h1>Camera Management</h1>

    <div class="camera-list">
        {% for key, info in cameras.items() %}
        <div class="camera-item" id="card-{{ key }}">

            <div class="header-row">
                <div class="camera-info">
                    <strong>{{ key }}</strong> 
                    <span style="color: #888; font-size: 0.8em;">({{ info['source'] }})</span>
                    | Status: 
                    <span id="status-text-{{ key }}" class="status-{{ info['status'] }}">
                        {{ info['status'] }}
                    </span>
                </div>

                {% if info['status'] == 'STOP' %}
                    <button id="btn-{{ key }}" class="btn-start" onclick="toggleCamera('{{ key }}')">START CAMERA</button>
                {% else %}
                    <button id="btn-{{ key }}" class="btn-stop" onclick="toggleCamera('{{ key }}')">STOP CAMERA</button>
                {% endif %}
            </div>

            <div id="video-container-{{ key }}" class="video-container {% if info['status'] != 'RUN' %}hidden{% endif %}">
                {% if info['status'] == 'RUN' %}
                    <img id="img-{{ key }}" src="/video_feed/{{ key }}" class="live-feed">
                {% endif %}
            </div>

        </div>
        {% endfor %}
    </div>

    <script>
        // 1. Connect to SSE Stream for Real-time Status Updates
        const evtSource = new EventSource("/api/socket/status");

        evtSource.onmessage = function(event) {
            const changes = JSON.parse(event.data);

            for (const [key, val] of Object.entries(changes)) {
                if (val.status) {
                    updateCameraUI(key, val.status);
                }
            }
        };

        // 2. Function to Update UI Elements dynamically
        function updateCameraUI(key, status) {
            // Update Status Text
            const statusSpan = document.getElementById(`status-text-${key}`);
            if (statusSpan) {
                statusSpan.textContent = status;
                statusSpan.className = `status-${status}`;
            }

            // Update Button
            const btn = document.getElementById(`btn-${key}`);
            if (btn) {
                if (status === 'STOP') {
                    btn.textContent = "START CAMERA";
                    btn.className = "btn-start";
                } else {
                    btn.textContent = "STOP CAMERA";
                    btn.className = "btn-stop";
                }
            }

            // Update Video Feed
            const videoContainer = document.getElementById(`video-container-${key}`);
            if (videoContainer) {
                if (status === 'RUN') {
                    videoContainer.classList.remove("hidden");

                    let img = document.getElementById(`img-${key}`);
                    if (!img) {
                        img = document.createElement('img');
                        img.id = `img-${key}`;
                        img.className = 'live-feed';
                        videoContainer.appendChild(img);
                    }
                    // Refresh source to restart stream
                    if (img.src.indexOf('video_feed') === -1) {
                         img.src = `/video_feed/${key}?t=` + new Date().getTime();
                    }
                } else {
                    videoContainer.classList.add("hidden");
                    const img = document.getElementById(`img-${key}`);
                    if (img) img.remove();
                }
            }
        }

        // 3. Button Click Handler
        function toggleCamera(key) {
            fetch(`/api/toggle/${key}`, { method: 'POST' })
                .then(response => console.log(`Command sent for ${key}`))
                .catch(err => console.error(err));
        }
    </script>

</body>
</html>
"""


@app.route("/")
def index():
    shared_state = app.config.get("shared_state", {})
    cameras = shared_state.get('cameras', {})
    return render_template_string(INDEX_TEMPLATE, cameras=cameras)


@app.route("/api/toggle/<key>", methods=["POST"])
def api_toggle_status(key):
    shared_state = app.config.get("shared_state", {})
    cameras = shared_state.get('cameras', {})

    if key in cameras:
        current_status = cameras[key]['status']
        if current_status == 'STOP':
            cameras[key]['status'] = 'START'
        else:
            cameras[key]['status'] = 'STOP'
    return "OK", 200


@app.route("/api/socket/status")
def api_socket_status():
    def get_recursive_diff(old_state, new_state):
        changes = {}
        for key, value in new_state.items():
            if key not in old_state:
                changes[key] = value
            elif isinstance(value, dict) and isinstance(old_state[key], dict):
                nested_change = get_recursive_diff(old_state[key], value)
                if nested_change:
                    changes[key] = nested_change
            elif value != old_state[key]:
                changes[key] = value
        return changes

    def get_snapshot():
        cameras = {}
        source_data = app.config.get("shared_state", {}).get('cameras', {})
        for key, info in source_data.items():
            cameras[key] = {
                'status': info['status'],
                'source': info['source'],
            }
        return cameras

    def generate():
        old = get_snapshot()
        try:
            while True:
                new = get_snapshot()
                change = get_recursive_diff(old, new)

                if change:
                    old = deepcopy(new)
                    payload = json.dumps(change, ensure_ascii=False)
                    yield f"data: {payload}\n\n"

                time.sleep(0.5)
        except GeneratorExit:
            pass

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive"
        },
    )


def generate_frames(key):
    shared_state = app.config.get("shared_state", {})
    while True:
        cameras = shared_state.get('cameras', {})
        if key not in cameras:
            break

        camera_data = cameras[key]
        if camera_data['status'] != 'RUN':
            break

        frame = camera_data.get('latest image')
        if frame is None:
            time.sleep(0.1)
            continue

        ret, buffer = cv2.imencode('.jpg', frame)
        if not ret:
            time.sleep(0.1)
            continue

        frame_bytes = buffer.tobytes()

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

        time.sleep(0.05)


@app.route('/video_feed/<key>')
def video_feed(key):
    return Response(generate_frames(key), mimetype='multipart/x-mixed-replace; boundary=frame')


def run_server(shared_state: dict) -> None:
    app.config["shared_state"] = shared_state
    host = shared_state.get('ipv4', '0.0.0.0')
    port = shared_state.get('port', 5000)

    print(f"Server running on http://{host}:{port}")
    app.run(host=host, port=port, debug=False, threaded=True, use_reloader=False)
