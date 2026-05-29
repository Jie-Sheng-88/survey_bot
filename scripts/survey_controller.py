#!/usr/bin/env python3

import rospy
import requests
import csv
import os
from datetime import datetime
from opencv_apps.msg import FaceArrayStamped
from std_msgs.msg import Int32, Bool, String
from sound_play.libsoundplay import SoundClient
import speech_recognition as sr
from survey_bot.srv import GetAIResponse, GetAIResponseResponse
DB_FILE = os.path.expanduser("~/catkin_ws/src/survey_bot/feedback_database.csv")

class SurveyBot:
    def __init__(self):
        rospy.init_node('survey_bot_controller')
        self.soundhandle = SoundClient()
        rospy.sleep(2) 
        
        self.recognizer = sr.Recognizer()
        
        # State variables
        self.state = 'STANDBY'
        self.face_start_time = None
        
        # Gesture stability variables
        self.current_gesture = -1
        self.last_gesture = -1
        self.gesture_stable_start = None

        # Listen question
        self.listen_pub = rospy.Publisher(
            '/survey/listen',
            Bool,
            queue_size=10
        )
        
        # Survey Data
        self.survey_data = {"food": None, "service": None, "atmosphere": None, "comment": ""}
        self.current_category = ""
        self.active_session_id = -1
        
        # Subscribers
        rospy.Subscriber('/face_detection/faces', FaceArrayStamped, self.face_callback)
        rospy.Subscriber('/survey/current_gesture', Int32, self.gesture_callback)
        rospy.Subscriber('/survey/speech_text', String, self.speech_callback)

        self.last_speech = None
        
        self.questions = requests.get(
            'http://localhost:8000/questions'
        ).json()

        self.current_question = -1

        self.init_db()
        rospy.loginfo("Survey Bot Ready.")

    def init_db(self):
        if not os.path.exists(DB_FILE):
            with open(DB_FILE, "w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(["timestamp", "food_rating", "service_rating", "atmosphere_rating", "overall_rating", "comment"])

    def save_to_db(self):
        avg = round((self.survey_data["food"] + self.survey_data["service"] + self.survey_data["atmosphere"]) / 3.0, 2)
        with open(DB_FILE, "a", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            rospy.loginfo(f"update to db{self.survey_data['comment']}")
            writer.writerow([
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                self.survey_data["food"],
                self.survey_data["service"],
                self.survey_data["atmosphere"],
                avg,
                self.survey_data["comment"]
            ])
        rospy.loginfo("Feedback saved to DB.")

    def face_callback(self, msg):
        if self.state != 'STANDBY': return
        if len(msg.faces) > 0:
            if self.face_start_time is None:
                self.face_start_time = rospy.Time.now()
            elif (rospy.Time.now() - self.face_start_time).to_sec() >= 2.0:
                self.state = 'ASK_CONSENT_SPEECH'
        else:
            self.face_start_time = None

    def gesture_callback(self, msg):
        self.current_gesture = msg.data

    def speech_callback(self, msg):
        self.last_speech = msg.data

    def get_ai_response(self, customer_input, customer_question):
        rospy.wait_for_service("/survey_bot/get_ai_response")

        try:
            ai_service = rospy.ServiceProxy("/survey_bot/get_ai_response", GetAIResponse)
            response = ai_service(str(customer_question), str(customer_input))
            return response.ai_response

        except rospy.ServiceException as e:
            rospy.logerr(f"AI service failed: {e}")
            return "Thank you for your feedback."

    def wait_for_stable_gesture(self, target_time=2.0):
        """Monitors the gesture topic until a gesture is held steadily for X seconds."""
        if self.current_gesture == -1:
            self.last_gesture = -1
            self.gesture_stable_start = None
            return None

        if self.current_gesture == self.last_gesture:
            if self.gesture_stable_start is None:
                self.gesture_stable_start = rospy.Time.now()
            elif (rospy.Time.now() - self.gesture_stable_start).to_sec() >= target_time:
                confirmed = self.current_gesture
                self.gesture_stable_start = None # Reset for next use
                return confirmed
        else:
            self.last_gesture = self.current_gesture
            self.gesture_stable_start = rospy.Time.now()
            
        return None
    
    def updateCurrentQuestion(self):
        question = self.questions[self.current_question]
        self.active_question = question
        self.current_category = question['category']
        question_type = question['question_type']
        self.state = 'RATING' if question_type == "rating" else 'ASK_COMMENT'
        return

    def run(self):
        rate = rospy.Rate(10)
        while not rospy.is_shutdown():
            
            if self.state == 'ASK_CONSENT_SPEECH':
                self.soundhandle.say("Hi, would you like to answer a short survey for a voucher? Please say yes or no.")
                rospy.sleep(6)

                self.last_speech = None
                self.listen_pub.publish(True)
                rospy.sleep(1)

                rospy.loginfo("Please answer now")
                rospy.sleep(1)
                timeout = rospy.Time.now() + rospy.Duration(8)

                while self.last_speech is None and rospy.Time.now() < timeout:
                    rospy.sleep(0.1)

                text = self.last_speech if self.last_speech else "timeout"
                
                yes_words = ["yes", "yeah", "sure", "okay", "ok", "can"]
                no_words = ["no", "later", "not now"]
                
                if any(w in text for w in yes_words):
                    self.soundhandle.say("Great. Let's start.")
                    rospy.sleep(3)
                    
                    response = requests.post("http://127.0.0.1:8000/sessions/")
                    session_data = response.json()
                    self.active_session_id = session_data["session_id"]
                    rospy.loginfo(f"Session created: {self.active_session_id}")
                
                    self.current_question = 0
                    self.updateCurrentQuestion()
                elif any(w in text for w in no_words):
                    self.soundhandle.say("No problem. Thank you and have a nice day.")
                    rospy.sleep(4)
                    self.current_question = -1
                    self.state = 'STANDBY'
                    self.face_start_time = None
                else:
                    self.soundhandle.say("Sorry, I did not catch that.")
                    rospy.sleep(7)
                    self.gesture_stable_start = None
                    self.state = 'ASK_CONSENT_GESTURE'

            elif self.state == 'ASK_CONSENT_GESTURE':
                self.soundhandle.say("Please show an open palm with 5 fingers for yes, or a closed fist for no.")
                rospy.sleep(10)
                confirmed = self.wait_for_stable_gesture(2.0)
                if confirmed == 5:
                    self.soundhandle.say("Great. Let's start.")
                    rospy.sleep(3)

                    # Create a session
                    response = requests.post("http://127.0.0.1:8000/sessions/")
                    session_data = response.json()

                    self.active_session_id = session_data["session_id"]
                    self.current_question = 0
                    self.updateCurrentQuestion()
                elif confirmed == 0:
                    self.soundhandle.say("No problem. Thank you and have a nice day.")
                    rospy.sleep(4)
                    self.current_question = -1
                    self.state = 'STANDBY'
                    self.face_start_time = None

            elif self.state == 'RATING':

                question_text = self.active_question[
                    'question_text'
                ]
                self.soundhandle.say(f"{question_text} from 1 to 5 by showing your fingers.")
                rospy.sleep(5)
                self.gesture_stable_start = None
                self.rating_wait_start = rospy.Time.now()
                self.state = 'WAITING_RATING'


            
            elif self.state == 'WAITING_RATING':
                if (rospy.Time.now() - self.rating_wait_start).to_sec() > 15:
                    self.soundhandle.say("No response detected. I will wait for the next customer.")
                    rospy.sleep(4)

                    self.state = 'STANDBY'
                    self.face_start_time = None
                    self.current_question = -1
                    self.active_session_id = -1
                    self.gesture_stable_start = None
                    self.survey_data = {"food": None, "service": None, "atmosphere": None, "comment": ""}
                    continue
                
                confirmed = self.wait_for_stable_gesture(2.5)
                if confirmed is not None and 1 <= confirmed <= 5:

                    requests.post(
                        'http://localhost:8000/responses',
                        json={
                            'session_id': self.active_session_id,
                            'question_id': self.questions[self.current_question]['id'],
                            'rating_value': confirmed
                        }
                    )
                    question_text = self.active_question["question_text"]
                    rating_text = f"{confirmed} out of 5"
                    rospy.loginfo(f"Print {confirmed} in terminal")
                    result = self.get_ai_response(rating_text, question_text)
                    self.soundhandle.say(f"Recorded {confirmed} for {self.current_category}.")
                    rospy.sleep(5)
                    self.soundhandle.say(result )
                    rospy.sleep(18)
                    self.current_question += 1
                    self.survey_data[self.current_category] = confirmed
                    rospy.sleep(0.5)
                    if self.current_question >= len(self.questions):
                        self.state = 'DONE'
                    else:
                        self.updateCurrentQuestion()

            elif self.state == 'ASK_COMMENT':

                question_text = self.active_question[
                    'question_text'
                ]
                self.soundhandle.say(question_text)
                rospy.sleep(4)
                
                
                self.last_speech = None
                self.listen_pub.publish(True)

                timeout = rospy.Time.now() + rospy.Duration(8)

                while self.last_speech is None and rospy.Time.now() < timeout:
                    rospy.sleep(0.1)

                text = self.last_speech if self.last_speech else "timeout"
                
                if text in ["timeout", "unknown", "error"]:
                    self.soundhandle.say("Sorry, I did not catch your comment. Please try again.")
                    rospy.sleep(4)
                else:
                    requests.post(
                        'http://localhost:8000/responses',
                        json={
                            'session_id': self.active_session_id,
                            'question_id': self.questions[self.current_question]['id'],
                            'text_response': text
                        }
                    )
                    rospy.sleep(0.5)
                    self.survey_data["comment"] = text
                    rospy.loginfo(self.survey_data["comment"])
                    self.save_to_db()
                    num = 0
                    try:
                        rospy.wait_for_service("/survey_bot/get_ai_response", timeout=15.0)
                        result = self.get_ai_response(question_text, text)
                        result = result + " We will generate your voucher now."
                        num = 20
                    except rospy.ROSException:
                        rospy.logwarn("AI service not available, using fallback.")
                        result = "Thank you for your feedback. We will generate your voucher now."
                        num = 6
                    self.soundhandle.say(result)
                    rospy.sleep(num)
                    self.current_question = -1
                    self.state = 'DONE'
                    self.face_start_time = None

            elif self.state == 'DONE':
                self.soundhandle.say("Thank you for completing our survey! Have a wonderful day.")
                rospy.sleep(6)
                self.state = 'STANDBY'
                self.face_start_time = None
                self.current_question = -1
                self.active_session_id = -1
                self.survey_data = {"food": None, "service": None, "atmosphere": None, "comment": ""}
                rospy.loginfo("Survey complete. Waiting for next customer...")

                

            rate.sleep()

if __name__ == '__main__':
    try:
        bot = SurveyBot()
        bot.run()
    except rospy.ROSInterruptException:
        pass