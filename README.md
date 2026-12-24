# Survey Bot

A ROS 1 (Noetic) package for a restaurant robot that collects customer feedback. It notices a customer by their face, asks survey questions aloud, takes ratings as finger counts and comments as speech, and replies with an AI-generated response.

Built for the Autonomous Robots module as part of the Smart Customer Feedback Robot project.

## How it works

1. **Standby**: waits until a face has been visible for 2 seconds.
2. **Consent**: offers a short survey for a voucher. The customer says yes or no. If the speech is not understood, they show an open palm (yes) or a closed fist (no).
3. **Ratings**: asks each rating question; the customer holds up 1 to 5 fingers for 2.5 seconds. With no confirmed rating after 15 seconds, the robot returns to standby.
4. **Comment**: records a spoken comment and transcribes it, asking again if it was not understood.
5. **Done**: thanks the customer and returns to standby.

Each answer is sent to the backend, and completed surveys are also appended to `feedback_database.csv`. The robot announces a voucher, but this package does not generate one.

## Nodes

| Script | Node | Role |
| --- | --- | --- |
| `survey_controller.py` | `survey_controller` | Runs the survey, speaks, and saves the answers |
| `gesture_node.py` | `gesture_tracker` | Counts raised fingers with MediaPipe Hands |
| `speech_node.py` | `speech_recognition_node` | Transcribes the microphone with Google Speech Recognition |
| `ai_response_node.py` | `ai_response_node` | Generates replies with `openai/gpt-4o-mini` through OpenRouter |

The launch file also starts `usb_cam`, `opencv_apps` face detection and `sound_play`.

### Topics and service

| Name | Type | Purpose |
| --- | --- | --- |
| `/usb_cam/image_raw` | `sensor_msgs/Image` | Camera feed |
| `/face_detection/faces` | `opencv_apps/FaceArrayStamped` | Detected faces |
| `/survey/current_gesture` | `std_msgs/Int32` | Finger count, or `-1` for no hand |
| `/survey/listen` | `std_msgs/Bool` | Tells the speech node to start listening |
| `/survey/speech_text` | `std_msgs/String` | Transcript, or `timeout`, `unknown` or `error` |
| `/survey_bot/get_ai_response` | `survey_bot/GetAIResponse` (service) | Returns a spoken reply to an answer |

## Requirements

- Ubuntu 20.04 with ROS Noetic and a catkin workspace
- USB camera, microphone and speaker
- Internet access, for speech recognition and AI replies
- An [OpenRouter](https://openrouter.ai) API key
- The Smart Customer Feedback backend running on port 8000 (**not included in this branch**)

### Backend API

The controller needs these endpoints on `http://localhost:8000`:

| Request | Used for |
| --- | --- |
| `GET /questions` | A list of questions, each with `id`, `category`, `question_type` and `question_text` |
| `POST /sessions/` | Starts a survey; returns `session_id` |
| `POST /responses` | Saves an answer: `session_id`, `question_id`, and `rating_value` or `text_response` |

Questions are asked in the order returned. Rating questions have `question_type` set to `rating`; any other type is treated as a comment. The list must include ratings for the categories `food`, `service` and `atmosphere`, followed by one comment question last.

## Installation

```bash
sudo apt install ros-noetic-usb-cam ros-noetic-opencv-apps ros-noetic-sound-play \
  ros-noetic-cv-bridge python3-pip portaudio19-dev
pip3 install mediapipe SpeechRecognition PyAudio python-dotenv requests

cd ~/catkin_ws/src
git clone -b ros/jackson https://github.com/Jie-Sheng-88/survey_bot.git
cd ~/catkin_ws
catkin_make
source devel/setup.bash
```

## Configuration

These values are hardcoded, so check them before the first run:

| Setting | Where | Current value |
| --- | --- | --- |
| `.env` path | `env_path` in `scripts/ai_response_node.py` | `/home/mustar/Smart Customer Feedback/backend/app/.env` |
| CSV path | `DB_FILE` in `scripts/survey_controller.py` | `~/catkin_ws/src/survey_bot/feedback_database.csv` |
| Camera device | `launch/survey_system.launch` | `/dev/video2` |
| Backend address | `scripts/survey_controller.py` | port 8000 on the same machine |

The `.env` file must contain:

```
OPENROUTER_API_KEY=your_key_here
```

Keep the `.env` file out of git.

## Running

Start the backend first, because the controller loads the questions at startup. Then run:

```bash
roslaunch survey_bot survey_system.launch
```

## Troubleshooting

- **The controller exits at startup**: check that `curl http://localhost:8000/questions` returns the question list.
- **No camera image**: list the devices with `ls /dev/video*` and update `video_device` in the launch file.
- **The robot says the API key is not configured**: check the `.env` path and `OPENROUTER_API_KEY`.
- **Fingers are miscounted**: run `rostopic echo /survey/current_gesture` and hold the hand upright, facing the camera.
