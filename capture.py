import threading
import time
import cv2
from server import run_server

# main.py
def camera_worker(camera_key: str, camera_data: dict):
    print(f"[{camera_key}] Thread Started. Opening source: {camera_data['source']}")
    cap = cv2.VideoCapture(camera_data.get('source'))
    for prop, value in camera_data.get('setting', {}).items():
        if hasattr(cv2, prop):
            cap.set(getattr(cv2, prop), value)

    while camera_data.get('status') == 'RUN':
        if camera_data.get('call_videoCapture_in_loop'):
            cap = cv2.VideoCapture(camera_data.get('source'))
        ret, frame = cap.read()
        camera_data['ret'] = ret
        if ret:
            camera_data['latest image'] = frame
        else:
            time.sleep(0.1)

    print(f"[{camera_key}] Stopping...")
    if cap.isOpened():
        cap.release()

    camera_data['status'] = 'STOP'
    print(f"[{camera_key}] Thread Exited.")


if __name__ == "__main__":

    shared_state = {
        'ipv4': '0.0.0.0',
        'port': 5000,
        'cameras': {
            'camera 0': {
                'status': 'STOP',  # START, RUN, STOP
                'source': 0,
                'setting': {'CAP_PROP_FRAME_WIDTH': 640, 'CAP_PROP_FRAME_HEIGHT': 480},
                'ret': None,
                'latest image': None
            },
            'camera 1': {
                'status': 'STOP',
                'source': 1,
                'ret': None,
                'latest image': None
            },
            'video file': {
                'status': 'STOP',
                'source': 'video01.mp4',
                'ret': None,
                'latest image': None
            },
            'url': {
                'status': 'STOP',
                'source': 'http://192.168.225.137:2002/image?source=video_capture',
                'call_videoCapture_in_loop': True,
                'ret': None,
                'latest image': None
            }
        }
    }

    t_server = threading.Thread(target=run_server, args=(shared_state,), daemon=True)
    t_server.start()

    try:
        while True:
            for key, info in shared_state['cameras'].items():
                if info['status'] == 'START':
                    print(f"[{key}] Command received: START -> Switching to RUN")
                    info['status'] = 'RUN'
                    t = threading.Thread(target=camera_worker, args=(key, info), daemon=True)
                    t.start()
            time.sleep(0.5)

    except KeyboardInterrupt:
        print("Shutting down system...")
        for key, info in shared_state['cameras'].items():
            info['status'] = 'STOP'