#!/usr/bin/env python3

import rospy
import cv2
import mediapipe as mp
from sensor_msgs.msg import Image
from std_msgs.msg import Int32
from cv_bridge import CvBridge, CvBridgeError

class GestureNode:
    def __init__(self):
        rospy.init_node('gesture_tracker')
        
        self.bridge = CvBridge()
        self.gesture_pub = rospy.Publisher('/survey/current_gesture', Int32, queue_size=10)
        
        # Initialize MediaPipe Hands
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            max_num_hands=1,
            min_detection_confidence=0.7,
            min_tracking_confidence=0.7
        )
        
        self.image_sub = rospy.Subscriber('/usb_cam/image_raw', Image, self.image_callback)
        rospy.loginfo("Robust Gesture Node Initialized. Tracking hands...")

    def count_fingers(self, hand_landmarks, handedness_label):
        tips = [4, 8, 12, 16, 20]
        fingers = []
        
        # 1. THUMB LOGIC (Depends heavily on Left vs Right hand)
        # Because we flip the image below, MediaPipe's Left/Right labels might be inverted from reality,
        # but the spatial relationship remains consistent.
        if handedness_label == 'Right':
            if hand_landmarks.landmark[tips[0]].x < hand_landmarks.landmark[tips[0] - 1].x:
                fingers.append(1)
            else:
                fingers.append(0)
        else: # Left hand
            if hand_landmarks.landmark[tips[0]].x > hand_landmarks.landmark[tips[0] - 1].x:
                fingers.append(1)
            else:
                fingers.append(0)
                
        # 2. FOUR FINGERS LOGIC (Index, Middle, Ring, Pinky)
        for tip in tips[1:]:
            # If the tip (y-coordinate) is higher up on the screen than the PIP joint (tip - 2), it's raised
            if hand_landmarks.landmark[tip].y < hand_landmarks.landmark[tip - 2].y:
                fingers.append(1)
            else:
                fingers.append(0)
                
        return sum(fingers)

    def image_callback(self, data):
        try:
            cv_image = self.bridge.imgmsg_to_cv2(data, "bgr8")
        except CvBridgeError as e:
            rospy.logerr(e)
            return

        # FLIP THE IMAGE: This matches your original python script and makes interaction natural
        cv_image = cv2.flip(cv_image, 1)

        rgb_image = cv2.cvtColor(cv_image, cv2.COLOR_BGR2RGB)
        result = self.hands.process(rgb_image)

        current_count = -1

        # Check if we detected both landmarks AND handedness (Left/Right)
        if result.multi_hand_landmarks and result.multi_handedness:
            for hand_landmarks, handedness in zip(result.multi_hand_landmarks, result.multi_handedness):
                
                # Get whether MediaPipe thinks it's a Left or Right hand
                hand_label = handedness.classification[0].label 
                
                # Calculate fingers using the robust logic
                current_count = self.count_fingers(hand_landmarks, hand_label)
                break # Only process the first hand seen

        self.gesture_pub.publish(current_count)

if __name__ == '__main__':
    try:
        gn = GestureNode()
        rospy.spin()
    except rospy.ROSInterruptException:
        pass