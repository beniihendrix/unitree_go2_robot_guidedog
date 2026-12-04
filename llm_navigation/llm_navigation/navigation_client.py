"""Named saved-map goals, adapted from teammate's destination test."""
import argparse
import math
import time
from pathlib import Path
import yaml
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.signals import SignalHandlerOptions
from ament_index_python.packages import get_package_share_directory
from nav2_msgs.action import NavigateToPose
from action_msgs.msg import GoalStatus
from lifecycle_msgs.srv import GetState


class DestinationNavigator(Node):
    def __init__(self):
        super().__init__('destination_navigator', parameter_overrides=[
            Parameter('use_sim_time', value=True)])
        config = Path(get_package_share_directory('llm_navigation')) / 'config/waypoints.yaml'
        data = yaml.safe_load(config.read_text())
        self.frame = data['frame_id']
        self.waypoints = data['waypoints']
        self.nav = ActionClient(self, NavigateToPose, '/robot1/navigate_to_pose')
        self.states = [self.create_client(GetState, name) for name in (
            '/map_server/get_state', '/robot1/amcl/get_state', '/robot1/bt_navigator/get_state')]
        self.last_feedback = 0.0

    def wait(self, future, seconds):
        rclpy.spin_until_future_complete(self, future, timeout_sec=seconds)
        if not future.done():
            raise TimeoutError('ROS response timed out')
        return future.result()

    def feedback(self, msg):
        now = time.monotonic()
        if now - self.last_feedback >= 2.0:
            self.get_logger().info(f'Distance remaining: {msg.feedback.distance_remaining:.2f} m')
            self.last_feedback = now

    def navigate(self, destination):
        goal_handle = None
        pending = None
        try:
            if destination not in self.waypoints:
                raise ValueError(f'Unknown destination: {destination}')
            if '/slam_toolbox' in [ns.rstrip('/') + '/' + name for name, ns in self.get_node_names_and_namespaces()]:
                raise RuntimeError('Live SLAM is running; use the saved-map home_sim launch instead.')
            for state in self.states:
                if not state.wait_for_service(timeout_sec=5.0):
                    raise RuntimeError('Saved-map localization/Nav2 unavailable; start home_sim first.')
                if self.wait(state.call_async(GetState.Request()), 5.0).current_state.label != 'active':
                    raise RuntimeError('Saved-map localization or Nav2 is not active.')
            if not self.nav.wait_for_server(timeout_sec=10.0):
                raise RuntimeError('NavigateToPose unavailable')
            deadline = time.monotonic() + 5.0
            while not self.get_clock().now().nanoseconds and time.monotonic() < deadline:
                rclpy.spin_once(self, timeout_sec=0.2)
            if not self.get_clock().now().nanoseconds:
                raise RuntimeError('Simulation clock unavailable')
            p = self.waypoints[destination]
            norm = math.hypot(p['z'], p['w'])
            if not all(math.isfinite(p[k]) for k in ('x','y','z','w')) or norm < 1e-9:
                raise ValueError('Invalid waypoint pose')
            goal = NavigateToPose.Goal()
            goal.pose.header.frame_id = self.frame
            goal.pose.header.stamp = self.get_clock().now().to_msg()
            goal.pose.pose.position.x = float(p['x'])
            goal.pose.pose.position.y = float(p['y'])
            goal.pose.pose.orientation.z = p['z']/norm
            goal.pose.pose.orientation.w = p['w']/norm
            self.get_logger().info(f'Sending robot to {destination}')
            pending = self.nav.send_goal_async(goal, feedback_callback=self.feedback)
            goal_handle = self.wait(pending, 20.0)
            if not goal_handle.accepted:
                self.get_logger().error('Goal rejected')
                return False
            result = self.wait(goal_handle.get_result_async(), 300.0)
            if result.status == GoalStatus.STATUS_SUCCEEDED:
                self.get_logger().info(f'Destination reached: {destination}')
                return True
            self.get_logger().error(f'Navigation ended with status {result.status}')
            return False
        except (KeyboardInterrupt, Exception) as exc:
            if pending is not None:
                try:
                    if goal_handle is None:
                        goal_handle = self.wait(pending, 5.0)
                    if goal_handle.accepted:
                        response = self.wait(goal_handle.cancel_goal_async(), 5.0)
                        if response.goals_canceling:
                            self.get_logger().warning('Cancel accepted; check robot has stopped.')
                        else:
                            self.get_logger().warning('Cancel not accepted; check robot state.')
                except Exception:
                    self.get_logger().error('Could not confirm cancellation; stop simulation if needed.')
            self.get_logger().error(f'Navigation interrupted or failed: {exc}')
            if isinstance(exc, KeyboardInterrupt):
                raise
            return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('destination', nargs='?')
    parser.add_argument('--list', action='store_true')
    args = parser.parse_args()
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = None
    try:
        node = DestinationNavigator()
        if args.list or args.destination is None:
            print('\n'.join(node.waypoints))
            return 0
        return 0 if node.navigate(args.destination.lower()) else 1
    except KeyboardInterrupt:
        return 130
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

if __name__ == '__main__':
    raise SystemExit(main())
