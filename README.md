\# PyAFAR Live - Real-Time Facial Action Unit Analysis



\[!\[Python Version](https://img.shields.io/badge/python-3.9%2B-blue)](https://python.org)

\[!\[Flask](https://img.shields.io/badge/flask-2.0+-green)](https://flask.palletsprojects.com/)

\[!\[PyAFAR](https://img.shields.io/badge/PyAFAR-4.0-orange)](https://github.com/rafaelctorres/pyafar)



A real-time web application that captures live video from your camera and processes facial expressions instantly using the PyAFAR library. Unlike traditional batch-processing tools, this version provides \*\*immediate visual feedback\*\* on Action Unit (AU) occurrence and intensity as you move your face in front of the camera.



> \*\*Academic Context:\*\* This project is part of an undergraduate thesis (BSc in Systems and Digital Media) at the Federal University of Ceará (UFC), developed by Rafael Torres under the supervision of Prof. Gilvan Maia.



\---



\## ✨ Key Features



\- \*\*Live Webcam Capture:\*\* Uses the browser's native `getUserMedia` API to stream video directly to the backend.

\- \*\*Real-Time AU Processing:\*\* Uses onnx models, converted from PyAFAR, to detect facial landmarks and estimate Action Units (e.g., AU01, AU02, AU04, etc.) on a frame-by-frame basis.

\- \*\*Instant Visual Feedback:\*\* Displays AU occurrence and intensity values dynamically on the screen—either live-updating bar.

\- \*\*Modular Web Interface:\*\* UI built with HTML5, CSS3, and JavaScript, communicating with Flask backend.



\---



\## 🧠 How It Works



1\. The user grants camera permissions via the browser.

2\. Video frames are captured and sent to the Flask server via a WebSocket or HTTP streaming endpoint.

3\. The server passes each frame through the PyAFAR inference pipeline.

4\. Detected Action Units (occurrence and intensity scores) are extracted.

5\. The results are sent back to the frontend and rendered in real-time alongside the original video feed.



\---



\## 🛠️ Tech Stack



\- \*\*Backend:\*\* Python 3.9.25, Flask

\- \*\*Computer Vision:\*\* PyAFAR 4.0 for GPU, OpenCV

\- \*\*Frontend:\*\* HTML5, CSS3, Vanilla JavaScript (Canvas/WebRTC)



\---



\## 🚀 Getting Started



\### Prerequisites

\- Python 3.9 or higher installed.

\- Anaconda (recommended for managing the PyAFAR GPU version) or `venv`.

\- A working webcam.



\### Installation



1\. \*\*Clone the repository:\*\*

&#x20;  ```bash

&#x20;  git clone https://github.com/rafaelctorres/pyafar-web-real-time.git

&#x20;  cd pyafar-web-real-time

2. \*\*Install Dependencies\*\*
   ```bash

&#x20;  pip install -r requirements.txt


3.Run the application:

&#x20;  ```bash

&#x20;  python run.py



4\. \*\*Open your browser\*\* 

&#x20;  and navigate to http://127.0.0.1:5000.





