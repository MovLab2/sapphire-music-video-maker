"""faces.py <video> <json [[take, start, secs], ...]>: how large the face is at five moments of each take.
It runs in the plugin's own env (OpenCV 4 is there, not in Sapphire's; OpenCV 5 dropped the cascade finder) and imports nothing of the plugin.
Prints {take: [height of the largest face as a share of the frame's height, or null where none is found]}."""
import json, sys
import cv2

def main():
    video, takes = sys.argv[1], json.loads(sys.argv[2])
    find = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(video); out = {}
    for name, start, secs in takes:
        got = []
        for k in range(5):
            cap.set(cv2.CAP_PROP_POS_MSEC, (start + 0.3 + (secs - 0.6) * k / 4) * 1000); ok, img = cap.read()
            if not ok: got.append(None); continue
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY); h = gray.shape[0]
            found = find.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(h // 10, h // 10))
            got.append(round(max(f[3] for f in found) / h, 4) if len(found) else None)
        out[name] = got
    print(json.dumps(out))


if __name__ == "__main__":                       # Windows starts any worker of this program by running this file again
    main()
