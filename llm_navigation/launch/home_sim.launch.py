"""Saved-map alternative to full_sim.launch.py; never starts live SLAM."""
from pathlib import Path
import yaml
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (DeclareLaunchArgument, EmitEvent, IncludeLaunchDescription,
                            LogInfo, RegisterEventHandler, SetEnvironmentVariable, TimerAction)
from launch.event_handlers import OnProcessExit
from launch.events import Shutdown
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    gazebo = Path(get_package_share_directory('gazebo_sim'))
    package = Path(get_package_share_directory('llm_navigation'))
    map_file = package / 'maps' / 'cafe_world_map_v2.yaml'
    with (gazebo / 'config' / 'nav2_params.yaml').open() as f:
        amcl_params = yaml.safe_load(f)['amcl']['ros__parameters']
    amcl_params.update({'use_sim_time': True, 'scan_topic': '/robot1/scan',
                        'map_topic': '/map', 'set_initial_pose': True,
                        'initial_pose.x': ParameterValue(LaunchConfiguration('initial_x'), value_type=float),
                        'initial_pose.y': ParameterValue(LaunchConfiguration('initial_y'), value_type=float),
                        'initial_pose.z': 0.0,
                        'initial_pose.yaw': ParameterValue(LaunchConfiguration('initial_yaw'), value_type=float)})
    tf = [('/tf', '/robot1/tf'), ('/tf_static', '/robot1/tf_static')]
    timeout = ParameterValue(LaunchConfiguration('startup_timeout'), value_type=float)

    def include(path, **kwargs):
        return IncludeLaunchDescription(PythonLaunchDescriptionSource(str(path)), launch_arguments=kwargs.items())

    def check(stage):
        return Node(package='llm_navigation', executable='startup_check', name=f'wait_for_{stage}',
                    output='screen', parameters=[{'stage': stage, 'use_sim_time': True,
                    'timeout_sec': timeout}], remappings=tf)

    def lifecycle(name, nodes, namespace=''):
        return Node(package='nav2_lifecycle_manager', executable='lifecycle_manager', name=name,
                    namespace=namespace, output='screen', parameters=[{'use_sim_time': True,
                    'autostart': True, 'node_names': nodes}])

    sim = include(Path(get_package_share_directory('ros_gz_sim')) / 'launch/gz_sim.launch.py',
                  gz_args=f'-r -v4 {gazebo / "world/cafe.world"}', on_exit_shutdown='true')
    robots = include(gazebo / 'launch/gazebo_multi_nav2_world.launch.py', use_sim_time='true')
    map_server = Node(package='nav2_map_server', executable='map_server', name='map_server',
                      output='screen', parameters=[{'use_sim_time': True, 'yaml_filename': str(map_file),
                      'topic_name': 'map', 'frame_id': 'map'}])
    amcl = Node(package='nav2_amcl', executable='amcl', name='amcl', namespace='robot1',
                output='screen', parameters=[amcl_params], remappings=tf + [('map', '/map')])
    wait_map, wait_nav = check('saved'), check('navigation')
    nav = include(gazebo / 'launch/go2_nav.launch.py')

    def after_map(event, context):
        if context.is_shutdown:
            return []
        if event.returncode:
            return [EmitEvent(event=Shutdown(reason='Saved-map readiness failed'))]
        return [LogInfo(msg='[home] Saved map and TF ready; launching existing Nav2.'), nav, wait_nav]

    def after_nav(event, context):
        if context.is_shutdown:
            return []
        if event.returncode:
            return [EmitEvent(event=Shutdown(reason='Navigation readiness failed'))]
        return [LogInfo(msg='[home] READY: verify AMCL scan alignment in RViz before sending goals.')]

    return LaunchDescription([
        DeclareLaunchArgument('startup_timeout', default_value='300.0'),
        DeclareLaunchArgument('initial_x', default_value='0.0'),
        DeclareLaunchArgument('initial_y', default_value='0.0'),
        DeclareLaunchArgument('initial_yaw', default_value='0.0'),
        SetEnvironmentVariable('QT_QPA_PLATFORM', 'xcb'),
        SetEnvironmentVariable('LIBGL_ALWAYS_SOFTWARE', '1'),
        RegisterEventHandler(OnProcessExit(target_action=wait_map, on_exit=after_map)),
        RegisterEventHandler(OnProcessExit(target_action=wait_nav, on_exit=after_nav)),
        sim,
        TimerAction(period=6.0, actions=[robots]),
        TimerAction(period=18.0, actions=[map_server, lifecycle('lifecycle_manager_map_server', ['map_server']),
                    amcl, lifecycle('lifecycle_manager_localization', ['amcl'], 'robot1'), wait_map]),
    ])
