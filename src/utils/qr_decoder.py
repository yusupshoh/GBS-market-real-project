import cv2
import numpy as np


def decode_qr(image_bytes: bytes):
    try:
        # Baytlarni rasmdagi piksellarga o'tkazamiz
        nparr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return None

        # Rasmni kulrang qilib, kontrastni oshiramiz (skanerlash osonlashadi)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        detector = cv2.QRCodeDetector()

        # 1-urinish: Oddiy holatda
        data, points, _ = detector.detectAndDecode(gray)

        # 2-urinish: Agar o'qimasa, rasmni oq-qora (Threshold) qilamiz
        if not data:
            _, threshold_img = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)
            data, points, _ = detector.detectAndDecode(threshold_img)

        return data if data else None
    except Exception as e:
        print(f"QR Decoder Error: {e}")
        return None