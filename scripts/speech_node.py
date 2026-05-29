#!/usr/bin/env python3

import rospy
import speech_recognition as sr
from std_msgs.msg import Bool, String

class SpeechNode:

    def __init__(self):

        rospy.init_node('speech_recognition_node')

        self.recognizer = sr.Recognizer()

        self.speech_pub = rospy.Publisher(
            '/survey/speech_text',
            String,
            queue_size=10
        )

        rospy.Subscriber(
            '/survey/listen',
            Bool,
            self.listen_callback
        )

        rospy.loginfo("Speech Node Ready.")

    def listen_callback(self, msg):

        if not msg.data:
            return

        rospy.loginfo("Listening for speech...")

        with sr.Microphone() as source:

            self.recognizer.adjust_for_ambient_noise(
                source,
                duration=1.0
            )

            try:

                audio = self.recognizer.listen(
                    source,
                    timeout=10,
                    phrase_time_limit=6
                )

                text = self.recognizer.recognize_google(audio)

                rospy.loginfo(f"Recognized: {text}")

                self.speech_pub.publish(text)

            except sr.WaitTimeoutError:

                rospy.logwarn("Speech timeout")
                self.speech_pub.publish("timeout")

            except sr.UnknownValueError:

                rospy.logwarn("Unknown speech")
                self.speech_pub.publish("unknown")

            except sr.RequestError:

                rospy.logwarn("Speech service error")
                self.speech_pub.publish("error")


if __name__ == '__main__':

    try:
        SpeechNode()
        rospy.spin()

    except rospy.ROSInterruptException:
        pass